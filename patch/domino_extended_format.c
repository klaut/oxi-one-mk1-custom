/* Version 10 is specific to this experimental MkI Domino extension.
 * The stock prefix/common bytes are followed by DEX1, three global settings,
 * schema 1, then 64 extension records. It does not use the MkII file layout.
 */
#include "domino_extended.h"

#define LEGACY_LENGTH 0x6c7
#define EXTENSION_LENGTH 0x408
#define EXTENDED_LENGTH (LEGACY_LENGTH + EXTENSION_LENGTH)

extern u32 domino_serializer_original(u8 *, const u8 *, u8 *, u32);

NOINLINE void domino_initialize(u8 *seq, unsigned policy) {
    static const u8 defaults[17] = {0, 0, 255, 255, 255, 1, 75, 50, 0, 0, 1};
    u8 *steps = *(u8 **)(seq + 4), *extra = *(u8 **)(seq + 8);
    for (unsigned i = 0; i < 64; ++i)
        FN(0x08063065, void *(*)(void *, const void *, u32))(steps + i * 17, defaults, 17);
    if (policy) {
        seq[0xed] = seq[0xee] = 0;
        seq[0xf5] = seq[0xf6] = 7;
    }
    extra[0] = 1;
    extra[1] = 0;
    extra[2] = extra[3] = 255;
    FN(0x080630B5, void *(*)(void *, int, u32))(extra + 4, 0, 5);
    FN(0x080630B5, void *(*)(void *, int, u32))(seq + 12, 255, 8);
    domino_extension_init(seq);
    *(u8 *)0x20009340 = 0;
}

NOINLINE u32 domino_serializer_guard(u8 *seq, const u8 *input, u8 *output, u32 op) {
    /* Operation 7 copies an opaque 8 KiB clipboard buffer. Preserve that path.
     * Reject malformed new records before the stock loader can change RAM.
     * The original routine subsequently validates the complete checksum.
     */
    if (op >= 2 && op <= 6 && input[0] == 6 && input[1] >= 10 && input[1] != 255) {
        if (input[1] != 10 || (input[2] | input[3] << 8) != EXTENDED_LENGTH)
            return 0;
        const u8 *tail = input + LEGACY_LENGTH;
        if (tail[0] != 'D' || tail[1] != 'E' || tail[2] != 'X' || tail[3] != '1' || tail[7] != 1)
            return 0;
    }
    return domino_serializer_original(seq, input, output, op);
}

NOINLINE void domino_extension_reset(u8 *seq) {
    DominoExtension *steps = domino_extensions(seq);
    for (unsigned i = 0; i < 64; ++i) {
        steps[i].accumulator.current = -128;
        steps[i].accumulator.direction = 0;
    }
    AccumulatorGlobal *g = domino_global(seq);
    g->current = -128;
    g->triggered = 0;
    /* Editor and repeat-scheduler state is transient, never serialized. */
    FN(0x080630B5, void *(*)(void *, int, u32))(*(u8 **)(seq + 8) + 0x20, 0, 0x188);
}

NOINLINE void domino_extension_init(u8 *seq) {
    static const DominoExtension defaults = {1, 1, 0, 0, 0, 0, {0, 0, 0, 7, 0, 0, 0, -128, 0}, 0};
    DominoExtension *steps = domino_extensions(seq);
    for (unsigned i = 0; i < 64; ++i)
        FN(0x08063065, void *(*)(void *, const void *, u32))(steps + i, &defaults, sizeof defaults);
    AccumulatorGlobal *g = domino_global(seq);
    g->enabled = 0;
    g->upper = 7;
    g->lower = 0;
    domino_extension_reset(seq);
}

NOINLINE void domino_extension_sanitize(u8 *seq) {
    static const i8 limits[][2] = {{-24, 24}, {0, 3}, {0, 6}, {0, 28}, {-28, 0}, {0, 15}, {0, 1}};
    DominoExtension *steps = domino_extensions(seq);
    for (unsigned i = 0; i < 64; ++i) {
        u8 *p = (u8 *)(steps + i);
        for (unsigned field = 0; field < 6; ++field) {
            int low = p[field] & 15, high = p[field] >> 4;
            if (field < 2) {
                low = clamp(low, 1, 15);
                high = clamp(high, 0, 14);
            } else {
                /* -8 is the only disallowed signed-nibble value. */
                if (field < 4 && low == 8) low = 9;
                if (high == 8) high = 9;
            }
            p[field] = (u8)(low | high << 4);
        }
        for (unsigned field = 0; field < 7; ++field)
            p[field + 6] = (u8)clamp((i8)p[field + 6], limits[field][0], limits[field][1]);
        steps[i].note_offset = (i8)clamp(steps[i].note_offset, -45, 45);
    }
    AccumulatorGlobal *g = domino_global(seq);
    g->enabled = (u8)clamp(g->enabled, 0, 1);
    g->upper = (i8)clamp(g->upper, 0, 28);
    g->lower = (i8)clamp(g->lower, -28, 0);
    domino_extension_reset(seq);
}

NOINLINE u32 domino_common_format(u8 *seq, u8 *common, u32 op, u32 version) {
    int extended = seq[1] == 6 && version == 10;
    u32 length = FN(0x080314B1, u32 (*)(u8 *, u8 *, u32, u32))(
        seq, common, op, extended ? 9 : version);
    if (seq[1] != 6 || version == 255)
        return length;
#ifdef OXI_DOMINO_PARITY
    /* Same-mode paste/load can keep the native initial chord alive, but the
     * repeat queue is about to be reset. Release its separate owned voices
     * after stock validation and before discarding that ownership. */
    if (op >= 2 && op <= 6) domino_repeat_release(seq);
#endif
    if (!extended) {
        if (op >= 2 && op <= 6)
            domino_extension_init(seq);
        return length;
    }
    u8 *tail = common + length;
    AccumulatorGlobal *g = domino_global(seq);
    void *(*copy)(void *, const void *, u32) = FN(0x08063065, void *(*)(void *, const void *, u32));
    if (op < 2) {
        tail[0] = 'D'; tail[1] = 'E'; tail[2] = 'X'; tail[3] = '1'; tail[7] = 1;
        copy(tail + 4, g, 3);
        copy(tail + 8, domino_extensions(seq), 64 * sizeof(DominoExtension));
        /* Save only settings. Playback history must not become file state. */
        for (unsigned i = 0; i < 64; ++i) {
            tail[8 + i * 16 + 13] = 128;
            tail[8 + i * 16 + 14] = 0;
        }
    } else {
        copy(g, tail + 4, 3);
        copy(domino_extensions(seq), tail + 8, 64 * sizeof(DominoExtension));
        domino_extension_sanitize(seq);
    }
    return length + EXTENSION_LENGTH;
}
