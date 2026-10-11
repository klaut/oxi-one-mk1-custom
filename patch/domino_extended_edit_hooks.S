.syntax unified
.cpu cortex-m4
.thumb

.section .text.domino_copy_step_bridge,"ax",%progbits
.global domino_copy_step_bridge
.thumb_func
domino_copy_step_bridge:
    mov r2, r6
    mov r3, r7
    bl domino_copy_step
    b.w firmware_0x08049817
.ltorg

.section .text.domino_shift_mod_bridge,"ax",%progbits
.global domino_shift_mod_bridge
.thumb_func
domino_shift_mod_bridge:
    mov r1, r0
    mov r0, r10
    mov r2, r3
    mov r3, r4
    bl domino_shift_mod
    b.w firmware_0x08049DB3
.ltorg

.section .text.domino_clipboard_export_bridge,"ax",%progbits
.global domino_clipboard_export_bridge
.thumb_func
domino_clipboard_export_bridge:
    mov r1, r6
    bl domino_clipboard_export
    pop {r3, r4, r5, r6, r7, pc}

.section .text.domino_clipboard_import_bridge,"ax",%progbits
.global domino_clipboard_import_bridge
.thumb_func
domino_clipboard_import_bridge:
    mov r0, r4
    mov r1, r6
    mov r2, r7
    bl domino_clipboard_import
    b.w firmware_0x0804F357
.ltorg
