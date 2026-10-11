/* r5 adds the 19 existing extra scales to Chord mode. Existing scales retain
 * their exact chord rules. New scales choose an in-scale default from each
 * bank's actual vocabulary; variation remains an intentional type offset.
 */
#include "domino_cv_r4.S"

.balign 4
.global extended_chord_quality
.thumb_func
extended_chord_quality:
    /* 0x080451a4: the original function has already saved r4-r7/lr.
     * r0=degree, r1=scale, r2=variation*, r3=voicing*, r4=output voicing*,
     * r5=bank, r6=bank global*, r7=voice-leading global*, lr=octave offset.
     * Caller output type* is at sp+20. Do not change scale/pattern fields.
     */
    strb r5, [r6]
    subs r1, #13
    cmp r1, #18
    bhi 1f
    cmp r0, #11
    bhi 1f
    cmp r5, #1
    bhi 1f
    /* An existing Chromatic pattern can retain degree 8..11 when switching
     * with confirmation disabled. Select its quality modulo the new scale.
     * Stored root/voicing and the pitch engine retain the octave separately.
     */
    push {r2, r3}
    ldr r2, =0x08076ef8     /* First added scale's note-count byte. */
    add r3, r1, r1, lsl #2
    ldrb r2, [r2, r3, lsl #2]
    udiv r3, r0, r2
    mls r0, r3, r2, r0
    pop {r2, r3}
    add r0, r0, r1, lsl #3
    adr r1, extended_chord_defaults
    ldrb r0, [r1, r0]
    cbz r5, 2f
    lsrs r0, #4
2:  and r0, r0, #15
    add r0, r0, r5, lsl #1
    add r0, r0, r5, lsl #3  /* Ten vocabulary entries per bank. */
    adr r1, extended_chord_types
    ldrb r0, [r1, r0]
    ldrb r1, [r2]
    add r0, r1
    ldr r1, [sp, #20]
    strb r0, [r1]
    movs r0, #0
    strb r0, [r4]
    jump_absolute 0x080453b1 /* Stock voicing and type normalization. */
1:  adds r1, #13             /* Replay the untouched legacy scale value. */
    cbz r5, 3f
    jump_absolute 0x080451a9
3:  jump_absolute 0x080451e1
.ltorg

.global extended_chord_root_wrap
.thumb_func
extended_chord_root_wrap:
    /* 0x0803718c, after the original root-degree validity check.
     * r6=modulated degree, r7=octave semitones, lr=scale; r1 is live.
     * Legacy scales retain their original seven-degree wrapping exactly.
     */
    cmp lr, #12
    ble 1f
    add r0, lr, lr, lsl #2
    ldr r2, =0x08076df4      /* Shared scale table + note-count offset. */
    ldrb r0, [r2, r0, lsl #2]
2:  cmp r6, #0
    bge 3f
    add r6, r0
    subs r7, #12
    b 2b
3:  cmp r6, r0
    blt 4f
    sub r6, r0
    adds r7, #12
    b 3b
4:  jump_absolute 0x080371a7
1:  cmp r6, #7
    it gt
    movgt r3, r6
    jump_absolute 0x08037193
.ltorg

/* Kind: major, minor, diminished, augmented, sus2, sus4, min6, 6,
 * fifth, octave. Basic has no dim/aug; its unused entries are never selected.
 * Low nibble selects Basic's kind; high nibble selects Full's kind.
 * Prefer major/minor, dim/aug, suspended, sixth, fifth, then octave.
 * Every default pitch class is in the selected scale, at every shown root.
 */
.balign 4
extended_chord_types:
    .byte 0, 17, 0, 0, 14, 15, 18, 1, 13, 12
    .byte 0, 17, 38, 33, 15, 16, 18, 1, 14, 13
extended_chord_defaults:
    .byte 0x11, 0x00, 0x44, 0x77, 0x99, 0x44, 0x11, 0x00 /* 13 Blues */
    .byte 0x39, 0x29, 0x39, 0x11, 0x39, 0x37, 0x00, 0x39 /* 14 Arabian */
    .byte 0x11, 0x00, 0x00, 0x26, 0x11, 0x26, 0x37, 0x11 /* 15 Romanian */
    .byte 0x11, 0x99, 0x77, 0x55, 0x00, 0x11, 0x99, 0x77 /* 16 Balinese */
    .byte 0x11, 0x77, 0x36, 0x99, 0x00, 0x00, 0x00, 0x11 /* 17 Hungar 1 */
    .byte 0x00, 0x00, 0x29, 0x26, 0x66, 0x11, 0x99, 0x00 /* 18 Hungar 2 */
    .byte 0x39, 0x00, 0x37, 0x11, 0x00, 0x37, 0x11, 0x39 /* 19 Oriental */
    .byte 0x11, 0x44, 0x00, 0x00, 0x29, 0x00, 0x66, 0x11 /* 20 RagaToe */
    .byte 0x00, 0x11, 0x99, 0x77, 0x55, 0x00, 0x11, 0x99 /* 21 Chinese */
    .byte 0x55, 0x00, 0x11, 0x99, 0x77, 0x55, 0x00, 0x11 /* 22 Japan 1 */
    .byte 0x44, 0x29, 0x11, 0x55, 0x77, 0x44, 0x29, 0x11 /* 23 Japan 2 */
    .byte 0x39, 0x11, 0x00, 0x44, 0x39, 0x44, 0x39, 0x11 /* 24 Persian */
    .byte 0x26, 0x00, 0x26, 0x00, 0x26, 0x00, 0x26, 0x00 /* 25 Diminish */
    .byte 0x00, 0x00, 0x26, 0x11, 0x26, 0x37, 0x11, 0x00 /* 26 PhrygDom */
    .byte 0x00, 0x00, 0x00, 0x11, 0x77, 0x36, 0x99, 0x00 /* 27 Byzantine */
    .byte 0x00, 0x00, 0x00, 0x26, 0x11, 0x26, 0x00, 0x11 /* 28 SpainPhry */
    .byte 0x11, 0x00, 0x37, 0x11, 0x39, 0x00, 0x37, 0x11 /* 29 NeapolMin */
    .byte 0x11, 0x39, 0x37, 0x00, 0x39, 0x29, 0x39, 0x11 /* 30 NeapolMaj */
    .byte 0x11, 0x00, 0x00, 0x26, 0x11, 0x26, 0x37, 0x11 /* 31 UkranDori */
