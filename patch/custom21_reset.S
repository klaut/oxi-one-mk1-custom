.syntax unified
.cpu cortex-m4
.thumb

/* Compact equivalents of voice_reset.c. These retain the existing initializer
 * contract, including the CV-only field preserved by the global clear.
 * Compaction creates space for the two transition fixes; it adds no RAM.
 */
.section .text.voice_reset_sequence,"ax",%progbits
.global voice_reset_sequence
.thumb_func
voice_reset_sequence:
    movs r1, #18
    muls r0, r1, r0
    ldr r1, =0x2000983c
    adds r0, r1
    movs r2, #2
1:  movs r1, #0
    str r1, [r0]
    str r1, [r0, #4]
    strh r1, [r0, #16]
    ldr r1, =0x04050607
    str r1, [r0, #8]
    eor r1, r1, #0x04040404
    str r1, [r0, #12]
    adds r0, #72
    subs r2, #1
    bne 1b
    bx lr
.ltorg

.section .text.voice_reset_all,"ax",%progbits
.global voice_reset_all
.thumb_func
voice_reset_all:
    push {r4, lr}
    movs r4, #3
1:  mov r0, r4
    bl voice_reset_sequence
    subs r4, #1
    bpl 1b
    pop {r4, pc}

.section .text.voice_cleanup_assignment,"ax",%progbits
.global voice_cleanup_assignment
.thumb_func
voice_cleanup_assignment:
    push {r3-r7, lr}
    mov r4, r0
    ldr r5, =0x20006c78
    ldr r5, [r5]
    movs r6, #0
    cmp r4, #4
    bhs 1f
    ldr r1, =0x08067e38
    ldr r1, [r1, r4, lsl #2]
    ldrb r1, [r1, #1]
    cmp r1, #6
    bhi 1f
    ldr r2, =0x08068e6c
    ldr r6, [r2, r1, lsl #2]
1:  movs r7, #0
2:  cmp r4, #4
    bhs 3f
    ldrb r0, [r5]
    cmp r0, r4
    bne 5f
    ldrsb r0, [r5, #16]
    cmp r0, r6
    blt 5f
3:  movs r0, #255
    strb r0, [r5]
    strb r0, [r5, #8]
    strb r0, [r5, #16]
    movs r0, #0
    strb r0, [r5, #24]
    adds r1, r5, #16
    strb r0, [r1, #16]
    cmp r4, #4
    blo 4f
    cmp r7, #8
    blo 5f
4:  strb r0, [r1, #24]
5:  adds r5, #1
    adds r7, #1
    cmp r7, #8
    it eq
    addeq r5, #40
    cmp r7, #16
    bne 2b
    cmp r4, #4
    bhs 6f
    mov r0, r4
    bl voice_reset_sequence
6:  bl native_capacity
    pop {r3-r7, pc}
.ltorg
