.syntax unified
.cpu cortex-m4
.thumb
.macro fn name
.section .text.\name,"ax",%progbits
.global \name
.thumb_func
\name:
.endm

/* Replay the exact displaced Thumb prologues. */
fn original_copy
    push.w {r4-r10,lr}
    b.w copy_cont
fn original_export
    push {r3-r7,lr}
    ldrb r5,[r0,#1]
    b.w export_cont
fn original_erase
    push {r4-r6}
    ldrb r4,[r0,#1]
    b.w erase_cont
fn original_remove
    push.w {r4-r11,lr}
    b.w remove_cont
fn original_sequence
    push.w {r4-r11,lr}
    b.w sequence_cont

fn note_entry
    ldrh.w ip,[sp]
    cmp.w ip,#0
    beq 1f
    b.w ve_note
1:  b.w original_note
fn original_note
    push.w {r4-r11,lr}
    b.w note_cont
fn slot_entry
    push {r0-r3,ip,lr}
    bl ve_delete_slot
    pop {r0-r3,ip,lr}
    adds r3,r0,r1
    push {r4-r7}
    b.w slot_cont
fn clear_entry
    push {r0-r2,lr}
    bl ve_clear
    pop {r0-r2,lr}
    push {r3-r5,lr}
    ldr r4,[r0,#4]
    b.w clear_cont

fn capture_entry
    bl undo_begin
    mov r0,r6
    mov r1,r4
    add r2,sp,#0x38
    mov r3,r7
    bl ve_capture
    b.w capture_cont
fn toggle_entry
    strb.w r2,[r10,r0]
    mov r0,r6
    mov r1,r3
    bl ve_toggle
    b.w toggle_cont

fn save_end
    mov r3,r10
    b.w ve_save_end
fn restore_end
    mov r3,r10
    b.w ve_restore_end
fn rotate_entry
    bl mod_active
    cmp r0,#0
    bne 2f
    ldrb r1,[r10,#1]
    cmp r1,#6
    bne 2f
    cmp r6,#0
    beq 1f
    cmp r6,#3
    bne 2f
1:  mov r0,r10
    mov r1,r6
    bl ve_rotate
    b.w rotate_done
2:  b.w rotate_cont

/* Preserve the original loop and its relative pitch arithmetic. */
fn paste_check
    ldr r3,[sp,#0x58]
    ldr r4,[r3]
    cmp r7,#0
    bge 1f
    b.w paste_next
1:
    b.w paste_cont
fn paste_column
    strb.w r3,[r7,#0x3d]
    mov r0,r4
    mov r1,r7
    bl ve_column
    b.w paste_next
fn paste_single
    strb.w r6,[r0,#0x31]
    subs r2,r0,r7
    mov r0,r4
    mov r1,r9
    mov r3,r11
    bl ve_single
    b.w paste_next
fn paste_chord
    strb.w r2,[r7,#0x101]
    mov r0,r4
    mov r1,r6
    mov r2,r7
    bl ve_paste_chord
    b.w paste_next
fn paste_domino
    mov r0,r4
    mov r1,r6
    mov r2,r7
    bl ve_paste_domino
    b.w paste_next
fn sequence_message
    mov r3,r2
    mov r2,r0
    mov r0,r4
    mov r1,r11
    b.w ve_message

/* Domino is omitted from the native page switch. Dispatch its 16 steps
 * through the existing Mono/Chord loop, preserving the MOD-only branch. */
fn page_dispatch
    ldrb r3,[r0,#1]
    cmp r3,#6
    bne 1f
    b.w page_loop
1:  cmp r3,#3
    b.w page_switch
fn duplicate_entry
    ldrb r2,[r0,#1]
    cmp r2,#6
    bne 1f
    b.w ve_duplicate
1:  push.w {r4-r10,lr}
    b.w duplicate_cont
fn parent_copy_button
    push.w {r4-r11,lr}
    b.w copy_button_cont
