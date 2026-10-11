/* Original code: narrow adapters for the official MkI 6.0.8 binary.
 * No vendor code or MkII machine code is embedded here.
 * The patcher places .text at 0x08078328, after the initialized-data image.
 * Each hook's register/stack contract is specific to the pinned input hash.
 */
.syntax unified
.cpu cortex-m4
.thumb
.text
.balign 4

.macro call_absolute address
    ldr r12, =\address
    blx r12
.endm
.macro jump_absolute address
    ldr r12, =\address
    bx r12
.endm

/* Enter after the stock note-on routine has loaded mode into r2 and the
 * requested voice into r3. Its Multitrack branch has already been handled.
 * Match MkII's Domino contract: explicit voice 0..3; legacy 0xff means 0.
 */
.global cv_on_dispatch
.thumb_func
cv_on_dispatch:
    cmp r2, #6
    bne 1f
#ifdef DOMINO_LIVE_KEYBOARD
    cmp r3, #254
    beq 3f                  /* Live notes use the existing note allocator. */
#endif
    cmp r3, #255
    it eq
    moveq r3, #0
    b 2f
1:  cmp r2, #5
    bne 3f
2:  jump_absolute 0x0801955b
3:  jump_absolute 0x08019695

/* Same contract for stock note-off: mode r0, voice r8. */
.global cv_off_dispatch
.thumb_func
cv_off_dispatch:
    cmp r0, #6
    bne 1f
#ifdef DOMINO_LIVE_KEYBOARD
    cmp r8, #254
    beq 3f                  /* Release a live note by its allocated pitch. */
#endif
    cmp r8, #255
    it eq
    moveq r8, #0
    b 2f
1:  cmp r0, #5
    bne 3f
2:  jump_absolute 0x08018fd1
3:  jump_absolute 0x08019053

/* Two extra-note loops have the same MIDI call arguments and stack locals,
 * but carry the chord-note index in different callee-saved registers.
 * Caller sp+0x42 = glide, sp+0x44 = effective gate/envelope length.
 * Caller r11 = sequencer. Keep the existing MIDI event, then dispatch CV.
 */
.global extra_on_r7
.thumb_func
extra_on_r7:
    push {r0, r1, r2, r3, r4, lr}
    mov r4, r7
    b extra_on_common
.global extra_on_r5
.thumb_func
extra_on_r5:
    push {r0, r1, r2, r3, r4, lr}
    mov r4, r5
extra_on_common:
    call_absolute 0x0802907d
    sub sp, #8
    str r4, [sp, #4]
    ldrb r3, [sp, #0x62]
    str r3, [sp]
    mov r0, r11
    ldr r1, [sp, #12]
    ldr r2, [sp, #16]
    ldrb r3, [sp, #0x64]
    call_absolute 0x08019529
    add sp, #8
    pop {r0, r1, r2, r3, r4, pc}

/* Shared extra-note release helper: r5=seq, r4=next active-note slot.
 * voice index = (next slot - seq) - 13. */
.global extra_off_r5
.thumb_func
extra_off_r5:
    push {r0, r1, r2, r3, r4, lr}
    call_absolute 0x08028ff9
    mov r0, r5
    ldr r1, [sp, #4]
    sub r2, r4, r5
    sub r2, #13
    ldrb r3, [r5, #0x1c]
    call_absolute 0x08018fb9
    pop {r0, r1, r2, r3, r4, pc}

/* Reset's inline extra-note release loop: r4=seq, r5=next slot. */
.global extra_off_r4
.thumb_func
extra_off_r4:
    push {r0, r1, r2, r3, r4, lr}
    call_absolute 0x08028ff9
    mov r0, r4
    ldr r1, [sp, #4]
    sub r2, r5, r4
    sub r2, #13
    ldrb r3, [r4, #0x1c]
    call_absolute 0x08018fb9
    pop {r0, r1, r2, r3, r4, pc}

/* Stop clears Domino's extra voices before entering the unchanged stop
 * body. Preserve all incoming arguments and reproduce its displaced push.
 */
.global stop_dispatch
.thumb_func
stop_dispatch:
    push {r0, r1, r2, r3, r12, lr}
    ldrb r2, [r0, #1]
    cmp r2, #6
    bne 1f
    call_absolute 0x08039c85
1:  pop {r0, r1, r2, r3, r12, lr}
    push {r4, r5, r6, r7, r8, r9, lr}
    jump_absolute 0x08047bcd
.ltorg
