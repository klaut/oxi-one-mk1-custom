/* Pitch ranks for Poly/Chord only. Eight held pitches use the existing pair
 * of 18-byte allocator records: notes, velocity, length and glide each get
 * eight bytes. Capacity bytes retain their assignment meanings. No heap or
 * additional persistent RAM. Native CV math and gate polarity are retained.
 */
typedef unsigned char u8;
typedef signed char s8;
extern void native_note_on(u8 *, int, unsigned, unsigned, unsigned, unsigned);
extern void native_note_off(u8 *, int, unsigned, unsigned);
extern void native_gate(unsigned, unsigned, unsigned);
extern void native_sequence_stop(u8 *);
extern void voice_reset_sequence(unsigned);
extern void voice_reset_all(void);
extern void native_capacity(void);
extern unsigned native_setting(int, unsigned, unsigned, const char *const *);

static const char sort_name[] = "SORT";
static const char *const choices[] = {
    (const char *)0x08068e20, (const char *)0x08068e24,
    (const char *)0x08068e28, sort_name
};

static u8 *record(const u8 *seq) { return (u8 *)0x2000983c + seq[0] * 18; }

static __attribute__((noinline)) void copy_note(u8 *r, unsigned to, unsigned from) {
    r[to] = r[from];
    r[8+to] = r[8+from];
    r[72+to] = r[72+from];
    r[80+to] = r[80+from];
}

static __attribute__((noinline)) void sorted_gates(const u8 *seq, const u8 *r) {
    const u8 *map = *(const u8 *const *)0x20006c78;
    for (unsigned port = 0; port < 8; ++port) {
        if (map[48+port] != seq[0]) continue;
        unsigned type = map[56+port], rank = map[64+port];
        if (type != 0 && type != 2) continue;
        if (rank == 85) rank = 0;
        unsigned active = rank < r[17], value = active;
        int note = active ? r[rank] & 127 : -1;
        if (type == 2 && active) value = r[8+rank] >= (s8)map[72+port];
        u8 *gate = (u8 *)0x10000360 + port * 4;
        gate[0] = (u8)active;
        *(short *)(gate+2) = (short)note;
        native_gate(value, port, type == 0 ? map[72+port] : 0);
    }
}

static __attribute__((noinline)) void sorted_emit(u8 *seq, unsigned first, unsigned last, unsigned length) {
    u8 *r = record(seq);
    for (unsigned rank = first; rank <= last; ++rank) {
        if (rank < r[17])
            native_note_on(seq, r[rank] & 127, r[8+rank], r[72+rank], r[80+rank], rank | 128);
        else
            native_note_off(seq, 0, rank | 128, length);
    }
    sorted_gates(seq, r);
}

void voice_sorted_event(u8 *seq, unsigned note, unsigned velocity, unsigned length, unsigned glide, unsigned on) {
    if (note > 127) return;
    u8 *r = record(seq);
    unsigned count = r[17], first = 0, last;
    if (count > 8) return;
    while (first < count && (r[first] & 127u) < note) ++first;
    if (on) {
        if (first == 8) return;
        last = first;
        if (first == count || (r[first] & 127u) != note) {
            if (count < 8) ++count;
            last = count - 1;
            for (unsigned i = last; i > first; --i) copy_note(r, i, i-1);
        }
        r[first] = (u8)(note | 128);
        r[8+first] = (u8)velocity;
        r[72+first] = (u8)length;
        r[80+first] = (u8)glide;
    } else {
        if (first == count || (r[first] & 127u) != note) return;
        last = --count;
        for (unsigned i = first; i < count; ++i) copy_note(r, i, i+1);
        r[count] = 0;
    }
    r[17] = r[89] = (u8)count;
    sorted_emit(seq, first, last, length);
}

void voice_sorted_stop(u8 *seq) {
    native_sequence_stop(seq);
    if (*(volatile u8 *)0x20000030 == 3 && (unsigned)(seq[1]-1) <= 1) {
        u8 *r = record(seq);
        for (unsigned i = 0; i < 8; ++i) r[i] = 0;
        r[17] = r[89] = 0;
        sorted_emit(seq, 0, 7, 1);
    }
}

unsigned voice_sorted_setting(int delta, unsigned action) {
    unsigned old = *(volatile u8 *)0x20000030;
    int next = (short)(*(volatile s8 *)0x20006e48 + delta);
    if (next < 0) next = 0;
    if (next > 3) next = 3;
    if (action == 128 && old != (unsigned)next && (old == 3 || next == 3)) {
        for (unsigned i = 0; i < 4; ++i) {
            u8 *seq = ((u8 *const *)0x08067e38)[i];
            voice_sorted_stop(seq);
        }
        voice_reset_all();
        native_capacity();
    }
    return native_setting(delta, action, 4, choices);
}
