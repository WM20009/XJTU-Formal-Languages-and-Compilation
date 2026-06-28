# 语义分析完整例子的带注释分析树

对应网页中的示例程序：

```c
int g;
int a[5,20];

int inc(int x; int step;) {
    int r;
    r = x + step;
    return r;
}

int main() {
    int i;
    int j;
    int t;

    i = 0;
    j = 1;
    while (i < 5 && j < 20) {
        t = inc(a[i,j], 1);
        if (t > 10 || g) {
            a[i,j] = t * 2;
            goto next;
        } else {
            a[i,j] = t;
        }
        next: i = i + 1;
    }
    return t;
}
```

说明：

- 这不是纯语法树，而是“带注释分析树”：每个重要节点旁边标出属性值。
- `D.place`：声明出的名字列表。
- `E.place`：表达式运行后结果所在位置。
- `E.code`：计算表达式的三地址代码。
- `S.code`：语句翻译后的三地址代码。
- `B.tc` / `B.fc`：布尔表达式真假出口标号表。
- 临时变量和标号编号不唯一。本文使用 `t0,t1,...` 和 `L1,L2,...`。

---

## 1. 顶层程序声明列表

可以把整个程序看成声明列表 `P -> DList`：

```text
P
└── DList
    ├── D1: int g;
    │   D1.place = (g)
    │   side effect: bind(g, INT), g.offset = 4
    │
    ├── D2: int a[5,20];
    │   D2.place = (a)
    │   side effect:
    │     bind(a, ARRAY)
    │     a.etype = INT
    │     a.dims = 2
    │     a.dim[0] = 5
    │     a.dim[1] = 20
    │     a.base = 404
    │     width += 5 * 20 * 4 = 400
    │
    ├── D3: int inc(int x; int step;) { ... }
    │   D3.place = (inc)
    │   side effect:
    │     bind(inc, FUNC)
    │     inc.mytab = inc@table
    │     inc@table.outer = @table
    │     inc@table.rtype = INT
    │     inc@table.argc = 2
    │     inc@table.arglist = (x step)
    │
    └── D4: int main() { ... }
        D4.place = (main)
        side effect:
          bind(main, FUNC)
          main.mytab = main@table
          main@table.outer = @table
          main@table.rtype = INT
          main@table.argc = 0
          main@table.arglist = NIL
```

---

## 2. 全局简单变量声明 `int g;`

```text
D1
├── T
│   └── int
│       T.type = INT
└── d
    └── g
        getn(d) = g

D1.place = (g)
side effect:
  bind(g, INT)
  update[width, 4, add]
  lookup(g, offset:, 4)
```

符号表登记项：

```text
g:
  type = INT
  offset = 4
```

---

## 3. 全局数组声明 `int a[5,20];`

```text
D2
├── T
│   └── int
│       T.type = INT
├── d
│   └── a
│       getn(d) = a
├── [
├── I
│   I.val = (5 20)
│   ├── I
│   │   I.val = (5)
│   │   ├── I
│   │   │   I.val = NIL
│   │   │   └── ε
│   │   ├── 5
│   │   └── ,
│   ├── 20
│   └── ,
└── ]

D2.place = (a)
```

语义动作：

```text
x = getn(d) = a
bind(a, ARRAY)
k = length(I.val) = 2
lookup(a, dims:, 2)

size = 1
i = 0: c = nth(0, I.val) = 5
       lookup(a, dim:0, 5)
       size = 5
i = 1: c = nth(1, I.val) = 20
       lookup(a, dim:1, 20)
       size = 100

size *= sizeof(INT) = 100 * 4 = 400
lookup(a, etype:, INT)
update[width, 400, add]
lookup(a, base:, 404)
D2.place = (a)
```

符号表登记项：

```text
a:
  type = ARRAY
  base = 404
  etype = INT
  dims = 2
  dim[0] = 5
  dim[1] = 20
```

---

## 4. 函数声明 `int inc(int x; int step;) { ... }`

### 4.1 函数声明主树

```text
D3
├── T
│   └── int
│       T.type = INT
├── d
│   └── inc
│       getn(d) = inc
├── (
├── AList
│   AList.place = (x step)
│   AList.code = NIL
├── )
├── {
├── DList
│   DList.place = (r)
├── SList
│   SList.code = [t1 = x + step; r = t1; RETURN r]
└── }

D3.place = (inc)
D3.tab = inc@table
inc@table.code = [t1 = x + step; r = t1; RETURN r]
```

### 4.2 形参列表

```text
AList
├── A1: int x
│   A1.place = (x)
│   side effect:
│     bind(x, INT)
│     x.offset = 4
│     arglist = (x)
│     argc = 1
│
└── A2: int step
    A2.place = (step)
    side effect:
      bind(step, INT)
      step.offset = 8
      arglist = (x step)
      argc = 2
```

### 4.3 局部变量声明 `int r;`

```text
D
├── T -> int
│   T.type = INT
└── d -> r
    getn(d) = r

D.place = (r)
side effect:
  bind(r, INT)
  r.offset = 12
```

### 4.4 语句 `r = x + step;`

```text
S1
├── d
│   └── r
│       getn(d) = r
├── =
└── E0: x + step
    E0.place = t1
    E0.code = [t1 = x + step]
    ├── E1: x
    │   E1.place = x
    │   E1.code = []
    ├── +
    └── E2: step
        E2.place = step
        E2.code = []

S1.code = E0.code ++ [r = E0.place]
        = [t1 = x + step; r = t1]
```

### 4.5 语句 `return r;`

```text
S2
├── return
└── E: r
    E.place = r
    E.code = []

S2.code = E.code ++ [RETURN E.place]
        = [RETURN r]
```

### 4.6 inc 函数最终代码

```text
inc@code =
[
  t1 = x + step;
  r = t1;
  RETURN r
]
```

---

## 5. 函数声明 `int main() { ... }`

### 5.1 main 声明主树

```text
D4
├── T
│   └── int
│       T.type = INT
├── d
│   └── main
│       getn(d) = main
├── (
├── AList
│   AList.place = NIL
│   main@table.argc = 0
│   main@table.arglist = NIL
├── )
├── {
├── DList
│   DList.place = (i j t)
├── SList
│   SList.code = main@code
└── }

D4.place = (main)
D4.tab = main@table
```

### 5.2 main 局部声明

```text
DList
├── D1: int i;
│   D1.place = (i)
│   bind(i, INT), i.offset = 4
├── D2: int j;
│   D2.place = (j)
│   bind(j, INT), j.offset = 8
└── D3: int t;
    D3.place = (t)
    bind(t, INT), t.offset = 12

DList.place = (i j t)
```

---

## 6. main 语句列表总树

```text
SList
├── S1: i = 0;
│   S1.code = [t0 = 0; i = t0]
├── S2: j = 1;
│   S2.code = [t1 = 1; j = t1]
├── S3: while (i < 5 && j < 20) { ... }
│   S3.code = while-code
└── S4: return t;
    S4.code = [RETURN t]

main@code = S1.code ++ S2.code ++ S3.code ++ S4.code
```

---

## 7. 赋值 `i = 0;`

```text
S1
├── d -> i
├── =
└── E -> i_const
    E.place = t0
    E.code = [t0 = 0]

S1.code = [t0 = 0; i = t0]
```

---

## 8. 赋值 `j = 1;`

```text
S2
├── d -> j
├── =
└── E -> i_const
    E.place = t1
    E.code = [t1 = 1]

S2.code = [t1 = 1; j = t1]
```

---

## 9. while 语句主树

源语句：

```c
while (i < 5 && j < 20) {
    t = inc(a[i,j], 1);
    if (t > 10 || g) {
        a[i,j] = t * 2;
        goto next;
    } else {
        a[i,j] = t;
    }
    next: i = i + 1;
}
```

主树：

```text
S3
├── while
├── (
├── B0: i < 5 && j < 20
│   B0.tc = (L4)
│   B0.fc = (L3 L5)
│   B0.code =
│     [
│       t6 = 5;
│       IF i < t6 THEN L2 ELSE L3;
│       LABEL L2;
│       t7 = 20;
│       IF j < t7 THEN L4 ELSE L5
│     ]
├── )
└── SBody
    SBody.code = body-code

S3.code =
[
  LABEL L1;
  B0.code;
  LABEL L4;
  SBody.code;
  GOTO L1;
  LABEL L3;
  LABEL L5
]
```

---

## 10. while 条件 `i < 5 && j < 20`

### 10.1 左布尔子式 `i < 5`

```text
B1
├── E1: i
│   E1.place = i
│   E1.code = []
├── <
└── E2: 5
    E2.place = t6
    E2.code = [t6 = 5]

B1.tc = (L2)
B1.fc = (L3)
B1.code = [t6 = 5; IF i < t6 THEN L2 ELSE L3]
```

### 10.2 右布尔子式 `j < 20`

```text
B2
├── E1: j
│   E1.place = j
│   E1.code = []
├── <
└── E2: 20
    E2.place = t7
    E2.code = [t7 = 20]

B2.tc = (L4)
B2.fc = (L5)
B2.code = [t7 = 20; IF j < t7 THEN L4 ELSE L5]
```

### 10.3 合成 `B1 && B2`

```text
B0 -> B1 && B2

B0.tc = B2.tc = (L4)
B0.fc = append(B1.fc, B2.fc) = (L3 L5)
B0.code = B1.code ++ LABEL B1.tc ++ B2.code
        = [
            t6 = 5;
            IF i < t6 THEN L2 ELSE L3;
            LABEL L2;
            t7 = 20;
            IF j < t7 THEN L4 ELSE L5
          ]
```

---

## 11. while 循环体语句列表

```text
SBody -> { SList }

SList
├── S5: t = inc(a[i,j], 1);
│   S5.code = call-assign-code
├── S6: if (t > 10 || g) { ... } else { ... }
│   S6.code = if-code
└── S7: next: i = i + 1;
    S7.code = [LABEL L9; t20 = 1; t21 = i + t20; i = t21]

SBody.code = S5.code ++ S6.code ++ S7.code
```

---

## 12. 函数调用赋值 `t = inc(a[i,j], 1);`

### 12.1 第一个实参：数组右值 `a[i,j]`

```text
E_arg1 -> d[ExprList]
├── d -> a
└── ExprList
    ExprList.place = (i j)
    ExprList.code = ([] [])
    ├── E1: i
    │   E1.place = i
    │   E1.code = []
    └── E2: j
        E2.place = j
        E2.code = []
```

数组偏移计算：

```text
dim[1] = 20
etype = INT
sizeof(INT) = 4

t2 = i * 20
t3 = t2 + j
t4 = t3 * 4
t5 = a[t4]
```

所以：

```text
E_arg1.place = t5
E_arg1.code = [t2 = i * 20; t3 = t2 + j; t4 = t3 * 4; t5 = a[t4]]
```

### 12.2 第二个实参：常量 `1`

```text
E_arg2 -> 1
E_arg2.place = t15
E_arg2.code = [t15 = 1]
```

### 12.3 实参列表

```text
ArgList.place = (t5 t15)
ArgList.code = (E_arg1.code E_arg2.code)
merge_code(ArgList.code) =
[
  t2 = i * 20;
  t3 = t2 + j;
  t4 = t3 * 4;
  t5 = a[t4];
  t15 = 1
]
```

### 12.4 调用表达式 `inc(a[i,j], 1)`

PPT 采用倒序传参：

```text
E_call.place = t16
E_call.code =
[
  t2 = i * 20;
  t3 = t2 + j;
  t4 = t3 * 4;
  t5 = a[t4];
  t15 = 1;
  PAR t15;
  PAR t5;
  t16 = CALL inc, 2
]
```

### 12.5 赋值给 `t`

```text
S5
├── d -> t
├── =
└── E_call
    E_call.place = t16
    E_call.code = 上述代码

S5.code = E_call.code ++ [t = t16]
```

最终：

```text
S5.code =
[
  t2 = i * 20;
  t3 = t2 + j;
  t4 = t3 * 4;
  t5 = a[t4];
  t15 = 1;
  PAR t15;
  PAR t5;
  t16 = CALL inc, 2;
  t = t16
]
```

---

## 13. if-else 语句主树

源语句：

```c
if (t > 10 || g) {
    a[i,j] = t * 2;
    goto next;
} else {
    a[i,j] = t;
}
```

主树：

```text
S6
├── if
├── (
├── B0: t > 10 || g
│   B0.tc = (L6 L8)
│   B0.fc = (L10)
│   B0.code =
│     [
│       t8 = 10;
│       IF t > t8 THEN L6 ELSE L7;
│       LABEL L7;
│       IF g != 0 THEN L8 ELSE L10
│     ]
├── )
├── SThen
│   SThen.code = then-code
├── else
└── SElse
    SElse.code = else-code

S6.code =
[
  B0.code;
  LABEL L6;
  LABEL L8;
  SThen.code;
  GOTO L11;
  LABEL L10;
  SElse.code;
  LABEL L11
]
```

---

## 14. if 条件 `t > 10 || g`

### 14.1 左布尔子式 `t > 10`

```text
B1
├── E1: t
│   E1.place = t
│   E1.code = []
├── >
└── E2: 10
    E2.place = t8
    E2.code = [t8 = 10]

B1.tc = (L6)
B1.fc = (L7)
B1.code = [t8 = 10; IF t > t8 THEN L6 ELSE L7]
```

### 14.2 右布尔子式 `g`

```text
B2 -> E
└── E: g
    E.place = g
    E.code = []

B2.tc = (L8)
B2.fc = (L10)
B2.code = [IF g != 0 THEN L8 ELSE L10]
```

### 14.3 合成 `B1 || B2`

```text
B0 -> B1 || B2

B0.tc = append(B1.tc, B2.tc) = (L6 L8)
B0.fc = B2.fc = (L10)
B0.code = B1.code ++ LABEL B1.fc ++ B2.code
        = [
            t8 = 10;
            IF t > t8 THEN L6 ELSE L7;
            LABEL L7;
            IF g != 0 THEN L8 ELSE L10
          ]
```

---

## 15. then 分支

源代码：

```c
{
    a[i,j] = t * 2;
    goto next;
}
```

### 15.1 右侧表达式 `t * 2`

```text
E0: t * 2
├── E1: t
│   E1.place = t
│   E1.code = []
├── *
└── E2: 2
    E2.place = t10
    E2.code = [t10 = 2]

E0.place = t11
E0.code = [t10 = 2; t11 = t * t10]
```

### 15.2 左值数组 `a[i,j]`

```text
V -> d[ExprList]
├── d -> a
└── ExprList.place = (i j)

offset-code =
[
  t12 = i * 20;
  t13 = t12 + j;
  t14 = t13 * 4
]
```

### 15.3 数组赋值 `a[i,j] = t * 2`

```text
S_then_1.code =
[
  t10 = 2;
  t11 = t * t10;
  t12 = i * 20;
  t13 = t12 + j;
  t14 = t13 * 4;
  a[t14] = t11
]
```

### 15.4 `goto next`

第一次处理 `goto next` 时，如果 `next` 未登记：

```text
bind(next, LAB)
lookup(next, place:, L9)
lookup(next, def:, NO)
```

生成：

```text
S_then_2.code = [GOTO L9]
```

### 15.5 then 分支整体

```text
SThen.code =
[
  t10 = 2;
  t11 = t * t10;
  t12 = i * 20;
  t13 = t12 + j;
  t14 = t13 * 4;
  a[t14] = t11;
  GOTO L9
]
```

---

## 16. else 分支

源代码：

```c
{
    a[i,j] = t;
}
```

右侧表达式：

```text
E: t
E.place = t
E.code = []
```

左值数组偏移：

```text
t17 = i * 20
t18 = t17 + j
t19 = t18 * 4
```

赋值：

```text
SElse.code =
[
  t17 = i * 20;
  t18 = t17 + j;
  t19 = t18 * 4;
  a[t19] = t
]
```

---

## 17. 标号语句 `next: i = i + 1;`

### 17.1 标号定义

如果之前 `goto next` 已经建立：

```text
lookup(next) exists
lookup(next, def:) = NO
lookup(next, place:) = L9
lookup(next, def:, YES)
```

生成：

```text
LABEL L9
```

如果之前没有 `goto next`，则这里会：

```text
bind(next, LAB)
next.place = L9
next.def = YES
```

### 17.2 赋值 `i = i + 1`

```text
E0: i + 1
├── E1: i
│   E1.place = i
│   E1.code = []
├── +
└── E2: 1
    E2.place = t20
    E2.code = [t20 = 1]

E0.place = t21
E0.code = [t20 = 1; t21 = i + t20]

S_assign.code = [t20 = 1; t21 = i + t20; i = t21]
```

### 17.3 带标号语句整体

```text
S7.code =
[
  LABEL L9;
  t20 = 1;
  t21 = i + t20;
  i = t21
]
```

---

## 18. `return t;`

```text
S4
├── return
└── E: t
    E.place = t
    E.code = []

S4.code = [RETURN t]
```

---

## 19. main 函数最终带注释根节点

```text
D4: int main() { ... }

D4.place = (main)
D4.tab = main@table
main@table.code =
[
  t0 = 0;
  i = t0;
  t1 = 1;
  j = t1;

  LABEL L1;
  t6 = 5;
  IF i < t6 THEN L2 ELSE L3;
  LABEL L2;
  t7 = 20;
  IF j < t7 THEN L4 ELSE L5;

  LABEL L4;
  t2 = i * 20;
  t3 = t2 + j;
  t4 = t3 * 4;
  t5 = a[t4];
  t15 = 1;
  PAR t15;
  PAR t5;
  t16 = CALL inc, 2;
  t = t16;

  t8 = 10;
  IF t > t8 THEN L6 ELSE L7;
  LABEL L7;
  IF g != 0 THEN L8 ELSE L10;

  LABEL L6;
  LABEL L8;
  t10 = 2;
  t11 = t * t10;
  t12 = i * 20;
  t13 = t12 + j;
  t14 = t13 * 4;
  a[t14] = t11;
  GOTO L9;
  GOTO L11;

  LABEL L10;
  t17 = i * 20;
  t18 = t17 + j;
  t19 = t18 * 4;
  a[t19] = t;

  LABEL L11;
  LABEL L9;
  t20 = 1;
  t21 = i + t20;
  i = t21;
  GOTO L1;

  LABEL L3;
  LABEL L5;
  RETURN t
]
```

注意：

- `GOTO L11` 在 `GOTO L9` 后面不可达，但这是按结构化 if-else 模板生成的结果，优化阶段可以删除。
- `LABEL L3; LABEL L5` 连续出现是因为 `i < 5 && j < 20` 有两个假出口。
- `LABEL L6; LABEL L8` 连续出现是因为 `t > 10 || g` 有两个真出口。
- 数组右值 `a[i,j]` 的最后一步是 `t5 = a[t4]`。
- 数组左值 `a[i,j] = ...` 的最后一步是 `a[t14] = t11` 或 `a[t19] = t`。

---

## 20. 最终符号表摘要

### 20.1 全局表 `@table`

```text
@table:
  outer = NULL
  width = 416
  argc = 0
  arglist = NIL
  entry:
    g:
      type = INT
      offset = 4
    a:
      type = ARRAY
      base = 404
      etype = INT
      dims = 2
      dim[0] = 5
      dim[1] = 20
    inc:
      type = FUNC
      offset = 408
      rtype = INT
      mytab = inc@table
    main:
      type = FUNC
      offset = 416
      rtype = INT
      mytab = main@table
```

### 20.2 `inc@table`

```text
inc@table:
  outer = @table
  width = 12
  argc = 2
  arglist = (x step)
  rtype = INT
  code = [t1 = x + step; r = t1; RETURN r]
  entry:
    x:
      type = INT
      offset = 4
    step:
      type = INT
      offset = 8
    r:
      type = INT
      offset = 12
```

### 20.3 `main@table`

```text
main@table:
  outer = @table
  width = 12
  argc = 0
  arglist = NIL
  rtype = INT
  code = main@code
  entry:
    i:
      type = INT
      offset = 4
    j:
      type = INT
      offset = 8
    t:
      type = INT
      offset = 12
    next:
      type = LAB
      place = L9
      def = YES
```

---

## 21. 压缩版树形总览

```text
P
└── DList
    ├── D(int g)                       place=(g)
    ├── D(int a[5,20])                 place=(a), I.val=(5 20)
    ├── D(int inc(AList){DList SList}) place=(inc)
    │   ├── AList                      place=(x step)
    │   ├── DList                      place=(r)
    │   └── SList                      code=[t1=x+step; r=t1; RETURN r]
    └── D(int main(){DList SList})     place=(main)
        ├── DList                      place=(i j t)
        └── SList
            ├── S(i=0)                 code=[t0=0; i=t0]
            ├── S(j=1)                 code=[t1=1; j=t1]
            ├── S(while(B) S)
            │   ├── B(i<5 && j<20)     tc=(L4), fc=(L3 L5)
            │   └── SBody
            │       ├── S(t=inc(...))  code=[array-read; PAR; CALL; t=t16]
            │       ├── S(if(B)S else S)
            │       │   ├── B(t>10||g) tc=(L6 L8), fc=(L10)
            │       │   ├── SThen      code=[array-write; GOTO L9]
            │       │   └── SElse      code=[array-write]
            │       └── S(next:i=i+1)  code=[LABEL L9; t20=1; t21=i+t20; i=t21]
            └── S(return t)            code=[RETURN t]
```

