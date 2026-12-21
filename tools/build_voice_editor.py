"""Build the offline MkI Voices editor against the exact storage image."""
import json
import build_voice_pattern as storage
from build_rhythm_space import BASE, END, ROOT, require, region, sha
from thumb_link import compile_thumb, link, encode_branch_delta
from oxi_syx import Firmware

PARENT_SHA = "85444fe18435a03da6b5538219b3ba3208f0e8fc45397c1c64f180cc1defba8b"
FREE = 0x080720F4
IMAGE = ROOT/"firmware/experimental/custom22-voice-editor.bin"
RECORD = ROOT/"analysis/custom22-voice-editor.json"
SOURCES = ["voice_editor.c", "voice_editor_hooks.S"]
HOOKS = (
    (0x0804FF7C, "2de9f04f", "ve_copy_button", False),
    (0x0804EEF8, "4378032b", "page_dispatch", False),
    (0x0804A9DC, "2de9f047", "duplicate_entry", False),
    (0x080337C4, "eef726ff", "sequence_message", True),
    (0x0805A954, "e9f7fafb", "ve_activity", True),
    (0x0805ADC8, "b5f73afb", "ve_editor", True),
    (0x0800F594, "22f00eb8", "ve_domino", False),
    (0x08012712, "32f0d3fc", "ve_chord", True),
    (0x08040504, "2de9f04f", "note_entry", False),
    (0x080401C4, "4318f0b4", "slot_entry", False),
    (0x0803DEB4, "38b54468", "clear_entry", False),
    (0x08040D48, "70b44478", "ve_erase", False),
    (0x08040ED4, "2de9f04f", "ve_remove", False),
    (0x0805CE28, "e7f70cfa", "ve_key", True),
    (0x0805C9B2, "dcf7edf8", "capture_entry", False),
    (0x0805CD62, "0af80020", "toggle_entry", False),
    (0x08049760, "2de9f047", "ve_copy", False),
    (0x08049528, "f8b54578", "ve_export", False),
    (0x080337A0, "2de9f04f", "ve_sequence", False),
    (0x0804F328, "169b1c68", "paste_check", False),
    (0x0804FE90, "87f83d30", "paste_column", False),
    (0x0804FF2A, "80f83160", "paste_single", False),
    (0x0804FE78, "87f80121", "paste_chord", False),
    (0x0804FD06, "e1f738bd", "paste_domino", False),
    (0x08049D04, "e4f742fd", "rotate_entry", False),
    (0x08049D76, "19f075f9", "save_end", True),
    (0x08049F7E, "19f071f8", "save_end", True),
    (0x0804A4D4, "18f0c6fd", "save_end", True),
    (0x0804A8CE, "18f0c9fb", "save_end", True),
    (0x08049DAE, "19f059f9", "restore_end", True),
    (0x08049FC2, "19f04ff8", "restore_end", True),
    (0x0804A516, "18f0a5fd", "restore_end", True),
    (0x0804A906, "18f0adfb", "restore_end", True),
)
# Existing Domino note page count, unchanged three trigger pages.
LITERALS = ((0x08034021,"35","36"), (0x0803CE42,"0521","0621"),
            (0x080441BC,"4ff00503","4ff00603"))
EXTERNALS = dict(
    copy_button_cont=0x0804FF81,
    page_switch=0x0804EEFD, page_loop=0x0804EF07, duplicate_cont=0x0804A9E1, set_end=0x08047755,
    va_get_row=0x08071F09, va_set_row=0x08071E31, va_reset=0x08071F7D,
    pad_at=0x080554ED, copy_bytes=0x08063065, parent_activity=0x0804414D,
    native_activity=0x08055981, parent_editor=0x08010441, parent_domino=0x080315B5,
    parent_key=0x08044245, snapshot=0x080389D9, undo_begin=0x08038B91,
    prepare=0x0802259D, commit=0x08022565, format=0x08063145, note_name=0x0803EF11,
    poly_pitch=0x08047DA1, domino_pitch=0x08047F15, generate=0x080457CD,
    voice_chord=0x080450BD, poly_slot=0x08041639, alert=0x08022615,
    import_domino=0x0803DA5B, mod_active=0x0802E78D,
    copy_cont=0x08049765, export_cont=0x0804952D, erase_cont=0x08040D4D,
    remove_cont=0x08040ED9, sequence_cont=0x080337A5, note_cont=0x08040509,
    slot_cont=0x080401C9, clear_cont=0x0803DEB9, capture_cont=0x0805C9B7,
    toggle_cont=0x0805CD67, rotate_cont=0x08049D09, rotate_done=0x08049DB3,
    paste_next=0x0804F357, paste_cont=0x0804F32D)


def parent():
    fw, _ = storage.build(storage.parent())
    require(fw == storage.IMAGE.read_bytes() and sha(fw) == PARENT_SHA, "Storage mismatch")
    return fw


def build(fw):
    require(sha(fw) == PARENT_SHA and not any(region(fw,FREE,END)), "Wrong parent")
    objects = [(name, compile_thumb(ROOT/"patch"/name)) for name in SOURCES]
    linked = link(objects, [(FREE,END)], externals=EXTERNALS)
    out = bytearray(fw)
    sections, allowed = [], []
    for item in linked.chunks:
        a, data = item["address"], item["data"]
        b = a+len(data)
        require(FREE <= a < b <= END, "Section outside reserve")
        allowed.append((a,b))
        out[a-BASE:b-BASE] = data
        sections.append(dict(section=item["section"], start=hex(a), bytes=len(data)))
    for a, expected, symbol, call in HOOKS:
        require(region(fw,a,a+4) == bytes.fromhex(expected), f"Changed hook at {a:#x}")
        dest = linked.symbols[symbol] & ~1
        require(FREE <= dest < END, "Invalid hook destination")
        out[a-BASE:a+4-BASE] = encode_branch_delta(dest-a-4, link=call)
        allowed.append((a,a+4))
    for a, expected, value in LITERALS:
        b = a + len(bytes.fromhex(expected))
        require(region(fw,a,b)==bytes.fromhex(expected),f"Literal mismatch {a:#x}")
        out[a-BASE:b-BASE]=bytes.fromhex(value)
        allowed.append((a,b))
    cursor = BASE
    for a,b in sorted(allowed):
        require(cursor <= a and region(fw,cursor,a) == region(out,cursor,a), "Unexpected edit")
        cursor = b
    out = bytes(out)
    require(len(out)==len(fw) and out[cursor-BASE:] == fw[cursor-BASE:], "Image boundary")
    require(Firmware.parse(Firmware("mki",out).encode(),"mki").image==out, "Container round trip")
    return out, dict(scope="Offline editor and note assignment lifetime. No playback mapping or package.",
        parent_sha256=sha(fw), image_sha256=sha(out), image_bytes=len(out),
        hooks=[[hex(a),s,n,call] for a,s,n,call in HOOKS], sections=sections,
        source_sha256={n:sha((ROOT/"patch"/n).read_bytes()) for n in SOURCES},
        symbols={k:hex(v) for k,v in linked.symbols.items() if k not in EXTERNALS},
        code_and_data_bytes=sum(s["bytes"] for s in sections),
        free_in_reserve=[[hex(a),hex(b)] for a,b in linked.free_ranges],
        largest_remaining_bytes=max(b-a for a,b in linked.free_ranges),
        extra_buffer_offsets_end_exclusive=[1156,1200],
        literals=[[hex(a),b,c] for a,b,c in LITERALS])


if __name__ == "__main__":
    image, record = build(parent())
    IMAGE.write_bytes(image)
    RECORD.write_text(json.dumps(record, indent=2)+"\n")
    print(IMAGE, record["image_sha256"], record["code_and_data_bytes"], "bytes used")
