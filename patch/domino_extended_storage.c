/* Equivalent current-format serializers used to make code room for Domino.
 * No load path, old-format conversion, field offset or format version changes
 * are made here. Whole serialized buffers are compared against the r7 image.
 */
#include "domino_extended.h"

#ifdef OXI_OPT_SPACE
/* Most destinations are consecutive. A four-byte jump record handles the
 * gaps; no serialized offsets, lengths, source buffers or format tags change.
 * 0xffff is outside every valid tagged source offset in these fixed tables. */
typedef struct { u16 source, length; } Copy;
#define RECORD(source, destination, length) {source, length}
#define JUMP(destination) {0xffff, destination},
#else
typedef struct { u16 source, destination, length; } Copy;
#define RECORD(source, destination, length) {source, destination, length}
#define JUMP(destination)
#endif
#define S(source, destination, length) RECORD(source, destination, length)
#define T(source, destination, length) RECORD(0x4000 | source, destination, length)
#define E(source, destination, length) RECORD(0x8000 | source, destination, length)
#define END RECORD(0, 0, 0)

static const Copy mono[] = {END};
static const Copy poly[] = {
    JUMP(4) E(0x33, 4, 1), JUMP(0x1bc9) S(0x5e8, 0x1bc9, 1), S(0x5f0, 0x1bca, 1), S(0x620, 0x1bcb, 1),
    S(0x5f5, 0x1bcc, 3), S(0x608, 0x1bcf, 1), S(0x60c, 0x1bd0, 1), S(0x634, 0x1bd1, 1),
    E(0x44, 0x1bd2, 0xa8), END,
};
static const Copy chord[] = {
    JUMP(0x604) S(0x5e8, 0x604, 1), S(0x5f0, 0x605, 1), S(0x620, 0x606, 1), S(0x5f5, 0x607, 3),
    S(0x608, 0x60a, 1), S(0x60c, 0x60b, 1), S(0x634, 0x60c, 1),
    E(1, 0x60d, 0x100), E(0x181, 0x70d, 1), E(0x101, 0x70e, 0x80),
    E(0x182, 0x78e, 2), E(0x184, 0x790, 0x78), END,
};
static const Copy multitrack[] = {
    JUMP(4) T(0, 4, 0x1c80), E(0, 0x1c84, 0x10), E(0x18, 0x1c94, 8), S(0x140, 0x1c9c, 0x50),
    E(0x20, 0x1cec, 1), E(0x24, 0x1ced, 2), E(0x28, 0x1cef, 3),
    S(0x190, 0x1cf2, 8), S(0x1a0, 0x1cfa, 0x28), E(0x2b, 0x1d22, 3),
    E(0x31, 0x1d25, 1), E(0x2e, 0x1d26, 3), JUMP(0x1d2a) S(0x198, 0x1d2a, 8),
    E(0x38, 0x1d32, 0x20), E(0x98, 0x1d52, 8), END,
};
static const Copy stochastic[] = {
    JUMP(4) T(0, 4, 0x780), E(4, 0x784, 0x10), E(0x20, 0x794, 2), E(0x24, 0x796, 4), END,
};
static const Copy matriceal[] = {
    JUMP(4) T(0x2a0, 4, 0x540), T(0, 0x544, 0x240), T(0x240, 0x784, 4),
    T(0x25c, 0x788, 0x18), T(0x7e0, 0x7a0, 0x200), END,
};
static const Copy domino[] = {JUMP(4) T(0, 4, 0x440), JUMP(0x488) E(0, 0x488, 1), END};
static const Copy common[] = {
    S(2, 0, 1), JUMP(9) S(0x24, 9, 8), S(0xf5, 0x11, 8), S(0xed, 0x19, 8),
    S(0x272, 0x21, 1), S(0x268, 0x22, 1), S(0x273, 0x23, 1),
    S(0xdc, 0x24, 1), S(0x2e4, 0x25, 1), S(0x2e6, 0x26, 32),
    S(0xb4, 0x46, 32), S(0x275, 0x66, 48), S(0x31e, 0x96, 20),
    S(0x2e1, 0xaa, 1), S(0x2e3, 0xab, 1), S(0x336, 0xac, 16),
    JUMP(0xbd) S(0x110, 0xbd, 8), S(0x120, 0xc5, 32), JUMP(0x205) S(0x2d6, 0x205, 1),
    S(0x306, 0x206, 8), S(0x2a5, 0x20e, 48), END,
};
static const Copy *const tables[] = {mono, poly, chord, multitrack, stochastic, matriceal, domino};
const u8 domino_save_versions[] = {9, 11, 10, 10, 9, 9, 9};
static const u16 lengths[] = {0x648, 0x1c7a, 0x84c, 0x1d5a, 0x7de, 0x9e4, 0x489};
static const u16 parameters[] = {0x604, 0x1b85, 0x808, 0, 0x79a, 0x9a0, 0x444};

NOINLINE void domino_copy_records(u8 *seq, u8 *output, const Copy *table) {
#ifdef OXI_OPT_SPACE
    u8 *cursor = output;
#endif
    for (; table->length; ++table) {
#ifdef OXI_OPT_SPACE
        if (table->source == 0xffff) {
            cursor = output + table->length;
            continue;
        }
#endif
        u8 *source = seq;
        if (table->source & 0x4000)
            source = *(u8 **)(seq + 4);
        if (table->source & 0x8000)
            source = *(u8 **)(seq + 8);
        FN(0x08063065, void *(*)(void *, const void *, u32))(
#ifdef OXI_OPT_SPACE
            cursor, source + (table->source & 0x3fff), table->length);
        cursor += table->length;
#else
            output + table->destination, source + (table->source & 0x3fff), table->length);
#endif
    }
}

NOINLINE void domino_copy_parameters(u8 *seq, u8 *output, int after) {
    void *(*copy)(void *, const void *, u32) = FN(0x08063065, void *(*)(void *, const void *, u32));
    if (!after) {
        copy(output, seq + 0x188, 4);
        output += 4;
    }
    for (u32 offset = 0x140; offset <= 0x180; offset += 8) {
        copy(output, seq + offset, 4);
        output += 4;
    }
    if (after) {
        copy(output, seq + 0x188, 4);
        output += 4;
    }
    copy(output, seq + 0x190, 4);
    copy(output + 4, seq + 0x1a0, 20);
    copy(output + 24, seq + 0x198, 4);
}

/* These sparse current/legacy parameter copies all have the same stride.
 * The caller retains each original version check and field conversion. */
NOINLINE void domino_unpack_parameters(u8 *destination, const u8 *source, unsigned count) {
    for (; count; --count, destination += 8, source += 4)
        FN(0x08063065, void *(*)(void *, const void *, u32))(destination, source, 4);
}

NOINLINE void domino_pack_mono(u8 *source, u8 *output) {
    for (u32 step = 0; step < 128; ++step, source += 20, output += 12) {
        FN(0x08063065, void *(*)(void *, const void *, u32))(output, source + 8, 8);
        output[8] = source[17];
        output[9] = source[16];
        output[10] = source[18];
        output[11] = source[19];
    }
}

NOINLINE void domino_pack_poly(u8 *source, u8 *output) {
    for (u32 step = 0; step < 128; ++step, source += 62, output += 55)
        FN(0x08063065, void *(*)(void *, const void *, u32))(output, source + 7, 55);
}

NOINLINE void domino_unpack_mono(u8 *destination, const u8 *source) {
    for (unsigned i = 0; i < 128; ++i, destination += 20, source += 12) {
        FN(0x08063065, void *(*)(void *, const void *, u32))(destination + 8, source, 8);
        destination[17] = source[8];
        destination[16] = source[9];
        destination[18] = source[10];
        destination[19] = source[11];
    }
}

NOINLINE u32 domino_save_compact(u8 *seq, u8 *output, u32 mode) {
    output[0] = (u8)mode;
    output[1] = domino_save_versions[mode];
    if (mode == 0 || mode == 2)
        domino_pack_mono(*(u8 **)(seq + 4), output + 4);
    if (mode == 1)
        domino_pack_poly(*(u8 **)(seq + 4), output + 5);
    domino_copy_records(seq, output, tables[mode]);
    if (mode == 3)
        output[0x1d29] = 255;
    else
        domino_copy_parameters(seq, output + parameters[mode], mode == 4 || mode == 5);
    return lengths[mode];
}

NOINLINE void domino_save_common_compact(u8 *seq, u8 *output) {
    domino_copy_records(seq, output, common);
    for (unsigned i = 0; i < 8; ++i)
        output[i + 1] = seq[0xd4 + i] & 15;
    output[0xbc] = seq[1] == 6 && (*(u8 **)(seq + 8))[1] == 1 ? 0xa5 : 0;
    for (unsigned i = 0; i < 16; ++i)
        FN(0x08063065, void *(*)(void *, const void *, u32))(
            output + 0xe5 + i * 18, seq + 0x347 + i * 23, 18);
}
