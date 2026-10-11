/* r7: Domino's Mono/Poly note-entry setting.
 * Keep the r6 padding payload unchanged. Compact two equivalent Domino-only
 * serialization blocks to house the added adapters inside the original image.
 * EXTRA+1 is the alignment byte before the selected-step halfword. Zero means
 * Poly; one means Mono. The ignored common-format byte +0xbc stores 0xa5 for
 * Mono and zero for Poly. Stock files therefore retain their Poly behavior.
 */
#include "domino_cv_r6.S"

.section .text.domino_save,"ax",%progbits
.balign 4
.global domino_compact_save
.thumb_func
domino_compact_save:
    /* 0x080345d4..0x0803471c; r4=seq, r8=output, r7=save operation.
     * All 64 17-byte records are already contiguous and serialized verbatim.
     */
    movs r3, #6
    strb r3, [r8]
    movs r3, #9
    strb r3, [r8, #1]
    ldr r1, [r4, #4]
    add r0, r8, #4
    movw r2, #0x440
    call_absolute 0x08063065
    ldr r3, [r4, #0x188]
    str r3, [r8, #0x444]
    add r0, r4, #0x140
    add r1, r8, #0x448
    movs r2, #9
1:  ldr r3, [r0], #8
    str r3, [r1], #4
    subs r2, #1
    bne 1b
    ldr r3, [r4, #0x190]
    str r3, [r8, #0x46c]
    ldr r3, [r4, #0x198]
    str r3, [r8, #0x484]
    add r1, r4, #0x1a0
    add r0, r8, #0x470
    movs r2, #0x14
    call_absolute 0x08063065
    jump_absolute 0x0803471d
.ltorg

.global domino_voice_setup
.thumb_func
domino_voice_setup:
    /* Replaces the load at 0x080083f2, reached after the other mode controls.
     * r4=seq, r6=menu, r7=encoder deltas. All callee-saved registers stay live.
     */
    ldrb r3, [r4, #1]
    cmp r3, #6
    bne 4f
    ldr r0, [r4, #8]
    ldrb r1, [r0, #1]
    ldrsb r2, [r7]
    cmp r2, #0
    beq 1f
    ite lt
    movlt r1, #1
    movge r1, #0
    b 2f
1:  ldr r2, =0x20006e54
    ldr r2, [r2]
    ldrb r2, [r2]
    cmp r2, #0x80
    it eq
    moveq r1, #0
2:  strb r1, [r0, #1]
    adr r2, domino_voice_label
    str r2, [r6, #16]
    cmp r1, #1
    beq 3f
    adr r1, domino_poly_label
    b 5f
3:  adr r1, domino_mono_label
5:  ldr r0, =0x20000080
    call_absolute 0x0806320b
4:  ldrsb r3, [r7, #2]
    jump_absolute 0x080083f7
.ltorg
domino_voice_label: .asciz "Voice"
domino_poly_label: .asciz "Poly"
domino_mono_label: .asciz "Mono"
.balign 2

.global domino_save_voice
.thumb_func
domino_save_voice:
    /* Common serializer 0x080316ce: r4=seq, r6=common output.
     * Preserve its exact zero reserved byte in every other mode.
     */
    movs r3, #0
    ldrb r1, [r4, #1]
    cmp r1, #6
    bne 1f
    ldr r1, [r4, #8]
    ldrb r1, [r1, #1]
    cmp r1, #1
    it eq
    moveq r3, #0xa5
1:  strb r3, [r6, #0xbc]
    jump_absolute 0x080316d5
.ltorg

.section .text.domino_load,"ax",%progbits
.balign 4
.global domino_compact_load
.thumb_func
domino_compact_load:
    /* 0x08034740..0x0803489e; r4=seq, r6=input, r5=reset policy,
     * r7=load operation, r9=mode. Do not change r5, r7 or r9.
     */
    ldr r0, [r4, #4]
    add r1, r6, #4
    movw r2, #0x440
    call_absolute 0x08063065
    /* Common byte 0xbc follows the unchanged 0x489-byte Domino prefix. */
    ldrb r0, [r6, #0x545]
    cmp r0, #0xa5
    ite eq
    moveq r0, #1
    movne r0, #0
    ldr r3, [r4, #8]
    strb r0, [r3, #1]
    ldr r3, [r6, #0x444]
    str r3, [r4, #0x188]
    /* Retain the original signed -5..128 validation of all four roles. */
    add r0, r4, #0x140
    add r1, r6, #0x448
    movs r2, #1
1:  ldrsb r3, [r1], #1
    add r12, r3, #5
    uxth r12, r12
    cmp r12, #0x85
    it hi
    movhi r3, r2
    strb r3, [r0], #1
    adds r2, #1
    cmp r2, #5
    bne 1b
    add r0, r4, #0x148
    add r1, r6, #0x44c
    movs r2, #8
2:  ldr r3, [r1], #4
    str r3, [r0], #8
    subs r2, #1
    bne 2b
    ldr r3, [r6, #0x46c]
    str r3, [r4, #0x190]
    ldr r3, [r6, #0x484]
    str r3, [r4, #0x198]
    add r1, r6, #0x470
    add r0, r4, #0x1a0
    movs r2, #0x14
    call_absolute 0x08063065
    jump_absolute 0x0803489f
.ltorg

.global domino_voice_add
.thumb_func
domino_voice_add:
    /* 0x080442cc: r0=degree, r6=step, r10=seq, r9+r8=step.
     * Existing-note removal and the four-note limit stay stock, as in MkII.
     * An active Mono step replaces its pitch and keeps velocity and gate.
     */
    ldrb r2, [r9, r8]
    ldr r3, [r10, #8]
    ldrb r3, [r3, #1]
    cmp r3, #1
    bne 1f
    tst r2, #2
    beq 1f
    strb r0, [r6, #1]
    movs r3, #0xff
    strb r3, [r6, #2]
    strb r3, [r6, #3]
    strb r3, [r6, #4]
    movs r3, #1
    strb r3, [r6, #5]
    jump_absolute 0x080442dd
1:  bx lr
.ltorg

.global domino_voice_capture_limit
.thumb_func
domino_voice_capture_limit:
    /* 0x0805c948: r6=seq, r10=collected count. Return only comparison flags;
     * the following stock ADD.W does not overwrite those flags.
     */
    ldr r0, [r6, #8]
    ldrb r0, [r0, #1]
    movs r3, #4
    cmp r0, #1
    it eq
    moveq r3, #1
    cmp r10, r3
    bx lr
