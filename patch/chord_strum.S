/* Chord uses step[0..7] as generated notes. Only the descending path
 * inspects them before dispatch. Track the prepared step for one lane-zero
 * call in the two tail padding bytes of the per-sequencer Voices Work
 * record (+528..623). No serialized state or change to repeat counters.
 */
.syntax unified
.cpu cortex-m4
.thumb
.equ prepared, 622
.text

/* The native Start path has already generated the first chord. On a
 * descending start, count all eight lanes from zero. A leftover completion
 * count can otherwise advance the step before the final (low) note. */
.global strum_start
.thumb_func
strum_start:
    ldrsb r1, [r3, #0x13]
    ldr r2, [r4, #8]
    cbz r2, 2f
    cmp r1, #0
    bge 1f
    mov.w r12, #0
    strb r12, [r2]
    ldrb r12, [r4, #0x106]
    orr r12, r12, #0xa500
    strh r12, [r2, #prepared]
    bx lr
1:  ldrb r12, [r2, #(prepared+1)]
    cmp r12, #0xa5
    bne 2f
    mov.w r12, #0
    strh r12, [r2, #prepared]
2:  bx lr

/* Tail branch from function entry. Preserve LR for the early rest return.
 * Invalidate even if the previous strum was stopped before its last note. */
.global strum_begin
.thumb_func
strum_begin:
    ldr r3, [r0, #8]
    cbz r3, 1f
    ldrb r2, [r3, #(prepared+1)]
    cmp r2, #0xa5
    bne 1f
    movs r2, #0
    strh r2, [r3, #prepared]
1:  ldrb r2, [r0, #0x106]
    b.w schedule_continue

/* Called only after the native probability check, modulation and clamp.
 * Preserve the signed amount in r3. The scheduler already saved LR and
 * maintains an eight-byte aligned stack. Arp owns its separate generator. */
.global strum_descending
.thumb_func
strum_descending:
    ldrb r1, [r4, #0x106]
    ldrb r2, [r4, #0x5e8]
    cbnz r2, 1f
    ldr r2, [r4, #8]
    cbz r2, 1f
    push {r0-r3, r12, lr}
    mov r0, r4
    bl generate_chord
    pop {r0-r3, r12, lr}
    orr r0, r1, #0xa500
    strh r0, [r2, #prepared]
1:  bx lr

/* A repeat or a newly scheduled chord still takes the original call.
 * Consume the marker once. r0/r1 are already the native arguments. */
.global strum_lane_zero
.thumb_func
strum_lane_zero:
    ldr r2, [r0, #8]
    cbz r2, 1f
    ldrh r3, [r2, #prepared]
    sub.w r3, r3, #0xa500
    cmp r3, r1
    bne 1f
    mov.w r12, #0
    strh r12, [r2, #prepared]
    bx lr
1:  b.w generate_chord
