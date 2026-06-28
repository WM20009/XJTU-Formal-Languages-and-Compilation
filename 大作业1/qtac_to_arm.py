#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QTAC → ARM64 代码生成器
基于 σ-DFA(ℒ) 实现，将 QTAC 中间语言程序转换为 ARM64 汇编代码。

用法:
    python3 qtac_to_arm.py fact.qtac          # 输出到 stdout
    python3 qtac_to_arm.py fact.qtac out.s     # 输出到文件
    python3 qtac_to_arm.py < fact.qtac         # 从 stdin 读取

参考:
    实验指导书：基于中间语言与指令模板的多语言联合DFA构建及鲲鹏环境验证
    中间语言QTAC和指令模板Q2ARM
"""

import sys
import re
import argparse

# ============================================================
# 第1部分: QTAC 词法/语法分析器
# ============================================================

# 关系运算符映射
ROP_MAP = {
    '<':  'LT', '<=': 'LE', '>':  'GT',
    '>=': 'GE', '==': 'EQ', '!=': 'NE',
}

# 双目运算符
BOP_SET = {'+', '-', '*', '/'}

# 指令类型枚举
(
    T_LABEL,       # LABEL l
    T_GOTO_L,      # GOTO l
    T_GOTO_R,      # GOTO qs (qs 为变量名)
    T_IF_RR,       # IF qs rop qt THEN l1 ELSE l2
    T_IF_RI,       # IF qs rop k THEN l1 ELSE l2
    T_RETURN_R,    # RETURN q
    T_RETURN_I,    # RETURN k
    T_ASGN_BOP_RR, # qd = qs bop qt
    T_ASGN_BOP_RI, # qd = qs bop k
    T_ASGN_MOV,    # qd = qs
    T_ASGN_IMM,    # qd = k
    T_LOAD_R,      # qd = M[qs]
    T_LOAD_L,      # qd = M[l]
    T_STORE_R,     # M[qs] = qt
    T_STORE_L,     # M[l] = qs
    T_ADDR_CALC,   # t = qs + k
    T_LOAD_OFF,    # qd = M[t]
    T_STORE_OFF,   # M[t] = qt
    T_NOP,         # NOP / 空指令
) = range(19)

TOKEN_NAMES = [
    "LABEL", "GOTO_L", "GOTO_R", "IF_RR", "IF_RI",
    "RETURN_R", "RETURN_I", "ASGN_BOP_RR", "ASGN_BOP_RI",
    "ASGN_MOV", "ASGN_IMM", "LOAD_R", "LOAD_L",
    "STORE_R", "STORE_L", "ADDR_CALC", "LOAD_OFF", "STORE_OFF", "NOP"
]


class QTACInstruction:
    """QTAC 指令的解析表示"""
    __slots__ = ('type', 'raw', 'params')

    def __init__(self, typ, raw, params):
        self.type = typ
        self.raw = raw          # 原始指令文本
        self.params = params    # 参数字典

    def __repr__(self):
        return f"<{TOKEN_NAMES[self.type]} {self.params}>"


def is_var(name):
    """判断是否为变量名（临时变量 Ti 或数据变量如 n, a）"""
    return re.match(r'^[A-Za-z_]\w*$', name) is not None and not is_label(name)


def is_label(name):
    """判断是否为标号名（形式为 Li）"""
    return re.match(r'^L\d+$', name) is not None


def is_immediate(s):
    """判断是否为立即数（整数）"""
    return re.match(r'^-?\d+$', s) is not None


def classify_store(inst_text):
    """
    分类存储指令: M[addr] = val
    返回 (token_type, params) 或 None
    """
    # 模式: M[l] = qs
    m = re.match(r'^M\[([A-Za-z_]\w*)\]\s*=\s*([A-Za-z_]\w*)$', inst_text)
    if m:
        addr, val = m.group(1), m.group(2)
        if is_label(addr):
            return (T_STORE_L, {'addr_l': addr, 'val': val})
        else:
            return (T_STORE_R, {'addr': addr, 'val': val})
    return None


def classify_load(inst_text):
    """
    分类加载指令: qd = M[addr]
    返回 (token_type, params) 或 None
    """
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*M\[([A-Za-z_]\w*)\]$', inst_text)
    if m:
        dest, addr = m.group(1), m.group(2)
        if is_label(addr):
            return (T_LOAD_L, {'dest': dest, 'addr_l': addr})
        else:
            return (T_LOAD_R, {'dest': dest, 'addr': addr})
    return None


def classify_assign(inst_text):
    """
    分类赋值指令: qd = expr
    返回 (token_type, params) 或 None
    """
    # qd = qs bop qt  (双目寄存器-寄存器)
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\s*([+\-*/])\s*([A-Za-z_]\w*)$', inst_text)
    if m:
        dest, src1, op, src2 = m.group(1), m.group(2), m.group(3), m.group(4)
        return (T_ASGN_BOP_RR, {'dest': dest, 'src1': src1, 'bop': op, 'src2': src2})

    # qd = qs bop k  (双目寄存器-立即数)
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\s*([+\-*/])\s*(-?\d+)$', inst_text)
    if m:
        dest, src1, op, imm = m.group(1), m.group(2), m.group(3), m.group(4)
        return (T_ASGN_BOP_RI, {'dest': dest, 'src1': src1, 'bop': op, 'k': imm})

    # qd = qs + k  (有可能是地址计算 ADDR_CALC)
    # 需要进一步判断：如果 dest 是临时变量且后续是 M[dest] 则为地址计算
    # 这里先当作 ADDR_CALC 处理，如果不是，在 DFA 中会被当作 ASGN_BOP_RI
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\s*\+\s*(-?\d+)$', inst_text)
    if m:
        dest, base, offset = m.group(1), m.group(2), m.group(3)
        return (T_ADDR_CALC, {'dest': dest, 'base': base, 'k': offset})

    # qd = qs  (寄存器传送)
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)$', inst_text)
    if m:
        dest, src = m.group(1), m.group(2)
        return (T_ASGN_MOV, {'dest': dest, 'src': src})

    # qd = k  (加载立即数)
    m = re.match(r'^([A-Za-z_]\w*)\s*=\s*(-?\d+)$', inst_text)
    if m:
        dest, imm = m.group(1), m.group(2)
        return (T_ASGN_IMM, {'dest': dest, 'k': imm})

    return None


def classify_if(inst_text):
    """
    分类条件跳转指令: IF q rop a THEN l1 ELSE l2
    返回 (token_type, params) 或 None
    """
    m = re.match(
        r'^IF\s+([A-Za-z_]\w*)\s*('
        r'<=|>=|!=|==|<|>'
        r')\s*([A-Za-z_]\w*|-?\d+)\s+THEN\s+(L\d+)\s+ELSE\s+(L\d+)$',
        inst_text
    )
    if m:
        qs, rop, a, l1, l2 = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if is_immediate(a):
            return (T_IF_RI, {'qs': qs, 'rop': rop, 'k': a, 'l1': l1, 'l2': l2})
        else:
            return (T_IF_RR, {'qs': qs, 'rop': rop, 'qt': a, 'l1': l1, 'l2': l2})
    return None


def parse_instruction(inst_text):
    """解析单条 QTAC 指令，返回 QTACInstruction"""
    inst_text = inst_text.strip()
    if not inst_text:
        return QTACInstruction(T_NOP, inst_text, {})

    # LABEL l
    m = re.match(r'^LABEL\s+(L\d+)$', inst_text)
    if m:
        return QTACInstruction(T_LABEL, inst_text, {'l': m.group(1)})

    # GOTO l
    m = re.match(r'^GOTO\s+(L\d+)$', inst_text)
    if m:
        return QTACInstruction(T_GOTO_L, inst_text, {'l': m.group(1)})

    # GOTO qs (间接跳转)
    m = re.match(r'^GOTO\s+([A-Za-z_]\w*)$', inst_text)
    if m:
        return QTACInstruction(T_GOTO_R, inst_text, {'qs': m.group(1)})

    # RETURN q
    m = re.match(r'^RETURN\s+([A-Za-z_]\w*)$', inst_text)
    if m:
        val = m.group(1)
        if is_immediate(val):
            return QTACInstruction(T_RETURN_I, inst_text, {'k': val})
        else:
            return QTACInstruction(T_RETURN_R, inst_text, {'q': val})

    # RETURN k
    m = re.match(r'^RETURN\s+(-?\d+)$', inst_text)
    if m:
        return QTACInstruction(T_RETURN_I, inst_text, {'k': m.group(1)})

    # IF q rop a THEN l1 ELSE l2
    result = classify_if(inst_text)
    if result:
        typ, params = result
        return QTACInstruction(typ, inst_text, params)

    # M[addr] = val
    result = classify_store(inst_text)
    if result:
        typ, params = result
        return QTACInstruction(typ, inst_text, params)

    # qd = M[addr]
    result = classify_load(inst_text)
    if result:
        typ, params = result
        return QTACInstruction(typ, inst_text, params)

    # qd = expr (各种赋值)
    result = classify_assign(inst_text)
    if result:
        typ, params = result
        return QTACInstruction(typ, inst_text, params)

    # NOP ( unrecognized / empty )
    return QTACInstruction(T_NOP, inst_text, {})


def parse_qtac(source):
    """
    解析 QTAC 源程序，返回 (program_name, instruction_list)
    语法: d@code=[ QTAC-ins; QTAC-ins; ... ]
    """
    # 去掉注释和多余空白
    source = source.strip()

    # 匹配程序头部: name@code=[ ... ]
    m = re.match(r'^([A-Za-z_]\w*)\s*@\s*code\s*=\s*\[(.*)\]$', source, re.DOTALL)
    if not m:
        raise ValueError("无法解析 QTAC 程序头，期望格式: name@code=[...]")

    prog_name = m.group(1)
    body = m.group(2)

    # 按分号分割指令
    # 先用换行和空白规范化
    body = body.replace('\n', ' ').replace('\r', ' ')
    raw_parts = body.split(';')

    instructions = []
    for part in raw_parts:
        part = part.strip()
        if part:
            instructions.append(parse_instruction(part))

    return prog_name, instructions


# ============================================================
# 第2部分: σ-DFA 状态机
# ============================================================

# DFA 状态
S_START  = 0  # q₀: 初始状态
S_IF_RR  = 1  # q₁: 等待 LABEL after IF reg-reg
S_IF_RI  = 2  # q₂: 等待 LABEL after IF reg-imm
S_ADDR   = 3  # q₃: 等待 LOAD_OFF 或 STORE_OFF

STATE_NAMES = ["q0", "q1(IF_RR)", "q2(IF_RI)", "q3(ADDR)"]

# Jrop 映射表: rop → ARM condition
JROP = {
    '<':  'B.LT', '<=': 'B.LE', '>':  'B.GT',
    '>=': 'B.GE', '==': 'B.EQ', '!=': 'B.NE',
}

# Jrop' 映射表 (取反条件)
JROP_PRIME = {
    '<':  'B.GE', '<=': 'B.GT', '>':  'B.LE',
    '>=': 'B.LT', '==': 'B.NE', '!=': 'B.EQ',
}

# Xaop 映射表: bop → ARM instruction
XAOP = {
    '+': 'ADD', '-': 'SUB', '*': 'MUL', '/': 'SDIV',
}

# Kaop 映射表 (仅 ADD/SUB 用于立即数)
KAOP = {
    '+': 'ADD', '-': 'SUB',
}

# Xcr 寄存器池 (X9–X15)
XCR_POOL = [f'X{i}' for i in range(9, 16)]
_xcr_index = 0


def get_xcr():
    """获取下一个可用的 Xcr 寄存器（轮转）"""
    global _xcr_index
    reg = XCR_POOL[_xcr_index]
    _xcr_index = (_xcr_index + 1) % len(XCR_POOL)
    return reg


class RegisterAllocator:
    """
    寄存器分配器
    - QTAC 变量名 (Ti, 数据变量) → ARM64 X0–X8
    - X9–X15 保留为 Xcr
    - 固定映射：按首次出现顺序分配
    """

    def __init__(self):
        self.var_to_reg = {}   # QTAC变量名 → ARM寄存器 (X0–X8)
        self.reg_to_var = {}   # ARM寄存器 → QTAC变量名
        self.reg_pool = [f'X{i}' for i in range(9)]  # X0–X8 (X0 兼返回值)
        self.next_idx = 0
        self._used_regs = set()

    def pre_register(self, var_name, reg):
        """预分配：将变量名映射到指定寄存器（用于与main初始化对齐）"""
        if reg in self._used_regs:
            old_var = self.reg_to_var.get(reg)
            raise RuntimeError(
                f"寄存器 {reg} 已被变量 '{old_var}' 占用，"
                f"无法预分配给 '{var_name}'"
            )
        self.var_to_reg[var_name] = reg
        self.reg_to_var[reg] = var_name
        self._used_regs.add(reg)
        # 从 pool 中移除已使用的寄存器
        if reg in self.reg_pool:
            idx = self.reg_pool.index(reg)
            if idx <= self.next_idx:
                # 该寄存器已被标记为已分配
                pass

    def get_reg(self, var_name):
        """获取变量对应的 ARM 寄存器，若不存在则分配"""
        if var_name in self.var_to_reg:
            return self.var_to_reg[var_name]
        # 跳过已被预分配的寄存器
        while self.next_idx < len(self.reg_pool):
            reg = self.reg_pool[self.next_idx]
            self.next_idx += 1
            if reg not in self._used_regs:
                self._used_regs.add(reg)
                self.var_to_reg[var_name] = reg
                self.reg_to_var[reg] = var_name
                return reg
        raise RuntimeError(f"寄存器耗尽！无法为变量 '{var_name}' 分配寄存器")

    def has_reg(self, var_name):
        return var_name in self.var_to_reg

    def xreg(self, var_name):
        """获取变量的 ARM 寄存器名（用于代码生成）"""
        return self.get_reg(var_name)


class ARMCodeEmitter:
    """ARM64 汇编代码输出管理器"""

    def __init__(self, func_name):
        self.func_name = func_name
        self.lines = []
        self.indent = "    "

    def emit(self, code):
        """输出一行 ARM 代码"""
        if code.endswith(':') and not code.startswith(self.indent):
            self.lines.append(code)
        else:
            self.lines.append(f"{self.indent}{code}")

    def emit_raw(self, text):
        self.lines.append(text)

    def get_output(self, n_reg, a_reg, n_init, a_init):
        """生成完整的 ARM64 汇编文件，包含 main 入口"""
        lines = []
        lines.append("    .section .text")
        lines.append("    .globl main")
        lines.append("")
        lines.append("main:")
        lines.append(f"    MOV {n_reg}, #{n_init}       // n = {n_init}")
        lines.append(f"    MOV {a_reg}, #{a_init}       // a = {a_init}")
        for line in self.lines:
            lines.append(line)
        # 如果最后没有 RET，添加一个
        last_code = self.lines[-1] if self.lines else ""
        if not last_code.strip().startswith('RET'):
            lines.append(f"    MOV X0, {a_reg}")
            lines.append("    RET")
        return '\n'.join(lines)


class DFACodeGenerator:
    """基于 σ-DFA 的 QTAC→ARM64 代码生成器"""

    def __init__(self, prog_name, n_init=5, a_init=1):
        self.prog_name = prog_name
        self.n_init = n_init
        self.a_init = a_init
        self.regs = RegisterAllocator()
        # 预分配数据变量 n 和 a，与 main 初始化保持一致
        self.regs.pre_register('n', 'X4')
        self.regs.pre_register('a', 'X5')
        self.emitter = ARMCodeEmitter(prog_name)
        self.state = S_START
        self.aux = None  # 辅助信息

    def generate(self, instructions):
        """主循环：逐条处理 QTAC 指令，运行 DFA"""
        pending_inst = None  # 需要重新处理的指令

        i = 0
        while i < len(instructions):
            inst = instructions[i]

            # 如果需要重新处理（如 q1/q2 退出时），跳过后面的 i++
            reprocess = pending_inst is not None
            if reprocess:
                inst = pending_inst
                pending_inst = None
            else:
                i += 1

            # 跳过空指令
            if inst.type == T_NOP:
                continue

            # 根据当前状态和输入符号执行转移
            next_state, arm_codes = self._transition(self.state, inst)

            # 输出 ARM 代码
            for code in arm_codes:
                self.emitter.emit(code)

            # 如果状态从 q1/q2 回到 q0 且不是 LABEL 匹配，需要重新处理当前指令
            if self.state in (S_IF_RR, S_IF_RI) and next_state == S_START:
                if inst.type != T_LABEL:
                    # 已经在 _transition 中处理了（先输出 CMP+B，然后重新处理）
                    pending_inst = inst
                    self.state = next_state
                    continue

            self.state = next_state

    def _transition(self, state, inst):
        """
        DFA 转移函数 δ: Q × Σ → Q
        返回 (next_state, [arm_code_strings])
        """
        typ = inst.type
        p = inst.params

        if state == S_START:
            return self._from_start(inst)

        elif state == S_IF_RR:
            return self._from_if_rr(inst)

        elif state == S_IF_RI:
            return self._from_if_ri(inst)

        elif state == S_ADDR:
            return self._from_addr(inst)

        else:
            return S_START, [f"// ERROR: unknown state"]

    def _from_start(self, inst):
        """从 q₀ 出发的转移"""
        typ, p = inst.type, inst.params

        # s₀: LABEL l
        if typ == T_LABEL:
            return S_START, [f"{p['l']}:"]

        # s₁: GOTO l
        elif typ == T_GOTO_L:
            return S_START, [f"B {p['l']}"]

        # s₂: GOTO qs
        elif typ == T_GOTO_R:
            xs = self.regs.xreg(p['qs'])
            return S_START, [f"BR {xs}"]

        # s₃: IF qs rop qt THEN l1 ELSE l2
        elif typ == T_IF_RR:
            self.aux = {
                'type': 'IF_RR',
                'qs': p['qs'], 'rop': p['rop'], 'qt': p['qt'],
                'l1': p['l1'], 'l2': p['l2'],
            }
            return S_IF_RR, []

        # s₄: IF qs rop k THEN l1 ELSE l2
        elif typ == T_IF_RI:
            self.aux = {
                'type': 'IF_RI',
                'qs': p['qs'], 'rop': p['rop'], 'k': p['k'],
                'l1': p['l1'], 'l2': p['l2'],
            }
            return S_IF_RI, []

        # s₅: RETURN q
        elif typ == T_RETURN_R:
            xq = self.regs.xreg(p['q'])
            return S_START, [f"MOV X0, {xq}", "RET"]

        # s₆: RETURN k
        elif typ == T_RETURN_I:
            return S_START, [f"MOV X0, #{p['k']}", "RET"]

        # s₇: qd = qs bop qt
        elif typ == T_ASGN_BOP_RR:
            xd = self.regs.xreg(p['dest'])
            xs = self.regs.xreg(p['src1'])
            xt = self.regs.xreg(p['src2'])
            aop = XAOP[p['bop']]
            return S_START, [f"{aop} {xd}, {xs}, {xt}"]

        # s₈: qd = qs bop k
        elif typ == T_ASGN_BOP_RI:
            xd = self.regs.xreg(p['dest'])
            xs = self.regs.xreg(p['src1'])
            aop = KAOP[p['bop']]
            return S_START, [f"{aop} {xd}, {xs}, #{p['k']}"]

        # s₉: qd = qs
        elif typ == T_ASGN_MOV:
            xd = self.regs.xreg(p['dest'])
            xs = self.regs.xreg(p['src'])
            return S_START, [f"MOV {xd}, {xs}"]

        # s₁₀: qd = k
        elif typ == T_ASGN_IMM:
            xd = self.regs.xreg(p['dest'])
            return S_START, [f"MOV {xd}, #{p['k']}"]

        # s₁₁: qd = M[qs]
        elif typ == T_LOAD_R:
            xd = self.regs.xreg(p['dest'])
            xs = self.regs.xreg(p['addr'])
            return S_START, [f"LDR {xd}, [{xs}]"]

        # s₁₂: qd = M[l]
        elif typ == T_LOAD_L:
            xd = self.regs.xreg(p['dest'])
            xcr = get_xcr()
            return S_START, [
                f"LDR {xcr}, ={p['addr_l']}",
                f"LDR {xd}, [{xcr}]"
            ]

        # s₁₃: M[qs] = qt
        elif typ == T_STORE_R:
            xs = self.regs.xreg(p['addr'])
            xt = self.regs.xreg(p['val'])
            return S_START, [f"STR {xt}, [{xs}]"]

        # s₁₄: M[l] = qs
        elif typ == T_STORE_L:
            xcr = get_xcr()
            xs = self.regs.xreg(p['val'])
            return S_START, [
                f"LDR {xcr}, ={p['addr_l']}",
                f"STR {xs}, [{xcr}]"
            ]

        # s₁₅: t = qs + k (地址计算)
        elif typ == T_ADDR_CALC:
            self.aux = {
                'type': 'ADDR',
                't': p['dest'], 'qs': p['base'], 'k': p['k'],
            }
            return S_ADDR, []

        # s₁₆: qd = M[t] (偏移加载，应跟随 ADDR_CALC)
        elif typ == T_LOAD_R:
            # 检查是否匹配 aux 中的地址计算
            if self.aux and self.aux['type'] == 'ADDR' and self.aux['t'] == p['addr']:
                # 偏移加载模式
                xd = self.regs.xreg(p['dest'])
                xs = self.regs.xreg(self.aux['qs'])
                k = self.aux['k']
                self.aux = None
                return S_START, [f"LDR {xd}, [{xs}, #{k}]"]
            else:
                # 普通加载
                xd = self.regs.xreg(p['dest'])
                xs = self.regs.xreg(p['addr'])
                return S_START, [f"LDR {xd}, [{xs}]"]

        # s₁₇: M[t] = qt (偏移存储，应跟随 ADDR_CALC)
        elif typ == T_STORE_R:
            if self.aux and self.aux['type'] == 'ADDR' and self.aux['t'] == p['addr']:
                # 偏移存储模式
                xs = self.regs.xreg(self.aux['qs'])
                xt_reg = self.regs.xreg(p['val'])
                k = self.aux['k']
                self.aux = None
                return S_START, [f"STR {xt_reg}, [{xs}, #{k}]"]
            else:
                # 普通存储
                xs = self.regs.xreg(p['addr'])
                xt = self.regs.xreg(p['val'])
                return S_START, [f"STR {xt}, [{xs}]"]

        # s₁₀ (fallback for ADDR_CALC as regular add): handled above

        else:
            return S_START, [f"// UNKNOWN: {inst.raw}"]

    def _from_if_rr(self, inst):
        """从 q₁ 出发的转移 (等待 LABEL after IF reg-reg)"""
        aux = self.aux
        xs = self.regs.xreg(aux['qs'])
        xt = self.regs.xreg(aux['qt'])
        rop = aux['rop']
        l1, l2 = aux['l1'], aux['l2']

        codes = [f"CMP {xs}, {xt}"]

        if inst.type == T_LABEL:
            lab = inst.params['l']
            if lab == l2:
                # IF ... THEN l1 ELSE l2; LABEL l2  → CMP; Jrop l1; l2:
                codes.append(f"{JROP[rop]} {l1}")
                codes.append(f"{l2}:")
                self.aux = None
                return S_START, codes
            elif lab == l1:
                # IF ... THEN l1 ELSE l2; LABEL l1  → CMP; Jrop' l2; l1:
                codes.append(f"{JROP_PRIME[rop]} {l2}")
                codes.append(f"{l1}:")
                self.aux = None
                return S_START, codes

        # 其他情况：单独的 IF 或 LABEL 不匹配
        # IF ... THEN l1 ELSE l2 → CMP; Jrop l1; B l2
        codes.append(f"{JROP[rop]} {l1}")
        codes.append(f"B {l2}")
        self.aux = None
        return S_START, codes

    def _from_if_ri(self, inst):
        """从 q₂ 出发的转移 (等待 LABEL after IF reg-imm)"""
        aux = self.aux
        xs = self.regs.xreg(aux['qs'])
        k = aux['k']
        rop = aux['rop']
        l1, l2 = aux['l1'], aux['l2']

        codes = [f"CMP {xs}, #{k}"]

        if inst.type == T_LABEL:
            lab = inst.params['l']
            if lab == l2:
                codes.append(f"{JROP[rop]} {l1}")
                codes.append(f"{l2}:")
                self.aux = None
                return S_START, codes
            elif lab == l1:
                codes.append(f"{JROP_PRIME[rop]} {l2}")
                codes.append(f"{l1}:")
                self.aux = None
                return S_START, codes

        # 单独的 IF
        codes.append(f"{JROP[rop]} {l1}")
        codes.append(f"B {l2}")
        self.aux = None
        return S_START, codes

    def _from_addr(self, inst):
        """从 q₃ 出发的转移 (等待 LOAD_OFF 或 STORE_OFF)"""
        aux = self.aux
        xs = self.regs.xreg(aux['qs'])
        k = aux['k']
        t_var = aux['t']

        typ, p = inst.type, inst.params

        # s₁₆: qd = M[t] (t == tlast)
        if typ == T_LOAD_R and p['addr'] == t_var:
            xd = self.regs.xreg(p['dest'])
            self.aux = None
            return S_START, [f"LDR {xd}, [{xs}, #{k}]"]

        # s₁₇: M[t] = qt (t == tlast)
        elif typ == T_STORE_R and p['addr'] == t_var:
            xt = self.regs.xreg(p['val'])
            self.aux = None
            return S_START, [f"STR {xt}, [{xs}, #{k}]"]

        # 不匹配：当作普通 ADD + 重新处理当前指令
        # 将 t = qs + k 当作普通立即数加法
        td = self.regs.xreg(t_var)
        codes = [f"ADD {td}, {xs}, #{k}"]
        # 注意：当前指令需要被重新处理！
        # 这里通过 return 让 generate() 自行处理
        self.aux = None
        return S_START, codes

    def get_output(self):
        n_reg = self.regs.xreg('n')
        a_reg = self.regs.xreg('a')
        return self.emitter.get_output(n_reg, a_reg, self.n_init, self.a_init)


# ============================================================
# 第3部分: 主程序入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description='QTAC → ARM64 代码生成器 (基于 σ-DFA)'
    )
    parser.add_argument(
        'input', nargs='?', default=None,
        help='输入 QTAC 文件 (默认从 stdin 读取)'
    )
    parser.add_argument(
        'output', nargs='?', default=None,
        help='输出 ARM 汇编文件 (默认输出到 stdout)'
    )
    parser.add_argument(
        '-n', type=int, default=5,
        help='fact 函数参数 n 的初始值 (默认: 5)'
    )
    parser.add_argument(
        '-a', type=int, default=1,
        help='fact 函数参数 a 的初始值 (默认: 1)'
    )
    parser.add_argument(
        '-v', '--verbose', action='store_true',
        help='显示 DFA 运行轨迹'
    )

    args = parser.parse_args()

    # 读取输入
    if args.input:
        with open(args.input, 'r', encoding='utf-8') as f:
            source = f.read()
    else:
        source = sys.stdin.read()

    # 解析 QTAC
    prog_name, instructions = parse_qtac(source)

    if args.verbose:
        print(f"; 程序名: {prog_name}", file=sys.stderr)
        print(f"; 指令数: {len(instructions)}", file=sys.stderr)
        for i, inst in enumerate(instructions):
            print(f"; [{i}] {TOKEN_NAMES[inst.type]}: {inst.raw}", file=sys.stderr)

    # DFA 代码生成
    gen = DFACodeGenerator(prog_name, n_init=args.n, a_init=args.a)

    if args.verbose:
        print("; --- DFA Trace ---", file=sys.stderr)

    gen.generate(instructions)
    output = gen.get_output()

    # 输出
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(output)
            f.write('\n')
        print(f"生成完成: {args.output}")
    else:
        print(output)


if __name__ == '__main__':
    main()
