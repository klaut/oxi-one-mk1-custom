/* MkI pattern extension for individual CV voice destinations. No playback
 * state or physical routes are stored. The caller supplies a full 8 KiB slot.
 * All serialized accesses below are byte-wise, including unaligned Domino.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef struct { u16 length, bytes; u8 version, steps, voices, bits; } Format;
static const Format formats[7] = {
    [1] = {0x1eb8, 272, 11, 128, 7, 17},
    [2] = {0x0a8a, 512, 10, 128, 8, 32},
    [6] = {0x0acf, 128, 10,  64, 4, 16}
};
typedef struct { u32 row[128], tag; } Assignments;
_Static_assert(0x280 + sizeof(Assignments) <= 1200, "Auxiliary buffer overflow");
#define TAG 0x56415300u

extern u32 va_rank(u32), va_unrank(u32);
extern u32 va_parent(u8 *, const u8 *, u8 *, u32);
extern u32 va_native(u8 *, const u8 *, u8 *, u32);
extern u32 va_parent_common(u8 *, u8 *, u32, u32);
extern u32 va_crc(const u8 *, u32);
extern void *va_fill(void *, int, u32);

static const Format *format(u32 mode) {
    return mode < 7 && formats[mode].steps ? &formats[mode] : 0;
}

static Assignments *storage(u8 *seq) {
    u8 *extra = *(u8 **)(seq+8);
    return extra ? (Assignments *)(extra+0x280) : 0;
}

static Assignments *active(u8 *seq) {
    Assignments *a = storage(seq);
    return a && a->tag == (TAG | seq[1]) ? a : 0;
}

void va_reset(u8 *seq) {
    Assignments *a = storage(seq);
    if (a && (a->tag & ~255u) == TAG && format(a->tag & 255))
        va_fill(a, 0, sizeof *a);
}

static int valid_row(u32 row, u32 voices) {
    u32 used = 0;
    for (u32 i = 0; i < voices; ++i, row >>= 4) {
        u32 v = row & 15;
        if (!v) continue;
        if (v > voices || (used & (1u << v))) return 0;
        used |= 1u << v;
    }
    return row == 0;
}

/* Poly uses stored pitch slots, not the seven transient ordering bytes.
 * Chord stores the root and voicing recipe, not the generated pitch list.
 * The editor supplies the visible position count to va_set_row. */
static int present(u32 mode, const u8 *step, u32 row) {
    if (!row) return 1;
    if (mode == 2) return step[0] != 255;
    /* Domino degrees are signed. The stored count bounds the four slots. */
    if (mode == 6) return step[5] <= 4 && !(row >> (4*step[5]));
    for (; row; ++step, row >>= 4)
        if ((row & 15) && *step == 255) return 0;
    return 1;
}

static const u8 *live_step(u8 *seq, u32 step) {
    const u8 *p = *(u8 **)(seq+4);
    if (seq[1] == 1) return p + 62*step + 7;
    if (seq[1] == 2) return p + 20*step + 8;
    return p + 17*step;
}

u32 va_get_row(u8 *seq, u32 step) {
    const Format *f = format(seq[1]);
    Assignments *a = active(seq);
    return f && step < f->steps && a ? a->row[step] : 0;
}

/* Four register arguments. positions is the generated count for Chord and
 * the number of addressable slots for Poly and Domino. Zero clears a row. */
u32 va_set_row(u8 *seq, u32 step, u32 row, u32 positions) {
    const Format *f = format(seq[1]);
    if (!f || step >= f->steps || positions > f->voices ||
        (positions < 8 && row >> (4*positions)) || !valid_row(row, f->voices) ||
        !present(seq[1], live_step(seq,step), row)) return 0;
    Assignments *a = storage(seq);
    if (!a) return 0;
    if (!active(seq)) {
        if (!row) return 1;
        va_fill(a, 0, sizeof *a);
        a->tag = TAG | seq[1];
    }
    a->row[step] = row;
    return 1;
}

static u32 read16(const u8 *p) { return p[0] | (u32)p[1] << 8; }
static u32 read32(const u8 *p) { return read16(p) | read16(p+2) << 16; }

static void encode(u8 *data, const Format *f, const Assignments *a) {
    for (u32 i = 0; i < f->steps; ++i) {
        u32 row = a->row[i];
        if (f->bits == 17) {
            u32 code = va_rank(row) << (i & 7);
            u8 *p = data + (17*i >> 3);
            /* Low bits are the preceding step. The buffer starts zeroed. */
            p[0] |= code;
            p[1] = code >> 8;
            p[2] = code >> 16;
        } else {
            for (u32 j = 0; j < f->bits; j += 8)
                *data++ = row >> j;
        }
    }
}

/* Validate without materializing a scratch pattern. Commit on a second
 * pass only after the original parser has accepted the whole pattern. */
static int decode(const u8 *input, const Format *f, Assignments *dest) {
    const u8 *data = input + f->length + 8;
    u32 any = 0;
    for (u32 i = 0; i < f->steps; ++i) {
        u32 row;
        const u8 *step;
        if (f->bits == 17) {
            const u8 *p = data + (17*i >> 3);
            u32 code = read16(p) | (u32)p[2] << 16;
            row = va_unrank((code >> (i & 7)) & 0x1ffff);
            step = input + 5 + 55*i;
        } else if (f->bits == 32) {
            row = read32(data + 4*i);
            step = input + 4 + 12*i;
        } else {
            row = read16(data + 2*i);
            step = input + 4 + 17*i;
        }
        if (!dest && row && (!valid_row(row, f->voices) ||
                            !present(input[0], step, row))) return 0;
        if (dest) dest->row[i] = row;
        any |= row;
    }
    return any != 0;
}

static int validate_extension(const u8 *input, const Format *f) {
    const u8 *p = input + f->length;
    u32 n = f->length + 8 + f->bytes;
    if (read16(input+2) != n || read32(p) != 0x31534156u || /* VAS1 */
        p[4] != 1 || p[5] != f->bits || read16(p+6) != f->bytes) return 0;
    if (input[0] == 6 && (read32(input+0x6c7) != 0x31584544u ||
                          input[0x6ce] != 1)) return 0; /* DEX1 */
    for (u32 i = n; i & 3; ++i) if (input[i]) return 0;
    u32 words = (n+3)/4;
    return va_crc(input, words) == read32(input + words*4) && decode(input,f,0);
}

/* Both original common-format calls pass the slot base as argument five.
 * Let the original finalizer cover the added data in its length and CRC. */
u32 va_common(u8 *seq, u8 *common, u32 op, u32 version, u8 *slot) {
    u32 n = va_parent_common(seq,common,op,version);
    const Format *f = format(slot[0]);
    if (!f) return n;
    if (op >= 2) return slot[1] == f->version+1 ? n + 8 + f->bytes : n;
    Assignments *a = active(seq);
    if (!a) return n;
    u32 i = 0;
    while (i < f->steps && !a->row[i]) ++i;
    if (i == f->steps) return n;
    u8 *p = slot + f->length;
    slot[1] = f->version + 1;
    p[0] = 'V'; p[1] = 'A'; p[2] = 'S'; p[3] = '1';
    p[4] = 1; p[5] = f->bits; p[6] = f->bytes; p[7] = f->bytes >> 8;
    va_fill(p+8, 0, f->bytes + ((0u-f->length) & 3));
    encode(p+8, f, a);
    return n + 8 + f->bytes;
}

u32 va_pattern(u8 *seq, const u8 *input, u8 *output, u32 op) {
    if (op >= 7) return va_parent(seq,input,output,op);
    if (op < 2) {
        const Format *f = format(seq[1]);
        Assignments *a = f ? active(seq) : 0;
        if (a) for (u32 i = 0; i < f->steps; ++i) {
            u32 row = a->row[i];
            if (row && (!valid_row(row,f->voices) ||
                        !present(seq[1],live_step(seq,i),row))) return 0;
        }
        return va_parent(seq,input,output,op);
    }
    const Format *f = format(input[0]);
    if (f && input[1] == f->version+1) {
        if (!storage(seq) || !validate_extension(input,f)) return 0;
        u32 result = va_native(seq,input,output,op);
        if (result != f->length + 8u + f->bytes) return 0;
        Assignments *a = storage(seq);
        va_fill(a,0,sizeof *a);
        decode(input,f,a);
        a->tag = TAG | input[0];
        return result;
    }
    /* Never interpret an extended record with a damaged version as legacy. */
    if (f && ((input[1] > f->version && input[1] != 255) ||
              read16(input+2) > f->length ||
              (input[1] == f->version && read16(input+2) != f->length))) return 0;
    u32 length = read16(input+2);
    if (!f && (length == formats[1].length + 8 + formats[1].bytes ||
               length == formats[2].length + 8 + formats[2].bytes ||
               length == formats[6].length + 8 + formats[6].bytes)) return 0;
    if (f && input[1] == f->version) {
        u32 words = (length+3)/4;
        if (va_crc(input,words) != read32(input+words*4)) return 0;
    }
    int was_assigned = format(seq[1]) && active(seq);
    u32 result = va_parent(seq,input,output,op);
    if (result && (f || was_assigned)) va_reset(seq);
    return result;
}
