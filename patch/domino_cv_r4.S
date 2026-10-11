/* r4 distinguishes live held notes from the fixed voices of Domino steps.
 * 0xfe is private to the CV adapters; it is never written into a pattern or
 * the held-note list. All other modes retain their original call arguments.
 */
#define DOMINO_LIVE_KEYBOARD
#include "domino_cv_r3.S"

.balign 4
.global domino_live_on
.thumb_func
domino_live_on:
    ldrb r12, [r0, #1]
    cmp r12, #6
    beq 1f
    jump_absolute 0x08019529
1:  push {r4, lr}
    sub sp, #8
    ldr r4, [sp, #16]       /* Original glide argument. */
    str r4, [sp]
    movs r4, #254
    str r4, [sp, #4]
    call_absolute 0x08019529
    add sp, #8
    pop {r4, pc}

.global domino_live_off_default
.thumb_func
domino_live_off_default:
    ldrb r12, [r0, #1]
    cmp r12, #6
    it eq
    moveq r2, #254
    jump_absolute 0x08019519 /* Stock wrapper supplies the global release. */

.global domino_live_off
.thumb_func
domino_live_off:
    ldrb r12, [r0, #1]
    cmp r12, #6
    it eq
    moveq r2, #254
    jump_absolute 0x08018fb9 /* Caller already supplied the release length. */
.ltorg

/* Fixed sequencer voices and allocated live notes share physical outputs.
 * Remember the indexed gate's pitch in the same per-output state already used
 * by live notes, then ignore stale note-offs after a different pitch replaces
 * them. ALL gates retain the stock aggregate policy. No new RAM is allocated.
 */
.global domino_indexed_gate_on
.thumb_func
domino_indexed_gate_on:
    push {r3, r12}
    ldrb r3, [r11, #1]     /* Indexed CV routine keeps its sequencer in r11. */
    cmp r3, #6
    bne 1f
    ldrsb r3, [r4, #0x40]  /* Gate assignment; r4 is map + output index. */
    cmp r3, #0x55
    beq 1f
    ldr r3, =0x10000360
    add r3, r3, r1, lsl #2
    strb r0, [r3]
    ldr r12, [sp, #24]     /* Caller sp+16 holds the untransposed pitch. */
    strh r12, [r3, #2]
1:  pop {r3, r12}
    jump_absolute 0x08016a45

.global domino_cv_release_guard
.thumb_func
domino_cv_release_guard:
    /* Both release call sites keep seq in r4 and original pitch at sp+0.
     * r0 is the output's CV state, including the current transposed pitch.
     */
    push {r2, r3, r12, lr}
    ldrb r2, [r4, #1]
    cmp r2, #6
    bne 1f
    ldr r2, =0x10000000
    sub r2, r0, r2
    movs r3, #0x6c
    udiv r2, r2, r3
    ldr r3, =0x20006c78
    ldr r3, [r3]
    add r3, r2
    ldrsb r3, [r3, #0x18]
    ldrsh r2, [sp, #16]
    add r2, r3
    ldrsh r3, [r0, #0x18]
    cmp r2, r3
    bne 2f
1:  pop {r2, r3, r12, lr}
    jump_absolute 0x080169b9
2:  pop {r2, r3, r12, pc}

.global domino_indexed_gate_off_guard
.thumb_func
domino_indexed_gate_off_guard:
    push {r0, r2, r3, r12}
    ldrb r0, [r4, #1]
    cmp r0, #6
    bne 1f
    ldrsb r0, [r3, #0x40]
    cmp r0, #0x55
    beq 1f
    ldr r2, =0x10000360
    add r2, r2, r1, lsl #2
    ldrsh r0, [r2, #2]
    ldrsh r12, [sp, #16]
    cmp r0, r12
    bne 2f
    movs r0, #0
    strb r0, [r2]
    movw r0, #65535
    strh r0, [r2, #2]
1:  pop {r0, r2, r3, r12}
    ldrsb r2, [r3, #0x48]  /* Replaced instruction. */
    jump_absolute 0x0801904b
2:  pop {r0, r2, r3, r12}
    jump_absolute 0x08019017

.global domino_allocated_gate_off_guard
.thumb_func
domino_allocated_gate_off_guard:
    push {r0, r2, r3, r12}
    ldrb r0, [r4, #1]
    cmp r0, #6
    bne 1f
    ldrsb r0, [r2, #0x40]
    cmp r0, #0x55
    beq 1f
    ldr r3, =0x10000360
    add r3, r3, r1, lsl #2
    ldrsh r0, [r3, #2]
    ldrsh r12, [sp, #16]
    cmp r0, r12
    bne 2f
1:  pop {r0, r2, r3, r12}
    ldrsb r2, [r2, #0x48]  /* Replaced instruction. */
    jump_absolute 0x08019207
2:  pop {r0, r2, r3, r12}
    jump_absolute 0x0801918d /* Skip the old gate write AND its state clear. */
.ltorg
