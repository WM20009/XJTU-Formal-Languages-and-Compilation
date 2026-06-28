.section .data
.align 3
a: .skip 80

.section .text
.global _start
swap:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #80
    stur x0, [x29, #-8]
    stur x1, [x29, #-16]
    stur x2, [x29, #-24]
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-16]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-32]
    ldur x9, [x29, #-32]
    ldr x10, [x9]
    stur x10, [x29, #-40]
    ldur x9, [x29, #-40]
    stur x9, [x29, #-80]
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-24]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-48]
    ldur x9, [x29, #-48]
    ldr x10, [x9]
    stur x10, [x29, #-56]
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-16]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-64]
    ldur x9, [x29, #-64]
    ldur x10, [x29, #-56]
    str x10, [x9]
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-24]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-72]
    ldur x9, [x29, #-72]
    ldur x10, [x29, #-80]
    str x10, [x9]
    mov x0, #0
    b .Lswap_exit
.Lswap_exit:
    add sp, sp, #80
    ldp x29, x30, [sp], #16
    ret

partition:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #192
    stur x0, [x29, #-8]
    stur x1, [x29, #-88]
    stur x2, [x29, #-16]
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-16]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-168]
    ldur x9, [x29, #-168]
    ldr x10, [x9]
    stur x10, [x29, #-176]
    ldur x9, [x29, #-176]
    stur x9, [x29, #-96]
    ldur x9, [x29, #-88]
    mov x10, #1
    sub x11, x9, x10
    stur x11, [x29, #-184]
    ldur x9, [x29, #-184]
    stur x9, [x29, #-24]
    ldur x9, [x29, #-88]
    mov x10, #1
    sub x11, x9, x10
    stur x11, [x29, #-192]
    ldur x9, [x29, #-192]
    stur x9, [x29, #-32]
l0:
    ldur x9, [x29, #-32]
    mov x10, #1
    add x11, x9, x10
    stur x11, [x29, #-104]
    ldur x9, [x29, #-104]
    stur x9, [x29, #-32]
    ldur x9, [x29, #-32]
    ldur x10, [x29, #-16]
    cmp x9, x10
    b.lt l1
    b l2
l1:
    ldur x9, [x29, #-8]
    ldur x10, [x29, #-32]
    add x11, x9, x10, lsl #3
    stur x11, [x29, #-112]
    ldur x9, [x29, #-112]
    ldr x10, [x9]
    stur x10, [x29, #-120]
    ldur x9, [x29, #-120]
    ldur x10, [x29, #-96]
    cmp x9, x10
    b.lt l3
    b l4
l3:
    ldur x9, [x29, #-24]
    mov x10, #1
    add x11, x9, x10
    stur x11, [x29, #-128]
    ldur x9, [x29, #-128]
    stur x9, [x29, #-24]
    ldur x0, [x29, #-8]
    ldur x1, [x29, #-24]
    ldur x2, [x29, #-32]
    bl swap
    stur x0, [x29, #-136]
    b l5
l4:
l5:
    b l0
l2:
    ldur x9, [x29, #-24]
    mov x10, #1
    add x11, x9, x10
    stur x11, [x29, #-144]
    ldur x0, [x29, #-8]
    ldur x1, [x29, #-144]
    ldur x2, [x29, #-16]
    bl swap
    stur x0, [x29, #-152]
    ldur x9, [x29, #-24]
    mov x10, #1
    add x11, x9, x10
    stur x11, [x29, #-160]
    ldur x0, [x29, #-160]
    b .Lpartition_exit
.Lpartition_exit:
    add sp, sp, #192
    ldp x29, x30, [sp], #16
    ret

qsort:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #96
    stur x0, [x29, #-8]
    stur x1, [x29, #-48]
    stur x2, [x29, #-16]
    ldur x9, [x29, #-48]
    ldur x10, [x29, #-16]
    cmp x9, x10
    b.lt l6
    b l7
l6:
    ldur x0, [x29, #-8]
    ldur x1, [x29, #-48]
    ldur x2, [x29, #-16]
    bl partition
    stur x0, [x29, #-64]
    ldur x9, [x29, #-64]
    stur x9, [x29, #-56]
    ldur x9, [x29, #-56]
    mov x10, #1
    sub x11, x9, x10
    stur x11, [x29, #-72]
    ldur x0, [x29, #-8]
    ldur x1, [x29, #-48]
    ldur x2, [x29, #-72]
    bl qsort
    stur x0, [x29, #-80]
    ldur x9, [x29, #-56]
    mov x10, #1
    add x11, x9, x10
    stur x11, [x29, #-88]
    ldur x0, [x29, #-8]
    ldur x1, [x29, #-88]
    ldur x2, [x29, #-16]
    bl qsort
    stur x0, [x29, #-96]
    b l8
l7:
l8:
    mov x0, #0
    b .Lqsort_exit
.Lqsort_exit:
    add sp, sp, #96
    ldp x29, x30, [sp], #16
    ret

_start:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    adrp x0, a
    add x0, x0, :lo12:a
    mov x1, #0
    mov x2, #9
    bl qsort
    mov x0, #0
    mov x8, #93
    svc #0
