/* Compact the three previously audited copy blocks for Domino parity space.
 * The original memcpy calls keep their exact arguments and order.
 * The unchanged caller owns LR; each loop adds eight temporary stack bytes.
 */
.syntax unified
.cpu cortex-m4
.thumb
.section .text.domino_parity_copy,"ax",%progbits
.global domino_parity_copy
.thumb_func
domino_parity_copy:
#if OXI_COPY_BLOCK == 1 || OXI_COPY_BLOCK == 2
    push {r6, r7}
    movs r6, #8
#if OXI_COPY_BLOCK == 1
    addw r7, r4, #0x118
#else
    addw r7, r5, #0x118
#endif
1:
#if OXI_COPY_BLOCK == 1
    adds r0, r7, r6
    adds r1, r5, r6
#else
    adds r0, r4, r6
    adds r1, r7, r6
#endif
    movs r2, #8
    bl parity_memcpy
    adds r6, #8
    cmp r6, #0x88
    bne 1b
    pop {r6, r7}
    b.w parity_continue
#elif OXI_COPY_BLOCK == 3
    push {r4, r7}
    ldr r4, =copy_fields
    movs r7, #13
1:
    ldrh r2, [r4], #2
    adds r0, r5, r2
    adds r1, r6, r2
    ldrh r2, [r4], #2
    bl parity_memcpy
    subs r7, #1
    bne 1b
    pop {r4, r7}
    b.w parity_continue
.ltorg
.balign 2
copy_fields:
    .hword 0x000, 0x040, 0x040, 0x040, 0x080, 0x040, 0x0c0, 0x040
    .hword 0x100, 0x140, 0x240, 0x004, 0x25c, 0x004, 0x260, 0x004
    .hword 0x264, 0x004, 0x268, 0x004, 0x26c, 0x004, 0x270, 0x004
    .hword 0x7e0, 0x200
#elif OXI_COPY_BLOCK == 4
    /* Legacy Poly record expansion: retain all seven 7-byte memcpy calls,
     * followed by six individual byte copies, in their exact original order.
     * r6 is the source base, r8 its offset and r10 the destination. Preserve
     * first-call full-width addressing and later 16-bit offset wrapping.
     * The native continuation sets r8 and calls 0x0804089c, overwriting the
     * otherwise dead scratch-register values. r4 must become destination-7. */
    push {r4, r5}
    movs r4, #0
1:  add.w r1, r8, r4
    cbz r4, 2f
    uxth r1, r1
2:  add r1, r6
    add.w r0, r10, r4
    movs r2, #7
    bl parity_memcpy
    adds r4, #7
    cmp r4, #49
    bne 1b
3:  add.w r1, r8, r4
    uxth r1, r1
    ldrb r2, [r6, r1]
    strb.w r2, [r10, r4]
    adds r4, #1
    cmp r4, #55
    bne 3b
    pop {r4, r5}
    sub.w r4, r10, #7
    b.w parity_continue
#elif OXI_COPY_BLOCK == 5
    /* Four existing Multitrack parameter copies, same call boundaries/order.
     * r4 is the source base, r10 its offset, r5 the destination structure. */
    push {r6, r7}
    movs r6, #0
1:  add.w r1, r10, r6
    cbz r6, 2f
    uxth r1, r1
2:  add r1, r4
    add.w r0, r6, #0x38
    add r0, r5
    movs r2, #8
    bl parity_memcpy
    adds r6, #8
    cmp r6, #32
    bne 1b
    pop {r6, r7}
    b.w parity_continue
#else
#error Specify OXI_COPY_BLOCK 1, 2, 3, 4 or 5
#endif
