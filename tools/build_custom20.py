"""Build Custom20's Unison repair and SORT option from pinned MkI Custom19.

No hardware discovery, communication, installation, or publishing. Only the
integrated audit may package this firmware after all required checks pass.
"""
from build_voice_sort import build_compact, SOURCE, ROOT, BASE
from build_allocation_repair import sha, SOURCE_SYX_SHA, SOURCE_IMAGE_SHA
from build_custom_release import LABEL_ADDRESS, LABEL_CAPACITY, PROTOCOL_LENGTH
from oxi_syx import Firmware

OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_20.syx"
LABEL = b"6.0.8-custom.20\0"
DATE = b"Oct 10 2026\0"


def build_custom20(original):
    _, image, manifest = build_compact(original, sorted_option=True)
    result = bytearray(image)
    result[LABEL_ADDRESS-BASE:LABEL_ADDRESS-BASE+LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY,b"\0")
    result[PROTOCOL_LENGTH-BASE] = len(LABEL)
    image = bytes(result)
    syx = Firmware("mki",image).encode()
    source = Firmware.parse(original,"mki").image
    if len(syx) != len(original) or Firmware.parse(syx,"mki").image != image:
        raise ValueError("MkI size or container round trip changed")
    intervals = sorted((s["address"],s["address"]+s["data"]) for s in manifest["sections"])
    if any(end > start for (_,end),(start,_) in zip(intervals,intervals[1:])):
        raise ValueError("Linked sections overlap")
    free = [tuple(int(x,16) for x in r) for r in manifest["free_ranges"]]
    if any(a < d and c < b for a,b in free for c,d in intervals):
        raise ValueError("Reported free space contains a linked section")
    import json
    previous = json.loads(SOURCE.with_suffix(".json").read_text())
    for s in previous["sections"]:
        offset,size = s["address"]-BASE,s["data"]
        if image[offset:offset+size] != source[offset:offset+size]:
            raise ValueError(f"Existing Domino section changed: {s['section']}")
    manifest.update({
        "status":"offline Custom20 candidate; installation and physical allocation/CV/Gate checks pending",
        "release":LABEL.rstrip(b"\0").decode(),"revision":"custom20",
        "source_revision":"Custom19",
        "device_version_label":LABEL.rstrip(b"\0").decode(),
        "app_protocol_version":LABEL.rstrip(b"\0").decode(),
        "input_syx_sha256":SOURCE_SYX_SHA,"input_image_sha256":SOURCE_IMAGE_SHA,
        "image_sha256":sha(image),"output_syx_sha256":sha(syx),
        "changed_bytes_from_custom19":sum(a!=b for a,b in zip(source,image)),
        "linked_section_bytes":sum(s["data"] for s in manifest["sections"]),
        "allocation_sections":[s for s in manifest["sections"] if s not in previous["sections"]],
        "sorted_voice_option":True,
        "sorted_voice_contract":{
            "label":"SORT","value":3,"modes":["Poly","Chord"],
            "ordering":"Lowest held pitch is Voice 1; subsequent voices ascend by pitch",
            "held_pitch_limit":8,"overflow":"Keep the eight lowest pitches; displaced higher pitches are forgotten",
            "duplicate_note_policy":"Repeated attack updates the existing pitch; first release releases it",
            "restoration":"Higher held pitches return when a lower pitch is released",
            "attributes":"Each retained note keeps its velocity, gate length and glide when reassigned",
            "unused_ranks":"CV releases and gate closes; ALL stays active while a note is held",
            "velocity_ALL_gate":"Uses the lowest held note's velocity",
            "setting_transition":"Entering or leaving SORT stops all four sequencers and resets allocator records",
            "assignment_changes":"Use a stopped boundary, as in the existing assignment workflow",
            "RAM":"Reuses the two existing allocator records per sequencer; no new allocation",
        },
        "scope":previous["scope"]+"; active-only Unison release/accounting repair; optional ascending Poly/Chord CV/Gate ranks",
        "ram_layout_change":False,"additional_heap_allocation":0,
        "installed":False,"hardware_verified":False,
    })
    manifest["total_new_code_and_data_bytes"] = manifest["linked_section_bytes"] + manifest["copy_block_code_bytes"]
    return syx,image,manifest


def build_from_official(original):
    from build_custom19 import build_from_official as build19
    syx,_,_ = build19(original)
    return build_custom20(syx)
