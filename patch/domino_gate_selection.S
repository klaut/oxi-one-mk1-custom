/* Custom19: one decoded Gate movement selects one special value, including
 * at the slowest native encoder speed. Ordinary numeric editing keeps its
 * existing native acceleration and bounds. Fits Custom18's 44-byte function;
 * both undo capture and the original callee-saved register ABI are retained.
 * r0 = sequencer, r1 = gate, r2 = signed decoded movement.
 */
.syntax unified
.thumb
.section .text.domino_gate_edit, "ax", %progbits
.balign 2
.global domino_gate_edit
.type domino_gate_edit, %function
.thumb_func
domino_gate_edit:
    cmp r1, #99
    blo .Lnumeric
    cmp r2, #0
    beq .Lunchanged
    bgt .Lup
    cmp r1, #99
    beq .Lnumeric
    subs r1, #1
    b .Lcapture
.Lup:
    cmp r1, #101
    bhs .Lunchanged
    adds r1, #1
.Lcapture:
    push {r4, lr}
    mov r4, r1
    bl firmware_0x08038B91
    mov r0, r4
    pop {r4, pc}
.Lunchanged:
    mov r0, r1
    bx lr
.Lnumeric:
    b.w firmware_0x08041531
.size domino_gate_edit, .-domino_gate_edit
