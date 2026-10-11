/* Compact, behavior-preserving replacement for MkI 6.0.8 0x08019e2c.
 * Recompute each sequencer's CV and gate allocator capacity from assignments.
 * A changed capacity resets exactly the existing 18-byte allocator record.
 * Unchanged capacities and unsupported sequencer modes retain their state.
 * This creates code space for allocation repairs without new persistent RAM.
 */
typedef unsigned char u8;

void voice_capacity(void) {
    for (unsigned seq = 0; seq < 4; ++seq) {
        const u8 *sequencer = ((const u8 *const *)0x08067e38)[seq];
        if (sequencer[1] > 6) continue;
        for (unsigned kind = 0; kind < 2; ++kind) {
            const u8 *map = *(const u8 *const *)0x20006c78 + kind * 48;
            u8 capacity = 0;
            for (unsigned port = 0; port < 8; ++port) {
                unsigned type = map[8 + port], voice = map[16 + port];
                if (map[port] == seq && type <= 2 && (!kind || type != 1)
                        && voice < 8 && voice >= capacity)
                    capacity = (u8)(voice + 1);
            }
            u8 *record = (u8 *)0x2000983c + kind * 72 + seq * 18;
            if (record[16] == capacity) continue;
            record[16] = capacity;
            for (unsigned i = 0; i < 8; ++i) {
                record[i] = 0;
                record[8 + i] = (u8)(7 - i);
            }
            record[17] = 0;
        }
    }
}
