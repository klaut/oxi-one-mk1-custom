/* In-place held-note accounting guards for the MkI 6.0.8 allocators.
 * Each fragment is linked at its original address with an exact size guard.
 * Activity is bit 7. A repeated attack still retriggers/reorders normally, but
 * counts a slot only once. A release only matches an active slot. The stock
 * voice-stealing paths bypass the increment, as before. Normal allocation and
 * the first-release policy for repeated attacks are retained in all modes.
 */
.syntax unified
.cpu cortex-m4
.thumb
.section .text.unison_accounting,"ax",%progbits

#if FRAGMENT == 1
    /* CV release: compare the encoded active note instead of masking activity. */
    orr r10, r10, #128
#elif FRAGMENT == 2
    /* Gate release: same active-only comparison. */
    orr r11, r11, #128
#elif FRAGMENT == 3
    /* Clear the matched CV slot; r7 already holds its allocator base. */
    subs r2, #128
    strb r2, [r7, r3]
    add.w r2, r7, #16
#elif FRAGMENT == 4
    /* ip still holds this allocator's base. Preserve r0: the final-note path
     * uses it as memset's destination. Fragment 5 replaces the old literal use.
     */
    subs r3, #128
    nop
#elif FRAGMENT == 5
    /* Recency scan endpoints derived directly from the existing base in ip. */
    add.w r1, r12, #16
    add.w r10, r12, #8
#elif FRAGMENT == 6
    /* CV onset: r3 is the selected slot on both matched-note and free-slot paths.
     * Only an inactive slot can increase the count; it implies count < capacity.
     * The separate full-capacity stealing path still enters after this block.
     */
    ldrsb r5, [r4, r3]
    cmp r5, #0
    bmi 1f
    ldrb r5, [r4, #17]
    adds r5, #1
    strb r5, [r4, #17]
1:
#elif FRAGMENT == 7
    /* Gate onset: r0 is the same selected slot as r10 on both increment paths. */
    ldrsb r2, [r3, r0]
    cmp r2, #0
    bmi 1f
    ldrb r2, [r3, #17]
    adds r2, #1
    strb r2, [r3, #17]
1:
#else
#error Select one exact-address accounting fragment
#endif
