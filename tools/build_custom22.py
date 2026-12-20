"""Build Custom22 from an exact MkI Custom21 rebuild."""
import json

from build_custom21 import (BASE, OUTPUT as SOURCE, apply_allocation, link_allocation,
                            merge_ranges, sha)
from build_custom_release import DATE_ADDRESS, LABEL_ADDRESS, LABEL_CAPACITY
from oxi_syx import Firmware

SOURCE_SYX_SHA = "88e0d41ed04d930e16d5c630a8c8e97ea64b0531b031955eb541b922ce1c3905"
SOURCE_IMAGE_SHA = "d929aeb4e7c46b5863539d498d4c1ed6f8924052cb7905ccc9222e47a1488a90"
SOURCE_MANIFEST_SHA = "ec1433d5170ab67d738983f8864731bf810b6355bb5a8b869010c24393bc6a10"
LABEL = b"6.0.8-custom.22\0"
DATE = b"Dec 20 2026\0"
# The output worker's prologue and the paths from indexed CV to gate output.
BOUNDARIES = (
    (0x08018778, "2de9f04f", "sort_output_boundary"),
    (0x08019638, "00254646", "sort_after_cv_on"),
    (0x08019012, "002603e0", "sort_after_cv_off"),
)


def build_custom22(original):
    if sha(original) != SOURCE_SYX_SHA:
        raise ValueError("Custom22 requires the pinned, unmodified Custom21 MkI package")
    source = Firmware.parse(original, "mki").image
    previous = SOURCE.with_suffix(".json").read_bytes()
    if sha(source) != SOURCE_IMAGE_SHA or sha(previous) != SOURCE_MANIFEST_SHA:
        raise ValueError("Custom21 image or allocation manifest changed")
    manifest = json.loads(previous)
    # Derive placement only from the pinned, rebuilt parent. No new flash holes.
    ranges = merge_ranges(
        [(s["address"], s["address"] + s["data"]) for s in manifest["allocation_sections"]]
        + [tuple(int(v, 16) for v in r) for r in manifest["free_ranges"]])
    result, hooks = link_allocation(
        ranges, slots="custom22_slots.c", sort_sources=("custom22_sort.S",), defines=("STABLE_SORT",),
        extra_externals={"output_continue": 0x0801877d, "indexed_gate_on": 0x0801963d,
                         "indexed_gate_off": 0x0801901f})
    for address, expected, name in BOUNDARIES:
        if source[address-BASE:address-BASE+4] != bytes.fromhex(expected):
            raise ValueError(f"Unexpected native entry at {address:#x}")
        hooks.append((address, name))
    image = apply_allocation(source, ranges, result, hooks)
    if len(LABEL) != LABEL_CAPACITY or len(DATE) != 12:
        raise ValueError("Identity must fit the existing version and date fields")
    image[LABEL_ADDRESS-BASE:LABEL_ADDRESS-BASE+LABEL_CAPACITY] = LABEL
    image[DATE_ADDRESS-BASE:DATE_ADDRESS-BASE+len(DATE)] = DATE
    allowed = merge_ranges(ranges + [(a, a+4) for a, _ in hooks] +
                           [(LABEL_ADDRESS, LABEL_ADDRESS+LABEL_CAPACITY),
                            (DATE_ADDRESS, DATE_ADDRESS+len(DATE))])
    if any(x != y and not any(a <= BASE+i < b for a, b in allowed)
           for i, (x, y) in enumerate(zip(source, image))):
        raise ValueError("Change outside declared Custom22 regions")
    retained = [s for s in manifest["sections"] if s not in manifest["allocation_sections"]]
    for section in retained:
        start = section["address"] - BASE
        end = start + section["data"]
        if image[start:end] != source[start:end]:
            raise ValueError(f"Existing Domino section changed: {section['section']}")
    sections = [dict(s, data=len(s["data"])) for s in result.chunks]
    image = bytes(image)
    syx = Firmware("mki", image).encode()
    if len(image) != len(source) or len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("MkI size or container round trip changed")
    label = LABEL.rstrip(b"\0").decode()
    manifest.update(
        status="Offline build. See TESTING.md for separate hardware results.", release=label,
        revision="custom22", source_revision="Custom21", device_version_label=label,
        app_protocol_version=label, device_build_date=DATE.rstrip(b"\0").decode(),
        input_image_sha256=SOURCE_IMAGE_SHA, input_syx_sha256=SOURCE_SYX_SHA,
        image_sha256=sha(image), output_syx_sha256=sha(syx),
        changed_bytes_from_custom21=sum(a != b for a, b in zip(source, image)),
        sections=sorted(retained + sections, key=lambda s: s["address"]),
        allocation_sections=sections, free_ranges=[list(map(hex, r)) for r in result.free_ranges],
        free_bytes=sum(b-a for a, b in result.free_ranges),
        permitted_custom22_regions=[list(map(hex, r)) for r in allowed],
        sort_hooks=[dict(address=hex(a), expected=e, symbol=n) for a, e, n in BOUNDARIES],
        installed=False, hardware_verified=False)
    # The parent inherits these historical status notes from earlier builds.
    # Its Unison and live reassignment repairs are already part of Custom21.
    manifest.pop("unmerged_repairs", None)
    manifest.pop("start_clock_hardware_acceptance", None)
    manifest["symbols"].update({k: hex(v) for k, v in result.symbols.items()})
    manifest["linked_section_bytes"] = sum(s["data"] for s in manifest["sections"])
    manifest["total_new_code_and_data_bytes"] = manifest["linked_section_bytes"] + manifest["copy_block_code_bytes"]
    manifest["capacity_compaction"].update(
        current_body=hex(result.symbols["voice_capacity"] & ~1),
        placement="Repacked. Preserve shared SORT records on a capacity change.")
    manifest["scope"] += ". Stable SORT voices for Poly/Chord and live capacity changes."
    manifest["sorted_voice_contract"].update(
        ordering="Ascending first group until output worker or first release, then lowest free voice",
        overflow="Keep the first eight distinct held pitches. Ignore the ninth until it is played again.",
        restoration="Fill a released routed voice with the lowest waiting pitch beyond both capacities.",
        setting_transition="Entering or leaving SORT releases notes on all four sequencers and resets voice allocation.",
        assignment_changes="Release changed owners and retain the paired ledger on capacity changes.",
        grouping="High bit of the gate count marks the initial unsampled group. No extra timer or RAM.")
    return syx, image, manifest


def build_from_official(original):
    from build_custom21 import build_from_official as build21
    return build_custom22(build21(original)[0])
