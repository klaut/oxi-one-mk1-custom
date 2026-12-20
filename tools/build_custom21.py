"""Pinned Custom20 -> Custom21 transition repairs; no hardware I/O.

Only the already recovered allocation regions are repacked. Existing linked
Domino sections retain their exact bytes and addresses; a native load gains a guard.
The assignment UI gains an owner-aware physical-output cleanup wrapper.
"""
import json
from pathlib import Path

from build_allocation_repair import BASE, ROOT, sha, CAPACITY
from build_custom_release import LABEL_ADDRESS, LABEL_CAPACITY, PROTOCOL_LENGTH
from build_domino_patch import thumb_branch
from build_voice_sort import BLOCKS, EXTERNALS
from build_unison_candidate import EXTERNALS as UNISON_EXTERNALS
from oxi_syx import Firmware
from thumb_link import compile_thumb, link

SOURCE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_20.syx"
SOURCE_SYX_SHA = "ddbc1d19efb303b2d193748d880a9378a9485a5bebc417b2010568eeacecf0d5"
SOURCE_IMAGE_SHA = "086c9533dc3352af7c29c931d1876850e0058e72467a80a26408bd9dab6e4a3e"
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_21.syx"
LABEL = b"6.0.8-custom.21\0"
DATE = b"Oct 10 2026\0"


def merge_ranges(ranges):
    result = []
    for a, b in sorted(ranges):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(b, result[-1][1]))
        else:
            result.append((a, b))
    return result


def link_allocation(ranges, *, slots="voice_slots.c", sort_sources=("voice_sorted.c", "voice_sorted_bridges.S"),
                    defines=(), extra_externals=()):
    """Pack the complete allocator so no branch can retain a stale address."""
    objects = [(n, compile_thumb(ROOT / "patch" / n, defines=defines)) for n in
               (slots, "custom21_reset.S", *sort_sources,
                "unison_release.S", "custom21_capacity.S", "custom21_transitions.S")]
    objects += [(f"voice_slot_bridges_{b}.S", compile_thumb(ROOT / "patch/voice_slot_bridges.S",
                defines=(f"BRIDGE={b}",))) for b in (1, 2, 3, 4, 6)]
    externals = dict(EXTERNALS, **UNISON_EXTERNALS)
    externals.update({"native_note_on": 0x08019529, "native_note_off": 0x08018fb9,
        "native_gate": 0x08016a45, "native_indexed_on": 0x08019563,
        "native_indexed_off": 0x08018fd7, "note_off_return": 0x08019081,
        "domino_on_adapter": 0x08078329, "domino_off_adapter": 0x08078349,
        "native_sequence_stop": 0x080316c3, "native_setting": 0x0801627d,
        "native_cv_release": 0x080169b9, "native_assignment_continue": 0x08019f6d})
    externals.update(extra_externals)
    result = link(objects, ranges, externals=externals,
                  small_section_search=1000000, small_section_threshold=256)
    hooks = [(a, symbol) for a, _, _, symbol in BLOCKS if symbol]
    hooks += [(CAPACITY[0], "voice_capacity"), (0x08019554, "voice_sorted_on_bridge"),
              (0x08018fcc, "voice_sorted_off_bridge"), (0x08038ee4, "voice_sorted_stop"),
              (0x08016488, "voice_sorted_setting"), (0x0801936e, "unison_cv_fallback"),
              (0x08019492, "unison_gate_fallback"), (0x08019f68, "custom21_assignment"),
              (0x08034760, "custom21_load_mode")]
    return result, hooks


def apply_allocation(source, ranges, result, hooks):
    image = bytearray(source)
    for a, b in ranges:
        image[a-BASE:b-BASE] = (b"\x00\xbf" * ((b-a+1)//2))[:b-a]
    for chunk in result.chunks:
        a, data = chunk["address"] - BASE, chunk["data"]
        image[a:a+len(data)] = data
    for address, symbol in hooks:
        image[address-BASE:address-BASE+4] = thumb_branch(address, result.symbols[symbol] & ~1,
                                                       link=address == 0x08034760)
    return image


def build_custom21(original):
    if sha(original) != SOURCE_SYX_SHA:
        raise ValueError("Custom21 requires the pinned, unmodified Custom20 MkI package")
    source = Firmware.parse(original, "mki").image
    if sha(source) != SOURCE_IMAGE_SHA:
        raise ValueError("Decoded Custom20 hash changed")
    manifest = json.loads(SOURCE.with_suffix(".json").read_text())
    audit = json.loads((ROOT / "analysis/custom20-validation.json").read_text())
    if (manifest["image_sha256"] != SOURCE_IMAGE_SHA
            or manifest["output_syx_sha256"] != SOURCE_SYX_SHA
            or not audit["successful"] or audit["image_sha256"] != SOURCE_IMAGE_SHA):
        raise ValueError("Matching Custom20 manifest and acceptance are required")
    for name, digest in audit["sources"].items():
        if sha((ROOT / name).read_bytes()) != digest:
            raise ValueError(f"Historical Custom20 source changed: {name}")

    ranges = [(a + (4 if symbol else 0), b) for a, b, _, symbol in BLOCKS]
    ranges += [(CAPACITY[0] + 4, CAPACITY[1]), (0x0801648c, 0x08016494)]
    ranges += [tuple(int(v, 16) for v in r) for r in manifest["free_ranges"]]
    ranges = merge_ranges(ranges)
    result, hooks = link_allocation(ranges)
    for address, expected in ((0x08019f68, "2de9f04f"), (0x08034760, "d6f84434")):
        if source[address-BASE:address-BASE+4] != bytes.fromhex(expected):
            raise ValueError(f"Transition boundary changed at {address:#x}")
    image = apply_allocation(source, ranges, result, hooks)
    image[LABEL_ADDRESS-BASE:LABEL_ADDRESS-BASE+LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    image[PROTOCOL_LENGTH-BASE] = len(LABEL)
    allowed = merge_ranges(ranges + [(a,a+4) for a,_ in hooks] +
                           [(LABEL_ADDRESS,LABEL_ADDRESS+LABEL_CAPACITY), (PROTOCOL_LENGTH,PROTOCOL_LENGTH+1)])
    if any(x != y and not any(a <= BASE+i < b for a,b in allowed)
           for i,(x,y) in enumerate(zip(source,image))):
        raise ValueError("Change outside the declared Custom21 regions")
    previous_allocation = manifest["allocation_sections"]
    retained = [s for s in manifest["sections"] if s not in previous_allocation]
    for s in retained:
        a, size = s["address"]-BASE, s["data"]
        if image[a:a+size] != source[a:a+size]:
            raise ValueError(f"Existing Domino section changed: {s['section']}")
    sections = [{k:len(v) if k == "data" else v for k,v in s.items()} for s in result.chunks]
    image = bytes(image)
    syx = Firmware("mki",image).encode()
    if len(image) != len(source) or len(syx) != len(original) or Firmware.parse(syx,"mki").image != image:
        raise ValueError("MkI size or container round trip changed")
    manifest.update({"status":"offline Custom21 candidate; installation and physical checks pending",
        "release":LABEL.rstrip(b"\0").decode(), "revision":"custom21", "source_revision":"Custom20",
        "device_version_label":LABEL.rstrip(b"\0").decode(), "app_protocol_version":LABEL.rstrip(b"\0").decode(),
        "input_image_sha256":SOURCE_IMAGE_SHA,"input_syx_sha256":SOURCE_SYX_SHA,
        "image_sha256":sha(image),"output_syx_sha256":sha(syx),
        "changed_bytes_from_custom20":sum(x!=y for x,y in zip(source,image)),
        "sections":sorted(retained+sections,key=lambda s:s["address"]), "allocation_sections":sections,
        "free_ranges":[list(map(hex,r)) for r in result.free_ranges],
        "free_bytes":sum(b-a for a,b in result.free_ranges),
        "permitted_custom21_regions":[list(map(hex,r)) for r in allowed],
        "transition_hooks":[{"address":hex(a),"symbol":s,"expected":source[a-BASE:a-BASE+4].hex()}
                            for a,s in hooks[-2:]],
        "ram_layout_change":False,"additional_heap_allocation":0,"installed":False,"hardware_verified":False})
    manifest["symbols"].update({k:hex(v) for k,v in result.symbols.items()})
    manifest["linked_section_bytes"] = sum(s["data"] for s in manifest["sections"])
    manifest["total_new_code_and_data_bytes"] = manifest["linked_section_bytes"] + manifest["copy_block_code_bytes"]
    manifest["capacity_compaction"].update({"current_body":hex(result.symbols["voice_capacity"] & ~1),
        "placement":"Equivalent compact Thumb implementation, globally packed allocation helpers"})
    manifest["transition_repairs"] = {
        "CV05":"The native assignment UI snapshots owners and gate type/polarity, then releases each changed physical output without consulting its replaced owner",
        "disconnected_velocity_gate":"Normalize the disconnected port's idle polarity so a former threshold of 1 cannot reopen it in the output worker",
        "mode_load":"Clear the shared buffer's stale Domino repeat mask during a validated load from another mode, before common formatting or nested Stop can treat it as owned notes",
        "old_Domino_code":"All linked section addresses and bytes retained; one guarded four-byte native prefix-load instruction gains a bridge",
        "new_stack_frame_bytes":56,"new_persistent_RAM_bytes":0,
        "compaction":"Capacity, assignment initialization and startup reset retain their prior RAM and ABI contracts"}
    manifest["scope"] += "; CV-05 live owner-change cleanup and cross-mode unowned-repeat-release repair"
    manifest["sorted_voice_contract"]["assignment_changes"] = "Changed owners release the affected physical CV/Gate outputs"
    return syx,image,manifest


def build_from_official(original):
    from build_custom20 import build_from_official as build20
    syx,_,_ = build20(original)
    return build_custom21(syx)
