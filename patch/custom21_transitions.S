.syntax unified
.cpu cortex-m4
.thumb

/* The assignment screen can edit several ports in one scan. Keep just the
 * sixteen old owners and old gate type/polarity on the stack, then retire each changed physical output
 * directly. A release must not search the already-replaced owner map.
 * Unchanged ports, note ledgers, MIDI and undo history retain native behavior.
 */
.section .text.custom21_assignment,"ax",%progbits
.global custom21_assignment
.thumb_func
custom21_assignment:
    push {r4-r7, lr}
    sub sp, #36
    ldr r4, =0x20006c78
    ldr r4, [r4]
    mov r5, r4
    mov r6, sp
    ldmia r5!, {r0, r1}
    stmia r6!, {r0, r1}
    adds r5, #40
    ldmia r5!, {r0-r3}
    stmia r6!, {r0-r3}
    adds r5, #8
    ldmia r5!, {r0, r1}
    stmia r6!, {r0, r1}
    bl custom21_assignment_original
    mov r7, r0
    mov r6, sp
    movs r5, #0
1:  ldrb r3, [r4]
    ldrb r1, [r6, r5]
    cmp r3, r1
    beq 4f
    cmp r5, #8
    bhs 2f
    movs r1, #108
    mov.w r0, #0x10000000
    mla r0, r5, r1, r0
    ldrb r1, [r0, #48]
    bl native_cv_release
    b 4f
2:  sub.w r1, r5, #8
    ldr r0, =0x10000360
    add.w r0, r0, r1, lsl #2
    movs r2, #0
    strb r2, [r0]
    subs r2, #1
    strh r2, [r0, #2]
    adds r0, r6, r5
    ldrb r2, [r0, #8]
    cmp r2, #0
    ite eq
    ldrbeq r2, [r0, #16]
    movne r2, #0
    /* The unassigned-output worker interprets this field as polarity. A
     * former velocity threshold of 1 must not reopen the disconnected gate. */
    cmp r3, #255
    it eq
    strbeq r2, [r4, #24]
    movs r0, #0
    bl native_gate
4:  adds r4, #1
    adds r5, #1
    cmp r5, #8
    it eq
    addeq r4, #40
    cmp r5, #16
    bne 1b
    mov r0, r7
    add sp, #36
    pop {r4-r7, pc}
.ltorg

.section .text.custom21_assignment_original,"ax",%progbits
.global custom21_assignment_original
.thumb_func
custom21_assignment_original:
    push.w {r4-r11, lr}
    b.w native_assignment_continue

/* The validated Domino-prefix load has r3 = shared extra buffer here, while
 * seq[1] still identifies the previous mode. A different old mode cannot own
 * Domino repeats: clear its stale mask before any common formatter or Stop
 * path can interpret it. Same-mode loads retain legitimate repeat releases.
 * r1 is dead until the native continuation initializes its next copy. Replay
 * the displaced load exactly; the original formatter remains byte-identical.
 * BL is safe at this pinned site: the caller's LR is saved in its prologue,
 * unused here, and overwritten by the next native copy call at 0x080347c4.
 */
.section .text.custom21_load_mode,"ax",%progbits
.global custom21_load_mode
.thumb_func
custom21_load_mode:
    ldrb r1, [r4, #1]
    cmp r1, #6
    itt ne
    movne r1, #0
    strbne r1, [r3, #0x2f]
    ldr r3, [r6, #0x444]
    bx lr
