# σ-DFA 设计文档：QTAC → ARM64 代码生成

## 一、语言簇 ℒ 设计

### 1.1 输入符号集 Σ

QTAC 每条指令按其操作码和操作数类型归类为以下输入符号（token types）：

| 符号编号 | 符号名 | QTAC 指令模式 | 说明 |
|---------|-------|-------------|------|
| s0 | LABEL | `LABEL l` | 标号定义 |
| s1 | GOTO_L | `GOTO l` | 无条件跳转到标号 |
| s2 | GOTO_R | `GOTO qs` | 间接跳转到寄存器 |
| s3 | IF_RR | `IF qs rop qt THEN l1 ELSE l2` | 寄存器-寄存器条件跳转 |
| s4 | IF_RI | `IF qs rop k THEN l1 ELSE l2` | 寄存器-立即数条件跳转 |
| s5 | RET_R | `RETURN q` | 返回寄存器值 |
| s6 | RET_I | `RETURN k` | 返回立即数 |
| s7 | ASGN_BOP_RR | `qd = qs bop qt` | 双目运算（寄存器-寄存器） |
| s8 | ASGN_BOP_RI | `qd = qs bop k` | 双目运算（寄存器-立即数） |
| s9 | ASGN_MOV | `qd = qs` | 寄存器传送 |
| s10 | ASGN_IMM | `qd = k` | 加载立即数 |
| s11 | LOAD_R | `qd = M[qs]` | 从寄存器地址加载 |
| s12 | LOAD_L | `qd = M[l]` | 从标号地址加载 |
| s13 | STORE_R | `M[qs] = qt` | 存储到寄存器地址 |
| s14 | STORE_L | `M[l] = qs` | 存储到标号地址 |
| s15 | ADDR_CALC | `t = qs + k` | 地址计算（复合模板第一部分） |
| s16 | LOAD_OFF | `qd = M[tlast]` | 偏移加载（复合模板第二部分） |
| s17 | STORE_OFF | `M[tlast] = qt` | 偏移存储（复合模板第二部分） |

> **注**：
> - `rop ∈ {<, <=, >, >=, ==, !=}`
> - `bop ∈ {+, -, *, /}`
> - `uop ∈ {-, !}`（本次实现暂不涉及）
> - `qs, qt, qd, q` 为变量（临时变量 Ti 或数据变量 di）
> - `k` 为立即数（小整数）；`l` 为标号名（形式为 Li）

### 1.2 语言簇划分

将 QTAC 指令序列按 Q2ARM 模板划分为若干正则语言，构成语言簇 ℒ = {L₀, L₁, ..., L₁₇}。各语言两两不相交，满足 σ-DFA(ℒ) 的构建条件。

每个 Li 对应一个 ARM64 指令模板输出，定义如下：

---

**L₀: 标号定义**
```
Pattern:  LABEL l
ARM:      l:
```

**L₁: 无条件跳转（标号）**
```
Pattern:  GOTO l
ARM:      B l
```

**L₂: 无条件跳转（寄存器）**
```
Pattern:  GOTO qs
ARM:      BR Xs
```

**L₃: 条件跳转（寄存器-寄存器）+ 后继LABEL l2**
```
Pattern:  IF qs rop qt THEN l1 ELSE l2 ; LABEL l2
ARM:      CMP Xs, Xt ; ⧼Jrop⧽ l1 ; l2:
```
Jrop 映射：`< → B.LT`, `<= → B.LE`, `> → B.GT`, `>= → B.GE`, `== → B.EQ`, `!= → B.NE`

**L₄: 条件跳转（寄存器-寄存器）+ 后继LABEL l1**
```
Pattern:  IF qs rop qt THEN l1 ELSE l2 ; LABEL l1
ARM:      CMP Xs, Xt ; ⧼Jrop'⧽ l2 ; l1:
```
Jrop' 映射：`< → B.GE`, `<= → B.GT`, `> → B.LE`, `>= → B.LT`, `== → B.NE`, `!= → B.EQ`

**L₅: 条件跳转（寄存器-寄存器）单独**
```
Pattern:  IF qs rop qt THEN l1 ELSE l2
ARM:      CMP Xs, Xt ; ⧼Jrop⧽ l1 ; B l2
```

**L₆: 条件跳转（寄存器-立即数）+ 后继LABEL l2**
```
Pattern:  IF qs rop k THEN l1 ELSE l2 ; LABEL l2
ARM:      CMP Xs, #k ; ⧼Jrop⧽ l1 ; l2:
```

**L₇: 条件跳转（寄存器-立即数）+ 后继LABEL l1**
```
Pattern:  IF qs rop k THEN l1 ELSE l2 ; LABEL l1
ARM:      CMP Xs, #k ; ⧼Jrop'⧽ l2 ; l1:
```

**L₈: 条件跳转（寄存器-立即数）单独**
```
Pattern:  IF qs rop k THEN l1 ELSE l2
ARM:      CMP Xs, #k ; ⧼Jrop⧽ l1 ; B l2
```

**L₉: 偏移加载**
```
Pattern:  t = qs + k ; qd = M[t]
ARM:      LDR Xd, [Xs, #k]
```

**L₁₀: 寄存器间接加载**
```
Pattern:  qd = M[qs]
ARM:      LDR Xd, [Xs]
```

**L₁₁: 标号地址加载**
```
Pattern:  qd = M[l]
ARM:      LDR Xcr, =l ; LDR Xd, [Xcr]
```

**L₁₂: 偏移存储**
```
Pattern:  t = qs + k ; M[t] = qt
ARM:      STR Xt, [Xs, #k]
```

**L₁₃: 寄存器间接存储**
```
Pattern:  M[qs] = qt
ARM:      STR Xt, [Xs]
```

**L₁₄: 标号地址存储**
```
Pattern:  M[l] = qs
ARM:      LDR Xcr, =l ; STR Xs, [Xcr]
```

**L₁₅: 双目运算（寄存器-寄存器）**
```
Pattern:  qd = qs bop qt
ARM:      ⧼Xaop⧽ Xd, Xs, Xt
```
Xaop 映射：`+ → ADD`, `- → SUB`, `* → MUL`, `/ → SDIV`

**L₁₆: 寄存器传送**
```
Pattern:  qd = qs
ARM:      MOV Xd, Xs
```

**L₁₇: 双目运算（寄存器-立即数）**
```
Pattern:  qd = qs bop k
ARM:      ⧼Kaop⧽ Xd, Xs, #k
```
Kaop 映射：`+ → ADD`, `- → SUB`

**L₁₈: 加载立即数**
```
Pattern:  qd = k
ARM:      MOV Xd, #k
```

**L₁₉: 返回（寄存器）**
```
Pattern:  RETURN q
ARM:      MOV X0, Xq ; RET
```

**L₂₀: 返回（立即数）**
```
Pattern:  RETURN k
ARM:      MOV X0, #k ; RET
```

### 1.3 语言簇不相交性验证

各语言通过**首指令模式**即可区分，不存在歧义：

| 首指令模式 | 对应语言 | 区分依据 |
|-----------|---------|---------|
| LABEL l | L₀ | 关键字 LABEL |
| GOTO l | L₁ | GOTO + 标号 |
| GOTO q | L₂ | GOTO + 寄存器（首字符为 T 或非 L 标识符） |
| IF q rop q ... | L₃/L₄/L₅ | IF + 寄存器比较（第二操作数为寄存器） |
| IF q rop k ... | L₆/L₇/L₈ | IF + 立即数比较（第二操作数为数字） |
| t = q + k | L₉/L₁₂ | 地址计算（需后续指令区分 L₉ 和 L₁₂） |
| qd = M[qs] | L₁₀ | 加载 + 寄存器地址 |
| qd = M[l] | L₁₁ | 加载 + 标号地址 |
| M[qs] = qt | L₁₃ | 存储 + 寄存器地址 |
| M[l] = qs | L₁₄ | 存储 + 标号地址 |
| qd = qs bop qt | L₁₅ | 赋值 + 双目运算（寄存器） |
| qd = qs | L₁₆ | 赋值 + 传送 |
| qd = qs bop k | L₁₇ | 赋值 + 双目运算（立即数） |
| qd = k | L₁₈ | 赋值 + 立即数 |
| RETURN q | L₁₉ | 返回 + 寄存器 |
| RETURN k | L₂₀ | 返回 + 立即数 |

对于 L₉/L₁₂（均由 `t = q + k` 开始）以及 L₃-L₈（均由 `IF` 开始），通过引入**中间状态**和**状态上下文**消除歧义，由 σ-DFA 的转移函数保证确定性。

---

## 二、σ-DFA(ℒ) 形式化定义

### 2.1 五元组

σ-DFA(ℒ) = (Q, Σ, δ, q₀, F, σ)，其中：

- **Q** = {q₀, q₁, q₂, q₃} 为状态集
- **Σ** = {s₀, s₁, ..., s₁₇} 为输入符号集（见 1.1 节）
- **δ**: Q × Σ → Q 为状态转移函数
- **q₀** = q₀ 为初始状态
- **F** = Q（所有状态均可为接受状态，具体取决于转移路径）
- **σ**: Q × Σ → {emit(ARM code)} 为输出函数（附加信息映射）

### 2.2 状态说明

| 状态 | 含义 |
|-----|------|
| q₀ | 初始状态，无上下文 |
| q₁ | 刚处理 IF qs rop qt THEN l1 ELSE l2（等待后继 LABEL） |
| q₂ | 刚处理 IF qs rop k THEN l1 ELSE l2（等待后继 LABEL） |
| q₃ | 刚处理 t = qs + k（等待后继 LOAD_OFF 或 STORE_OFF） |

### 2.3 转移表 δ 与 输出表 σ

以下表格中，每格内容为 `下一状态 / 输出的ARM代码`，"—" 表示正常不应出现的情况。

#### 从 q₀（初始状态）出发：

| 输入符号 | δ(q₀, s) | σ(q₀, s) 输出 |
|---------|----------|-------------|
| s₀: LABEL l | q₀ | `l:` |
| s₁: GOTO l | q₀ | `B l` |
| s₂: GOTO qs | q₀ | `BR Xs` |
| s₃: IF q rop q THEN l1 ELSE l2 | q₁ | 保存 (qs, rop, qt, l1, l2) 到辅助信息 |
| s₄: IF q rop k THEN l1 ELSE l2 | q₂ | 保存 (qs, rop, k, l1, l2) 到辅助信息 |
| s₅: RETURN q | q₀ | `MOV X0, Xq` ; `RET` |
| s₆: RETURN k | q₀ | `MOV X0, #k` ; `RET` |
| s₇: qd = qs bop qt | q₀ | `⧼Xaop⧽ Xd, Xs, Xt` |
| s₈: qd = qs bop k | q₀ | `⧼Kaop⧽ Xd, Xs, #k` |
| s₉: qd = qs | q₀ | `MOV Xd, Xs` |
| s₁₀: qd = k | q₀ | `MOV Xd, #k` |
| s₁₁: qd = M[qs] | q₀ | `LDR Xd, [Xs]` |
| s₁₂: qd = M[l] | q₀ | `LDR Xcr, =l` ; `LDR Xd, [Xcr]` |
| s₁₃: M[qs] = qt | q₀ | `STR Xt, [Xs]` |
| s₁₄: M[l] = qs | q₀ | `LDR Xcr, =l` ; `STR Xs, [Xcr]` |
| s₁₅: t = qs + k | q₃ | 保存 (t, qs, k) 到辅助信息 |
| s₁₆: qd = M[tlast] | q₀ | —（应跟随在 q₃ 状态之后） |
| s₁₇: M[tlast] = qt | q₀ | —（应跟随在 q₃ 状态之后） |

#### 从 q₁（等待 LABEL after IF reg-reg）：

| 输入符号 | δ(q₁, s) | σ(q₁, s) 输出 |
|---------|----------|-------------|
| s₀: LABEL l（且 l == l2） | q₀ | `CMP Xs, Xt` ; `⧼Jrop⧽ l1` ; `l2:` |
| s₀: LABEL l（且 l == l1） | q₀ | `CMP Xs, Xt` ; `⧼Jrop'⧽ l2` ; `l1:` |
| 任何其他符号 | q₀ | `CMP Xs, Xt` ; `⧼Jrop⧽ l1` ; `B l2`（然后从 q₀ 重新处理当前符号） |

#### 从 q₂（等待 LABEL after IF reg-imm）：

| 输入符号 | δ(q₂, s) | σ(q₂, s) 输出 |
|---------|----------|-------------|
| s₀: LABEL l（且 l == l2） | q₀ | `CMP Xs, #k` ; `⧼Jrop⧽ l1` ; `l2:` |
| s₀: LABEL l（且 l == l1） | q₀ | `CMP Xs, #k` ; `⧼Jrop'⧽ l2` ; `l1:` |
| 任何其他符号 | q₀ | `CMP Xs, #k` ; `⧼Jrop⧽ l1` ; `B l2`（然后从 q₀ 重新处理当前符号） |

#### 从 q₃（等待 LOAD_OFF 或 STORE_OFF）：

| 输入符号 | δ(q₃, s) | σ(q₃, s) 输出 |
|---------|----------|-------------|
| s₁₆: qd = M[t]（且 t == tlast） | q₀ | `LDR Xd, [Xs, #k]` |
| s₁₇: M[t] = qt（且 t == tlast） | q₀ | `STR Xt, [Xs, #k]` |
| 任何其他符号 | q₀ | **错误**：t = qs + k 之后必须跟随加载或存储 |

### 2.4 辅助信息管理

建立独立辅助信息表 `AUX`，存储跨状态需要的上下文信息：

| 字段 | 存储内容 | 用途 |
|-----|---------|------|
| aux_type | IF_RR / IF_RI / ADDR | 标识当前上下文类型 |
| qs | 源寄存器编号 | CMP 左操作数 / 地址基址寄存器 |
| rop | 关系运算符 | Jrop/Jrop' 映射 |
| qt / k | 比较对象 | CMP 右操作数 |
| l1, l2 | 跳转标号 | 条件/非条件跳转目标 |

### 2.5 寄存器映射策略

| QTAC 变量 | ARM64 寄存器 | 用途 |
|-----------|-------------|------|
| T0, T1, T2, T3 (临时变量) | X0–X3 | 通用计算，X0 兼作返回值 |
| n, a (数据变量) | X4–X5 | 函数参数/局部变量（示例） |
| 更多变量 | X6–X8 | 可扩展 |
| (保留) | X9–X15 | 用作文本池加载的临时寄存器 (Xcr) |
| (保留) | SP (XSP) | 栈指针 |
| (保留) | LR (X30) | 链接寄存器 |

寄存器分配采用**固定映射**策略（简化设计），将 QTAC 变量名映射到固定 ARM 寄存器：

```
reg_map = {
    "T0": "X0", "T1": "X1", "T2": "X2", "T3": "X3",
    "n":  "X4", "a":  "X5",
}
```

`Xcr` 池从 X9 开始轮转使用。

---

## 三、DFA 工作流程

```
输入: fact@code=[ QTAC指令1; QTAC指令2; ... QTAC指令n ]
输出: ARM64汇编代码 (.s文件)

1. 解析 QTAC 程序，提取指令列表
2. 初始化: current_state = q₀
3. for each 指令 in 指令列表:
   a. 根据 current_state 和 当前指令的模式类型 s，
      查表得到 next_state 和 ARM 代码
   b. 如果 next_state != q₀，保存辅助信息到 AUX
   c. 输出 ARM 代码
   d. current_state = next_state
4. 添加 ARM 程序必要的段声明和入口点
```

### 转移图（ASCII）

```
                    ┌──────────────────────────────────────────────┐
                    │  s7-s14, s5,s6,s1,s2,s0  →  emit ARM, stay q₀│
                    └──────────────────────────────────────────────┘
                                          ↑
                    ┌─────────────────────┴──────────────────────┐
                    │                    q₀ (Start)              │
                    └──────────┬──────────────┬──────────────────┘
                               │              │
                     s3: IF_RR │   s15: ADDR_CALC              │ s4: IF_RI
                               ↓             ↓                 ↓
                    ┌──────────┴──────┐  ┌───┴──────────┐  ┌───┴──────────┐
                    │  q₁ (等待LABEL) │  │ q₃ (等待LD/ST)│  │ q₂ (等待LABEL)│
                    └──────────┬──────┘  └───┬──────┬───┘  └───┬──────────┘
                               │             │      │          │
                  s0(LABEL匹配)│     s16:LOAD│      │s17:STORE │ s0(LABEL匹配)
                               ↓             ↓      ↓          ↓
                    ┌──────────┴─────────────┴──────┴──────────┴──────────┐
                    │                    回到 q₀,emit ARM                 │
                    └─────────────────────────────────────────────────────┘
```

---

## 四、DFA 转移表（压缩矩阵形式）

```
DELTA[q][s]:
         s0  s1  s2  s3  s4  s5  s6  s7  s8  s9  s10 s11 s12 s13 s14 s15 s16 s17
    q₀:  q₀  q₀  q₀  q₁  q₂  q₀  q₀  q₀  q₀  q₀  q₀  q₀  q₀  q₀  q₀  q₃  —   —
    q₁:  q₀* —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   —
    q₂:  q₀* —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   —
    q₃:  —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   —   q₀  q₀

注: q₀* 表示 q₁/q₂ 遇到 s₀ 时转到 q₀，但需根据 LABEL 匹配情况选择不同的输出模板
```

---

## 五、测试用例：fact 程序

### 5.1 QTAC 源码

```
fact@code=[
LABEL L0;
T1=2;
IF n<T1 THEN L1 ELSE L2;
LABEL L1;
RETURN a;
GOTO L3;
LABEL L2;
T2=n-1;
T3=n*a;
n=T2;
a=T3;
GOTO L0;
LABEL L3
]
```

### 5.2 预期行为

初始化 n=5, a=1：
- 当 n ≥ 2 时循环：n ← n-1, a ← n×a
- 当 n < 2 时返回 a
- 运行结束后 a=120 (5!)

### 5.3 DFA 跟踪示例

| 步骤 | 状态 | QTAC指令 | 符号 | 下一状态 | ARM输出 |
|-----|------|---------|------|---------|--------|
| 1 | q₀ | LABEL L0 | s₀ | q₀ | `L0:` |
| 2 | q₀ | T1=2 | s₁₀ | q₀ | `MOV X1, #2` |
| 3 | q₀ | IF n<T1 THEN L1 ELSE L2 | s₃ | q₁ | (aux: n,<,T1,L1,L2) |
| 4 | q₁ | LABEL L1 | s₀ | q₀ | `CMP X4, X1` ; `B.GE L2` ; `L1:` |
| 5 | q₀ | RETURN a | s₅ | q₀ | `MOV X0, X5` ; `RET` |
| 6 | q₀ | GOTO L3 | s₁ | q₀ | `B L3` |
| 7 | q₀ | LABEL L2 | s₀ | q₀ | `L2:` |
| 8 | q₀ | T2=n-1 | s₈ | q₀ | `SUB X2, X4, #1` |
| 9 | q₀ | T3=n*a | s₇ | q₀ | `MUL X3, X4, X5` |
| 10 | q₀ | n=T2 | s₉ | q₀ | `MOV X4, X2` |
| 11 | q₀ | a=T3 | s₉ | q₀ | `MOV X5, X3` |
| 12 | q₀ | GOTO L0 | s₁ | q₀ | `B L0` |
| 13 | q₀ | LABEL L3 | s₀ | q₀ | `L3:` |

### 5.4 预期 ARM64 输出

```asm
    .section .text
    .globl fact
fact:
    // prologue: n in X4, a in X5
    MOV X4, #5       // n = 5
    MOV X5, #1       // a = 1
L0:
    MOV X1, #2
    CMP X4, X1
    B.LT L1
    B L2
L1:
    MOV X0, X5
    RET
    B L3
L2:
    SUB X2, X4, #1
    MUL X3, X4, X5
    MOV X4, X2
    MOV X5, X3
    B L0
L3:
    MOV X0, X5
    RET
```
