#!/usr/bin/env python3
"""
QCompiler for the course assignment.

Pipeline:
QL source -> tokens -> recursive-descent QAST -> QTAC + symbol table
          -> ARM64 assembly -> peephole optimized ARM64 assembly
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


KEYWORDS = {"int", "void", "if", "else", "while", "return"}
TOKEN_SPEC = [
    ("COMMENT", r"//[^\n]*"),
    ("NUMBER", r"[0-9]+"),
    ("ID", r"[A-Za-z]+"),
    ("OP", r"\+=|==|!=|<=|>=|&&|\|\||[+\-*/=<>!]"),
    ("PUNC", r"[{}()\[\];,]"),
    ("NEWLINE", r"\n"),
    ("SKIP", r"[ \t\r]+"),
    ("MISMATCH", r"."),
]
TOKEN_RE = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPEC))


@dataclass
class Token:
    typ: str
    value: str
    line: int
    col: int

    def dump(self) -> str:
        return f"({self.typ}, {self.value})"


def lex(source: str) -> List[Token]:
    tokens: List[Token] = []
    line, line_start = 1, 0
    source = source.replace("–", "-").replace("−", "-").replace("×", "*")
    for mo in TOKEN_RE.finditer(source):
        kind = mo.lastgroup or "MISMATCH"
        value = mo.group()
        col = mo.start() - line_start + 1
        if kind == "NEWLINE":
            line += 1
            line_start = mo.end()
            continue
        if kind in {"SKIP", "COMMENT"}:
            continue
        if kind == "ID" and value in KEYWORDS:
            kind = "KEY"
        if kind == "MISMATCH":
            raise SyntaxError(f"Illegal character {value!r} at {line}:{col}")
        tokens.append(Token(kind, value, line, col))
    tokens.append(Token("EOF", "$", line, 1))
    return tokens


@dataclass
class Node:
    kind: str
    fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        result = {"kind": self.kind}
        for key, value in self.fields.items():
            result[key] = to_jsonable(value)
        return result


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Node):
        return value.to_dict()
    if isinstance(value, list):
        return [to_jsonable(v) for v in value]
    return value


class Parser:
    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.i = 0

    def cur(self) -> Token:
        return self.tokens[self.i]

    def peek(self, n: int = 1) -> Token:
        return self.tokens[self.i + n]

    def at(self, value: str) -> bool:
        return self.cur().value == value

    def match(self, value: str) -> bool:
        if self.at(value):
            self.i += 1
            return True
        return False

    def expect(self, value: str) -> Token:
        tok = self.cur()
        if tok.value != value:
            raise SyntaxError(f"Expected {value!r}, got {tok.value!r} at {tok.line}:{tok.col}")
        self.i += 1
        return tok

    def expect_typ(self, typ: str) -> Token:
        tok = self.cur()
        if tok.typ != typ:
            raise SyntaxError(f"Expected {typ}, got {tok.typ}/{tok.value!r} at {tok.line}:{tok.col}")
        self.i += 1
        return tok

    def parse(self) -> Node:
        block = self.parse_block(top_level=True)
        self.expect("$")
        decls = [s for s in block.fields["items"] if s.kind in {"DVar", "DFunc"}]
        stmts = [s for s in block.fields["items"] if s.kind not in {"DVar", "DFunc"}]
        return Node("P", {"decls": decls, "stmts": stmts})

    def parse_block(self, top_level: bool = False) -> Node:
        self.expect("{")
        items: List[Node] = []
        while not self.at("}"):
            if self.cur().value in {"int", "void"}:
                items.append(self.parse_decl())
            else:
                items.append(self.parse_stmt())
        self.expect("}")
        return Node("B", {"items": items, "top_level": top_level})

    def parse_type(self) -> str:
        tok = self.cur()
        if tok.value not in {"int", "void"}:
            raise SyntaxError(f"Expected type at {tok.line}:{tok.col}")
        self.i += 1
        return tok.value

    def parse_decl(self) -> Node:
        typ = self.parse_type()
        name = self.expect_typ("ID").value
        if self.match("("):
            params = self.parse_params()
            self.expect(")")
            body = self.parse_block()
            return Node("DFunc", {"type": typ, "name": name, "params": params, "body": body})
        dims = self.parse_array_dims()
        self.expect(";")
        return Node("DVar", {"type": typ, "name": name, "dims": dims})

    def parse_array_dims(self) -> List[Optional[Node]]:
        dims: List[Optional[Node]] = []
        while self.match("["):
            if self.match("]"):
                dims.append(None)
            else:
                dims.append(self.parse_expr())
                self.expect("]")
        return dims

    def parse_params(self) -> List[Node]:
        params: List[Node] = []
        while not self.at(")"):
            typ = self.parse_type()
            name = self.expect_typ("ID").value
            dims = self.parse_array_dims()
            params.append(Node("Param", {"type": typ, "name": name, "dims": dims}))
            self.expect(";")
        return params

    def parse_stmt(self) -> Node:
        if self.match(";"):
            return Node("NOP")
        if self.at("{"):
            return self.parse_block()
        if self.match("if"):
            self.expect("(")
            cond = self.parse_cond()
            self.expect(")")
            then_stmt = self.parse_stmt()
            else_stmt = self.parse_stmt() if self.match("else") else None
            return Node("IF", {"cond": cond, "then": then_stmt, "else": else_stmt})
        if self.match("while"):
            self.expect("(")
            cond = self.parse_cond()
            self.expect(")")
            body = self.parse_stmt()
            return Node("WHILE", {"cond": cond, "body": body})
        if self.match("return"):
            value = self.parse_expr()
            self.expect(";")
            return Node("RETURN", {"value": value})
        expr = self.parse_expr()
        self.expect(";")
        return Node("SExpr", {"expr": expr})

    def parse_cond(self) -> Node:
        return self.parse_or()

    def parse_or(self) -> Node:
        node = self.parse_and()
        while self.match("||"):
            node = Node("OR", {"left": node, "right": self.parse_and()})
        return node

    def parse_and(self) -> Node:
        node = self.parse_not()
        while self.match("&&"):
            node = Node("AND", {"left": node, "right": self.parse_not()})
        return node

    def parse_not(self) -> Node:
        if self.match("!"):
            return Node("NOT", {"expr": self.parse_not()})
        left = self.parse_expr()
        if self.cur().value in {"<", "<=", ">", ">=", "==", "!="}:
            op = self.cur().value
            self.i += 1
            return Node("ROP", {"op": op, "left": left, "right": self.parse_expr()})
        return Node("NZ", {"expr": left})

    def parse_expr(self) -> Node:
        return self.parse_assign()

    def parse_assign(self) -> Node:
        left = self.parse_add()
        if self.cur().value in {"=", "+="}:
            op = self.cur().value
            self.i += 1
            right = self.parse_assign()
            return Node("AOP", {"op": op, "left": left, "right": right})
        return left

    def parse_add(self) -> Node:
        node = self.parse_mul()
        while self.cur().value in {"+", "-"}:
            op = self.cur().value
            self.i += 1
            node = Node("AOP", {"op": op, "left": node, "right": self.parse_mul()})
        return node

    def parse_mul(self) -> Node:
        node = self.parse_unary()
        while self.cur().value in {"*", "/"}:
            op = self.cur().value
            self.i += 1
            node = Node("AOP", {"op": op, "left": node, "right": self.parse_unary()})
        return node

    def parse_unary(self) -> Node:
        if self.match("-"):
            return Node("UOP", {"op": "-", "expr": self.parse_unary()})
        return self.parse_primary()

    def parse_primary(self) -> Node:
        if self.match("("):
            if self.looks_like_cond_until_rparen():
                node = self.parse_cond()
            else:
                node = self.parse_expr()
            self.expect(")")
            return node
        if self.cur().typ == "NUMBER":
            return Node("NUM", {"value": int(self.expect_typ("NUMBER").value)})
        name = self.expect_typ("ID").value
        if self.match("("):
            args = self.parse_args()
            self.expect(")")
            return Node("Call", {"name": name, "args": args})
        node: Node = Node("ID", {"name": name})
        while self.match("["):
            if self.match("]"):
                node = Node("ArrayName", {"base": node})
            else:
                idx = self.parse_expr()
                self.expect("]")
                node = Node("ArrayAccess", {"base": node, "index": idx})
        return node

    def looks_like_cond_until_rparen(self) -> bool:
        depth = 0
        j = self.i
        while j < len(self.tokens):
            v = self.tokens[j].value
            if v == "(":
                depth += 1
            elif v == ")":
                if depth == 0:
                    return False
                depth -= 1
            elif depth == 0 and v in {"<", "<=", ">", ">=", "==", "!=", "&&", "||"}:
                return True
            j += 1
        return False

    def parse_args(self) -> List[Node]:
        args: List[Node] = []
        while not self.at(")"):
            args.append(self.parse_expr())
            self.expect(",")
        return args


class TacGen:
    def __init__(self):
        self.temp_i = 0
        self.label_i = 0
        self.lines: List[str] = []
        self.symbols: List[Dict[str, Any]] = []
        self.func_locals: Dict[str, List[str]] = {}
        self.current_func = "_start"

    def temp(self) -> str:
        name = f"t{self.temp_i}"
        self.temp_i += 1
        return name

    def label(self) -> str:
        name = f"l{self.label_i}"
        self.label_i += 1
        return name

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def generate(self, ast: Node) -> Tuple[List[str], List[Dict[str, Any]]]:
        globals_: List[Node] = []
        funcs: List[Node] = []
        stmts: List[Node] = []
        for item in ast.fields["decls"] + ast.fields["stmts"]:
            if item.kind == "DFunc":
                funcs.append(item)
            elif item.kind == "DVar":
                globals_.append(item)
            else:
                stmts.append(item)
        for decl in globals_:
            size = 8
            dims = decl.fields["dims"]
            if dims:
                n = dims[0].fields.get("value", 1) if dims[0] else 1
                size *= int(n)
            self.symbols.append({"scope": "global", "name": decl.fields["name"], "kind": "array" if dims else "var", "type": decl.fields["type"], "bytes": size})
            self.emit(f"i{size} {decl.fields['name']};")
        for func in funcs:
            self.gen_func(func)
        self.current_func = "_start"
        for stmt in stmts:
            self.gen_stmt(stmt)
        return self.lines, self.symbols

    def gen_func(self, func: Node) -> None:
        name = func.fields["name"]
        self.current_func = name
        params = [p.fields["name"] for p in func.fields["params"]]
        self.symbols.append({"scope": "global", "name": name, "kind": "function", "type": func.fields["type"], "params": params})
        for p in func.fields["params"]:
            self.symbols.append({"scope": name, "name": p.fields["name"], "kind": "param", "type": p.fields["type"], "array": bool(p.fields["dims"])})
        self.func_locals[name] = []
        self.emit(f"define {name}({', '.join(params)}){{")
        self.emit(f"LABEL {name};")
        for item in func.fields["body"].fields["items"]:
            if item.kind == "DVar":
                self.symbols.append({"scope": name, "name": item.fields["name"], "kind": "local", "type": item.fields["type"], "array": bool(item.fields["dims"])})
                self.func_locals[name].append(item.fields["name"])
            else:
                self.gen_stmt(item)
        if func.fields["type"] == "void":
            self.emit("RETURN 0;")
        self.emit("}")

    def gen_stmt(self, stmt: Node) -> None:
        if stmt.kind in {"NOP", "DVar"}:
            return
        if stmt.kind == "B":
            for item in stmt.fields["items"]:
                if item.kind == "DVar":
                    self.symbols.append({"scope": self.current_func, "name": item.fields["name"], "kind": "local", "type": item.fields["type"], "array": bool(item.fields["dims"])})
                    self.func_locals.setdefault(self.current_func, []).append(item.fields["name"])
                else:
                    self.gen_stmt(item)
            return
        if stmt.kind == "SExpr":
            self.gen_expr(stmt.fields["expr"])
            return
        if stmt.kind == "RETURN":
            value = self.gen_expr(stmt.fields["value"])
            self.emit(f"RETURN {value};")
            return
        if stmt.kind == "IF":
            l_then, l_else, l_end = self.label(), self.label(), self.label()
            self.gen_cond(stmt.fields["cond"], l_then, l_else)
            self.emit(f"LABEL {l_then};")
            self.gen_stmt(stmt.fields["then"])
            self.emit(f"GOTO {l_end};")
            self.emit(f"LABEL {l_else};")
            if stmt.fields["else"]:
                self.gen_stmt(stmt.fields["else"])
            self.emit(f"LABEL {l_end};")
            return
        if stmt.kind == "WHILE":
            l_head, l_body, l_end = self.label(), self.label(), self.label()
            self.emit(f"LABEL {l_head};")
            self.gen_cond(stmt.fields["cond"], l_body, l_end)
            self.emit(f"LABEL {l_body};")
            self.gen_stmt(stmt.fields["body"])
            self.emit(f"GOTO {l_head};")
            self.emit(f"LABEL {l_end};")
            return
        raise NotImplementedError(stmt.kind)

    def gen_cond(self, cond: Node, true_label: str, false_label: str) -> None:
        if cond.kind == "ROP":
            left = self.gen_expr(cond.fields["left"])
            right = self.gen_expr(cond.fields["right"])
            self.emit(f"IF {left} {cond.fields['op']} {right} THEN {true_label} ELSE {false_label};")
        elif cond.kind == "NZ":
            value = self.gen_expr(cond.fields["expr"])
            self.emit(f"IF {value} != 0 THEN {true_label} ELSE {false_label};")
        elif cond.kind == "AND":
            mid = self.label()
            self.gen_cond(cond.fields["left"], mid, false_label)
            self.emit(f"LABEL {mid};")
            self.gen_cond(cond.fields["right"], true_label, false_label)
        elif cond.kind == "OR":
            mid = self.label()
            self.gen_cond(cond.fields["left"], true_label, mid)
            self.emit(f"LABEL {mid};")
            self.gen_cond(cond.fields["right"], true_label, false_label)
        elif cond.kind == "NOT":
            self.gen_cond(cond.fields["expr"], false_label, true_label)
        else:
            raise NotImplementedError(cond.kind)

    def gen_expr(self, expr: Node) -> str:
        if expr.kind == "NUM":
            return str(expr.fields["value"])
        if expr.kind == "ID":
            return expr.fields["name"]
        if expr.kind == "ArrayName":
            return self.array_base_name(expr)
        if expr.kind == "ArrayAccess":
            addr = self.gen_array_addr(expr)
            target = self.temp()
            self.emit(f"{target} = M[{addr}];")
            return target
        if expr.kind == "UOP":
            val = self.gen_expr(expr.fields["expr"])
            zero = "0"
            target = self.temp()
            self.emit(f"{target} = {zero} - {val};")
            return target
        if expr.kind == "Call":
            for arg in expr.fields["args"]:
                self.emit(f"PAR {self.gen_expr(arg)};")
            target = self.temp()
            self.emit(f"{target} = CALL {expr.fields['name']}, {len(expr.fields['args'])};")
            return target
        if expr.kind == "AOP":
            op = expr.fields["op"]
            if op in {"=", "+="}:
                return self.gen_assign(expr)
            left = self.gen_expr(expr.fields["left"])
            right = self.gen_expr(expr.fields["right"])
            target = self.temp()
            self.emit(f"{target} = {left} {op} {right};")
            return target
        raise NotImplementedError(expr.kind)

    def gen_assign(self, expr: Node) -> str:
        left_node = expr.fields["left"]
        right = self.gen_expr(expr.fields["right"])
        if expr.fields["op"] == "+=":
            current = self.gen_expr(left_node)
            plus = self.temp()
            self.emit(f"{plus} = {current} + {right};")
            right = plus
        if left_node.kind == "ID":
            self.emit(f"{left_node.fields['name']} = {right};")
            return left_node.fields["name"]
        if left_node.kind == "ArrayAccess":
            addr = self.gen_array_addr(left_node)
            self.emit(f"M[{addr}] = {right};")
            return right
        raise SyntaxError("Left side of assignment must be an identifier or array element")

    def array_base_name(self, expr: Node) -> str:
        node = expr.fields["base"]
        while node.kind == "ArrayName":
            node = node.fields["base"]
        if node.kind != "ID":
            raise SyntaxError("Unsupported array base")
        return node.fields["name"]

    def gen_array_addr(self, expr: Node) -> str:
        base = expr.fields["base"]
        if base.kind == "ID":
            base_name = base.fields["name"]
        elif base.kind == "ArrayName":
            base_name = self.array_base_name(base)
        else:
            base_name = self.gen_array_addr(base)
        idx = self.gen_expr(expr.fields["index"])
        addr = self.temp()
        self.emit(f"{addr} = {base_name} + {idx};")
        return addr


class ArmGen:
    def __init__(self, qtac: List[str], symbols: List[Dict[str, Any]]):
        self.qtac = qtac
        self.symbols = symbols
        self.globals = {s["name"]: s for s in symbols if s.get("scope") == "global" and s.get("kind") in {"var", "array"}}
        self.array_names = {s["name"] for s in symbols if s.get("kind") == "array" or s.get("array")}
        self.functions = {s["name"]: s for s in symbols if s.get("kind") == "function"}
        self.locals_by_func: Dict[str, List[str]] = {}
        for s in symbols:
            if s.get("kind") in {"local", "param"}:
                self.locals_by_func.setdefault(s["scope"], []).append(s["name"])
        self.lines: List[str] = []
        self.current_func = "_start"
        self.slots: Dict[str, int] = {}
        self.frame_size = 0
        self.pending_pars: List[str] = []

    def generate(self) -> List[str]:
        self.lines.extend([".section .data", ".align 3"])
        for name, sym in self.globals.items():
            self.lines.append(f"{name}: .skip {sym['bytes']}")
        self.lines.extend(["", ".section .text", ".global _start"])
        i = 0
        main_lines: List[str] = []
        while i < len(self.qtac):
            line = self.qtac[i]
            if line.startswith("i"):
                i += 1
                continue
            if line.startswith("define "):
                i = self.emit_function(i)
                continue
            main_lines.append(line)
            i += 1
        self.begin_frame("_start", [])
        self.lines.append("_start:")
        self.lines.append("    stp x29, x30, [sp, #-16]!")
        self.lines.append("    mov x29, sp")
        for q in main_lines:
            self.emit_qtac(q)
        self.lines.extend(["    mov x0, #0", "    mov x8, #93", "    svc #0"])
        return self.lines

    def emit_function(self, index: int) -> int:
        header = self.qtac[index]
        m = re.match(r"define\s+([A-Za-z]+)\(([^)]*)\)\{", header)
        if not m:
            raise SyntaxError(header)
        name = m.group(1)
        params = [p.strip() for p in m.group(2).split(",") if p.strip()]
        body: List[str] = []
        index += 1
        while self.qtac[index] != "}":
            body.append(self.qtac[index])
            index += 1
        self.begin_frame(name, params, body)
        self.lines.append(f"{name}:")
        self.lines.append("    stp x29, x30, [sp, #-16]!")
        self.lines.append("    mov x29, sp")
        if self.frame_size:
            self.lines.append(f"    sub sp, sp, #{self.frame_size}")
        for n, p in enumerate(params[:8]):
            self.store_reg(f"x{n}", p)
        for q in body:
            if q == f"LABEL {name};":
                continue
            self.emit_qtac(q)
        self.lines.append(f".L{name}_exit:")
        if self.frame_size:
            self.lines.append(f"    add sp, sp, #{self.frame_size}")
        self.lines.append("    ldp x29, x30, [sp], #16")
        self.lines.append("    ret")
        self.lines.append("")
        return index + 1

    def begin_frame(self, name: str, params: List[str], body: Optional[List[str]] = None) -> None:
        self.current_func = name
        names = set(params + self.locals_by_func.get(name, []))
        if body:
            for line in body:
                for n in re.findall(r"\b[A-Za-z][A-Za-z0-9]*\b|\bt[0-9]+\b", line):
                    if n not in {"LABEL", "GOTO", "IF", "THEN", "ELSE", "PAR", "CALL", "RETURN", "M", "define"} and n not in self.functions and n not in self.globals:
                        names.add(n)
        self.slots = {name: -8 * (i + 1) for i, name in enumerate(sorted(names))}
        raw = len(self.slots) * 8
        self.frame_size = ((raw + 15) // 16) * 16
        self.pending_pars = []

    def is_imm(self, x: str) -> bool:
        return re.fullmatch(r"-?[0-9]+", x) is not None

    def load(self, operand: str, reg: str) -> None:
        operand = operand.strip()
        if self.is_imm(operand):
            self.lines.append(f"    mov {reg}, #{operand}")
        elif operand in self.globals:
            self.lines.append(f"    adrp {reg}, {operand}")
            self.lines.append(f"    add {reg}, {reg}, :lo12:{operand}")
        elif operand in self.slots:
            self.lines.append(f"    ldur {reg}, [x29, #{self.slots[operand]}]")
        else:
            self.lines.append(f"    mov {reg}, #0")

    def store_reg(self, reg: str, name: str) -> None:
        if name in self.globals:
            self.lines.append(f"    adrp x17, {name}")
            self.lines.append(f"    add x17, x17, :lo12:{name}")
            self.lines.append(f"    str {reg}, [x17]")
        elif name in self.slots:
            self.lines.append(f"    stur {reg}, [x29, #{self.slots[name]}]")

    def emit_qtac(self, q: str) -> None:
        q = q.strip()
        if not q:
            return
        if q.endswith(";"):
            q = q[:-1]
        if q.startswith("LABEL "):
            self.lines.append(f"{q.split()[1]}:")
            return
        if q.startswith("GOTO "):
            self.lines.append(f"    b {q.split()[1]}")
            return
        if q.startswith("IF "):
            m = re.match(r"IF\s+(\S+)\s+(<=|>=|==|!=|<|>)\s+(\S+)\s+THEN\s+(\S+)\s+ELSE\s+(\S+)", q)
            if not m:
                raise SyntaxError(q)
            a, op, b, lt, lf = m.groups()
            self.load(a, "x9")
            self.load(b, "x10")
            self.lines.append("    cmp x9, x10")
            br = {"<": "b.lt", "<=": "b.le", ">": "b.gt", ">=": "b.ge", "==": "b.eq", "!=": "b.ne"}[op]
            self.lines.append(f"    {br} {lt}")
            self.lines.append(f"    b {lf}")
            return
        if q.startswith("PAR "):
            self.pending_pars.append(q[4:].strip())
            return
        if " = CALL " in q:
            target, rest = q.split(" = CALL ", 1)
            func, _argc = [x.strip() for x in rest.split(",", 1)]
            for n, arg in enumerate(self.pending_pars[:8]):
                self.load(arg, f"x{n}")
            self.pending_pars.clear()
            self.lines.append(f"    bl {func}")
            self.store_reg("x0", target.strip())
            return
        if q.startswith("RETURN "):
            self.load(q[7:].strip(), "x0")
            self.lines.append(f"    b .L{self.current_func}_exit")
            return
        if " = M[" in q:
            target, rest = q.split(" = M[", 1)
            addr = rest.rstrip("]")
            self.load(addr, "x9")
            self.lines.append("    ldr x10, [x9]")
            self.store_reg("x10", target.strip())
            return
        if q.startswith("M["):
            m = re.match(r"M\[(\S+)\]\s*=\s*(\S+)", q)
            if not m:
                raise SyntaxError(q)
            addr, value = m.groups()
            self.load(addr, "x9")
            self.load(value, "x10")
            self.lines.append("    str x10, [x9]")
            return
        m = re.match(r"(\S+)\s*=\s*(\S+)\s*([+\-*/])\s*(\S+)", q)
        if m:
            target, a, op, b = m.groups()
            if op == "+" and a in self.array_names:
                self.load(a, "x9")
                self.load(b, "x10")
                self.lines.append("    add x11, x9, x10, lsl #3")
            else:
                self.load(a, "x9")
                self.load(b, "x10")
                ins = {"+": "add", "-": "sub", "*": "mul", "/": "sdiv"}[op]
                self.lines.append(f"    {ins} x11, x9, x10")
            self.store_reg("x11", target)
            return
        m = re.match(r"(\S+)\s*=\s*(\S+)", q)
        if m:
            target, value = m.groups()
            self.load(value, "x9")
            self.store_reg("x9", target)
            return
        raise SyntaxError(q)


def optimize_asm(lines: List[str]) -> List[str]:
    out: List[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("mov ") and re.match(r"mov\s+(x\d+),\s*\1$", stripped):
            continue
        if out and out[-1].strip() == stripped and stripped.startswith("b "):
            continue
        out.append(line)
    compact: List[str] = []
    i = 0
    while i < len(out):
        if i + 1 < len(out) and out[i].strip().startswith("b ") and out[i + 1].endswith(":"):
            target = out[i].strip().split()[1]
            label = out[i + 1].strip().rstrip(":")
            if target == label:
                i += 1
                continue
        compact.append(out[i])
        i += 1
    return compact


def run(src: Path, outdir: Path) -> None:
    source = src.read_text(encoding="utf-8")
    tokens = lex(source)
    ast = Parser(tokens).parse()
    tac, symbols = TacGen().generate(ast)
    arm = ArmGen(tac, symbols).generate()
    opt = optimize_asm(arm)

    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "tokens.txt").write_text("\n".join(t.dump() for t in tokens if t.typ != "EOF") + "\n", encoding="utf-8")
    (outdir / "qast.json").write_text(json.dumps(ast.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "qsort.qtac").write_text("\n".join(tac) + "\n", encoding="utf-8")
    (outdir / "symbol_table.json").write_text(json.dumps(symbols, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "qsort.s").write_text("\n".join(arm) + "\n", encoding="utf-8")
    (outdir / "qsort_opt.s").write_text("\n".join(opt) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", nargs="?", default="qsort.ql")
    ap.add_argument("-o", "--outdir", default=".")
    args = ap.parse_args()
    run(Path(args.source), Path(args.outdir))


if __name__ == "__main__":
    main()
