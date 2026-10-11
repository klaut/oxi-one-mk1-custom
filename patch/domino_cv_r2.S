/* r2 extends the original CV adapters with a whole-chord TIE comparison.
 * The original source stays included so r1 remains reproducible separately.
 */
#include "domino_cv.S"

.balign 4
.global domino_tie_compare
.thumb_func
domino_tie_compare:
    /* Displaced BEQ at 0x0803d638: CMP r4,r3 established root equality.
     * r8=current step, r9=previous step, r1=previous sounding first note.
     * Different roots retain the original replacement path.
     */
    bne 4f
    push {r0, r2, r3, r12}
    ldrb r0, [r9, #7]
    cmp r0, #100
    bne 3f                  /* LEG (101) remains a separate policy. */
    ldrb r0, [r8, #5]
    ldrb r2, [r9, #5]
    cmp r0, r2
    bne 2f
    cmp r0, #4
    it hi
    movhi r0, #4            /* Never read past the four pitch fields. */
#ifdef DOMINO_HARMONIZER
    ldrb r2, [r11, #0x273]
    cmp r2, #0
    beq .Lharmon_tie
#endif
    movs r2, #1
1:  cmp r2, r0
    bhi 3f
    ldrb r3, [r8, r2]
    ldrb r12, [r9, r2]
    cmp r3, r12
    bne 2f
    adds r2, #1
    b 1b
2:  pop {r0, r2, r3, r12}
4:  jump_absolute 0x0803d63d
3:  pop {r0, r2, r3, r12}
    jump_absolute 0x0803d97b
.ltorg

#ifdef DOMINO_HARMONIZER
.Lharmon_tie:
    /* Root equality is already established by the stock playback routine.
     * Re-evaluate each upper voice exactly as its stock emission loop does:
     * stored scale degree + transpose, normalise, harmonise, add the cached
     * octave/random offset, then fold to MIDI range. Compare with the actual
     * sounding notes, since unchanged step bytes can follow a changed leader.
     * r11=sequence, r8=current step. No additional persistent state is used.
     */
    push {r4, r5, r6, r7, lr}
    sub sp, #12             /* Total saved/local frame is 48 bytes, aligned. */
    mov r5, r0              /* Bounded stored note count. */
    movs r6, #1             /* Voice 0 was already compared by stock code. */
.Lharmon_next:
    cmp r6, r5
    bhs .Lharmon_same
    add r1, r8, r6
    ldrsb r1, [r1, #1]
    cmp r1, #-1
    beq .Lharmon_absent
    ldrsb r2, [r11, #0x2e2]
    add r1, r2
    strh r1, [sp]
    movs r2, #0
    strh r2, [sp, #4]
    mov r0, r11
    mov r1, sp
    add r2, sp, #4
    call_absolute 0x08047f5d
    mov r0, r11
    ldrsh r1, [sp]
    ldrsh r2, [sp, #4]
    asr r3, r2, #31
    call_absolute 0x0803ec45
    cmp r0, #-1
    beq .Lharmon_absent
    ldr r2, [r11, #8]
    ldrsb r2, [r2, #7]
    add r0, r2
    sxth r0, r0
.Lharmon_fold_high:
    cmp r0, #127
    ble .Lharmon_fold_low
    sub r0, #12
    b .Lharmon_fold_high
.Lharmon_fold_low:
    cmp r0, #0
    bge .Lharmon_compare
    add r0, #12
    b .Lharmon_fold_low
.Lharmon_absent:
    mov r0, #-1
.Lharmon_compare:
    add r2, r11, r6
    ldrsb r2, [r2, #12]
    cmp r0, r2
    bne .Lharmon_changed
    add r6, #1
    b .Lharmon_next
.Lharmon_same:
    add sp, #12
    pop {r4, r5, r6, r7, lr}
    pop {r0, r2, r3, r12}
    jump_absolute 0x0803d97b
.Lharmon_changed:
    add sp, #12
    pop {r4, r5, r6, r7, lr}
    pop {r0, r2, r3, r12}
    jump_absolute 0x0803d63d
.ltorg
#endif
