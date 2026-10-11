"""Validate the equivalent legacy Poly and Multitrack copy loops used for LEG code room.

The original memcpy call boundaries and ordered byte transfers are preserved.
Compare the entire supplied arena, call arguments and all general registers at
the native continuation after its next unchanged single-argument helper call.
No filesystem storage or device is accessed by the emulated loader fragment.
"""
import hashlib
import random
import struct

from audit_code_space import CopyMachine, LIVE_REGS, WRAPPER
from build_domino_extended import LEGATO_COPY_BLOCKS, check_entries
from build_domino_patch import BASE, thumb_branch
from firmware_machine import SP

def reference_audit(image, block):
    _, START, END, EXPECTED = block
    assert hashlib.sha256(image[START-BASE:END-BASE]).hexdigest() == EXPECTED
    check_entries(image, ((START, END),))
    pointers = []
    for offset in range(0, len(image)-3, 2):
        value = struct.unpack_from("<I", image, offset)[0] & ~1
        if START < value < END:
            pointers.append({"at": hex(BASE+offset), "value": hex(value)})
    assert not pointers, pointers
    return {"range": [hex(START), hex(END)], "original_sha256": EXPECTED,
            "external_direct_branches_to_interior": 0,
            "halfword_aligned_absolute_interior_references": pointers,
            "entry": ("The unchanged Poly legacy-record loop branches to the block start." if block[0] == 4
                      else "The unchanged Multitrack version branch enters with r2=8 at the block start."),
            "continuation": hex(0x08035728 if block[0] == 4 else END),
            "scratch_liveness": ("Poly: 0x0804089c overwrites r1-r3 before reading them; r0 is supplied by the unchanged continuation. r4 becomes destination-7; r5-r12 and SP are preserved." if block[0] == 4 else "Multitrack: r0-r3 retain the final memcpy values; r4-r12 and SP are preserved. Only dead comparison flags differ."),
            "limits": "Direct-branch and stored-address audit, not all possible computed jumps."}


def compare_block(original, candidate, block):
    direction, START, END, _ = block
    audit = reference_audit(original, block)
    continuation = 0x08035728 if direction == 4 else END
    arena, length, source = 0x20004000, 0x22000, 0x20008000
    offsets = (0, 5, 55, 0xFFCD, 0xFFD0, 0xFFF9, 0xFFFF)
    deltas = (-128, -7, -1, 0, 1, 7, 49, 512)
    rows = []
    # Multitrack's preceding native instruction loads r2=8 before the version
    # branch. Supply that actual entry state after moving the offset to r10.
    setup = bytes.fromhex("06468a469046" if direction == 4 else "04460d4692460822")
    wrapper = setup + thumb_branch(WRAPPER+len(setup), START)
    for seed in (1709, 2741, 4919, 7331):
        data = random.Random(seed).randbytes(length)
        for offset in offsets:
            for delta in deltas:
                destination = source + offset + delta
                observations = []
                for image in (original, candidate):
                    m = CopyMachine(image)
                    m.write(arena, data)
                    m.write(WRAPPER, wrapper)
                    m.call(WRAPPER, source, destination, offset,
                           stop_at=continuation, check_abi=False)
                    observations.append({"memory": m.read(arena, length),
                        "registers": tuple(m.uc.reg_read(r) for r in LIVE_REGS),
                        "copy_calls": m.copy_calls, "instructions": m.instructions,
                        "stack": SP-m.minimum_sp})
                old, new = observations
                for key in ("memory", "registers", "copy_calls"):
                    assert old[key] == new[key], (seed, offset, delta, key)
                assert len(old["copy_calls"]) == (7 if direction == 4 else 4)
                assert [c[2] for c in old["copy_calls"]] == ([7]*7 if direction == 4 else [8]*4)
                rows.append({"seed": seed, "source_offset": offset,
                    "destination_relative_to_first_source": delta,
                    "original_instructions": old["instructions"],
                    "candidate_instructions": new["instructions"],
                    "original_stack_bytes": old["stack"], "candidate_stack_bytes": new["stack"]})
    return {"successful": True, "cases": len(rows), "compared_arena_bytes_per_case": length,
            "original_image_sha256": hashlib.sha256(original).hexdigest(),
            "candidate_image_sha256": hashlib.sha256(candidate).hexdigest(),
            "reference_audit": audit, "results": rows,
            "includes": ["separate and partially overlapping buffers", "unaligned pointers",
                         "16-bit source offset wrapping", "all original memcpy arguments in order",
                         "entire supplied memory including guard bytes", "r0-r12 and SP at native continuation"],
            "temporary_stack_change_bytes": sorted(set(r["candidate_stack_bytes"]-r["original_stack_bytes"] for r in rows)),
            "physical_stack_margin_verified": False}


def compare_copy(original, candidate):
    reports = [compare_block(original, candidate, block) for block in LEGATO_COPY_BLOCKS]
    return {"successful": all(r["successful"] for r in reports),
            "cases": sum(r["cases"] for r in reports), "blocks": reports,
            "additional_persistent_ram": 0, "physical_stack_margin_verified": False}
