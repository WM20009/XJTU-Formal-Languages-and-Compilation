// fact.c —— 阶乘计算源程序
// 此文件作为"原始源程序"，需手工翻译为 QTAC 中间语言
// 计算 factorial(n)，其中 n=5, a 为累积结果（初始 a=1），最终 a=120

int fact(int n, int a) {
    while (1) {
        if (n < 2)
            return a;
        a = n * a;
        n = n - 1;
    }
}
