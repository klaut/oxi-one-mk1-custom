/* Stable SORT for MkI Poly and Chord. The index is the voice for the
 * lifetime of a sounding pitch. Reuse both 18-byte records without moving
 * capacity/count offsets. In the CV record, [0..7] = pitch | 128 or empty,
 * [8..15] = velocity. In the gate record the same arrays hold length/glide.
 * Gate count bit 7 marks a first chord not yet seen by the output worker.
 * Neither note input nor the output worker waits for a timer.
 */
.syntax unified
.cpu cortex-m4
.thumb

.macro function name
.section .text.\name,"ax",%progbits
.global \name
.thumb_func
\name:
.endm

/* Close initial grouping before the worker samples any CV or gate. Ordinary
 * allocator counts are 0..8. Only a tagged count needs a write. Replay the
 * displaced register save and resume with exactly the native stack frame. */
function sort_output_boundary
    push.w {r4-r11, lr}
    ldr r0, =0x20000030
    ldrb r0, [r0]
    cmp r0, #3
    bne 2f
    ldr r0, =0x20009884 + 17
    movs r1, #4
1:  ldrb r2, [r0]
    subs r2, #128
    it hs
    strbhs r2, [r0]
    adds r0, #18
    subs r1, #1
    bne 1b
2:  b.w output_continue
.ltorg

/* Indexed native CV helpers ordinarily write ALL on every inner call.
 * SORT owns those gates and updates them just once after CV emission.
 * Only Poly/Chord use the tagged SORT entry to these indexed paths. */
function sort_after_cv_on
    ldrb r0, [r11, #1]
    cmp r0, #3
    bhs 1f
    b.w note_on_return
1:
    movs r5, #0
    mov r6, r8
    b.w indexed_gate_on

function sort_after_cv_off
    ldrb r0, [r4, #1]
    cmp r0, #3
    bhs 1f
    b.w note_off_return
1:
    movs r6, #0
    b.w indexed_gate_off

/* r0 = mode. Z is set only for SORT Poly/Chord. Preserve r1-r12. */
function sort_enabled
    subs r0, #1
    cmp r0, #1
    bhi 1f
    ldr r0, =0x20000030
    ldrb r0, [r0]
    cmp r0, #3
1:  bx lr
.ltorg

/* Native frames retain glide at SP+4 (on), pitch at SP (off). The
 * internal 128..135 tags select indexed CV without allocator recursion.
 * Negative velocity is a private release marker, never a MIDI value. */
function voice_sorted_on_bridge
    mov r0, r2
    bl sort_enabled
    mov r0, r8
    bne 2f
    subs r2, r3, #128
    cmp r2, #7
    bhi 1f
    mov r3, r2
    b.w native_indexed_on
1:  ldr r2, [sp, #8]
    ldr r3, [sp, #12]
    bl voice_sorted_event
    b.w note_on_return
2:  b.w domino_on_adapter
.ltorg

function voice_sorted_off_bridge
    bl sort_enabled
    bne 2f
    sub r0, r8, #128
    cmp r0, #7
    bhi 1f
    mov r8, r0
    b.w native_indexed_off
1:  mov r0, r4
    ldr r1, [sp]
    mov r3, r6
    movs r2, #1
    rsbs r2, r2, #0
    bl voice_sorted_event
    b.w note_off_return
2:  ldrb r0, [r4, #1]
    b.w domino_off_adapter
.ltorg

/* Both record addresses are derived from the sequencer in r4. */
.macro record
    ldrb r0, [r4]
    movs r5, #18
    muls r5, r0
    ldr r0, =0x2000983c
    add r5, r0
.endm

/* Private helpers preserve r4-r8. Find the lowest active pitch at or
 * beyond voice r0. Return its index (8 for none) in r0. */
function sort_lowest
    movs r1, #8
    movs r2, #255
1:  cmp r0, #8
    bhs 2f
    ldrb r3, [r5, r0]
    cbz r3, 3f
    cmp r3, r2
    itt ls
    movls r2, r3
    movls r1, r0
3:  adds r0, #1
    b 1b
2:  mov r0, r1
    bx lr

/* r0 = source, r6 = destination. Preserve the new pitch and velocity. */
function sort_copy
    adds r3, r5, r6
    add r0, r5
    ldrb r7, [r0]
    strb r7, [r3]
    ldrb r7, [r0, #8]
    strb r7, [r3, #8]
    adds r0, #72
    adds r3, #72
    ldrb r7, [r0]
    strb r7, [r3]
    ldrb r7, [r0, #8]
    strb r7, [r3, #8]
    bx lr

/* r0 = sequencer, r1 = pitch, r2 = velocity, r3 = length, glide at SP+4.
 * r4 = sequencer, r5 = record, r6 = first changed voice, r8 = length.
 * The bridges already own the outer note-on/off frames. */
function voice_sorted_event
    cmp r1, #127
    bhi 9f
    push {r4-r8, lr}
    mov r8, r3
    mov r4, r0
    record
    adds r1, #128
    movs r6, #8
    movs r0, #7
1:  ldrb r3, [r5, r0]
    cmp r3, r1
    beq 3f
    cmp r3, #0
    it eq
    moveq r6, r0
    subs r0, #1
    bpl 1b
    /* Absent key. Ignore stale releases and the ninth distinct attack. */
    cmp r2, #0
    bmi 8f
    cmp r6, #8
    beq 8f
    ldrb r0, [r5, #17]
    cmp r0, #8
    bhs 8f
    adds r0, #1
    strb r0, [r5, #17]
    ldrsb r3, [r5, #89]
    cmp r0, #1
    beq 2f
    cmp r3, #0
    bge 4f
2:  /* Only an unplayed group is dense and can be insertion-sorted. */
    adds r0, #128
    strb r0, [r5, #89]
    mov r12, r6
.Linsert:
    cbz r6, .Lstore
    subs r0, r6, #1
    ldrb r3, [r5, r0]
    cmp r3, r1
    bls .Lstore
    bl sort_copy
    subs r6, #1
    b .Linsert
3:  mov r6, r0
    cmp r2, #0
    bmi .Lrelease
    b .Lsingle
4:  strb r0, [r5, #89]
.Lsingle:
    mov r12, r6
.Lstore:
    adds r0, r5, r6
    strb r1, [r0]
    strb r2, [r0, #8]
    strb r8, [r0, #72]
    ldr r1, [sp, #28]
    strb r1, [r0, #80]
    mov r7, r12
    b .Lemit
.Lrelease:
    ldrb r1, [r5, #17]
    cbz r1, 8f
    subs r1, #1
    strb r1, [r5, #17]
    strb r1, [r5, #89]
    movs r0, #0
    strb r0, [r5, r6]
    /* Waiting keys occupy slots beyond both assignment capacities. A
     * released audible voice can promote one, never a different live voice. */
    ldrb r0, [r5, #16]
    ldrb r1, [r5, #88]
    cmp r0, r1
    it lo
    movlo r0, r1
    cmp r6, r0
    bhs 5f
    bl sort_lowest
    cmp r0, #8
    beq 5f
    mov r1, r0
    bl sort_copy
    movs r0, #0
    strb r0, [r5, r1]
5:  mov r7, r6
.Lemit:
    bl sort_emit
8:  pop {r4-r8, pc}
9:  bx lr
.ltorg

function voice_sorted_stop
    push {r4-r8, lr}
    mov r4, r0
    bl native_sequence_stop
    ldrb r0, [r4, #1]
    bl sort_enabled
    bne 1f
    record
    movs r6, #0
    str r6, [r5]
    str r6, [r5, #4]
    strb r6, [r5, #17]
    strb r6, [r5, #89]
    movs r7, #7
    mov.w r8, #1
    bl sort_emit
1:  pop {r4-r8, pc}
.ltorg

/* Private ABI above. Only changed indices receive native CV calls. */
function sort_emit
    push {r6, lr}
1:  ldrb r0, [r5, #16]
    cmp r6, r0
    bhs 4f
    adds r2, r5, r6
    ldrb r1, [r2]
    mov r0, r4
    cbz r1, 2f
    subs r1, #128
    ldrb r3, [r2, #80]
    adds r6, #128
    push {r3, r6}
    subs r6, #128
    ldrb r3, [r2, #72]
    ldrb r2, [r2, #8]
    bl native_note_on
    add sp, #8
    b 3f
2:  add.w r2, r6, #128
    mov r3, r8
    bl native_note_off
3:  adds r6, #1
    cmp r6, r7
    bls 1b
4:  pop.w {r6, lr}
    ldrb r0, [r5, #89]
    cmp r0, #129
    it eq
    moveq r7, #7      /* Initialize idle gate metadata and polarity too. */
    b.w sort_gates

/* Keep pitch gates and velocity gates independent. ALL uses the lowest
 * sounding velocity even when Voice 1 is empty. */
function sort_gates
    push {r4-r10, lr}
    ldrb r4, [r4]
    mov r8, r6
    mov r9, r7
    ldr r6, =0x20006c78
    ldr r6, [r6]
    adds r6, #48
    ldr r10, =0x10000360
    movs r7, #0
1:  ldrb r0, [r6]
    cmp r0, r4
    bne 6f
    ldrb r1, [r6, #8]
    bic r1, r1, #2
    cbnz r1, 6f
    ldrb r0, [r6, #16]
    cmp r0, #85
    bne 2f
    movs r0, #0
    bl sort_lowest
    cmp r0, #8
    beq 3f
    b 4f
2:  cmp r0, r8
    blo 6f
    cmp r0, r9
    bhi 6f
4:  adds r2, r5, r0
    ldrb r1, [r2]
    cbz r1, 3f
    subs r1, #128
    movs r0, #1
    b 5f
3:  movs r0, #0
    subs r1, r0, #1
5:  strb r0, [r10]
    strh r1, [r10, #2]
    ldrb r1, [r6, #8]
    ldrsb r3, [r6, #24]
    cbz r1, .Lgate
    cbz r0, .Lvelocity_idle
    ldrb r1, [r2, #8]
    cmp r1, r3
    it lt
    movlt r0, #0
.Lvelocity_idle:
    movs r3, #0
.Lgate:
    mov r2, r3
    mov r1, r7
    bl native_gate
6:  adds r6, #1
    add.w r10, r10, #4
    adds r7, #1
    cmp r7, #8
    bne 1b
    pop {r4-r10, pc}
.ltorg

/* Standard four-choice SORT editor. Preserve the native handler and reset
 * all sequencers only when actually crossing the SORT setting boundary. */
function voice_sorted_setting
    push {r4-r6, lr}
    mov r4, r0
    mov r5, r1
    cmp r1, #128
    bne 2f
    ldr r1, =0x20000030
    ldrb r1, [r1]
    ldr r2, =0x20006e48
    ldrsb r2, [r2]
    adds r2, r0
    sxth r2, r2
    cmp r2, #3
    blt 3f
    cmp r1, #3
    beq 2f
    b 4f
3:  cmp r1, #3
    bne 2f
4:
    movs r6, #0
1:  ldr r1, =0x08067e38
    ldr r0, [r1, r6, lsl #2]
    bl voice_sorted_stop
    adds r6, #1
    cmp r6, #4
    bne 1b
    bl voice_reset_all
    bl native_capacity
2:  mov r0, r4
    mov r1, r5
    movs r2, #4
    pop.w {r4-r6, lr}
    adr r3, .Lchoices
    b.w native_setting
.ltorg
.balign 4
.Lchoices:
    .word 0x08068e20, 0x08068e24, 0x08068e28, .Lsort
.Lsort:
    .asciz "SORT"
