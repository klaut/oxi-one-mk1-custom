"""Create a local, decoded research image from the exact published Custom22.

No hardware interface or installable output. The only new reserved range is
the contiguous tail of the old rhythm table. Never search for padding.
"""
import hashlib
import json
from pathlib import Path
import struct

from oxi_syx import Firmware
from thumb_link import compile_thumb, link

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "distribution/oxi-one-mk1-custom"
PACKAGE = RELEASE / "OXI_ONE_MkI_6.0.8-custom.22.syx"
PARENT = RELEASE / "validation/Custom22-manifest.json"
SOURCE = ROOT / "patch/rhythm_index.S"
IMAGE = ROOT / "firmware/experimental/custom22-rhythm-space.bin"
RECORD = ROOT / "analysis/custom22-rhythm-space.json"
BASE = 0x08004000
ENTRY, INDEX, RESUME = 0x080362AC, 0x080362DC, 0x080362EC
TABLE, END = 0x0806D988, 0x08075988
FREE = 0x08071888
PACKAGE_SHA = "3c417e549c5f9df45b3b396d8b0701742ac314761f6f49fb2ab69d564adaa32e"
PARENT_SHA = "95f0580f5b26755e56d437be5ff6a15edd3c75af36e9ed6fa69d0bfef4aa13a9"
IMAGE_SHA = "d133d7b36fa09470f516612e2604309134410b4fdb5e7a7f4234b84946c86240"
TABLE_SHA = "c67448a8107ff0ce86b2cffe8d538063116d36c4fe4fa1d1c568d5e51b2a575b"
ORIGINAL = bytes.fromhex("611e89019201b2fbf4f251fa82f292b2")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def region(image, start, end):
    return image[start - BASE:end - BASE]


def baseline():
    package = PACKAGE.read_bytes()
    require(sha(package) == PACKAGE_SHA, "Custom22 package changed")
    image = Firmware.parse(package, "mki").image
    require(sha(image) == IMAGE_SHA, "Custom22 application changed")
    return image


def compact(table):
    """Copy original masks exactly, including any vendor-specific rotation."""
    require(len(table) == END - TABLE and sha(table) == TABLE_SHA, "Wrong rhythm table")
    out = bytearray()
    for length in range(2, 65):
        for pulses in range(1, length):
            column = (64 * pulses) // length
            offset = ((length - 1) * 64 + column) * 8
            out.extend(table[offset:offset + 8])
    require(len(out) == FREE - TABLE, "Unexpected packed table size")
    return bytes(out)


def build(image):
    require(sha(image) == IMAGE_SHA and len(image) == 477184, "Requires the Custom22 image")
    raw_manifest = PARENT.read_bytes()
    require(sha(raw_manifest) == PARENT_SHA, "Parent manifest changed")
    parent = json.loads(raw_manifest)
    require(parent["image_sha256"] == sha(image), "Image and manifest disagree")
    require(region(image, INDEX, RESUME) == ORIGINAL, "Wrong index instructions")
    require(region(image, 0x080363DC, 0x080363E0) == struct.pack("<I", TABLE), "Table moved")
    gaps = [(int(a, 16), int(b, 16)) for a, b in parent["free_ranges"]]
    occupied = [(s["address"], s["address"] + s["data"]) for s in parent["sections"]]
    for a, b in gaps + occupied:
        for start, end in ((INDEX, RESUME), (TABLE, END)):
            require(b <= start or a >= end, f"Overlap with parent at {a:#x}")
    require(sum(b-a for a, b in gaps) == 82, "Parent space changed")
    obj = compile_thumb(SOURCE)
    linked = link([(SOURCE.name, obj)], [(INDEX, RESUME)])
    require(len(linked.chunks) == 1 and not linked.free_ranges, "Index must fill its site")
    chunk = linked.chunks[0]
    code = chunk["data"]
    require(chunk["address"] == INDEX and len(code) == len(ORIGINAL), "Wrong inline layout")
    table = compact(region(image, TABLE, END))
    out = bytearray(image)
    out[INDEX-BASE:RESUME-BASE] = code
    out[TABLE-BASE:FREE-BASE] = table
    out[FREE-BASE:END-BASE] = bytes(END - FREE)
    out = bytes(out)
    require(len(out) == len(image) and
            all(region(image, a, b) == region(out, a, b) for a, b in (
                (BASE, INDEX), (RESUME, TABLE), (END, BASE + len(image)))),
            "Change outside the two permitted regions")
    wire = Firmware("mki", out).encode()
    require(len(wire) == PACKAGE.stat().st_size and Firmware.parse(wire, "mki").image == out,
            "In-memory container round trip failed")
    return out, {
        "scope": "Offline decoded Custom22 experiment. Retains parent identity. No device package.",
        "parent_package_sha256": PACKAGE_SHA, "parent_image_sha256": IMAGE_SHA,
        "parent_manifest_sha256": PARENT_SHA, "image_sha256": sha(out),
        "image_bytes": len(out), "changed_bytes": sum(x != y for x, y in zip(image, out)),
        "source_sha256": sha(SOURCE.read_bytes()), "container_round_trip": True,
        "index": {"start": hex(INDEX), "end_exclusive": hex(RESUME),
                  "old": ORIGINAL.hex(), "new": code.hex(), "growth_bytes": 0},
        "table": {"start": hex(TABLE), "old_bytes": END-TABLE, "new_bytes": len(table),
                  "old_sha256": TABLE_SHA, "new_sha256": sha(table), "masks": len(table)//8},
        "new_range_end_exclusive": [hex(FREE), hex(END)], "recovered_bytes": END - FREE,
        "parent_fragment_bytes": parent["free_bytes"],
        "free_ranges": [[hex(a), hex(b)] for a, b in sorted(gaps + [(FREE, END)])],
        "free_bytes": parent["free_bytes"] + END - FREE,
        "qualification": "See the separate offline validation. No board or cycle timing claim.",
    }


if __name__ == "__main__":
    result, record = build(baseline())
    IMAGE.parent.mkdir(parents=True, exist_ok=True)
    IMAGE.write_bytes(result)
    RECORD.write_text(json.dumps(record, indent=2) + "\n")
    print(IMAGE, record["image_sha256"], record["recovered_bytes"], "bytes recovered")
