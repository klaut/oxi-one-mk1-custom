.syntax unified
.cpu cortex-m4
.thumb
.section .text.voice_sorted_on_bridge,"ax",%progbits
.global voice_sorted_on_bridge
.thumb_func
voice_sorted_on_bridge:
    subs r2, #1
    cmp r2, #1
    bhi 2f
    ldr r2, =0x20000030
    ldrb r2, [r2]
    cmp r2, #3
    bne 2f
    cmp r3, #128
    blo 1f
    cmp r3, #135
    bhi 1f
    and r3, r3, #7
    b.w native_indexed_on
1:  ldr r2, [sp, #4]
    str r2, [sp]
    movs r2, #1
    str r2, [sp, #4]
    mov r0, r8
    mov r1, r11
    ldr r2, [sp, #8]
    ldr r3, [sp, #12]
    bl voice_sorted_event
    b.w note_on_return
2:  ldrb r2, [r8, #1]
    b.w domino_on_adapter
.ltorg

.section .text.voice_sorted_off_bridge,"ax",%progbits
.global voice_sorted_off_bridge
.thumb_func
voice_sorted_off_bridge:
    subs r0, #1
    cmp r0, #1
    bhi 2f
    ldr r0, =0x20000030
    ldrb r0, [r0]
    cmp r0, #3
    bne 2f
    cmp r8, #128
    blo 1f
    cmp r8, #135
    bhi 1f
    and r8, r8, #7
    b.w native_indexed_off
1:  mov r0, r4
    ldr r1, [sp]
    mov r3, r6
    movs r2, #0
    str r2, [sp]
    str r2, [sp, #4]
    bl voice_sorted_event
    b.w note_off_return
2:  ldrb r0, [r4, #1]
    b.w domino_off_adapter
.ltorg
