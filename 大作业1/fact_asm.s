    .section .text
    .globl _start
    .globl main

// Standalone Linux AArch64 entry point.
// main() returns the factorial result in X0, then _start exits with that code.
_start:
    BL main
    MOV X8, #93      // Linux AArch64 syscall: exit(status)
    SVC #0

main:
    MOV X4, #5       // n = 5
    MOV X5, #1       // a = 1
L0:
    MOV X0, #2
    CMP X4, X0
    B.GE L2
L1:
    MOV X0, X5
    RET
    B L3
L2:
    SUB X1, X4, #1
    MUL X2, X4, X5
    MOV X4, X1
    MOV X5, X2
    B L0
L3:
    MOV X0, X5
    RET
