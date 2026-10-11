.syntax unified
.cpu cortex-m4
.thumb

.macro original_copy
    bl firmware_0x08063065
.endm

.section .text.domino_mono_load_steps,"ax",%progbits
.global domino_mono_load_steps
.thumb_func
domino_mono_load_steps:
    ldr r0, [r4, #4]
    add r1, r6, #4
    bl domino_unpack_mono
    b.w firmware_0x08035185
.ltorg

.section .text.domino_chord_load_steps,"ax",%progbits
.global domino_chord_load_steps
.thumb_func
domino_chord_load_steps:
    ldr r0, [r4, #4]
    add r1, r6, #4
    bl domino_unpack_mono
    b.w firmware_0x08035345
.ltorg

.section .text.domino_matriceal_load_steps,"ax",%progbits
.global domino_matriceal_load_steps
.thumb_func
domino_matriceal_load_steps:
    mov r0, r8
    addw r1, r6, #0x544
    movw r2, #0x240
    original_copy
    b.w firmware_0x08035B33
.ltorg

.section .text.domino_matriceal_load_copies,"ax",%progbits
.global domino_matriceal_load_copies
.thumb_func
domino_matriceal_load_copies:
    add r0, r8, #0x260
    add r1, r6, r10
    movs r2, #16
    original_copy
    b.w firmware_0x08035B9D
.ltorg

.macro unpack_parameters count, destination
    add r0, r4, #\destination
    movs r2, #\count
    bl domino_unpack_parameters
.endm

.section .text.domino_mono_load_parameters,"ax",%progbits
.global domino_mono_load_parameters
.thumb_func
domino_mono_load_parameters:
    addw r1, r6, #0x60c
    unpack_parameters 8, 0x148
    b.w firmware_0x0803522F
.ltorg

.section .text.domino_chord_load_parameters,"ax",%progbits
.global domino_chord_load_parameters
.thumb_func
domino_chord_load_parameters:
    add r1, r6, r8
    unpack_parameters 8, 0x148
    b.w firmware_0x0803554B
.ltorg

.section .text.domino_poly_load_parameters,"ax",%progbits
.global domino_poly_load_parameters
.thumb_func
domino_poly_load_parameters:
    add r1, r6, r10
    unpack_parameters 8, 0x148
    add r10, #0x20
    b.w firmware_0x08035855
.ltorg

.section .text.domino_matriceal_load_parameters,"ax",%progbits
.global domino_matriceal_load_parameters
.thumb_func
domino_matriceal_load_parameters:
    addw r1, r10, #0x214
    add r1, r6
    unpack_parameters 10, 0x140
    b.w firmware_0x08035CCD
.ltorg

.section .text.domino_stochastic_load_parameters,"ax",%progbits
.global domino_stochastic_load_parameters
.thumb_func
domino_stochastic_load_parameters:
    addw r1, r6, #0x79e
    unpack_parameters 8, 0x148
    b.w firmware_0x08035F51
.ltorg

/* Coalesce adjacent byte-for-byte copies only. All surrounding validation,
 * version conversion and side effects remain in the original load routines.
 */
.section .text.domino_multi_load_copies,"ax",%progbits
.global domino_multi_load_copies
.thumb_func
domino_multi_load_copies:
    movw r1, #0x1ca4
    add r1, r4
    add r0, r6, #0x148
    movs r2, #64
    original_copy
    b.w firmware_0x08031381
.ltorg

.section .text.domino_common_load_copies,"ax",%progbits
.global domino_common_load_copies
.thumb_func
domino_common_load_copies:
    addw r0, r4, #0x2ee
    add r1, r6, #0x2e
    movs r2, #24
    original_copy
    add r0, r4, #0xb4
    add r1, r6, #0x46
    movs r2, #32
    original_copy
    addw r0, r4, #0x275
    add r1, r6, #0x66
    movs r2, #48
    original_copy
    addw r0, r4, #0x31e
    add r1, r6, #0x96
    movs r2, #20
    original_copy
    addw r3, r4, #0x295
    str r3, [sp, #8]
    addw r3, r4, #0x29d
    str r3, [sp, #12]
    b.w firmware_0x08031939
.ltorg

.section .text.domino_common_load_mod_copies,"ax",%progbits
.global domino_common_load_mod_copies
.thumb_func
domino_common_load_mod_copies:
    add r1, r10, #9
    add r1, r6
    add r0, r4, #0x120
    movs r2, #32
    original_copy
    b.w firmware_0x080319C3
.ltorg

.section .text.domino_common_load_tail_copies,"ax",%progbits
.global domino_common_load_tail_copies
.thumb_func
domino_common_load_tail_copies:
    addw r1, r10, #0x152
    add r1, r6
    addw r0, r4, #0x2a5
    movs r2, #48
    original_copy
    addw r8, r10, #0x182
    b.w firmware_0x08031A95
.ltorg

/* Called via B.W from the six save-only branches in 0x080340a8.
 * Live r4=seq, r6=mode, r7=operation, r8=output; sp+0x14=prefix length.
 * C helpers obey AAPCS and preserve the original caller's live registers.
 */
.section .text.domino_save_bridge,"ax",%progbits
.global domino_save_bridge
.thumb_func
domino_save_bridge:
    mov r0, r4
    mov r1, r8
    mov r2, r6
    bl domino_save_compact
    strh r0, [sp, #0x14]
    add r1, r8, r0
    ldrb r3, [r8, #1]
    b.w firmware_0x080343A1
.ltorg

.section .text.domino_common_save_bridge,"ax",%progbits
.global domino_common_save_bridge
.thumb_func
domino_common_save_bridge:
    mov r0, r4
    mov r1, r6
    bl domino_save_common_compact
    b.w firmware_0x080317A5
.ltorg

.section .text.domino_serializer_original,"ax",%progbits
.global domino_serializer_original
.thumb_func
domino_serializer_original:
    /* Displaced original entry, then return through the untouched epilogue. */
    push.w {r4-r11, lr}
    b.w firmware_0x080340AD
.ltorg
