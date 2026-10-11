.syntax unified
.cpu cortex-m4
.thumb

.section .text.domino_fold,"ax",%progbits
.global domino_fold
.thumb_func
domino_fold:
    sxth r0, r0
1:  cmp r0, #127
    ble 2f
    subs r0, #12
    b 1b
2:  cmp r0, #0
    bge 3f
    adds r0, #12
    b 2b
3:  bx lr

.section .text.domino_play_step_bridge,"ax",%progbits
.global domino_play_step_bridge
.thumb_func
domino_play_step_bridge:
    /* Enter at the old conditional note-body branch, with mute CMP flags.
     * The original enclosing function owns the frame and advances the lanes. */
    bne 1f
    mov r0, r11
    mov r1, r10
    bl domino_play_step
    cmp r0, #0
    beq 2f
1:  ldrsb r3, [r11, #0x258]
    b.w firmware_0x0803B71B
2:  ldrsb r3, [r11, #0x258]
    b.w firmware_0x0803B749
.ltorg

.section .text.domino_tick_bridge,"ax",%progbits
.global domino_tick_bridge
.thumb_func
domino_tick_bridge:
    push {r0-r3, r12, lr}
    bl domino_repeat_tick
    pop {r0-r3, r12, lr}
    ldrb r3, [r1, #0x2d5]
    b.w firmware_0x0803B5E5
.ltorg

.section .text.domino_reset_bridge,"ax",%progbits
.global domino_reset_bridge
.thumb_func
domino_reset_bridge:
    push {r0-r3, r12, lr}
    bl domino_transport_reset
    pop {r0-r3, r12, lr}
    push.w {r4-r11, lr}
    b.w firmware_0x08038EE9
.ltorg

.section .text.domino_stop_bridge,"ax",%progbits
.global domino_stop_bridge
.thumb_func
domino_stop_bridge:
    push {r0-r3, r12, lr}
    bl domino_transport_reset
    pop {r0-r3, r12, lr}
    ldr r12, =0x080783d9
    bx r12
.ltorg

#ifdef OXI_DOMINO_START_TEMPO
.section .text.domino_start_tempo_bridge,"ax",%progbits
.global domino_start_tempo_bridge
.thumb_func
domino_start_tempo_bridge:
    /* Native Domino Start, after its initial lane indices are selected and
     * before subtracting the cached interval from the first time anchor.
     * Refresh through the same rate source/calculator as native advancement.
     * Replace exactly ldrh.w r1,[r4,#0x44]. The following instructions
     * reload r3, then r0, before the existing native call; r2/r12 are dead.
     * Save LR with one padding register to keep eight-byte stack alignment. */
    push {r3, lr}
    mov r0, r4
    movs r1, #5
    b.w domino_start_tempo_rate

/* Small tail-linked sections fit the existing free fragments. All four
 * pieces execute once per Start, with no additional stack frames or state. */
.section .text.domino_start_tempo_rate,"ax",%progbits
.thumb_func
domino_start_tempo_rate:
    bl firmware_0x080433ED
    mov r2, r0
    mov r0, r4
    b.w domino_start_tempo_interval

.section .text.domino_start_tempo_interval,"ax",%progbits
.thumb_func
domino_start_tempo_interval:
    movs r1, #0
    bl firmware_0x08047979
    b.w domino_start_tempo_return

.section .text.domino_start_tempo_return,"ax",%progbits
.thumb_func
domino_start_tempo_return:
    ldrh.w r1, [r4, #0x44]
    pop {r3, pc}
#endif

#ifdef OXI_DOMINO_START_CLOCK
.section .text.domino_start_clock_bridge,"ax",%progbits
.global domino_start_clock_bridge
.thumb_func
domino_start_clock_bridge:
#ifdef OXI_DOMINO_START_CLOCK_UPDATE
    /* Enter after native Start has stored ARR, with r2=TIM5. Request an
     * explicit preload transfer, suppressing its update IRQ with URS.
     * UDIS must be clear for the transfer. Restore the original CR1 only
     * after the peripheral writes complete, then use the native Start.
     * No additional stack, RAM, or changes to DIER/SR are needed. */
    ldr r1, [r2]
    bic r0, r1, #2
    orr r0, r0, #4
    str r0, [r2]
    b.w domino_start_clock_commit

.section .text.domino_start_clock_commit,"ax",%progbits
.thumb_func
domino_start_clock_commit:
    movs r0, #1
    str r0, [r2, #0x14]
    dsb sy
    str r1, [r2]
    b.w firmware_0x0802A0C1
#else
    /* Enter after native Start has calculated/stored ARR: r2=TIM5, r3=ARR.
     * Briefly bypass ARR buffering, rewrite the period, then restore CR1.
     * No UG event is generated: UIE can remain set after a previous Stop.
     * Tail-call the original counter reset/enable routine with the same LR.
     * Only caller-saved registers are used, with no added stack or RAM. */
    ldr r1, [r2]
    bic r0, r1, #0x80
    str r0, [r2]
    str r3, [r2, #0x2c]
    str r1, [r2]
    b.w firmware_0x0802A0C1
#endif
#endif
