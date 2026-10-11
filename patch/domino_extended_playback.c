/* The new pitch state is prepared once at the original note-probability call.
 * All sounding voices, including the r7 HARMON tie comparison, then use the
 * same scale-degree offset before the original normalization/quantization.
 */
#include "domino_extended.h"

NOINLINE int domino_probability(u8 *seq, unsigned lane, unsigned code) {
    static const u8 percentages[] = {100, 75, 50, 25, 10};
    if (!code) return 1;
    if (code < 5)
        return FN(0x08055A6D, u32 (*)(void))() <= percentages[code];
    if (code < 14) {
        unsigned period = code < 7 ? 2 : code < 10 ? 3 : 4;
        unsigned phase = code - (code < 7 ? 5 : code < 10 ? 7 : 10);
        return *(u16 *)(seq + 0x5a8 + lane * 2) % period == phase;
    }
    int flow = FN(0x080554C5, int (*)(void))();
    return code == 14 ? flow != 0 : code == 15 && !flow;
}

NOINLINE int domino_note_random(int range) {
#ifdef OXI_DOMINO_PARITY
    /* MkII consumes the probability draw even when the range is zero. */
    if (FN(0x08055A6D, u32 (*)(void))() >= 50 || !range) return 0;
#else
    /* Zero must leave the original MkI random stream untouched. */
    if (!range || FN(0x08055A6D, u32 (*)(void))() >= 50) return 0;
#endif
    unsigned extent = range < 0 ? -2 * range : range;
    unsigned sample = FN(0x08055AA1, u32 (*)(void))();
    return (int)(sample % (extent + 1)) + (range < 0 ? range : 0);
}

NOINLINE int domino_same_chord(const u8 *current, const u8 *previous) {
    if (previous[7] < 100 || current[5] != previous[5]) return 0;
    unsigned count = (unsigned)clamp(current[5], 1, 4);
    for (unsigned i = 1; i <= count; ++i)
        if (current[i] != previous[i]) return 0;
    return 1;
}

NOINLINE unsigned domino_note_probability(u8 *seq, int probability, int scale,
                                         unsigned lane, int update, int mute) {
    unsigned result = FN(0x08036B99, unsigned (*)(u8 *, int, int, unsigned, int, int))(
        seq, probability, scale, lane, update, mute);
    u8 *extra = *(u8 **)(seq + 8), *steps = *(u8 **)(seq + 4);
#ifdef OXI_DOMINO_PARITY
    extra[0x2e] = (u8)FN(0x08047B91, int (*)(int))(probability);
#endif
    unsigned index = seq[0x107], previous = seq[0xe6];
    if (index >= 64 || previous >= 64) {
        *(i16 *)(extra + 0x24) = 0;
        extra[0x22] = 0;
        return result;
    }
#ifdef OXI_DOMINO_PARITY
    if (!(steps[index * 17] & 2)) {
        *(i16 *)(extra + 0x24) = 0;
        extra[0x22] = 0;
        return result;
    }
    extra[0x22] = (u8)(result && domino_same_chord(steps + index * 17, steps + previous * 17));
    if (extra[0x22]) {
        extra[0x2e] = extra[0x26];
        *(i16 *)(extra + 0x24) = 0;
        return result;
    }
    extra[0x26] = extra[0x2e];
#else
    /* A continuing tie holds its already sounding offset. Its original
     * harmonizer still runs, so a changed leader can replace the chord. */
    if (result && extra[0x22] && seq[12] != 255 && (steps[previous * 17] & 2) &&
        domino_same_chord(steps + index * 17, steps + previous * 17))
        return result;
#endif
    DominoExtension *extension = domino_extensions(seq) + index;
    Accumulator *accumulator = &extension->accumulator;
    int trigger = domino_probability(seq, 1, accumulator->probability);
    int shift = domino_accumulator_advance(accumulator, domino_global(seq), 0, trigger);
#ifndef OXI_DOMINO_PARITY
    shift += domino_note_random((i8)extension->note_random >> 4);
#endif
    *(i16 *)(extra + 0x24) = (i16)shift;
#ifndef OXI_DOMINO_PARITY
    extra[0x22] = (u8)(result != 0);
#endif
    return result;
}

NOINLINE void domino_pitch_offset(u8 *seq, i16 *degree, i16 *octave) {
    *degree += *(i16 *)(*(u8 **)(seq + 8) + 0x24);
    FN(0x08047F5D, void (*)(u8 *, i16 *, i16 *))(seq, degree, octave);
}
