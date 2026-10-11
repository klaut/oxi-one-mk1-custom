/* MkI 6.0.8 Unison release repair, based on the exact Opt1 image.
 * Custom ABI: r0 is the allocator, r2 receives its selected active note as a
 * signed byte, or zero if none exists. r0/r1/r3 and all saved registers survive.
 * Start at the stock recency position (active count), retaining its choice
 * whenever valid, and scan forward through the eight-entry order. A real
 * release puts an inactive slot first, so at least one of the remaining active
 * slots must occur at or after that count. Reject out-of-capacity slots and
 * malformed counts. No allocator state or new RAM is introduced.
 */
.syntax unified
.cpu cortex-m4
.thumb

.section .text.unison_active_note,"ax",%progbits
.global unison_active_note
.thumb_func
unison_active_note:
    push {r1, r3}
    ldrb r1, [r0, #17]
    cmp r1, #8
    bhs 4f
1:  adds r3, r0, r1
    ldrb r2, [r3, #8]
    cmp r2, #8
    bhs 2f
    ldrb r3, [r0, #16]
    cmp r2, r3
    bhs 2f
    ldrsb r2, [r0, r2]
    cmp r2, #0
    bmi 3f
2:  adds r1, #1
    cmp r1, #8
    bne 1b
4:  movs r2, #0
3:  pop {r1, r3}
    bx lr

.section .text.unison_cv_fallback,"ax",%progbits
.global unison_cv_fallback
.thumb_func
unison_cv_fallback:
    bl unison_active_note
    cmp r2, #0
    bge 1f
    mov r0, r2
    mla r3, r10, r7, r3  /* Displaced CV-record address calculation. */
    b.w firmware_0x08019377
1:  b.w firmware_0x08019355 /* No active slot: use the stock envelope release. */

.section .text.unison_gate_fallback,"ax",%progbits
.global unison_gate_fallback
.thumb_func
unison_gate_fallback:
    mov r0, r2
    bl unison_active_note
    cmp r2, #0
    bge 1f
    movs r0, #1
    strb r0, [r9]         /* Displaced active flag; pitch mask/store stay stock. */
    b.w firmware_0x0801949B
1:  ldr r2, [r5]          /* Recreate the stock gate-close inputs after lookup. */
    add r2, r8
    uxth r1, r8
    b.w firmware_0x080194D7
