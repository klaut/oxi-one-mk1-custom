/* Step/page copies and the existing volatile clipboard carry the extension.
 * Only settings travel: accumulator history belongs to the destination step.
 * Clipboard staging already accommodates Poly's 59-byte record; Domino uses
 * 33 bytes and the stock bounded allocator accounts for its returned length.
 */
#include "domino_extended.h"

static NOINLINE void copy_settings(DominoExtension *to, const DominoExtension *from) {
    FN(0x08063065, void *(*)(void *, const void *, u32))(to, from, sizeof *to);
    to->accumulator.current = -128;
    to->accumulator.direction = 0;
}

NOINLINE void domino_copy_step(u8 *seq, unsigned source, unsigned destination, unsigned mods) {
    u8 *steps = *(u8 **)(seq + 4);
    FN(0x08063065, void *(*)(void *, const void *, u32))(
        steps + destination * 17, steps + source * 17, mods == 1 ? 17 : 13);
    copy_settings(domino_extensions(seq) + destination, domino_extensions(seq) + source);
}

NOINLINE unsigned domino_clipboard_export(u8 *seq, u8 *out, unsigned index) {
    if (index >= 64) return 0;
    FN(0x08063065, void *(*)(void *, const void *, u32))(
        out, *(u8 **)(seq + 4) + index * 17, 17);
    copy_settings((DominoExtension *)(out + 17), domino_extensions(seq) + index);
    return 33;
}

NOINLINE void domino_clipboard_import(u8 *seq, const u8 *data, unsigned index) {
    FN(0x08063065, void *(*)(void *, const void *, u32))(
        *(u8 **)(seq + 4) + index * 17, data, 17);
    copy_settings(domino_extensions(seq) + index, (const DominoExtension *)(data + 17));
}

/* The legacy MOD shift shared Mono's 20-byte stride with Domino, corrupting
 * notes and the new sidecar. Keep the old Mono/Chord result; use Domino's real
 * 17-byte stride and MOD offset for its existing left/right gesture. */
NOINLINE void domino_shift_mod(u8 *seq, unsigned mod, unsigned from, unsigned to) {
    unsigned stride = seq[1] == 6 ? 17 : 20, offset = seq[1] == 6 ? 13 : 12;
    if (seq[1] == 6 && (from >= 64 || to >= 64)) return;
    u8 *base = *(u8 **)(seq + 4) + mod + offset;
    u8 saved = base[from * stride];
    int direction = from < to ? 1 : -1;
    while (from != to) {
        base[from * stride] = base[(from + direction) * stride];
        from += direction;
    }
    base[to * stride] = saved;
}
