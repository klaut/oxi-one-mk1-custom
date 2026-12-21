/* MkI, inline at 0x080362dc. Empty and full patterns have already exited.
 * r4 = length (2..64), r6 = checked pulse count (1..length-1).
 * Keep the literal, both word loads, mask, rotation and inversion in place.
 * Use the checked count even if the byte was sampled again at 0x080362d8.
 * r1 and r6 die here and are redefined in the original code. No stack use.
 */
.syntax unified
.thumb
.section .text.rhythm_index,"ax",%progbits
.global rhythm_index
.thumb_func
rhythm_index:
    sub.w r1, r4, #1
    sub.w r2, r6, #1
    subs  r6, r4, #2
    muls  r1, r6
    add.w r2, r2, r1, lsr #1     /* (length-1)*(length-2)/2 + pulses-1 */
.size rhythm_index, .-rhythm_index
