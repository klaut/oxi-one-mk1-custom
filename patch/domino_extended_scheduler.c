/* The stock MkI clock still advances the trigger lane. Two bounded queues
 * service additional trigger and note articulations in that same clock call.
 * Extra notes retain the original four-voice MIDI/CV routing and release path.
 */
#include "domino_extended.h"

extern int domino_note_random(int);
extern int domino_quantize(u8 *, int);
extern int domino_fold(int);
extern void domino_release_root(u8 *, unsigned);
extern void domino_articulate(u8 *, const u8 *, int, unsigned, unsigned);
extern unsigned domino_play_step(u8 *, u32);
#ifdef OXI_DOMINO_PARITY
extern int domino_velocity(u8 *, int);
extern int domino_octave(u8 *);
#endif

NOINLINE unsigned domino_trigger_held(u8 *seq) {
    unsigned previous = seq[0xe5];
    return previous < 64 && previous != seq[0x106] &&
        ((*(u8 **)(seq + 4))[previous * 17] & 4);
}

/* Equivalent legacy trigger preparation, compacted without changing its RNG,
 * probability, repeat-modulation or deadline calls. */
NOINLINE unsigned domino_prepare_trigger(u8 *seq) {
    u8 *step = *(u8 **)(seq + 4) + seq[0x106] * 17;
    int count = 1;
    if (domino_trigger_held(seq)) seq[0x258] = 1;
    else {
      int hold = FN(0x08047B91, int (*)(int))((i8)step[8]);
      int random = (i8)seq[0x295];
      if (random && !hold) {
        int sample = FN(0x08055A6D, int (*)(void))();
        if (random < 0) count = -random <= sample;
        else if (sample < random) count = (i8)(FN(0x0803F7B9, int (*)(int))(random) + 1);
      }
      seq[0x258] = (u8)count;
      if (!(step[0] & 1) || count < 1 || !FN(0x08036B99, int (*)(u8 *, int, int, int, int, int))(
            seq, (i8)step[8], 100, 0, 1, step[6] & 128)) {
        seq[0x258] = 0;
        count = 1;
      } else {
#ifdef OXI_DOMINO_PARITY
        int modulation = 0; /* The existing Repeats target belongs to note bursts. */
        (void)hold;
#else
        int modulation = hold ? 0 : FN(0x080433ED, i16 (*)(u8 *, int))(seq, 6);
#endif
        count = clamp((i16)(count + modulation), 1, 7);
        seq[0x258] = (u8)count;
      }
    }
    seq[0x260] = (u8)count;
    if (seq[0x258] || seq[0xc4])
        *(u32 *)(seq + 0x74) = FN(0x08036661, u32 (*)(u8 *, int, int, int))(seq, (i8)step[11], count, 0);
    return 1;
}

NOINLINE void domino_schedule(u8 *seq, u32 now, unsigned which, unsigned velocity) {
    DominoRepeatLane *lane = domino_repeat_lanes(seq) + which;
    unsigned index = seq[which ? 0x106 : 0x107];
    if (index >= 64) return;
    DominoExtension *e = domino_extensions(seq) + index;
    unsigned packed = which ? e->trigger_repeat : e->note_repeat;
    unsigned probability = (which ? e->trigger_random : e->note_random) & 15;
    if (which) {
        if ((*(u8 **)(seq + 8))[0x23]) return;
        if ((*(u8 **)(seq + 4))[index * 17] & 4) {
            lane->count = 0;
            seq[0x258] = seq[0x260] = 1;
            return;
        }
        if (packed == 1 && !e->trigger_contour && !e->trigger_random) {
            lane->count = 0;
            return;
        }
        packed = (packed & 240) | (unsigned)clamp((packed & 15) + (i8)seq[0x258] - 1, 1, 15);
        seq[0x258] = seq[0x260] = 1;
    } else {
        const u8 *step = *(u8 **)(seq + 4) + index * 17;
        lane->step = (u8)index;
#ifdef OXI_DOMINO_PARITY
        lane->voices = (*(u8 **)(seq + 8))[0x35];
        lane->gate = seq[0x1c];
        lane->glide = (*(u8 **)(seq + 8))[0x2e];
        lane->octave = (i8)(*(u8 **)(seq + 8))[7];
        lane->degrees[0] = (i8)(*(u8 **)(seq + 8))[0x34];
        for (unsigned i = 1; i < 4; ++i) lane->degrees[i] = (i8)seq[12 + i];
#ifdef OXI_DOMINO_REPAIRS
        /* Plan the C0 contour from the stored step velocity. Fresh velocity
         * modulation/RNG is applied once at the attack, then clamped. */
        velocity = step[6] & 127;
#endif
        (void)step;
#else
        lane->gate = seq[0x1c];
        lane->glide = (*(u8 **)(seq + 8))[0x27];
        lane->octave = (i8)(*(u8 **)(seq + 8))[7];
        lane->voices = step[5] > 4 ? 4 : step[5];
        for (unsigned i = 0; i < 4; ++i) lane->degrees[i] = (i8)step[i + 1];
#endif
    }
    lane->velocity = (u8)velocity;
    if (probability && !domino_probability(seq, !which, probability)) packed = (packed & 240) | 1;
#ifdef OXI_DOMINO_PARITY
    if (!which)
        packed = (packed & 240) | (unsigned)clamp((packed & 15) + domino_modulation(seq, 6), 1, 15);
#endif
    domino_repeat_plan(lane, now, *(u16 *)(seq + 0x44), packed,
                       which ? e->trigger_contour : e->note_contour,
                       lane->velocity
#ifdef OXI_DOMINO_TRIGGER_C0
                       + (which ? 0 : domino_trigger_contour(seq))
#endif
                       , which ? 10 : lane->gate,
                       (i8)seq[0xdc], seq[0xdd + (which ? 0 : 1)], which);
    if (!which && (packed & 15) > 1 && lane->gate <= 100) {
        unsigned interval = *(u16 *)(seq + 0x44);
        unsigned length = interval * ((packed >> 4) + 1) * lane->gate / (packed & 15) / 100;
        if (length < interval / 50) length = interval / 50;
#ifdef OXI_DOMINO_PARITY
        *(u32 *)(seq + 0x94) = lane->gate == 100 ? ~0u : *(u32 *)(seq + 0x74) + length;
#else
        *(u32 *)(seq + 0x94) = lane->gate == 100 ? ~0u : now + length;
#endif
    }
}

#ifdef OXI_DOMINO_PARITY
/* Initial notes and repeated notes have independent release deadlines on MkII.
 * Keep the initial notes in the stock ledger. Four repeat pitches and a mask
 * fit in unused bytes of the already allocated/reset transient header. */
NOINLINE void domino_repeat_release(u8 *seq) {
    u8 *extra = *(u8 **)(seq + 8);
    unsigned active = extra[0x2f];
    extra[0x2f] = 0;
    for (unsigned voice = 0; voice < 4; ++voice) {
        if (!(active & (1u << voice))) continue;
        int pitch = (i8)extra[0x30 + voice];
        FN(0x08028FF9, void (*)(unsigned, int, unsigned))(seq[0x2e4], pitch, seq[0x2e6]);
        FN(0x08018FB9, void (*)(u8 *, int, unsigned, unsigned))(seq, pitch, voice, 0);
    }
}

NOINLINE void domino_repeat_note(u8 *seq, DominoRepeatEvent *event) {
    DominoRepeatLane *lane = domino_repeat_lanes(seq);
    DominoExtension *e = domino_extensions(seq) + lane->step;
    u8 *extra = *(u8 **)(seq + 8);
    extra[0x2e] = lane->glide; /* Captured probability-hold flag. */
    for (unsigned voice = 0; voice < lane->voices; ++voice) {
        unsigned bit = 1u << voice;
        if (!(event->reserved[0] & bit)) continue;
        event->reserved[0] &= (u8)~bit;
#ifdef OXI_DOMINO_REPAIRS
        unsigned velocity = (unsigned)domino_velocity(seq, *(i16 *)&event->reserved[1]);
#else
        unsigned velocity = (unsigned)domino_velocity(seq, event->velocity);
#endif
        int pitch = lane->degrees[voice];
        if (!voice) {
            int shift = domino_accumulator_advance(&e->accumulator, domino_global(seq), 1, 1);
            if (!lane->glide) shift += domino_note_random((i8)e->note_random >> 4);
            *(i16 *)(extra + 0x24) = (i16)shift;
            extra[0x23] = 2;
            /* Keep MkI's working transpose behavior. Parity1 deliberately
             * reproduces the reference for historical comparisons. */
            pitch = domino_quantize(seq, pitch + domino_modulation(seq, 1)
#ifdef OXI_DOMINO_REPAIRS
                + (i8)seq[0x2e2]
#endif
                );
            extra[0x23] = 0;
            if (pitch == -1) return;
            pitch = domino_fold(pitch + domino_octave(seq));
        }
        FN(0x0802907D, void (*)(unsigned, int, unsigned, unsigned))(seq[0x2e4], pitch, velocity, seq[0x2e6]);
        FN(0x08019529, void (*)(u8 *, int, unsigned, unsigned, unsigned, unsigned))(
            seq, pitch, velocity, lane->gate, 0, voice);
        extra[0x30 + voice] = (u8)pitch;
        extra[0x2f] |= (u8)bit;
    }
}
#else
NOINLINE void domino_repeat_note(u8 *seq, DominoRepeatEvent *event) {
    DominoRepeatLane *lane = domino_repeat_lanes(seq);
    DominoExtension *e = domino_extensions(seq) + lane->step;
    unsigned trigger = domino_probability(seq, 1, e->accumulator.probability);
    int shift = domino_accumulator_advance(&e->accumulator, domino_global(seq), 1, trigger);
    shift += domino_note_random((i8)e->note_random >> 4);
    *(i16 *)(*(u8 **)(seq + 8) + 0x24) = (i16)shift;
    u8 step[17];
    for (unsigned i = 0; i < 4; ++i) step[i + 1] = (u8)lane->degrees[i];
    step[5] = lane->voices;
    step[7] = lane->gate;
    step[11] = 0;
    step[12] = lane->glide;
    int root = domino_quantize(seq, lane->degrees[0] + (i8)seq[0x2e2] +
        FN(0x080433ED, i16 (*)(u8 *, int))(seq, 1));
    if (root == -1) return;
    (*(u8 **)(seq + 8))[7] = (u8)lane->octave;
    if (seq[12] != 255) domino_release_root(seq, lane->gate);
    (*(u8 **)(seq + 8))[0x23] = 2;
    domino_articulate(seq, step, domino_fold(root + lane->octave), event->velocity, 0);
    (*(u8 **)(seq + 8))[0x23] = 0;
    *(u32 *)(seq + 0x94) = event->off;
}
#endif

NOINLINE void domino_repeat_advance(u8 *seq) {
    unsigned index = seq[0x107];
    seq[0xe6] = (u8)index;
    if (index < seq[0xf6]) ++index;
    else {
        index = seq[0xee];
        unsigned cycle = *(u16 *)(seq + 0x5aa) + 1;
        *(u16 *)(seq + 0x5aa) = cycle == 0x348 ? 0 : (u16)cycle;
    }
    seq[0x107] = (u8)index;
}

NOINLINE void domino_repeat_tick(u32 now, u8 *seq) {
    if (seq[1] != 6 || seq[0x2d5] || *(i16 *)(seq + 0x2da)) return;
    DominoRepeatLane *lanes = domino_repeat_lanes(seq);
#ifdef OXI_OPT_IDLE
    /* With both counts zero the loop cannot emit, advance, or clear anything.
     * Keep this after the original guards so muted/uninitialized modes never
     * acquire a new extra-buffer read. Exhausted nonempty queues still run the
     * original path, including its stop/cancel handling. */
    if (!(lanes[0].count | lanes[1].count)) return;
#endif
    for (unsigned which = 0; which < 2; ++which) {
        DominoRepeatLane *lane = lanes + which;
        if (seq[0x2d6]) {
#ifdef OXI_DOMINO_PARITY
            if (!which) domino_repeat_release(seq);
#endif
            lane->count = 0;
        }
        if (lane->next >= lane->count || lane->next >= 14) continue;
        DominoRepeatEvent *event = lane->events + lane->next;
        if (event->on < now) {
#ifndef OXI_DOMINO_PARITY
            event->on = ~0u;
#endif
            if (!which) domino_repeat_note(seq, event);
            else {
                u8 *extra = *(u8 **)(seq + 8);
#ifdef OXI_DOMINO_TRIGGER_C0
                /* Trigger events contain a signed offset from zero. Apply it
                 * to the newly selected note, retaining it for nested repeats. */
                *(i16 *)(extra + 0x36) = *(i16 *)&event->reserved[1];
#endif
                extra[0x23] = 1;
                domino_play_step(seq, now);
                extra[0x23] = 0;
                domino_repeat_advance(seq);
            }
#ifdef OXI_DOMINO_PARITY
            if (which || !event->reserved[0]) event->on = ~0u;
#endif
        }
        if (event->off < now) {
#ifdef OXI_DOMINO_PARITY
            if (!which) domino_repeat_release(seq);
#endif
            ++lane->next;
        }
    }
}

NOINLINE void domino_transport_reset(u8 *seq) {
    if (seq[1] == 6) {
#ifdef OXI_DOMINO_PARITY
        domino_repeat_release(seq);
#endif
        domino_extension_reset(seq);
    }
}
