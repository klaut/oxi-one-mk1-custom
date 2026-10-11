"""Integrate the tested Unison/accounting repair into pinned Custom19, offline.

The original capacity updater is replaced by an equivalent compact function.
Its recovered bytes hold the unchanged Unison1 assembly, relocated by the
existing bounded linker. No Domino section moves, no RAM allocation changes,
and no device or distribution repository is accessed.
"""
import hashlib
import json
from pathlib import Path

from build_domino_patch import BASE, thumb_branch
from build_domino_extended import check_entries
from build_custom_release import LABEL_ADDRESS, LABEL_CAPACITY, PROTOCOL_LENGTH
from build_unison_candidate import HOOKS, ACCOUNTING, EXTERNALS, short_branch
from oxi_syx import Firmware
from thumb_link import compile_thumb, link

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_19.syx"
SOURCE_SYX_SHA = "f2a90600918ddf24865c1450a6e4b42b4fc76b9c8056913baee20f43310015d5"
SOURCE_IMAGE_SHA = "ec0d2a63fba4dfa8d3b17450b9357f348b20dfbc338169cb54bc5a07ba409cb5"
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_allocation_1.syx"
LABEL = b"6.0.8-alloc.1\0"
DATE = b"Oct 10 2026\0"
CAPACITY = (0x08019e2c, 0x08019f68)
CAPACITY_SHA = "1995a92b857d3fa98c73054a224ca97849a318bd0a8439223456b8c4ea1ef8b7"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build_repair(original):
    if sha(original) != SOURCE_SYX_SHA:
        raise ValueError("Allocation repair requires the pinned, unmodified Custom19 MkI package")
    source = Firmware.parse(original, "mki").image
    if sha(source) != SOURCE_IMAGE_SHA:
        raise ValueError("Decoded Custom19 hash changed")
    manifest = json.loads(SOURCE.with_suffix(".json").read_text())
    if manifest["image_sha256"] != SOURCE_IMAGE_SHA or manifest["output_syx_sha256"] != SOURCE_SYX_SHA:
        raise ValueError("Custom19 manifest no longer matches its image")
    audit = json.loads((ROOT / "analysis/custom19-validation.json").read_text())
    if not audit["successful"] or audit["image_sha256"] != SOURCE_IMAGE_SHA:
        raise ValueError("Custom19 acceptance is required")
    for name, digest in audit["sources"].items():
        if sha((ROOT / name).read_bytes()) != digest:
            raise ValueError(f"Historical Custom19 source changed: {name}")
    start, end = CAPACITY
    if sha(source[start - BASE:end - BASE]) != CAPACITY_SHA:
        raise ValueError("Original capacity updater differs from the reviewed instructions")
    regions = [CAPACITY, (0x08019338, 0x0801933c)]
    regions += [(address, address + len(bytes.fromhex(expected)))
                for address, expected, _ in HOOKS]
    regions += [(address, address + len(bytes.fromhex(expected)))
                for _, address, expected in ACCOUNTING]
    check_entries(source, tuple(regions))
    compact = link([("voice_capacity.c", compile_thumb(ROOT / "patch/voice_capacity.c"))], [CAPACITY])
    if compact.symbols["voice_capacity"] & ~1 != start:
        raise ValueError("Capacity updater must retain its original public entry")
    repair = link([("unison_release.S", compile_thumb(ROOT / "patch/unison_release.S"))],
                  compact.free_ranges, externals=EXTERNALS)
    image = bytearray(source)
    image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
    for chunk in compact.chunks + repair.chunks:
        image[chunk["address"] - BASE:chunk["address"] - BASE + len(chunk["data"])] = chunk["data"]
    accounting = []
    for fragment, address, expected in ACCOUNTING:
        expected = bytes.fromhex(expected)
        if source[address - BASE:address - BASE + len(expected)] != expected:
            raise ValueError(f"Accounting input changed at {address:#x}")
        compiled = compile_thumb(ROOT / "patch/unison_accounting.S", defines=(f"FRAGMENT={fragment}",))
        piece = link([("unison_accounting.S", compiled)], [(address, address + len(expected))])
        if piece.free_ranges or len(piece.chunks) != 1:
            raise ValueError("Accounting replacement must exactly fit its original block")
        data = piece.chunks[0]["data"]
        image[address - BASE:address - BASE + len(data)] = data
        accounting.append({"fragment": fragment, "address": hex(address),
                           "expected": expected.hex(), "replacement": data.hex()})
    for address, expected, symbol in HOOKS:
        expected = bytes.fromhex(expected)
        if source[address - BASE:address - BASE + len(expected)] != expected:
            raise ValueError(f"Unison fallback input changed at {address:#x}")
        data = thumb_branch(address, repair.symbols[symbol] & ~1)
        image[address - BASE:address - BASE + len(expected)] = data + b"\x00\xbf" * ((len(expected) - 4) // 2)
    if source[0x08019338 - BASE:0x0801933c - BASE] != bytes.fromhex("00f0db80"):
        raise ValueError("Unison owner comparison changed")
    image[0x08019338 - BASE:0x0801933c - BASE] = (
        short_branch(0x08019338, 0x080192ce, condition=1)
        + short_branch(0x0801933a, 0x080194f2))
    old_label = b"6.0.8-custom.19\0"
    if (source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY]
            != old_label.ljust(LABEL_CAPACITY, b"\0")
            or source[PROTOCOL_LENGTH - BASE] != len(old_label)):
        raise ValueError("Original identity reservation changed")
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    image[PROTOCOL_LENGTH - BASE] = len(LABEL)
    regions += [(LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY),
                (PROTOCOL_LENGTH, PROTOCOL_LENGTH + 2)]
    for i, (before, after) in enumerate(zip(source, image)):
        if before != after and not any(a <= BASE + i < b for a, b in regions):
            raise ValueError(f"Unreviewed byte changed: {BASE + i:#x}")
    image = bytes(image)
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("MkI payload/container round trip changed")
    sections = [{k: len(v) if k == "data" else v for k, v in c.items()}
                for c in compact.chunks + repair.chunks]
    free = [tuple(int(v, 16) for v in r) for r in manifest["free_ranges"]] + repair.free_ranges
    manifest.update({
        "status": "offline allocation repair on Custom19; not installed or hardware validated",
        "release": LABEL.rstrip(b"\0").decode(), "revision": "allocation1",
        "source_revision": "Custom19", "device_version_label": LABEL.rstrip(b"\0").decode(),
        "app_protocol_version": LABEL.rstrip(b"\0").decode(),
        "input_syx_sha256": SOURCE_SYX_SHA, "input_image_sha256": SOURCE_IMAGE_SHA,
        "output_syx_sha256": sha(syx), "image_sha256": sha(image),
        "changed_bytes_from_custom19": sum(a != b for a, b in zip(source, image)),
        "permitted_allocation_regions": [[hex(a), hex(b)] for a, b in sorted(regions)],
        "allocation_sections": sections,
        "sections": sorted(manifest["sections"] + sections, key=lambda x: x["address"]),
        "symbols": dict(manifest["symbols"], **{k: hex(v) for k, v in {**compact.symbols, **repair.symbols}.items()}),
        "free_ranges": [[hex(a), hex(b)] for a, b in sorted(free)],
        "free_bytes": sum(b - a for a, b in free),
        "capacity_compaction": {"range": list(map(hex, CAPACITY)), "original_bytes": end - start,
            "original_sha256": CAPACITY_SHA, "replacement_bytes": sum(len(c["data"]) for c in compact.chunks),
            "recovered_bytes": sum(b - a for a, b in compact.free_ranges)},
        "unison_repair": {"assembly_unchanged_from_Unison1": True,
            "helper_bytes": sum(len(c["data"]) for c in repair.chunks), "accounting": accounting,
            "scope": "CV-02 stale fallback, CV-03 foreign ownership, CV-04 active-slot accounting; existing onset priorities retained"},
        "ram_layout_change": False, "additional_heap_allocation": 0,
        "allocation_hardware_verified": False, "sorted_voice_option": False,
    })
    return syx, image, manifest
