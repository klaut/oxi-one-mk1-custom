.syntax unified
.cpu cortex-m4
.thumb
.macro fn name
.section .text.\name,"ax",%progbits
.global \name
.thumb_func
\name:
.endm

/* These two entry points are called directly by the renderer. This keeps
 * the indexed native envelope calls out of the new note dispatch. */
fn original_on
    push.w {r4-r11,lr}
    b.w on_cont
fn original_off
    push.w {r4-r11,lr}
    b.w off_cont

/* A plain pattern can skip both C dispatchers. Only reject a missing
 * high tag byte here. The C paths still validate the full tag and mode. */
.macro dispatch name,slow,fast
fn \name
    ldr ip,[r0,#8]
    cmp ip,#0
    beq 1f
    ldrb ip,[ip,#531]
    cmp ip,#0x56
    beq 2f
1:  b.w \fast
2:  b.w \slow
.endm
dispatch on_entry,vp_on,original_on
dispatch off_entry,vp_off,original_off

/* r5 still names the lane supplied to 37540/37c58. Their normal sixth
 * argument was 255. vp_sequence restores it on the unassigned path. */
fn lane_attack
    ldr ip,[r0,#8]
    cmp ip,#0
    beq 1f
    ldrb ip,[ip,#1155]
    cmp ip,#0x56
    beq 2f
    ldr ip,[r0,#8]
    ldrb ip,[ip,#531]
    cmp ip,#0x56
    beq 2f
1:  b.w original_on
2:
    str r5,[sp,#4]
    b.w vp_sequence

/* The native pitch sort's parallel array can repeat a source index when
 * several insertions shift the same entry. Save the filtered, unsorted
 * pitches in unused caller stack bytes +8..14. The original index still
 * drives velocity. Only CV identity uses this independent lookup. */
fn poly_unsorted
    ldr r3,[r0]
    str r3,[sp,#8]
    ldr r3,[r0,#4]
    str r3,[sp,#12]
    b.w native_pitch_sort
fn poly_index
    ldrb ip,[r6,#-8]
    push {r0-r3}
    add r0,sp,#24
    movs r1,#0
1:  ldrb r2,[r0,r1]
    cmp r2,ip
    beq 2f
    adds r1,#1
    cmp r1,#7
    blo 1b
2:  strb r1,[r0]
    pop {r0-r3}
    ldrb r6,[r6,#-16]
    bx lr
fn chord_index
    ldrsb r5,[r2,r3,lsl #2]
    strb r6,[sp,#8]
    bx lr
fn arp_attack
    ldrb ip,[sp,#8]
    add ip,#8
    str ip,[sp,#4]
    b.w vp_sequence

/* The sounding[] temporary has four unused bytes after glide. Record the
 * one-based source of each successful quantization, even across omissions. */
fn domino_index
    strb r0,[r1,r8]
    add ip,r1,#12
    strb r10,[ip,r8]
    bx lr

/* Skip only the second (gate) half of indexed Domino CV calls made by
 * the renderer. The normal Domino and all other mode paths are unchanged. */
fn after_on
    ldrb r0,[r11,#1]
    cmp r0,#6
    bne 1f
    push {r1,r2}
    ldr r1,[r11,#8]
    cbz r1,3f
    ldr r1,[r1,#528]
3:
    ldr r2,=0x56504c06
    cmp r1,r2
    pop {r1,r2}
    beq 2f
1:  b.w after_on_cont
2:  b.w on_return
.ltorg
fn after_off
    ldrb r0,[r4,#1]
    cmp r0,#6
    bne 1f
    push {r1,r2}
    ldr r1,[r4,#8]
    cbz r1,3f
    ldr r1,[r1,#528]
3:
    ldr r2,=0x56504c06
    cmp r1,r2
    pop {r1,r2}
    beq 2f
1:  cmp r0,#3
    b.w after_off_cont
2:  b.w off_return
.ltorg
