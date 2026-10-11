#ifndef DOMINO_EXTENDED_H
#define DOMINO_EXTENDED_H

typedef unsigned char u8;
typedef signed char i8;
typedef unsigned short u16;
typedef signed short i16;
typedef unsigned int u32;

#define NOINLINE __attribute__((noinline))
#define ALWAYS_INLINE __attribute__((always_inline)) inline
#include "domino_firmware_calls.h"

typedef struct {
    i8 increment, trigger, mode, upper, lower;
    u8 probability, untriggered;
    i8 current;
    u8 direction;
} Accumulator;

typedef struct {
    u8 enabled;
    i8 upper, lower, current;
    u8 triggered;
} AccumulatorGlobal;

/* The original 64 x 17-byte records stay at their original addresses. */
typedef struct {
    u8 note_repeat, trigger_repeat, note_contour, trigger_contour;
    u8 note_random, trigger_random;
    Accumulator accumulator;
    i8 note_offset;
} DominoExtension;

typedef struct {
    u8 velocity, reserved[3];
    u32 on, off;
} DominoRepeatEvent;

typedef struct {
    u8 count, next, step;
    i8 octave, degrees[4];
    u8 gate, glide, velocity, voices;
    DominoRepeatEvent events[14];
} DominoRepeatLane;

_Static_assert(sizeof(Accumulator) == 9, "Accumulator layout");
_Static_assert(sizeof(DominoExtension) == 16, "Domino extension layout");
_Static_assert(sizeof(DominoRepeatLane) == 180, "Domino repeat queue layout");

static ALWAYS_INLINE int clamp(int value, int low, int high) {
    return value < low ? low : value > high ? high : value;
}

static ALWAYS_INLINE DominoExtension *domino_extensions(u8 *seq) {
    return (DominoExtension *)(*(u8 **)(seq + 4) + 0x440);
}

static ALWAYS_INLINE AccumulatorGlobal *domino_global(u8 *seq) {
    return (AccumulatorGlobal *)(*(u8 **)(seq + 8) + 0x10);
}

static ALWAYS_INLINE DominoRepeatLane *domino_repeat_lanes(u8 *seq) {
    return (DominoRepeatLane *)(*(u8 **)(seq + 8) + 0x40);
}

#ifdef OXI_DOMINO_PARITY
/* Existing reset-only header: 0x2e probability hold, 0x2f repeat voice mask,
 * 0x30..0x33 repeat pitches, 0x34 raw root basis, 0x35 emitted voice count,
 * 0x36..0x37 signed trigger contour in the optional C0 profile.
 * No additional allocation or serialized fields are introduced. */
static ALWAYS_INLINE int domino_modulation(u8 *seq, int parameter) {
    return (*(u8 **)(seq + 8))[0x2e] ? 0 :
        FN(0x080433ED, i16 (*)(u8 *, int))(seq, parameter);
}
void domino_repeat_release(u8 *seq);
int domino_note_random(int range);
#endif

#ifdef OXI_DOMINO_TRIGGER_C0
static ALWAYS_INLINE int domino_trigger_contour(u8 *seq) {
    u8 *extra = *(u8 **)(seq + 8);
    return extra[0x23] == 1 ? *(i16 *)(extra + 0x36) : 0;
}
#endif

int domino_accumulator_advance(Accumulator *, AccumulatorGlobal *, int, int);
void domino_extension_init(u8 *seq);
void domino_extension_reset(u8 *seq);
int domino_probability(u8 *seq, unsigned lane, unsigned code);
void domino_repeat_plan(DominoRepeatLane *, u32 start, unsigned interval,
                        unsigned packed, unsigned contour, int velocity,
                        int gate, int swing, unsigned parity, unsigned trigger);
void domino_schedule(u8 *, u32, unsigned, unsigned);
unsigned domino_trigger_held(u8 *seq);

#endif
