/* Original repeat-contour implementation, compared with the executed MkII
 * planner. C0 changes velocity; C1 changes timing and gate length, not pitch.
 * Queues contain at most fourteen later events after the initial articulation.
 */
#include "domino_extended.h"

NOINLINE void domino_repeat_plan(DominoRepeatLane *lane, u32 start, unsigned interval,
                                 unsigned packed, unsigned contour, int velocity,
                                 int gate, int swing, unsigned parity, unsigned trigger) {
    unsigned count = (unsigned)clamp(packed & 15, 1, 15);
    unsigned duration = (packed >> 4) + 1;
    lane->count = (u8)(count - 1);
    lane->next = 0;
    if (count < 2) return;
    unsigned spacing = (u16)(duration * interval / count);
    unsigned gate_spacing = trigger && interval < spacing ? interval : spacing;
    int c0 = (i8)(contour << 4) >> 4;
    int c1 = (i8)contour >> 4;
    c1 *= c1 > 0 ? 3 : 2;
    int direction = c0 > 0 ? 1 : c0 < 0 ? -1 : 0;
    int velocity_offset = 0, timing_offset = 0;
    for (unsigned i = 0; i < count - 1; ++i) {
        velocity_offset += (direction * (int)i + c0) * 2;
        timing_offset += c1;
        int offset = parity ? (int)duration * swing / (int)count : 0;
        offset = clamp(offset + timing_offset, -95, 150);
        parity ^= 1;
        DominoRepeatEvent *event = lane->events + i;
#ifdef OXI_DOMINO_PARITY
        event->reserved[0] = trigger ? 0 : (u8)((1u << lane->voices) - 1);
#endif
#ifdef OXI_DOMINO_REPAIRS
        /* Existing aligned spare bytes retain the signed contour before any
         * clipping. Opposing modulation must be allowed to bring it back. */
        *(i16 *)&event->reserved[1] = (i16)(velocity + velocity_offset);
#endif
        event->velocity = (u8)clamp(velocity + velocity_offset, 1, 127);
        event->on = start + (unsigned)(offset + 100) * ((i + 1) * spacing) / 100;
        int length = gate + timing_offset;
        if (length < 5) length = 5;
        event->off = event->on + (unsigned)length * gate_spacing / 100;
    }
}
