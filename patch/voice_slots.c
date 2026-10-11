/* Shared MkI slot bookkeeping. Output/envelope code remains native.
 * The three existing onset policies, including LOW's first eligible physical
 * slot, retain their established selection order. Activity is counted once.
 */
typedef unsigned char u8;

static __attribute__((noinline)) void front(u8 *r, unsigned slot) {
    unsigned out = 7;
    for (unsigned i = 8; i; ) {
        unsigned value = r[8 + --i];
        if (value != slot) r[8 + out--] = (u8)value;
    }
    r[8] = (u8)slot;
}

unsigned voice_acquire(u8 *r, unsigned note, unsigned policy) {
    unsigned capacity = r[16], slot = 255;
    if (!capacity || capacity > 8) return 255;
    for (unsigned i = 0; i < capacity; ++i)
        if ((r[i] & 127u) == note) { slot = i; break; }
    if (slot == 255) {
        for (unsigned i = 0; i < 8; ++i) {
            unsigned s = r[8 + i];
            if (s < capacity && !(r[s] & 128)) slot = s;
        }
    }
    if (slot == 255) {
        if (policy == 1) {
            for (unsigned i = 0; i < capacity; ++i)
                if ((r[i] & 127u) > note) { slot = i; break; }
        } else {
            for (unsigned i = 0; i < 8; ++i)
                if (r[8 + i] < capacity) slot = r[8 + i];
        }
    }
    if (slot == 255) return slot;
    if (!(r[slot] & 128)) ++r[17];
    r[slot] = (u8)(note | 128);
    front(r, slot);
    return slot;
}

unsigned voice_release(u8 *r, unsigned note) {
    unsigned capacity = r[16], slot = 255;
    if (capacity > 8) return 255;
    for (unsigned i = 0; i < capacity; ++i) {
        if (r[i] != (note | 128)) continue;
        r[i] = (u8)note;
        if (r[17]) --r[17];
        front(r, i);
        slot = i;
        break;
    }
    if (!r[17]) {
        for (unsigned i = 0; i < 8; ++i) {
            r[i] = 0;
            r[8 + i] = (u8)(7 - i);
        }
    }
    return slot;
}
