/* Code-space audit prototype only. No production builder includes this file.
 * Preserve the original memcpy calls, sizes and order, including overlaps.
 * Each block resumes the unchanged original routine; the outer frame owns LR.
 */
.syntax unified
.cpu cortex-m4
.thumb
.section .text.audit_copy_block,"ax",%progbits
.global audit_copy_block
.thumb_func
audit_copy_block:
#if AUDIT_BLOCK == 1 || AUDIT_BLOCK == 2
    push {r6, r7}
    movs r6, #8
#if AUDIT_BLOCK == 1
    addw r7, r4, #0x118
#else
    addw r7, r5, #0x118
#endif
1:
#if AUDIT_BLOCK == 1
    adds r0, r7, r6
    adds r1, r5, r6
#else
    adds r0, r4, r6
    adds r1, r7, r6
#endif
    movs r2, #8
    bl audit_memcpy
    adds r6, #8
    cmp r6, #0x88
    bne 1b
    pop {r6, r7}
    b.w audit_continue
#elif AUDIT_BLOCK == 3
    push {r4, r7}
    ldr r4, =copy_fields
    movs r7, #13
1:
    ldrh r2, [r4], #2
    adds r0, r5, r2
    adds r1, r6, r2
    ldrh r2, [r4], #2
    bl audit_memcpy
    subs r7, #1
    bne 1b
    pop {r4, r7}
    b.w audit_continue
.ltorg
.balign 2
copy_fields:
    .hword 0x000, 0x040, 0x040, 0x040, 0x080, 0x040, 0x0c0, 0x040
    .hword 0x100, 0x140, 0x240, 0x004, 0x25c, 0x004, 0x260, 0x004
    .hword 0x264, 0x004, 0x268, 0x004, 0x26c, 0x004, 0x270, 0x004
    .hword 0x7e0, 0x200
#else
#error Specify AUDIT_BLOCK 1, 2 or 3
#endif
