/* Four-encoder adaptation of the inspected Domino step submenus.
 * The physical 16 button advances while a step editor is active. Each lane remembers its
 * own page; the original page-zero editors retain their original behavior.
 */
#include "domino_extended.h"

typedef struct {
    char label[7];
    u8 offset;
    i8 lower, upper, initial;
    u8 kind;
} Field;

enum { BYTE, LOW, HIGH, SIGNED_LOW, SIGNED_HIGH, ORIGINAL, GLOBAL, BOUND, FLAG };
static const Field fields[] = {
    {"Rept", 0, 1, 15, 1, LOW}, {"Durat", 0, 0, 14, 0, HIGH},
    {"C0", 2, -7, 7, 0, SIGNED_LOW}, {"C1", 2, -7, 7, 0, SIGNED_HIGH},
    {"Offst", 15, -45, 45, 0, BYTE}, {"CvGld", 12, 0, 100, 0, ORIGINAL},
    {"Rng", 4, -7, 7, 0, SIGNED_HIGH}, {"Rpt%", 4, 0, 15, 0, LOW},
    {"Accum", 6, -24, 24, 0, BYTE}, {"Mode", 8, 0, 6, 0, BYTE},
    {"Upper", 9, 0, 28, 7, BOUND}, {"Lower", 10, -28, 0, 0, BOUND},
    {"Trig", 7, 0, 3, 0, BYTE}, {"AProb", 11, 0, 15, 0, BYTE},
    {"Untrig", 12, 0, 1, 0, BYTE}, {"Global", 0, 0, 1, 0, GLOBAL},
    {"Tie", 0, 0, 1, 0, FLAG}, {"-", 5, 0, 0, 0, BYTE},
};

NOINLINE unsigned domino_editor_begin(u8 *seq) {
    i8 *encoders = (i8 *)0x20006e64;
    u8 **buttons = (u8 **)0x20006e54;
    unsigned changed = 0;
    for (unsigned i = 0; i < 4; ++i) changed |= encoders[i] || *buttons[i] == 128;
    if (changed) FN(0x08038B91, void (*)(u8 *))(seq);
    *(u8 *)0x20009340 = 1;
    FN(0x0802259D, void (*)(void))();
    return changed;
}

/* Same four original controls and text helpers, using a smaller edit loop. */
NOINLINE void domino_note_editor_original(u8 *seq, unsigned index) {
    u8 *step = *(u8 **)(seq + 4) + index * 17;
    i8 *enc = (i8 *)0x20006e64;
    u8 **buttons = (u8 **)0x20006e54;
    u8 *menu = (u8 *)0x2000006c;
    domino_editor_begin(seq);
    if (enc[0]) step[6] = (step[6] & 128) | clamp((step[6] & 127) + enc[0], 1, 127);
    if (*buttons[0] == 128) step[6] = 75;
    if (enc[1]) {
        unsigned count = step[5] ? step[5] : 1;
        for (unsigned i = 1; i <= count; ++i) step[i] = (u8)clamp((i8)step[i] + enc[1], -127, 127);
        step[0] |= 2;
    }
    if (*buttons[1] == 128) {
        step[1] = 0;
        step[2] = step[3] = step[4] = 255;
        step[5] = 1;
    }
    if (enc[2]) step[7] = FN(0x08041531, u8 (*)(u8 *, unsigned, int))(seq, step[7], enc[2]);
    if (*buttons[2] == 128) step[7] = 50;
    if (enc[3]) step[9] = (u8)clamp((i8)step[9] + enc[3], -100, 78);
    if (*buttons[3] == 128) step[9] = 0;
    *(u32 *)enc = 0;
    int (*format)(char *, u32, const char *, ...) = FN(0x08063145, int (*)(char *, u32, const char *, ...));
    const char *symbol = (const char *)(step[6] & 128 ? 0x08068490 : 0x08068494);
    const char *hold = (const char *)(FN(0x08047B91, int (*)(int))((i8)step[9]) ? 0x08068498 : 0x0806a610);
    format(*(char **)menu, 24, (const char *)0x0806849c, hold, symbol, index + 1);
    *(u32 *)(menu + 16) = 0x080652d4;
    *(u32 *)(menu + 28) = 0x080684b0;
    *(u32 *)(menu + 40) = 0x080652a0;
    *(u32 *)(menu + 52) = 0x0806cf54;
    format((char *)menu + 20, 7, "%d", step[6] & 127);
    if (step[5] > 1) format((char *)menu + 32, 7, (const char *)0x080684b8, step[5]);
    else {
        unsigned pitch = FN(0x08047F15, u16 (*)(u8 *, int))(seq, (i8)step[1]);
        if (pitch < 128) format((char *)menu + 32, 7, (const char *)0x08064ec0,
                               FN(0x0803EF11, const char *(*)(unsigned))(pitch), pitch / 12 - 2);
        else format((char *)menu + 32, 7, (const char *)0x08068d54);
    }
    FN(0x0806323F, char *(*)(char *, const char *, u32))((char *)menu + 44,
        FN(0x08041575, const char *(*)(int))((i8)step[7]), 7);
    FN(0x0800F489, void (*)(int, char *))((i8)step[9], (char *)menu + 56);
    FN(0x08022565, void (*)(void))();
}

NOINLINE void domino_trigger_editor_original(u8 *seq, i8 *enc, u8 **buttons, unsigned index) {
    u8 *step = *(u8 **)(seq + 4) + index * 17;
    u8 *menu = (u8 *)0x2000006c;
    if (*enc || **buttons == 128) FN(0x08038B91, void (*)(u8 *))(seq);
    *(u8 *)0x20009340 = 1;
    FN(0x0802259D, void (*)(void))();
    if (*enc) step[8] = (u8)clamp((i8)step[8] + *enc, -100, 78);
    *enc = 0;
    if (**buttons == 128) step[8] = 0;
    const char *hold = (const char *)(FN(0x08047B91, int (*)(int))((i8)step[8]) ? 0x08068498 : 0x0806a610);
    FN(0x08063145, int (*)(char *, u32, const char *, ...))(
        *(char **)menu, 24, (const char *)0x08076a0c, hold, index + 1);
    for (unsigned i = 0; i < 3; ++i) {
        *(u32 *)(menu + 16 + i * 12) = 0x0806bfcc;
        FN(0x0806320B, char *(*)(char *, const char *))((char *)menu + 20 + i * 12, (const char *)0x0806bfcc);
    }
    *(u32 *)(menu + 52) = 0x0806cf54;
    FN(0x0800F489, void (*)(int, char *))((i8)step[8], (char *)menu + 56);
    FN(0x08022565, void (*)(void))();
}

NOINLINE u8 *domino_editor_target(u8 *seq, unsigned step, unsigned note, unsigned index) {
    const Field *f = fields + index;
    u8 *base = (u8 *)(domino_extensions(seq) + step);
    unsigned offset = f->offset;
    if (!note && (index < 4 || index == 6 || index == 7)) ++offset;
    if (f->kind == ORIGINAL || f->kind == FLAG || (!note && index == 4)) {
        base = *(u8 **)(seq + 4) + step * 17;
        if (index == 4) offset = 11;
    }
    if (f->kind == GLOBAL || (f->kind == BOUND && domino_global(seq)->enabled)) {
        base = (u8 *)domino_global(seq);
        offset = index == 15 ? 0 : index - 9;
    }
    return base + offset;
}

NOINLINE int domino_editor_value(u8 *target, unsigned index, int delta, int reset) {
    if (index == 17) return 0;
    const Field *f = fields + index;
    int value = (i8)*target, kind = f->kind;
    if (kind == FLAG) value = (*target >> 2) & 1;
    if (kind >= LOW && kind <= SIGNED_HIGH) {
        value = *target;
        if (kind == HIGH || kind == SIGNED_HIGH) value >>= 4;
        value &= 15;
        if (kind >= SIGNED_LOW && value >= 8) value -= 16;
    }
    value = reset ? f->initial : clamp(value + delta, f->lower, f->upper);
    if (delta || reset) {
        if (kind == FLAG)
            *target = (u8)((*target & ~4u) | (value << 2));
        else if (kind == LOW || kind == SIGNED_LOW)
            *target = (u8)((*target & 0xf0) | (value & 15));
        else if (kind == HIGH || kind == SIGNED_HIGH)
            *target = (u8)((*target & 15) | ((value & 15) << 4));
        else
            *target = (u8)value;
    }
    return value;
}

NOINLINE void domino_editor_format(char *output, unsigned index, int value) {
    static const char modes[][7] = {"Wrap", "Bounce", "Reset", "RWrap", "RBounc", "RReset", "Clamp"};
    static const char triggers[][7] = {"All", "Step", "Repeat", "Silent"};
    static const char probabilities[][7] = {"100%", "75%", "50%", "25%", "10%",
        "1 | 2", "2 | 2", "1 | 3", "2 | 3", "3 | 3", "1 | 4", "2 | 4", "3 | 4", "4 | 4", "FLOW", "!FLOW"};
    const char *label = 0;
    if (index == 9) label = modes[value];
    if (index == 12) label = triggers[value];
    if (index == 7 || index == 13) label = probabilities[value];
    if (index >= 14) label = value ? "On" : "Off";
    if (index == 17) label = "-";
    if (label) {
        FN(0x0806320B, char *(*)(char *, const char *))(output, label);
        return;
    }
    if (index == 1) ++value;
    if (index == 2) value *= 10;
    if (index == 3) value *= 4;
    FN(0x08063145, int (*)(char *, u32, const char *, ...))(output, 7, "%d", value);
}

NOINLINE void domino_extended_editor(u8 *seq, unsigned step, unsigned note, unsigned page) {
    static const char titles[][8] = {"Repeat", "Motion", "Accum", "AccOpts"};
    i8 *encoders = (i8 *)0x20006e64;
    u8 **buttons = (u8 **)0x20006e54;
    u8 *menu = (u8 *)0x2000006c;
    unsigned changed = domino_editor_begin(seq);
    FN(0x08063145, int (*)(char *, u32, const char *, ...))(
        *(char **)menu, 24, "%s %u %s", note ? "Note" : "Trig", step + 1, titles[page - 1]);
    for (unsigned i = 0; i < 4; ++i) {
        unsigned index = (page - 1) * 4 + i;
        if (!note && (index == 5 || index == 6)) index += 11;
        int value = domino_editor_value(domino_editor_target(seq, step, note, index), index,
                                        encoders[i], *buttons[i] == 128);
        encoders[i] = 0;
        *(const char **)(menu + 16 + i * 12) = fields[index].label;
        domino_editor_format((char *)menu + 20 + i * 12, index, value);
    }
    if (changed && page >= 3) {
        Accumulator *a = &domino_extensions(seq)[step].accumulator;
        a->current = -128;
        a->direction = 0;
        domino_global(seq)->current = -128;
    }
    FN(0x08022565, void (*)(void))();
}

NOINLINE unsigned domino_editor_page(u8 *seq, unsigned note) {
    u8 *page = *(u8 **)(seq + 8) + 0x20 + !note;
    unsigned count = note ? 5 : 3;
    if (*page >= count) *page = 0;
    return *page;
}

NOINLINE unsigned domino_input_activity(void) {
    u8 *seq = *(u8 **)0x2000a150;
    /* Stock table 0x08068ed0: panel index 2 -> 0x08051534 (16 / left).
     * 0x20006f54 instead points to the latest GRID press, not a Page key.
     * Leave Shift, Init/End and Copy/Paste combinations to their stock handlers.
     */
    u8 *buttons = (u8 *)0x20006e1c;
    if (buttons[2] == 128 && buttons[0x4c] == 1 && *(u8 *)0x20006de2 == 255 &&
        *(u8 *)0x200000f8 == 6 && *(u8 *)0x200092c4 == 0 && seq && seq[1] == 6) {
        u8 *pads = (u8 *)0x100014cc;
        unsigned count = pads[0x100];
        for (unsigned i = 0; i < count && i < 15; ++i) {
            /* Active records rotate through 15 slots; the list is indirect. */
            u8 *pad = FN(0x080554ED, u8 *(*)(unsigned))(i);
            if (pad[0] < 16 && pad[1] >= 2 && pad[1] <= 7 && !pad[2] && *(u16 *)(pad + 4) >= 72) {
                unsigned note = pad[1] >= 6;
                u8 *page = *(u8 **)(seq + 8) + 0x20 + !note;
                unsigned next = *page + 1;
                *page = next < (note ? 5u : 3u) ? next : 0;
                /* Re-arm the stock held-pad display event after 16 releases. */
                pad[0xc] = 0;
                buttons[2] = 0; /* Consumed and still held; the scanner rearms on release. */
                /* The original held-step dispatch also accepts encoder activity. */
                return 1;
            }
        }
    }
    return FN(0x08055981, unsigned (*)(void))();
}

NOINLINE void domino_note_editor(u8 *seq, unsigned step) {
    unsigned page = domino_editor_page(seq, 1);
    if (page) domino_extended_editor(seq, step, 1, page);
    else domino_note_editor_original(seq, step);
}

NOINLINE void domino_trigger_editor(u8 *seq, i8 *enc, u8 **buttons, unsigned step) {
    unsigned page = domino_editor_page(seq, 0);
    if (page) domino_extended_editor(seq, step, 0, page);
    else domino_trigger_editor_original(seq, enc, buttons, step);
}
