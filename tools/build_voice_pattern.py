"""Build the offline voice-pattern candidate inside the verified rhythm reserve."""
import json
from build_rhythm_space import (BASE, FREE, END, IMAGE as COMPACT, ROOT,
    baseline, build as compact_build, require, region, sha)
from thumb_link import compile_thumb, link, encode_branch_delta
from oxi_syx import Firmware

PARENT_SHA = "d5bc189cdb251cb75bbeb6a743672dadfea2ff8e480c4f90f75cb645bcea50c2"
IMAGE = ROOT/"firmware/experimental/custom22-voice-pattern.bin"
RECORD = ROOT/"analysis/custom22-voice-pattern.json"
SOURCES = ["voice_poly_codec.c", "voice_pattern.c", "voice_pattern_hooks.S"]
HOOKS = (
    (0x080340A8, "00f08abe", "va_pattern", False),
    (0x080343A4, "fdf75efa", "va_save_common", True),
    (0x080343FE, "8df81330", "va_version", True),
    (0x0803445E, "fdf701fa", "va_load_common", True),
    (0x0804BC54, "2de9f843", "va_initialize", False),
    (0x08044148, "f0f7aeba", "va_domino_initialize", False),
)
EXTERNALS = dict(va_parent=0x08034DC1, va_native=0x08035227,
                 va_parent_common=0x08031865, va_crc=0x08006CE1, va_fill=0x080630B5,
                 va_init_continue=0x0804BC59, va_domino_parent=0x080346A9)


def parent():
    fw, _ = compact_build(baseline())
    require(fw == COMPACT.read_bytes() and sha(fw) == PARENT_SHA, "Compact build mismatch")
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
    return out, dict(scope="Offline pattern boundary only. No UI, playback mapping or installable package.",
        parent_sha256=sha(fw), image_sha256=sha(out), image_bytes=len(out),
        hooks=[[hex(a),s,n,call] for a,s,n,call in HOOKS], sections=sections,
        source_sha256={n:sha((ROOT/"patch"/n).read_bytes()) for n in SOURCES},
        symbols={k:hex(v) for k,v in linked.symbols.items() if k not in EXTERNALS},
        code_and_data_bytes=sum(s["bytes"] for s in sections),
        free_in_reserve=[[hex(a),hex(b)] for a,b in linked.free_ranges],
        largest_remaining_bytes=max(b-a for a,b in linked.free_ranges),
        extra_buffer_offsets_end_exclusive=[640,1156])


if __name__ == "__main__":
    image, record = build(parent())
    IMAGE.write_bytes(image)
    RECORD.write_text(json.dumps(record, indent=2)+"\n")
    print(IMAGE, record["image_sha256"], record["code_and_data_bytes"], "bytes used")
