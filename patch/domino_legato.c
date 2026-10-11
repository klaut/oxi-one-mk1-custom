/* Domino LEG transitions own the complete sounding chord. Match MIDI pitch
 * occurrences across the initial and repeat ledgers; transfer shared notes,
 * start new notes before retiring old notes, and retarget every logical CV
 * voice before releasing a dropped output. No persistent state is added. */
#include "domino_extended.h"

extern unsigned domino_gate_value(u8 *, unsigned);
extern void domino_gate_deadline(u8 *, const u8 *);

NOINLINE unsigned domino_gate_edit(u8 *seq, unsigned gate, int delta) {
    /* Match the native deliberate fast-turn threshold for special gates. */
    if ((gate == 100 && delta > 4) || (gate == 101 && delta < -4)) {
        /* The native special-gate transitions also request an undo snapshot. */
        FN(0x08038B91, void (*)(u8 *))(seq);
        return delta > 0 ? 101 : 100;
    }
    return FN(0x08041531, u8 (*)(u8 *, unsigned, int))(seq, gate, delta);
}

NOINLINE void domino_articulate(u8 *seq, const u8 *step, unsigned velocity, unsigned leg) {
    u32 old_words[2];
    u8 *old = (u8 *)old_words;
    u8 *extra = *(u8 **)(seq + 8);
    unsigned matched = 0, count = step[5];
    if (leg) {
        *(u32 *)old = *(u32 *)(seq + 12);
        *(u32 *)(old + 4) = *(u32 *)(extra + 0x30);
        for (unsigned i = 0; i < 4; ++i)
            if (!(extra[0x2f] & (1u << i))) old[4 + i] = 255;
        extra[0x2f] = 0;
    } else {
        /* The caller already released the initial chord for an ordinary or
         * changed TIE attack. LEG is the only path that transfers it alive. */
        domino_repeat_release(seq);
        FN(0x08039C85, void (*)(u8 *))(seq);
    }
    unsigned glide = (unsigned)clamp((i16)((i8)step[12] + domino_modulation(seq, 8)), 0, 100);
    extra[0x27] = (u8)glide;
    unsigned gate = domino_gate_value(seq, step[7]);
    if (gate >= 100) gate = 50;
    for (unsigned voice = 0; voice < 4; ++voice) {
        int pitch = voice < count ? step[voice + 1] : 255;
        seq[12 + voice] = (u8)pitch;
        if (pitch == 255) continue;
        unsigned i = 8;
        if (leg)
            for (i = 0; i < 8; ++i)
                if (!(matched & (1u << i)) && old[i] == pitch) break;
        if (i < 8) matched |= 1u << i;
        else FN(0x0802907D, void (*)(unsigned, int, unsigned, unsigned))(
            seq[0x2e4], pitch, velocity, seq[0x2e6]);
        if (!voice) {
            if (leg && old[0] != 255 && old[0] != pitch)
                FN(0x08029201, void (*)(u8 *, int, int))(seq, old[0], 1);
            FN(0x08043905, void (*)(u8 *))(seq);
            if (!leg || old[0] != pitch)
                FN(0x08029201, void (*)(u8 *, int, int))(seq, pitch, 0);
        }
        FN(0x08019529, void (*)(u8 *, int, unsigned, unsigned, unsigned, unsigned))(
            seq, pitch, velocity, gate, glide, voice ? voice : 255);
    }
    for (unsigned i = 0; leg && i < 8; ++i) {
        int pitch = old[i];
        if (pitch == 255) continue;
        if (!(matched & (1u << i)))
            FN(0x08028FF9, void (*)(unsigned, int, unsigned))(seq[0x2e4], pitch, seq[0x2e6]);
        unsigned voice = i & 3;
        if (voice >= count)
            FN(0x08018FB9, void (*)(u8 *, int, unsigned, unsigned))(seq, pitch, voice, 0);
    }
    domino_gate_deadline(seq, step);
}
