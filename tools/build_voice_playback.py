"""Link the offline CV/Gate renderer into the exact Voices editor build."""
import json
import build_voice_editor as editor
from build_rhythm_space import BASE, END, ROOT, require, region, sha
from thumb_link import compile_thumb, link, encode_branch_delta
from oxi_syx import Firmware

PARENT_SHA = "99d8d131d9be70c47521b0f43e15d2ea4dcfe582b6c032e2fa5a0fe022cc5e54"
FREE = 0x0807380C
IMAGE = ROOT/"firmware/experimental/custom22-voice-playback.bin"
RECORD = ROOT/"analysis/custom22-voice-playback.json"
SOURCES = ["voice_playback.c", "voice_playback_hooks.S"]
HOOKS = (
    (0x08037782, "e1f7d1fe", "lane_attack", True),
    (0x08038182, "e1f7d1f9", "lane_attack", True),
    (0x080378B4, "e3f77afa", "poly_unsorted", True),
    (0x080379DE, "16f8106c", "poly_index", True),
    (0x08037ED0, "12f92350", "chord_index", True),
    (0x08037A7A, "e1f755fd", "arp_attack", True),
    (0x08037FE0, "e1f7a2fa", "arp_attack", True),
    (0x0800F6A2, "01f80800", "domino_index", True),
    (0x0800F7AE, "25f07df9", "vp_articulate", True),
    (0x08034D98, "43f042fb", "vp_repeat", True),
    (0x080316B2, "03f013fb", "vp_clock", True),
    (0x08019528, "2de9f04f", "on_entry", False),
    (0x08018FB8, "2de9f04f", "off_entry", False),
    (0x08019124, "9bf80100", "after_on", False),
    (0x0801A5B8, "60780328", "after_off", False),
    (0x0801A462, "17f02ef9", "vp_stop", True),
    (0x08047BC8, "e9f71ebd", "vp_mute", False),
    (0x080720AE, "fff765ff", "vp_reset", True),
    (0x080720D0, "fff754ff", "vp_reset", True),
    (0x080719E8, "c3f7eaf9", "vp_legacy", True),
    (0x08071A8C, "c3f7cbfb", "vp_extended", True),
    (0x08019F68, "fff796b8", "vp_assignment", False),
    (0x080723AA, "b0f7dbf8", "vp_title", True),
)
EXTERNALS = dict(
    on_cont=0x0801952D, off_cont=0x08018FBD, after_on_cont=0x08019129,
    after_off_cont=0x0801A5BD, on_return=0x0801968B, off_return=0x08019081,
    parent_articulate=0x08034AAD, parent_repeat=0x08078421, native_gate=0x08016A45,
    native_release=0x080169B9, parent_stop=0x080316C3, sorted_stop=0x0801A45D,
    parent_mute=0x08031609, parent_assignment=0x08019099, legacy_load=0x08034DC1,
    extended_load=0x08035227, va_get_row=0x08071F09, va_reset=0x08071F7D,
    native_pitch_sort=0x0801ADAD, parent_clock=0x08034CDD,
    format=0x08063145, commit=0x08022565)


def parent():
    fw, _ = editor.build(editor.parent())
    require(fw == editor.IMAGE.read_bytes() and sha(fw) == PARENT_SHA, "Editor mismatch")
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
    cursor = BASE
    for a,b in sorted(allowed):
        require(cursor <= a and region(fw,cursor,a) == region(out,cursor,a), "Unexpected edit")
        cursor = b
    out = bytes(out)
    require(len(out)==len(fw) and out[cursor-BASE:] == fw[cursor-BASE:], "Image boundary")
    require(Firmware.parse(Firmware("mki",out).encode(),"mki").image==out, "Container round trip")
    return out, dict(scope="Offline CV and gate playback. No installable output.",
        parent_sha256=sha(fw), image_sha256=sha(out), image_bytes=len(out),
        hooks=[[hex(a),s,n,call] for a,s,n,call in HOOKS], sections=sections,
        source_sha256={n:sha((ROOT/"patch"/n).read_bytes()) for n in SOURCES},
        symbols={k:hex(v) for k,v in linked.symbols.items() if k not in EXTERNALS},
        code_and_data_bytes=sum(s["bytes"] for s in sections),
        free_in_reserve=[[hex(a),hex(b)] for a,b in linked.free_ranges],
        largest_remaining_bytes=max(b-a for a,b in linked.free_ranges),
        extra_buffer_offsets_end_exclusive=[528,624])


if __name__ == "__main__":
    image, record = build(parent())
    IMAGE.write_bytes(image)
    RECORD.write_text(json.dumps(record, indent=2)+"\n")
    print(IMAGE, record["image_sha256"], record["code_and_data_bytes"], "bytes used")
