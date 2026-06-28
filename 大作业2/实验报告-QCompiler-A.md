# 简易编译器 QCompiler 实现及验证实验报告

课程：形式语言与编译  
实验名称：大作业 2of2 简易编译器 QCompiler 实现及验证  
完成路线：A 路线，词法分析 + LL(1) 递归下降语法分析 + QAST + QTAC + ARM64 + 简单优化  
姓名：________  
学号：________  
日期：2026 年 6 月 19 日

## 摘要

本实验依据《实验指导书2of2：简易编译器 QCompiler 实现及鲲鹏环境验证》和《大作业2-实验素材》完成了一个面向 QL 语言子集的简易编译器 QCompiler。编译器采用 Python 实现，输入 qsort.ql 源程序，依次输出 Token 序列、QAST 抽象语法树、QTAC 三地址中间代码、符号表、ARM64 汇编代码和简单优化后的 ARM64 汇编代码。

本实现选择 A 路线。前端采用正则/DFA 思想实现词法扫描，语法阶段采用递归下降分析器，并在表达式层次中显式处理优先级和结合性。语义阶段遍历 QAST，生成 QTAC 和符号表。后端根据 Q2ARM 指令模板思想，将 QTAC 映射为 AArch64 汇编，并加入函数序言、尾声、参数传递、返回值和栈帧寻址。优化阶段实现了简单窥孔优化，包括删除无效自拷贝和跳转到下一条标签的冗余跳转。

## 目录

1. 实验目的与任务选择  
2. 实验环境与文件结构  
3. QL 语言文法处理  
4. 词法分析器设计与实现  
5. LL(1) 递归下降语法分析与 QAST  
6. 语义分析、符号表与 QTAC 生成  
7. QTAC 到 ARM64 汇编代码生成  
8. ARM 汇编代码优化  
9. 测试结果与阶段输出分析  
10. AI 使用方式及效果  
11. 问题解决、遗留问题与展望  
12. 附件清单

## 1. 实验目的与任务选择

本实验目标是完整复现一个简易编译器的主要流程：

- QL 源程序到 Token 流；
- Token 流到 QAST 抽象语法树；
- QAST 到 QTAC 三地址中间代码和符号表；
- QTAC 到 ARM64 汇编；
- 对 ARM64 汇编进行简单优化；
- 使用 qsort 测试程序验证各阶段输出。

指导书允许在 A、B、C 三条路线中任选一种。本报告选择 A 路线，即“LL(1) 递归下降分析 + QAST + AST 遍历生成 QTAC”。选择该路线的原因如下：

- 递归下降分析器结构清晰，便于将每个非终结符或表达式层次对应到一个分析函数；
- QAST 可以作为前端与中端之间的明确接口，便于调试和报告展示；
- AST 后序遍历生成三地址代码，符合课程 PPT 中关于语义属性、E.code、E.place、S.code、newvar、newlabel 的讲解思路；
- 相比直接在 SLR(1) 归约过程中生成代码，A 路线更容易说明编译器各阶段的职责边界。

## 2. 实验环境与文件结构

开发环境：

- 操作系统：Windows，本地开发；
- 编程语言：Python 3.9；
- 目标代码：AArch64/ARM64 汇编；
- 目标验证平台：ARM64 Linux 服务器 taishan；
- 鲲鹏/ARM64 验证环境：`Linux taishan 5.15.0-164-generic ... aarch64`，Python 3.10.12，GNU assembler 2.38，GNU ld 2.38。

大作业2目录中的主要文件如下：

| 文件 | 说明 |
|---|---|
| qcompiler.py | QCompiler 源码，包含词法、语法、QAST、QTAC、ARM64、优化 |
| qsort.ql | QL 测试程序 |
| tokens.txt | 词法分析输出 |
| qast.json | QAST 抽象语法树输出 |
| qsort.qtac | QTAC 三地址中间代码 |
| symbol_table.json | 符号表输出 |
| qsort.s | 未优化 ARM64 汇编 |
| qsort_opt.s | 优化后 ARM64 汇编 |
| kunpeng_run_log.txt | ARM64 服务器编译、汇编、链接、运行日志 |
| qsort_kunpeng | ARM64 服务器生成的可执行文件 |
| qsort_kunpeng.o | ARM64 服务器生成的目标文件 |
| QCompiler-A-源码与输出.zip | 源码和中间结果压缩包 |
| 实验报告-QCompiler-A.md | 本报告 Markdown 版本 |
| 实验报告-QCompiler-A.docx | 本报告 Word 版本 |

运行命令：

```bash
python qcompiler.py qsort.ql -o .
```

## 3. QL 语言文法处理

实验素材给出的 QL 文法包括：

- 程序与块：`P -> B`，`B -> { D* S* }`；
- 类型：`T -> int | void`；
- 声明：变量声明、数组声明、函数定义；
- 语句：空语句、表达式语句、if、if-else、while、return、复合块；
- 表达式：整数、变量、数组访问、函数调用、算术表达式、赋值表达式；
- 条件：关系表达式、逻辑非、逻辑与、逻辑或。

原始文法中存在左递归和二义性，例如：

- `E -> E o E`；
- `C -> C && C | C || C`；
- `S -> if(C)S | if(C)S else S` 的悬挂 else 问题。

为了适配递归下降分析，本实现做了如下处理：

1. 将表达式按优先级拆分为赋值、加减、乘除、一元、基本表达式：
   - `Expr -> Assign`
   - `Assign -> Add (("=" | "+=") Assign)?`
   - `Add -> Mul (("+" | "-") Mul)*`
   - `Mul -> Unary (("*" | "/") Unary)*`
   - `Unary -> "-" Unary | Primary`
2. 条件表达式拆分为：
   - `Cond -> Or`
   - `Or -> And ("||" And)*`
   - `And -> Not ("&&" Not)*`
   - `Not -> "!" Not | Rel`
3. 对 `if-else` 采用就近匹配规则，递归下降中在分析 then 语句后立即检查 `else`，使 `else` 绑定到最近的未匹配 `if`。
4. 对实验 qsort 程序中使用的数组实参 `a[]` 和 `arr[]` 建立 `ArrayName` 节点，用于表示数组基地址传递。

这些处理没有改变 qsort 测试程序的语义，只是将原始文法修剪为更适合 LL 风格实现的形式。

## 4. 词法分析器设计与实现

词法分析器位于 `qcompiler.py` 的 `lex()` 函数。其输入是 QL 源文件文本，输出是 `Token` 序列。

### 4.1 Token 类型

本实现识别以下 Token：

| 类型 | 示例 |
|---|---|
| KEY | int, void, if, else, while, return |
| ID | a, arr, qsort, partition |
| NUMBER | 0, 1, 10 |
| OP | +, -, *, /, =, +=, <, <=, >, >=, ==, !=, &&, ||, ! |
| PUNC | `{ } ( ) [ ] ; ,` |
| EOF | 输入结束 |

同时，词法分析器会跳过空白和 `//` 单行注释，并将素材中可能出现的 `–`、`−`、`×` 归一化为 `-` 和 `*`，避免复制 PDF 文本时产生不可识别字符。

### 4.2 输出结果

`tokens.txt` 采用 `(类型, 值)` 格式。例如：

```text
(PUNC, {)
(KEY, int)
(ID, a)
(PUNC, [)
(NUMBER, 10)
(PUNC, ])
(PUNC, ;)
```

该格式符合指导书“输出 `(类型, 值)` 格式 Token 序列”的要求。

## 5. LL(1) 递归下降语法分析与 QAST

语法分析器由 `Parser` 类实现，核心方法包括：

- `parse()`：分析整个程序；
- `parse_block()`：分析 `{ ... }` 块；
- `parse_decl()`：分析变量、数组和函数声明；
- `parse_stmt()`：分析语句；
- `parse_expr()` 与各优先级函数：分析表达式；
- `parse_cond()`：分析布尔条件。

本实现没有生成完整预测分析表，而是按修剪后的 LL 风格文法编写递归下降函数。每个分析函数都只消费属于本语法单元的 Token，并通过 `expect()` 在不匹配时报告具体行列位置。

### 5.1 QAST 节点设计

QAST 使用 `Node(kind, fields)` 表示，输出为 JSON。主要节点包括：

| 节点 | 含义 |
|---|---|
| P | 程序 |
| B | 复合块 |
| DVar | 变量或数组声明 |
| DFunc | 函数定义 |
| Param | 函数形参 |
| SExpr | 表达式语句 |
| IF | 条件语句 |
| WHILE | 循环语句 |
| RETURN | 返回语句 |
| NUM | 整数常量 |
| ID | 标识符 |
| ArrayAccess | 数组元素访问 |
| ArrayName | 数组基地址实参，如 `a[]` |
| Call | 函数调用 |
| AOP | 算术或赋值运算 |
| ROP | 关系运算 |
| AND, OR, NOT, NZ | 条件表达式节点 |

QAST 输出文件为 `qast.json`，便于人工查看，也便于后续工具读取。

## 6. 语义分析、符号表与 QTAC 生成

语义和中间代码生成由 `TacGen` 类实现。它遍历 QAST，完成三类工作：

1. 生成符号表；
2. 分配临时变量和标号；
3. 输出 QTAC 三地址代码。

课程 PPT 中强调，符号表记录标识符的类型、作用域和其他语义信息，并服务于中间代码生成和目标代码生成。本实现的 `symbol_table.json` 记录了：

- 全局数组 `a` 的类型和字节数；
- 函数 `swap`、`partition`、`qsort` 的返回类型和参数列表；
- 各函数形参；
- 各函数局部变量。

例如，全局数组 `a[10]` 被记录为 80 字节，因为本实现按 64 位整数/地址单元处理，每个元素 8 字节。

### 6.1 QTAC 生成规则

本实现采用后序遍历生成表达式代码：

- 常量直接返回立即数；
- 变量直接返回变量名；
- 二元运算生成新临时变量；
- 数组访问先生成地址，再用 `M[address]` 取值；
- 函数调用先生成多个 `PAR`，再生成 `t = CALL f, n`；
- 条件语句和循环语句使用 `IF ... THEN ... ELSE ...`、`LABEL`、`GOTO` 组织控制流。

qsort 的部分 QTAC 如下：

```text
define partition(arr, low, high){
LABEL partition;
t6 = arr + high;
t7 = M[t6];
pivot = t7;
t8 = low - 1;
i = t8;
...
IF j < high THEN l1 ELSE l2;
...
RETURN t17;
}
```

这与素材中给出的 QTAC 风格保持一致。

## 7. QTAC 到 ARM64 汇编代码生成

后端由 `ArmGen` 类实现。其任务是将 QTAC 指令映射为 ARM64 汇编。实现时参考了实验素材中的 Q2ARM 模板思想：

- `LABEL l` 映射为 `l:`；
- `GOTO l` 映射为 `b l`；
- `IF a rop b THEN l1 ELSE l2` 映射为 `cmp` 加条件跳转；
- `q = a op b` 映射为 `add/sub/mul/sdiv`；
- `q = M[p]` 映射为 `ldr`；
- `M[p] = q` 映射为 `str`；
- `PAR` 和 `CALL` 映射为 `x0-x7` 参数寄存器和 `bl`；
- `RETURN a` 将返回值放入 `x0`，再跳到函数尾声。

### 7.1 运行时栈帧

每个函数生成标准序言和尾声：

```asm
stp x29, x30, [sp, #-16]!
mov x29, sp
sub sp, sp, #N
...
add sp, sp, #N
ldp x29, x30, [sp], #16
ret
```

其中：

- `x29` 作为帧指针；
- `x30` 保存返回地址；
- `x0-x7` 用于参数和返回值；
- 局部变量和临时变量分配到当前栈帧；
- 全局数组放入 `.data` 段。

对于数组访问，QTAC 中的 `arr + i` 被解释为地址计算，后端生成：

```asm
add x11, x9, x10, lsl #3
```

其中 `lsl #3` 表示按 8 字节元素宽度计算偏移。普通整数加法不会使用 `lsl #3`，例如 `i + 1` 生成普通 `add x11, x9, x10`。

## 8. ARM 汇编代码优化

优化阶段由 `optimize_asm()` 实现，属于简单局部窥孔优化。当前实现包括：

1. 删除形如 `mov xN, xN` 的无效自拷贝；
2. 删除重复的连续无条件跳转；
3. 删除“跳转到下一条标签”的冗余 `b label`。

优化前汇编为 `qsort.s`，优化后汇编为 `qsort_opt.s`。本次生成中：

- `qsort.s` 共 199 行；
- `qsort_opt.s` 共 196 行。

优化规模不大，但满足“选择一个优化遍并保证语义不变”的要求，也体现了目标代码层面局部优化的基本思想。

## 9. 测试结果与阶段输出分析

### 9.1 测试输入

测试输入为 `qsort.ql`，程序包含：

- 全局数组 `int a[10]`；
- `swap` 函数；
- `partition` 函数；
- 递归 `qsort` 函数；
- 顶层调用 `qsort(a[], 0, 9,)`。

### 9.2 生成文件

执行：

```bash
python qcompiler.py qsort.ql -o .
```

生成以下核心文件：

| 文件 | 内容 | 大小 |
|---|---|---:|
| tokens.txt | Token 流 | 2585 字节 |
| qast.json | QAST | 14996 字节 |
| qsort.qtac | QTAC | 1082 字节 |
| symbol_table.json | 符号表 | 2255 字节 |
| qsort.s | ARM64 汇编 | 4230 字节 |
| qsort_opt.s | 优化后 ARM64 汇编 | 4167 字节 |

### 9.3 本地验证

本地完成了以下验证：

```bash
python -m py_compile qcompiler.py
python qcompiler.py qsort.ql -o .
```

结果：

- Python 源码语法检查通过；
- qsort.ql 能完整生成 Token、QAST、QTAC、符号表、ARM64 汇编和优化汇编；
- 手工检查汇编发现数组地址计算和普通整数加法已区分：数组使用 `lsl #3`，普通加法不使用移位。

### 9.4 鲲鹏/ARM64 平台验证结果

本实验已在 ARM64 Linux 服务器 taishan 上完成验证。服务器环境如下：

```text
Linux taishan 5.15.0-164-generic #174-Ubuntu SMP Fri Nov 14 20:32:57 UTC 2025 aarch64
Python 3.10.12
GNU assembler 2.38
GNU ld 2.38
```

服务器端执行命令：

```bash
cd ~/大作业2
python3 qcompiler.py qsort.ql -o .
as -o qsort.o qsort_opt.s
ld -o qsort qsort.o
./qsort
echo $?
file qsort qsort.o
```

验证结果：

```text
regenerate_exit:0
assemble_exit:0
link_exit:0
exit_code:0
qsort:   ELF 64-bit LSB executable, ARM aarch64, version 1 (SYSV), statically linked, not stripped
qsort.o: ELF 64-bit LSB relocatable, ARM aarch64, version 1 (SYSV), not stripped
```

完整日志已保存为 `kunpeng_run_log.txt`。当前 qsort.ql 主要验证编译链路和递归、数组、函数调用代码生成。由于测试程序没有输出函数，运行结果以 ARM64 可执行文件正常退出作为基本验证。

## 10. AI 使用方式及效果

本实验使用 AI 辅助完成以下工作：

- 阅读实验指导书和实验素材，提取任务要求；
- 根据 QL 文法选择 A 路线并规划实现结构；
- 辅助编写 Python 版 QCompiler；
- 辅助生成报告结构和阶段说明；
- 辅助检查实现中的语义问题。

AI 使用过程中并非直接替代实验理解，而是作为“编译器工程实现助手”。例如，在检查生成汇编时发现一个关键问题：最初后端将所有 `a + b` 都可能当成地址计算，从而把 `j + 1` 误生成带 `lsl #3` 的形式。后续将地址计算限定到数组名和数组形参，普通整数加法恢复为普通 `add`。这一过程说明 AI 辅助可以提高开发效率，但仍需要结合编译原理知识进行人工审查。

## 11. 问题解决、遗留问题与展望

### 11.1 已解决问题

1. 原始文法左递归问题  
   通过表达式优先级分层消除左递归，使其适合递归下降实现。

2. 悬挂 else 问题  
   在 `parse_stmt()` 中让 `else` 绑定到最近的 `if`。

3. PDF 复制字符问题  
   将 `–`、`−`、`×` 归一化为 `-`、`*`。

4. 数组地址计算与普通加法混淆问题  
   后端只对数组名或数组形参的 `base + index` 使用 `lsl #3`，普通算术加法保持不变。

5. 栈帧负偏移寻址问题  
   局部变量使用 `ldur/stur [x29, #-offset]`，避免普通 unsigned offset 形式不能表达负偏移的问题。

### 11.2 遗留问题

1. 未实现完整通用语义检查  
   当前符号表主要服务于 qsort 测试程序和代码生成，没有完整实现重定义检查、未声明检查、类型不匹配检查等错误诊断。

2. 未实现完整寄存器分配  
   当前后端采用栈槽保存变量和临时值，使用 `x9-x11` 等临时寄存器进行表达式计算，没有实现图着色寄存器分配。

3. 未实现标准库输出  
   qsort 程序没有打印排序结果，因此运行时只能通过正常退出和调试观察内存确认执行。

4. 运行结果可观察性有限  
   当前 QL 子集没有实现 `print` 或标准库输出，qsort 程序在 ARM64 服务器上能够正常汇编、链接和退出，但不能直接打印排序后的数组。后续可扩展输出语句或在汇编中加入 Linux 系统调用来展示数组内容。

### 11.3 展望

后续可以继续完善：

- 增加 print 或系统调用输出，直接显示数组排序结果；
- 增加更严格的语义检查；
- 生成控制流图并进行活跃变量分析；
- 实现更完整的寄存器分配；
- 扩展更多 QL 语法，如多维数组、更多类型、函数声明等。

## 12. 附件清单

随报告提交的附件包括：

- `qcompiler.py`：QCompiler 源码；
- `qsort.ql`：测试源程序；
- `tokens.txt`：词法分析结果；
- `qast.json`：抽象语法树；
- `qsort.qtac`：中间代码；
- `symbol_table.json`：符号表；
- `qsort.s`：未优化 ARM64 汇编；
- `qsort_opt.s`：优化后 ARM64 汇编；
- `kunpeng_run_log.txt`：ARM64 服务器编译、汇编、链接、运行日志；
- `qsort_kunpeng`：ARM64 服务器生成的可执行文件；
- `qsort_kunpeng.o`：ARM64 服务器生成的目标文件；
- `QCompiler-A-源码与输出.zip`：源码与阶段输出压缩包。

## 参考资料

1. 《实验指导书2of2：简易编译器 QCompiler 实现及鲲鹏环境验证》。
2. 《大作业2-实验素材》。
3. XJTU 形式语言与编译课程 PPT：第 9 章语法制导的语义分析、第 10 章中间语言代码生成、第 11 章目标代码生成与运行时环境。
