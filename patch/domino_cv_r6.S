/* r6 retains r5's payload exactly. The transpose correction replaces a
 * 28-byte block in the original caller, in its own assembler section.
 */
#include "domino_cv_r5.S"

.section .text.transpose,"ax",%progbits
.balign 2
.Ltranspose_r6:
    /* Installed at 0x08048422. The preceding branch has already excluded
     * Multitrack. r3 is mode, r5 is the within-octave scale degree, and the
     * helper's two outputs are at sp and sp+4. Domino's complete signed
     * degree is at sp, just as for Multitrack. Other modes use sp+4's
     * octave semitones. Their original signed division by 12 is replaced
     * with SDIV to make room for the additional Domino check in place.
     */
    cmp r3, #6
    .inst.n 0xd0df           /* beq.n 0x080483e6 from 0x08048424 */
    ldrsb r0, [r4, #0x273]
    .inst.w 0xf7f6fd91       /* bl 0x0803ef50 from 0x0804842a */
    ldr r3, [sp, #4]
    movs r2, #12
    sdiv r3, r3, r2
    mla r0, r0, r3, r5
    .inst.n 0xe7d5           /* b.n 0x080483e8 from 0x0804843a */
    nop
