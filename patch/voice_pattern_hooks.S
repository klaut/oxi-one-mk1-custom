.syntax unified
.thumb
.macro function name
.section .text.\name,"ax",%progbits
.global \name
.thumb_func
\name:
.endm

/* The parent holds the slot in r8 on save and r6 on load. */
function va_save_common
    push.w {r8,lr}
    bl va_common
    pop.w {r8,pc}

function va_load_common
    push {r6,lr}
    bl va_common
    pop {r6,pc}

/* va_pattern has checked the extended envelope and full CRC. Present
 * only the old version to the native parser, without touching the input.
 * The next native instruction compares r0 and r2 (the two CRC values). */
function va_version
    cmp r9, #1
    bne 1f
    cmp r3, #12
    beq 2f
    b 3f
1:  cmp r9, #2
    beq 4f
    cmp r9, #6
    bne 3f
4:  cmp r3, #11
    bne 3f
2:  subs r3, #1
3:  strb.w r3, [sp, #0x13]
    bx lr

/* A fresh pattern must not inherit assignments. Reproduce the displaced
 * prologue, or the existing Domino initialization branch, exactly. */
function va_initialize
    push {r0-r2,lr}
    bl va_reset
    pop.w {r0-r2,lr}
    push.w {r3-r9,lr}
    b.w va_init_continue

function va_domino_initialize
    push {r0-r2,lr}
    bl va_reset
    pop.w {r0-r2,lr}
    b.w va_domino_parent
