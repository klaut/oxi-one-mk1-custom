/* Targeted Domino extensions for the pinned MkI 6.0.8 image.
 * Original implementation; behavior is compared with executed MkII routines.
 * Every external address is a MkI address. No MkII code is linked or copied.
 */
#include "domino_extended.h"

/* The inspected reference stores every intermediate back into signed bytes.
 * Keep those conversions explicit, including wrap/reflection overshoots. */
NOINLINE int domino_accumulator_bound(Accumulator *a, i8 *current,
                                     int upper, int lower) {
    int delta = a->increment;
    int mode = a->mode;
    int movement = delta;
    if (mode >= 3 && mode <= 5) {
        u32 random = FN(0x08055A6D, u32 (*)(void))();
        movement = random < 61 ? delta : random < 81 ? -delta : 0;
    }
    if (mode == 1 || mode == 4) {
        if (a->direction)
            movement = -movement;
        *current = (i8)(*current + movement);
        if (*current > upper) {
            *current = (i8)(2 * upper - *current);
            a->direction = delta > 0;
        } else if (*current < lower) {
            *current = (i8)(2 * lower - *current);
            a->direction = delta <= 0;
        }
    } else if (mode == 0 || mode == 3) {
        *current = (i8)(*current + movement);
        if (*current > upper)
            *current = (i8)(*current - upper + lower - 1);
        else if (*current < lower)
            *current = (i8)(*current - lower + upper + 1);
    } else if (mode == 2 || mode == 5) {
        *current = (i8)(*current + movement);
        if (*current > upper)
            *current = (i8)lower;
        else if (*current < lower)
            *current = (i8)upper;
    } else if (mode == 6) {
        *current = (i8)(*current + movement);
    }
    *current = (i8)clamp(*current, lower, upper);
    return *current;
}

/* repeat == 0 is the initial note; positive values identify later repeats.
 * trigger is the result of the independent accumulator probability rule.
 * MkI modulation targets for the three new parameters are not introduced here.
 */
NOINLINE int domino_accumulator_advance(Accumulator *a, AccumulatorGlobal *g,
                                       int repeat, int trigger) {
    if (!repeat)
        g->triggered = (u8)trigger;
    else if (!g->triggered)
        return 0;
    if (a->trigger == 2 && !repeat)
        a->current = -128;
    if (!trigger && !a->untriggered)
        return 0;
    i8 *current;
    if (!g->enabled) {
        current = &a->current;
        g->current = 0;
    } else {
        current = &g->current;
        a->current = 0;
    }
    int result = *current;
    if (result == -128) {
        *current = 0;
        return 0;
    }
    if ((!trigger && a->untriggered == 1) || (a->trigger == 1 && repeat))
        return result;
    if (a->trigger != 2 || repeat) {
        int upper = g->enabled ? g->upper : a->upper;
        int lower = g->enabled ? g->lower : a->lower;
        result = domino_accumulator_bound(a, current, upper, lower);
    }
    return a->trigger == 3 ? 0 : *current;
}
