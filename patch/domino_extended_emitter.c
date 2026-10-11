/* Compact Domino-only articulation path. The original clock, lane advance,
 * MIDI/CV routing, scale conversion and modulation services remain in use.
 * Keeping articulation in one place also lets repeats use the same voice path.
 */
#include "domino_extended.h"

extern unsigned domino_note_probability(u8 *, int, int, unsigned, int, int);
extern void domino_pitch_offset(u8 *, i16 *, i16 *);

static ALWAYS_INLINE int modulation(u8 *seq, int parameter) {
#ifdef OXI_DOMINO_PARITY
    return domino_modulation(seq, parameter);
#else
    return FN(0x080433ED, i16 (*)(u8 *, int))(seq, parameter);
#endif
}

#ifdef OXI_DOMINO_PARITY
NOINLINE int domino_velocity(u8 *seq, int base) {
#ifdef OXI_DOMINO_TRIGGER_C0
    base += domino_trigger_contour(seq);
#endif
    if ((*(u8 **)(seq + 8))[0x2e]) return clamp(base, 1, 127);
    int velocity = modulation(seq, 0) + FN(0x0803F701, int (*)(int))((i8)seq[0x275]) + base;
    return clamp((i16)velocity, 1, 127);
}

NOINLINE int domino_octave(u8 *seq) {
    if ((*(u8 **)(seq + 8))[0x2e]) return 0;
    return FN(0x0803F745, int (*)(int))((i8)seq[0x27d]) + modulation(seq, 2) * 12;
}
#endif

NOINLINE int domino_quantize(u8 *seq, int degree) {
    i16 note = (i16)degree, octave = 0;
#if defined(OXI_DOMINO_PARITY) && !defined(OXI_DOMINO_REPAIRS)
    if ((*(u8 **)(seq + 8))[0x23] == 2) octave = domino_repeat_lanes(seq)->octave;
#endif
    domino_pitch_offset(seq, &note, &octave);
    if (seq[0x273])
        return FN(0x0803F001, i16 (*)(u8 *, int, int))(seq, note, octave);
    return FN(0x0803EC45, int (*)(u8 *, int, int, int))(seq, note, octave, octave < 0 ? -1 : 0);
}

extern int domino_fold(int note);

#ifndef OXI_DOMINO_PARITY
NOINLINE int domino_tie_matches(u8 *seq, const u8 *step, const u8 *previous) {
    unsigned count = step[5];
    if (count != previous[5]) return 0;
    if (count > 4) count = 4;
    if (seq[0x273]) {
        for (unsigned i = 1; i <= count; ++i)
            if (step[i] != previous[i]) return 0;
    } else {
        for (unsigned i = 1; i < count; ++i) {
            int pitch = -1;
            if ((i8)step[i + 1] != -1) {
                pitch = domino_quantize(seq, (i8)step[i + 1] + (i8)seq[0x2e2]);
                if (pitch != -1) pitch = domino_fold(pitch + (i8)(*(u8 **)(seq + 8))[7]);
            }
            if (pitch != (i8)seq[12 + i]) return 0;
        }
    }
    return 1;
}
#endif

NOINLINE void domino_release_root(u8 *seq, unsigned gate) {
    int old = (i8)seq[12];
    if (!FN(0x08037501, int (*)(u8 *, unsigned))(seq, (u8)old)) {
        FN(0x08028FF9, void (*)(unsigned, int, unsigned))(seq[0x2e4], old, seq[0x2e6]);
        FN(0x08029201, void (*)(u8 *, int, int))(seq, old, 1);
        FN(0x08018FB9, void (*)(u8 *, int, unsigned, unsigned))(seq, old, 255, gate);
    }
    seq[12] = 255;
    *(u32 *)(seq + 0x94) = ~0u;
    FN(0x08039C85, void (*)(u8 *))(seq);
}

NOINLINE unsigned domino_gate_value(u8 *seq, unsigned gate) {
    if (gate < 100) gate = (unsigned)clamp((i16)(gate + modulation(seq, 3)), 2, 99);
    seq[0x1c] = (u8)gate;
    return gate;
}

NOINLINE void domino_gate_deadline(u8 *seq, const u8 *step) {
#ifdef OXI_DOMINO_PARITY
    int offset = domino_extensions(seq)[seq[0x107]].note_offset;
    if (seq[0x1c] == 100) {
        *(u32 *)(seq + 0x94) = ~0u;
        return;
    }
#else
    int offset = (i8)step[11] + domino_extensions(seq)[seq[0x107]].note_offset;
#endif
    (void)step;
    u32 deadline = FN(0x08036709, u32 (*)(u8 *, unsigned, int, int, unsigned))(
        seq, seq[0x1c], (i8)seq[0x260], offset, 0);
#ifndef OXI_DOMINO_PARITY
    u8 *extra = *(u8 **)(seq + 8);
    if (extra[0x23] == 1) deadline += *(u32 *)(extra + 0x28) - *(u32 *)(seq + 0x74);
#endif
    *(u32 *)(seq + 0x94) = deadline;
}

#ifdef OXI_DOMINO_LEG
#include "domino_legato.c"
#else
NOINLINE void domino_articulate(u8 *seq, const u8 *step, int root, unsigned velocity, unsigned leg) {
#ifdef OXI_DOMINO_PARITY
    domino_repeat_release(seq);
    if ((i8)seq[12] != -1) {
        FN(0x08028FF9, void (*)(unsigned, int, unsigned))(seq[0x2e4], (i8)seq[12], seq[0x2e6]);
        FN(0x08029201, void (*)(u8 *, int, int))(seq, (i8)seq[12], 1);
        seq[12] = 255;
    }
    (void)leg;
#endif
    FN(0x08039C85, void (*)(u8 *))(seq);
    FN(0x0802907D, void (*)(unsigned, int, unsigned, unsigned))(seq[0x2e4], root, velocity, seq[0x2e6]);
    FN(0x08043905, void (*)(u8 *))(seq);
    FN(0x08029201, void (*)(u8 *, int, int))(seq, root, 0);
#ifndef OXI_DOMINO_PARITY
    if (leg && (i8)seq[12] != -1) {
        FN(0x08028FF9, void (*)(unsigned, int, unsigned))(seq[0x2e4], (i8)seq[12], seq[0x2e6]);
        FN(0x08029201, void (*)(u8 *, int, int))(seq, (i8)seq[12], 1);
    }
#endif
    seq[12] = (u8)root;
    u8 *extra = *(u8 **)(seq + 8);
#ifdef OXI_DOMINO_PARITY
    unsigned repeated = 0; /* Note repeats have independent sounding state. */
#else
    unsigned repeated = extra[0x23] == 2;
#endif
    unsigned glide = repeated ? step[12] : (unsigned)clamp((i16)((i8)step[12] + modulation(seq, 8)), 0, 100);
    extra[0x27] = (u8)glide;
    unsigned gate = repeated ? step[7] : domino_gate_value(seq, step[7]);
    seq[0x1c] = (u8)gate;
    if (gate >= 100
#ifdef OXI_DOMINO_PARITY
        && !repeated
#endif
        ) gate = 50;
    FN(0x08019529, void (*)(u8 *, int, unsigned, unsigned, unsigned, unsigned))(
        seq, root, velocity, gate, glide, 255);
    domino_gate_deadline(seq, step);
    unsigned count = step[5] > 4 ? 4 : step[5];
    for (unsigned i = 1; i < count; ++i) {
        if ((i8)step[i + 1] == -1) continue;
        int pitch;
#ifdef OXI_DOMINO_PARITY
        pitch = (i8)step[i + 1];
#else
        {
            pitch = domino_quantize(seq, (i8)step[i + 1] + (i8)seq[0x2e2]
                                    );
            if (pitch == -1) continue;
            pitch = domino_fold(pitch + (i8)(*(u8 **)(seq + 8))[7]);
        }
#endif
        FN(0x0802907D, void (*)(unsigned, int, unsigned, unsigned))(seq[0x2e4], pitch, velocity, seq[0x2e6]);
        FN(0x08019529, void (*)(u8 *, int, unsigned, unsigned, unsigned, unsigned))(
            seq, pitch, velocity, gate, glide, i);
        seq[12 + i] = (u8)pitch;
    }
}
#endif

#ifdef OXI_DOMINO_PARITY
NOINLINE void domino_play_note(u8 *seq, u32 now) {
    const u8 *steps = *(u8 **)(seq + 4);
    const u8 *step = steps + seq[0x107] * 17, *previous = steps + seq[0xe6] * 17;
    u8 *extra = *(u8 **)(seq + 8);
    unsigned probability = domino_note_probability(seq, (i8)step[9], 100, 1,
                                                   (step[0] & 2) >> 1, step[6] & 128);
    unsigned active = (step[0] & 2) && probability;
    u8 sounding[17];
    unsigned count = 0;
    int root = 0;
    if (step[0] & 2) {
        int pitch_mod = extra[0x22] ? 0 : modulation(seq, 1);
        /* The MkII initial-pitch slot is not the note Motion/Rng field. Its
         * zero range still consumes a draw, before octave preparation. */
        if (!extra[0x22] && !extra[0x2e]) domino_note_random(0);
        int octave = extra[0x22] ? 0 : domino_octave(seq);
        extra[7] = (u8)octave;
        unsigned voices = (unsigned)clamp(step[5], 1, 4);
        for (unsigned i = 0; i < voices; ++i) {
            int pitch = domino_quantize(seq, (i8)step[i + 1] + (i8)seq[0x2e2] + pitch_mod);
            if (pitch == -1) continue;
            pitch = domino_fold(pitch + octave);
            if (!count) {
                root = pitch;
#ifdef OXI_DOMINO_REPAIRS
                /* Store the raw degree, not an already modulated degree.
                 * A later attack applies current contributions exactly once. */
                extra[0x34] = step[i + 1];
#else
                extra[0x34] = (u8)(step[i + 1] + pitch_mod);
#endif
            }
            sounding[++count] = (u8)pitch;
        }
    }
    extra[0x35] = (u8)count;
    unsigned same = root == (i8)seq[12];
    /* Retain the accepted MkI HARMON repair: an unchanged root does not
     * imply that the leader's complete sounding chord is unchanged. */
#ifdef OXI_DOMINO_LEG
    if (previous[7] >= 100)
#else
    if (!seq[0x273] && previous[7] == 100)
#endif
        for (unsigned i = 1; i < 4; ++i)
            same &= seq[12 + i] == (i < count ? sounding[i + 1] : 255);
    if ((!active || previous[7] < 100 || !same || !extra[0x22]) &&
        (i8)seq[12] != -1 && previous[7] <= 100)
        domino_release_root(seq, step[7]);
    if (!count || FN(0x08037501, int (*)(u8 *, unsigned))(seq, (u8)root) == 1) return;
    unsigned velocity = (unsigned)domino_velocity(seq, step[6] & 127);
    if (!active) return;
    if (previous[7] >= 100 && same && root == (i8)seq[12]) {
        domino_gate_value(seq, step[7]);
        domino_gate_deadline(seq, step);
    } else {
        sounding[5] = (u8)count;
        sounding[7] = step[7];
        sounding[11] = step[11];
        sounding[12] = step[12];
#ifdef OXI_DOMINO_LEG
        domino_articulate(seq, sounding, velocity, previous[7] > 100);
#else
        domino_articulate(seq, sounding, root, velocity, previous[7] >= 100);
#endif
        domino_schedule(seq, now, 0, velocity);
    }
#ifdef OXI_DOMINO_TRIGGER_GATE
    /* Both the native helper and a nested burst's initial gate are based on
     * the primary trigger. Rebase once after either path selected its length.
     * Inactive/rejected notes return above; TIE keeps its infinite deadline. */
    if (extra[0x23] == 1 && *(u32 *)(seq + 0x94) != ~0u)
        *(u32 *)(seq + 0x94) += now - *(u32 *)(seq + 0x74);
#endif
}
#else
NOINLINE void domino_play_note(u8 *seq, u32 now) {
    const u8 *steps = *(u8 **)(seq + 4);
    const u8 *step = steps + seq[0x107] * 17, *previous = steps + seq[0xe6] * 17;
    unsigned active = (step[0] & 2) && domino_note_probability(seq, (i8)step[9], 100, 1, 1, step[6] & 128);
    int root = 0;
    unsigned same = 0;
    if (active) {
#ifdef OXI_DOMINO_PARITY
        *(i16 *)(*(u8 **)(seq + 8) + 0x2c) = (i16)modulation(seq, 1);
        root = domino_quantize(seq, (i8)step[1] + (i8)seq[0x2e2] +
                               *(i16 *)(*(u8 **)(seq + 8) + 0x2c));
#else
        root = domino_quantize(seq, (i8)step[1] + (i8)seq[0x2e2] + modulation(seq, 1));
#endif
        if (root == -1) return;
#ifdef OXI_DOMINO_PARITY
        int octave = domino_octave(seq);
#else
        int octave = FN(0x0803F745, int (*)(int))((i8)seq[0x27d]) + modulation(seq, 2) * 12;
#endif
        (*(u8 **)(seq + 8))[7] = (u8)octave;
        root = (i16)(root + octave);
        same = (previous[0] & 2) && previous[7] >= 100 && root == (i8)seq[12];
        if (same && previous[7] == 100) same = domino_tie_matches(seq, step, previous);
    }
    if (!same && (i8)seq[12] != -1 && previous[7] <= 100)
        domino_release_root(seq, step[7]);
    root = domino_fold(root);
    if (FN(0x08037501, int (*)(u8 *, unsigned))(seq, (u8)root) == 1) return;
#ifdef OXI_DOMINO_PARITY
    int velocity = domino_velocity(seq, step[6] & 127);
#else
    int velocity = modulation(seq, 0) + FN(0x0803F701, int (*)(int))((i8)seq[0x275]) + (step[6] & 127);
    velocity = clamp((i16)velocity, 1, 127);
#endif
    if (!active) return;
    if (same) {
        domino_gate_value(seq, step[7]);
        domino_gate_deadline(seq, step);
    } else {
        domino_articulate(seq, step, root, (unsigned)velocity, (previous[0] & 2) && previous[7] >= 100);
        domino_schedule(seq, now, 0, (unsigned)velocity);
    }
}
#endif

NOINLINE unsigned domino_play_step(u8 *seq, u32 now) {
    u8 *extra = *(u8 **)(seq + 8), *steps = *(u8 **)(seq + 4);
    unsigned current = seq[0x106];
    unsigned tie = steps[current * 17] & 4;
    *(u32 *)(extra + 0x28) = now;
    if (!extra[0x23] && domino_trigger_held(seq)) {
        domino_repeat_lanes(seq)[1].count = 0;
        seq[0x258] = seq[0x260] = 1;
        if (seq[12] != 255)
            *(u32 *)(seq + 0x94) = tie || seq[0x1c] == 100 ? ~0u :
                FN(0x08036709, u32 (*)(u8 *, unsigned, int, int, unsigned))(seq, seq[0x1c], 1, 0, 0);
        return 0;
    }
    domino_schedule(seq, now, 1, 0);
    domino_play_note(seq, now);
    if (!extra[0x23] && tie) *(u32 *)(seq + 0x94) = ~0u;
    return 1;
}
