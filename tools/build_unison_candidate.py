"""Build a separate Unison repair on the exact Opt1 MkI image, offline.

The active-note selectors occupy Opt1's audited 96-byte reserve. An in-place
ownership branch repair leaves the original same-owner paths reachable. This
tool never stages a release, discovers a device or installs firmware.
"""
import argparse
import hashlib
import json
from pathlib import Path

from build_domino_patch import BASE, thumb_branch
from build_domino_extended import check_entries, OPTIMIZED_CODE_RESERVE
from build_custom_release import LABEL_ADDRESS, LABEL_CAPACITY, PROTOCOL_LENGTH
from build_optimized_candidate import LABEL as PARENT_LABEL, OUTPUT as PARENT
from oxi_syx import Firmware
from thumb_link import compile_thumb, link

ROOT = Path(__file__).resolve().parents[1]
PARENT_SHA256 = "534c01278a2e7fa853e494069550a0cf813cd624227abb36425eba667199b6a6"
PARENT_IMAGE_SHA256 = "55ce778ddced49af178b6035be5392efe4f93fa79b125b7d70b94e88deb0582a"
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_unison_1.syx"
LABEL = b"6.0.8-unison.1\0"
HOOKS = (
    (0x0801936E, "127a0afb0733805c", "unison_cv_fallback"),
    (0x08019492, "097a89f80000525c", "unison_gate_fallback"),
)
ACCOUNTING = (
    (1, 0x08019250, "02f07f02"),
    (2, 0x080190CA, "03f07f03"),
    (3, 0x0801927A, "fa540cf110024244"),
    (4, 0x080190F6, "dff828c2"),
    (5, 0x080190FE, "0af110013144e244"),
    (6, 0x0801988C, "94f911508d4201da01356574"),
    (7, 0x08019714, "93f91120aa4201da01325a74"),
)
EXTERNALS = {f"firmware_0x{address:08X}": address for address in
             (0x08019377, 0x08019355, 0x0801949B, 0x080194D7)}


def short_branch(address, target, condition=None):
    delta = target - address - 4
    bits, opcode = (11, 0xE000) if condition is None else (8, 0xD000 | condition << 8)
    if delta & 1 or not -(1 << bits) <= delta < (1 << bits):
        raise ValueError("Unaligned or out-of-range short branch")
    return (opcode | ((delta // 2) & ((1 << bits) - 1))).to_bytes(2, "little")


def build_unison(original, *, clang="clang"):
    if hashlib.sha256(original).hexdigest() != PARENT_SHA256:
        raise ValueError("Unison repair requires the pinned, unmodified Opt1 MkI SysEx")
    source = Firmware.parse(original, "mki").image
    if hashlib.sha256(source).hexdigest() != PARENT_IMAGE_SHA256:
        raise ValueError("Decoded Opt1 image changed")
    parent = json.loads(PARENT.with_suffix(".json").read_text())
    if parent["image_sha256"] != PARENT_IMAGE_SHA256 or parent["free_bytes"] != 142:
        raise ValueError("Opt1 placement manifest changed")
    start, end = OPTIMIZED_CODE_RESERVE
    if source[start - BASE:end - BASE] != b"\x00\xbf" * ((end - start) // 2):
        raise ValueError("Audited Unison repair slot is not empty")
    if source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] != PARENT_LABEL.ljust(LABEL_CAPACITY, b"\0"):
        raise ValueError("Opt1 label reservation changed")
    if source[PROTOCOL_LENGTH - BASE:PROTOCOL_LENGTH - BASE + 2] != bytes((len(PARENT_LABEL), 0x23)):
        raise ValueError("Opt1 version response length changed")
    if len(LABEL) > LABEL_CAPACITY or len(b"SW: " + LABEL) > 20:
        raise ValueError("Unison candidate label exceeds its existing buffers")
    regions = [(address, address + len(bytes.fromhex(expected))) for address, expected, _ in HOOKS]
    regions.append((0x08019338, 0x0801933C))
    regions += [(address, address + len(bytes.fromhex(expected)))
                for _, address, expected in ACCOUNTING]
    check_entries(source, tuple(regions))
    linked = link([("unison_release.S", compile_thumb(ROOT / "patch/unison_release.S", clang=clang))],
                  [OPTIMIZED_CODE_RESERVE], externals=EXTERNALS)
    image = bytearray(source)
    accounting_sections = []
    for fragment, address, expected in ACCOUNTING:
        expected = bytes.fromhex(expected)
        if source[address - BASE:address - BASE + len(expected)] != expected:
            raise ValueError(f"Allocator accounting guard changed at {address:#x}")
        object_bytes = compile_thumb(ROOT / "patch/unison_accounting.S", clang=clang,
                                     defines=(f"FRAGMENT={fragment}",))
        replacement = link([("unison_accounting.S", object_bytes)],
                           [(address, address + len(expected))])
        if replacement.free_ranges or len(replacement.chunks) != 1:
            raise ValueError("Accounting fragment must exactly replace its guarded block")
        chunk = replacement.chunks[0]
        image[address - BASE:address - BASE + len(expected)] = chunk["data"]
        accounting_sections.append({"address": hex(address), "bytes": len(expected),
                                    "fragment": fragment,
                                    "expected": expected.hex(), "replacement": chunk["data"].hex()})
    for address, expected, symbol in HOOKS:
        expected = bytes.fromhex(expected)
        if source[address - BASE:address - BASE + len(expected)] != expected:
            raise ValueError(f"Unison selector guard changed at {address:#x}")
        replacement = thumb_branch(address, linked.symbols[symbol] & ~1)
        replacement += b"\x00\xbf" * ((len(expected) - 4) // 2)
        image[address - BASE:address - BASE + len(expected)] = replacement
    if source[0x08019338 - BASE:0x0801933C - BASE] != bytes.fromhex("00f0db80"):
        raise ValueError("Unison CV ownership branch changed")
    # CMP ip,r3 is the existing owner comparison. Mismatch skips this output;
    # match retains its original voice/pitch checks at 0x080194f2. The original
    # 0x0801933c path stays intact for the same-owner branch back from 0x080194fa.
    image[0x08019338 - BASE:0x0801933C - BASE] = (
        short_branch(0x08019338, 0x080192CE, condition=1) +
        short_branch(0x0801933A, 0x080194F2))
    for chunk in linked.chunks:
        image[chunk["address"] - BASE:chunk["address"] - BASE + len(chunk["data"])] = chunk["data"]
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    image[PROTOCOL_LENGTH - BASE] = len(LABEL)
    regions += [OPTIMIZED_CODE_RESERVE, (LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY),
                (PROTOCOL_LENGTH, PROTOCOL_LENGTH + 2)]
    for offset, (before, after) in enumerate(zip(source, image)):
        if before != after and not any(a <= BASE + offset < b for a, b in regions):
            raise ValueError(f"Unison repair changed an unreviewed byte: {BASE + offset:#x}")
    image = bytes(image)
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("Unison repair changed the MkI container or round trip")
    free = [tuple(int(n, 16) for n in row) for row in parent["free_ranges"]]
    free.remove(OPTIMIZED_CODE_RESERVE)
    free.extend(linked.free_ranges)
    sections = [{key: len(value) if key == "data" else value for key, value in row.items()}
                for row in linked.chunks]
    return syx, image, {
        "status": "offline Unison1 candidate; not installed or hardware validated",
        "model": "mki", "revision": "unison1", "source_revision": "Opt1",
        "input_syx_sha256": PARENT_SHA256, "input_image_sha256": PARENT_IMAGE_SHA256,
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "image_bytes": len(image), "syx_bytes": len(syx),
        "device_version_label": LABEL.rstrip(b"\0").decode(), "device_build_date": "Oct 05 2026",
        "changed_image_bytes_from_opt1": sum(a != b for a, b in zip(source, image)),
        "permitted_regions": [[hex(a), hex(b)] for a, b in sorted(regions)],
        "repair_sections": sections, "repair_bytes": sum(row["data"] for row in sections),
        "in_place_accounting": accounting_sections,
        "sections": sorted(parent["sections"] + sections, key=lambda row: row["address"]),
        "symbols": dict(parent["symbols"], **{key: hex(value) for key, value in linked.symbols.items()}),
        "free_ranges": [[hex(a), hex(b)] for a, b in sorted(free)],
        "free_bytes": sum(b - a for a, b in free),
        "pattern_format": parent["pattern_format"],
        "ram_layout_change": False, "additional_heap_allocation": 0,
        "selection_rule": "Keep the stock recency position (active count) when its slot is active and in range; otherwise scan forward through the remaining recency entries. At most eight entries; otherwise close the affected output through the stock release path.",
        "scope": "Unison active-note fallback for CV and gates; CV owner check; idempotent active-slot accounting in all allocation modes. Existing priority, repeated-attack retrigger and first-release policy, musical controls and storage formats retained.",
        "validation_limits": "Build integrity is not hardware or complete-system validation; see the separate acceptance report",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=PARENT)
    parser.add_argument("--clang", default="clang")
    args = parser.parse_args()
    syx, image, report = build_unison(args.input.read_bytes(), clang=args.clang)
    OUTPUT.write_bytes(syx)
    OUTPUT.with_suffix(".bin").write_bytes(image)
    OUTPUT.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("status", "device_version_label", "image_sha256",
        "output_syx_sha256", "repair_bytes", "free_bytes")}, indent=2))


if __name__ == "__main__":
    main()
