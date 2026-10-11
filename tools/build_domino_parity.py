"""Build a separately labelled MkI Domino parity candidate, entirely offline."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from build_domino_extended import build_extended
from build_custom_release import (BASE, LABEL_ADDRESS, LABEL_CAPACITY, DISPLAY_POINTER,
    ORIGINAL_VERSION, PROTOCOL_POINTER, PROTOCOL_LENGTH, DATE_ADDRESS, ORIGINAL_DATE,
    allowed_regions)
from build_optimized_candidate import BASELINE, BASELINE_SHA256
from domino_repeat_reference import REFERENCE_SHA
from oxi_syx import Firmware

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_1.syx"
LABEL = b"6.0.8-parity.1\0"
DATE = b"Oct 06 2026\0"


def build_parity(original, *, clang="clang", revision=1):
    if revision not in (1, 2, 3, 4, 5, 6, 7, 8):
        raise ValueError("Parity revision must be between 1 and 8")
    label = f"6.0.8-parity.{revision}\0".encode()
    date = b"Oct 10 2026\0" if revision >= 8 else b"Oct 07 2026\0" if revision >= 6 else DATE
    baseline_syx = BASELINE.read_bytes()
    if hashlib.sha256(baseline_syx).hexdigest() != BASELINE_SHA256:
        raise ValueError("Custom12 comparison input changed")
    baseline = Firmware.parse(baseline_syx, "mki").image
    _, source, report = build_extended(original, clang=clang,
        optimization={1: "domino_parity", 2: "domino_repairs", 3: "domino_trigger_c0", 4: "domino_trigger_gate", 5: "domino_start_tempo", 6: "domino_start_clock", 7: "domino_start_clock_update", 8: "domino_legato"}[revision])
    if source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] != b"\x00\xbf" * 8:
        raise ValueError("Reserved parity identity slot is occupied")
    if len(label) > LABEL_CAPACITY or len(b"SW: " + label) > 20 or len(date) != len(ORIGINAL_DATE):
        raise ValueError("Parity identity exceeds a fixed firmware buffer")
    if source[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(ORIGINAL_DATE)] != ORIGINAL_DATE:
        raise ValueError("Pinned build date changed")
    if source[PROTOCOL_LENGTH - BASE:PROTOCOL_LENGTH - BASE + 2] != b"\x06\x23":
        raise ValueError("Pinned version-reply instruction changed")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        if struct.unpack_from("<I", source, address - BASE)[0] != ORIGINAL_VERSION:
            raise ValueError("Pinned identity pointer changed")
    image = bytearray(source)
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = label.ljust(LABEL_CAPACITY, b"\0")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        struct.pack_into("<I", image, address - BASE, LABEL_ADDRESS)
    image[PROTOCOL_LENGTH - BASE] = len(label)
    image[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(date)] = date
    image = bytes(image)
    allowed = [tuple(int(n, 16) for n in row) for row in report["permitted_r8_regions"]]
    allowed.extend(allowed_regions(12))
    for offset, (before, after) in enumerate(zip(baseline, image)):
        if before != after and not any(a <= BASE + offset < b for a, b in allowed):
            raise ValueError(f"Parity changed an unaudited byte: {BASE + offset:#x}")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(baseline_syx) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("Parity changed the MkI container or round trip")
    report["changed_bytes_from_r7_before_identity"] = report.pop("changed_bytes_from_r7")
    linked_bytes = sum(row["data"] for row in report["sections"])
    copy_bytes = sum(row["replacement_bytes"] for row in report["copy_block_compaction"])
    report.update({
        "status": f"offline Domino Parity{revision} candidate; not installed or hardware validated",
        "revision": f"domino-parity{revision}", "source_revision": "Custom12 feature set / Opt1 compaction",
        "comparison_syx_sha256": BASELINE_SHA256,
        "comparison_image_sha256": hashlib.sha256(baseline).hexdigest(),
        "mkii_reference_image_sha256": REFERENCE_SHA,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "device_version_label": label.rstrip(b"\0").decode(),
        "device_build_date": date.rstrip(b"\0").decode(),
        "changed_bytes_from_custom12": sum(a != b for a, b in zip(baseline, image)),
        "changed_image_bytes": sum(a != b for a, b in zip(Firmware.parse(original, "mki").image, image)),
        "linked_section_bytes": linked_bytes, "copy_block_code_bytes": copy_bytes,
        "total_new_code_and_data_bytes": linked_bytes + copy_bytes,
        "permitted_parity_regions": [[hex(a), hex(b)] for a, b in sorted(set(allowed))],
        "ram_layout_change": False, "additional_heap_allocation": 0,
        "scope": "Existing Domino subpage musical semantics aligned with pinned MkII 2.2.10 within MkI routing, voices and modulation limits; separate initial and repeat note ownership within existing buffers",
        "retained_repairs": ["HARMON TIE compares upper sounding notes", "No release of unsounded repeat notes", "MkI logical CV voices 0 through 3"],
        "unmerged_repairs": "Unison1 CV-02/CV-03/CV-04 changes are separate; CV-05 live reassignment remains open",
        "validation_limits": "Bounded instruction execution is not boot, physical timing, flash persistence, voltage or gate verification",
    })
    if revision >= 2:
        report["scope"] = "Reviewed MkII Domino behavior with retained MkI fixes; reject repeated modulation and dropped transpose; preserve independent initial/repeat ownership, MkI routing and storage"
        report["retained_repairs"] += ["Pitch and octave contributions applied once",
            "MIDI transpose retained on repeat root", "Velocity contribution applied once after signed C0 contour"]
    if revision >= 3:
        report["scope"] += "; owner-approved trigger C0 shapes fresh-note velocity and is inherited by nested note repeats"
        report["retained_repairs"] += ["Trigger C0 contributes a signed velocity offset before final clipping; zero remains neutral"]
        report["trigger_c0_decision"] = "Owner approved 6 October 2026: positive C0 strengthens successive trigger repeats, negative C0 softens them; apply the existing curve to each selected note's base velocity"
    if revision >= 4:
        report["scope"] += "; fresh trigger-repeat gates use the actual attack time, including nested note bursts"
        report["retained_repairs"] += ["Fresh trigger-repeat release deadlines are rebased from the primary trigger to the actual attack"]
        report["trigger_gate_repair"] = "Custom13 USB MIDI captures showed immediate middle-repeat releases; the pinned Custom12 comparison and independent attack-relative gate contracts establish the correction"
    if revision >= 5:
        report["scope"] += "; native Domino Start refreshes its tempo/rate interval before preparing the first deadline and repeats"
        report["retained_repairs"] += ["Stopped tempo edits no longer leave the first Domino burst using the previous tempo interval"]
        report["start_tempo_repair"] = "Custom14 USB capture after a stopped 60-to-30 BPM edit exposed stale initial repeat timing; official 6.0.8 and Custom14 native per-sequencer Start retain the old interval in the bounded reproduction"
    if revision >= 6:
        report["scope"] += "; internal master-clock Start makes the new timer period active before enabling the counter"
        report["retained_repairs"] += ["First internal-clock interval uses the current tempo without generating a software update interrupt"]
        report["start_clock_repair"] = "Custom15 USB trials expose one old-tempo clock interval after a stopped tempo edit; native TIM5 setup enables ARR preload and native Start does not transfer the new period before enabling the counter"
    if revision >= 7:
        report["start_clock_repair"] = "Custom16 still fails the physical first-clock interval despite the transient-ARPE model passing. This candidate requests an explicit timer update with URS set and UDIS clear, completes peripheral writes, restores CR1, and calls native Start. The chip-level cause of Custom16's failed transfer is not established."
        report["start_clock_hardware_acceptance"] = "Pending; Custom16's failed capture remains a failed historical result. Model passes are not device acceptance."
    if revision >= 8:
        report["scope"] += "; Domino LEG is selectable and replaces complete chords with new-note-before-old-note release ordering, shared-pitch ownership and CV voice retargeting"
        report["retained_repairs"] += ["Domino LEG follows TIE in the existing Gate editor",
            "LEG compares and transitions every sounding voice, including HARMON and dropped voices"]
        report["legato_decision"] = "Owner requested proper LEG selection and chord handling on 10 October 2026; intentionally repairs the shared MkI/MkII same-root upper-voice limitation rather than preserving it"
    return syx, image, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=ROOT / "firmware/vendor/oxi_one_6_0_8.syx")
    parser.add_argument("--clang", default="clang")
    args = parser.parse_args()
    syx, image, report = build_parity(args.input.read_bytes(), clang=args.clang)
    OUTPUT.write_bytes(syx)
    OUTPUT.with_suffix(".bin").write_bytes(image)
    OUTPUT.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("status", "device_version_label",
        "image_sha256", "output_syx_sha256", "total_new_code_and_data_bytes", "free_bytes")}, indent=2))


if __name__ == "__main__":
    main()
