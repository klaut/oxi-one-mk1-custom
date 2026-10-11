.syntax unified
.cpu cortex-m4
.thumb

#if BRIDGE == 1
.section .text.voice_gate_acquire,"ax",%progbits
.global voice_gate_acquire
.thumb_func
voice_gate_acquire:
    mov r0, r3
    ldrsb r1, [r0, #17]
    str r1, [sp, #4]
    uxtb r1, r11
    ldr r2, =0x20000030
    ldrsb r2, [r2]
    bl voice_acquire
    mov r10, r0
    cmp r0, #255
    beq 1f
    ldr r5, =0x10000362
    ldr r9, =0x20006c78
    b.w gate_on_continue
1:  b.w note_on_return
.ltorg
#elif BRIDGE == 2
.section .text.voice_cv_acquire,"ax",%progbits
.global voice_cv_acquire
.thumb_func
voice_cv_acquire:
    mov r0, r10
    uxtb r1, r11
    bl voice_acquire
    str r0, [sp, #24]
    cmp r0, #255
    beq 1f
    ldr r2, =0x20000030
    ldrsb r2, [r2]
    b.w cv_on_continue
1:  b.w gate_on_entry
.ltorg
#elif BRIDGE == 3
.section .text.voice_gate_release,"ax",%progbits
.global voice_gate_release
.thumb_func
voice_gate_release:
    ldrsb r8, [r0, #17]
    ldrb r1, [sp]
    bl voice_release
    mov r7, r0
    ldrb r0, [r4]
    b.w gate_off_continue
#elif BRIDGE == 4
.section .text.voice_cv_release,"ax",%progbits
.global voice_cv_release
.thumb_func
voice_cv_release:
    ldr r0, [sp, #8]
    ldrb r1, [sp]
    bl voice_release
    mov r11, r0
    cmp r0, #255
    beq 1f
    b.w cv_off_continue
1:  add.w lr, r5, r5, lsl #3
    lsl.w lr, lr, #1
    b.w gate_off_entry
#elif BRIDGE == 6
.section .text.voice_reset_startup_bridge,"ax",%progbits
.global voice_reset_startup_bridge
.thumb_func
voice_reset_startup_bridge:
    str r6, [sp, #12]
    bl voice_reset_all
    movs r5, #0
    movs r7, #1
    movs r0, #4
    mov r8, r0
    movs r0, #3
    mov r9, r0
    movs r0, #6
    mov r10, r0
    b.w native_reset_startup_continue
#else
#error Select an exact-address bridge
#endif
