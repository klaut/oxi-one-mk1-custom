.syntax unified
.cpu cortex-m4
.thumb

/* Same eight existing 18-byte records and capacity rules as voice_capacity.c.
 * Traverse records in memory order to save the space needed by the transition
 * fixes. Unsupported modes and unchanged capacities retain every byte.
 */
.section .text.voice_capacity,"ax",%progbits
.global voice_capacity
.thumb_func
voice_capacity:
    push {r3-r7, lr}
    ldr r4, =0x2000983c
    ldr r5, =0x20006c78
    ldr r5, [r5]
    movs r7, #0
1:  and r2, r7, #3
    ldr r6, =0x08067e38
    ldr r0, [r6, r2, lsl #2]
    ldrb r0, [r0, #1]
    cmp r0, #6
    bhi 6f
#ifdef STABLE_SORT
    mov r12, r0
#endif
    mov r6, r5
    movs r0, #0
    movs r1, #8
2:  ldrb r3, [r6]
    cmp r3, r2
    bne 3f
    ldrb r3, [r6, #8]
    cmp r3, #2
    bhi 3f
    cmp r7, #4
    it hs
    cmphs r3, #1
    beq 3f
    ldrb r3, [r6, #16]
    cmp r3, #8
    bhs 3f
    cmp r3, r0
    it hs
    addhs r0, r3, #1
3:  adds r6, #1
    subs r1, #1
    bne 2b
    ldrb r3, [r4, #16]
    cmp r3, r0
    beq 6f
#ifdef STABLE_SORT
    /* SORT shares one ledger across both sides. Changing just the CV
     * capacity cannot invalidate the notes that still own live gates. */
    strb r0, [r4, #16]
    mov r0, r12
    bl sort_enabled
    beq 6f
    ldrb r0, [r4, #16]
    /* Only preserve initialized legacy slots. An invalid capacity must
     * never index beyond the eight slots. The recency bytes must be 0..7. */
    cmp r3, #8
    bhi 8f
    ldr r2, [r4, #8]
    ldr r6, [r4, #12]
    orrs r2, r6
    tst r2, #0xf8f8f8f8
    bne 8f
    ldrb r2, [r4, #17]
    cmp r2, r3
    bhi 8f
    cbz r2, 8f
5:  cmp r3, r0
    bls 7f
    subs r3, #1
    ldrsb r6, [r4, r3]
    strb r1, [r4, r3]
    cmp r6, #0
    bpl 5b
    subs r2, #1
    bne 5b
7:  strb r2, [r4, #17]
    cbnz r2, 6f
8:  mov r0, r4
    bl voice_idle
#else
    strh r0, [r4, #16]  /* Capacity 0..8 and zero active count. */
    movs r0, #0
    movs r1, #0
    movs r2, #7
5:  strb r0, [r4, r1]
    adds r3, r4, r1
    strb r2, [r3, #8]
    adds r1, #1
    subs r2, #1
    bpl 5b
#endif
6:  adds r4, #18
    adds r7, #1
    cmp r7, #4
    it eq
    addeq r5, #48
    cmp r7, #8
    bne 1b
    pop {r3-r7, pc}
.ltorg

#ifdef STABLE_SORT
.section .text.voice_idle,"ax",%progbits
.global voice_idle
.thumb_func
voice_idle:
    movs r1, #0
    strb r1, [r0, #17]
    movs r2, #7
1:  strb r1, [r0]
    strb r2, [r0, #8]
    adds r0, #1
    subs r2, #1
    bpl 1b
    bx lr
#endif
