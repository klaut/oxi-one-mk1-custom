/* The original assignment-change initializer, shared with startup. */
typedef unsigned char u8;
extern void native_capacity(void);
void voice_reset_sequence(unsigned sequence) {
    u8 *r = (u8 *)0x2000983c + 18 * sequence;
    for (unsigned kind = 0; kind < 2; ++kind, r += 72) {
        for (unsigned i = 0; i < 8; ++i) {
            r[i] = 0;
            r[8+i] = (u8)(7-i);
        }
        r[16] = r[17] = 0;
    }
}

void voice_reset_all(void) {
    for (unsigned sequence = 0; sequence < 4; ++sequence)
        voice_reset_sequence(sequence);
}

void voice_cleanup_assignment(unsigned sequence) {
    u8 *map = *(u8 **)0x20006c78;
    unsigned limit = 0;
    if (sequence < 4) {
        unsigned mode = ((const u8 *const *)0x08067e38)[sequence][1];
        if (mode <= 6) limit = ((const unsigned *)0x08068e6c)[mode];
    }
    for (unsigned kind = 0; kind < 2; ++kind) {
        u8 *m = map + kind * 48;
        for (unsigned port = 0; port < 8; ++port) {
            if (sequence < 4 && (m[port] != sequence || (signed char)m[16+port] < (int)limit)) continue;
            m[port] = m[8+port] = m[16+port] = 255;
            m[24+port] = m[32+port] = 0;
            if (sequence < 4 || kind) m[40+port] = 0;
        }
    }
    if (sequence < 4) voice_reset_sequence(sequence);
    native_capacity();
}
