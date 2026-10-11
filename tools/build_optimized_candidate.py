"""Build the separate Opt1 MkI candidate offline; never stages or installs it.

Preserves the complete r11 feature set and Custom12's identity capacity while
compacting read-only tables and bypassing empty repeat queues. The default
historical builders still produce their original bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from build_domino_extended import build_extended, OPTIMIZED_CODE_RESERVE
from build_custom_release import (BASE, LABEL_ADDRESS, LABEL_CAPACITY, DISPLAY_POINTER,
    ORIGINAL_VERSION, PROTOCOL_POINTER, PROTOCOL_LENGTH, DATE_ADDRESS, ORIGINAL_DATE,
    allowed_regions)
from oxi_syx import Firmware

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_opt_1.syx"
BASELINE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.syx"
BASELINE_SHA256 = "f5d683ec74b26289f458a3be8f88efc9b3bbd103b59cfc99d80db778d84c321f"
LABEL = b"6.0.8-opt.1\0"
DATE = b"Oct 05 2026\0"


def build_optimized(original, *, clang="clang"):
    baseline_syx = BASELINE.read_bytes()
    if hashlib.sha256(baseline_syx).hexdigest() != BASELINE_SHA256:
        raise ValueError("Custom12 comparison input no longer matches its recorded hash")
    baseline = Firmware.parse(baseline_syx, "mki").image
    _, source, report = build_extended(original, clang=clang, optimization="space_idle")
    if source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] != b"\x00\xbf" * 8:
        raise ValueError("Reserved optimization identity slot is occupied")
    if len(LABEL) > LABEL_CAPACITY or len(b"SW: " + LABEL) > 20 or len(DATE) != len(ORIGINAL_DATE):
        raise ValueError("Optimization identity exceeds a fixed firmware buffer")
    if source[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(ORIGINAL_DATE)] != ORIGINAL_DATE:
        raise ValueError("Pinned build date changed")
    if source[PROTOCOL_LENGTH - BASE:PROTOCOL_LENGTH - BASE + 2] != b"\x06\x23":
        raise ValueError("Pinned version-reply instruction changed")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        if struct.unpack_from("<I", source, address - BASE)[0] != ORIGINAL_VERSION:
            raise ValueError("Pinned identity pointer changed")
    image = bytearray(source)
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        struct.pack_into("<I", image, address - BASE, LABEL_ADDRESS)
    image[PROTOCOL_LENGTH - BASE] = len(LABEL)
    image[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(DATE)] = DATE
    image = bytes(image)
    allowed = [tuple(int(n, 16) for n in row) for row in report["permitted_r8_regions"]]
    allowed.extend(allowed_regions(12))
    for offset, (before, after) in enumerate(zip(baseline, image)):
        if before != after and not any(a <= BASE + offset < b for a, b in allowed):
            raise ValueError(f"Optimization changed an unaudited byte: {BASE + offset:#x}")
    start, end = OPTIMIZED_CODE_RESERVE
    if image[start - BASE:end - BASE] != b"\x00\xbf" * ((end - start) // 2):
        raise ValueError("Contiguous optimization reserve contains code or data")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(baseline_syx) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("Optimization changed the MkI container or its round trip")
    report["changed_bytes_from_r7_before_identity"] = report.pop("changed_bytes_from_r7")
    report.update({
        "status": "offline Opt1 candidate; not installed or hardware validated",
        "revision": "opt1", "source_revision": "r11 / Custom12",
        "comparison_syx_sha256": BASELINE_SHA256,
        "comparison_image_sha256": hashlib.sha256(baseline).hexdigest(),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "device_version_label": LABEL.rstrip(b"\0").decode(),
        "device_build_date": DATE.rstrip(b"\0").decode(),
        "changed_bytes_from_custom12": sum(a != b for a, b in zip(baseline, image)),
        "changed_image_bytes": sum(a != b for a, b in zip(Firmware.parse(original, "mki").image, image)),
        "linked_section_bytes": sum(row["data"] for row in report["sections"]),
        "permitted_optimization_regions": [[hex(a), hex(b)] for a, b in sorted(set(allowed))],
        "ram_layout_change": False, "additional_heap_allocation": 0,
        "scope": "Compact storage/editor tables; inline editor target lookup; empty-repeat early return. Complete musical controls and pattern formats retained.",
        "known_unison_bugs": "CV-02 and CV-03 remain; this candidate only prepares code space for their later repair",
        "validation_limits": "Build guards and emulation do not establish physical timing, flash persistence, voltage or gate behavior",
    })
    return syx, image, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=ROOT / "firmware/vendor/oxi_one_6_0_8.syx")
    parser.add_argument("--clang", default="clang")
    args = parser.parse_args()
    syx, image, report = build_optimized(args.input.read_bytes(), clang=args.clang)
    OUTPUT.write_bytes(syx)
    OUTPUT.with_suffix(".bin").write_bytes(image)
    OUTPUT.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("status", "device_version_label", "image_sha256",
        "output_syx_sha256", "linked_section_bytes", "free_bytes", "contiguous_code_reserve")}, indent=2))


if __name__ == "__main__":
    main()
