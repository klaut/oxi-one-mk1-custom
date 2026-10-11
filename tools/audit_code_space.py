"""Audit extra code room in pinned Unison1 without writing a firmware image.

Three conservative loop/table prototypes replace duplicated copy setup only
in emulator memory. They preserve every original memcpy call and its order,
including partially overlapping buffers, at the cost of eight stack bytes and
more instructions. This is a bounded equivalence/placement audit, not a new
candidate, a complete caller/concurrency proof, or hardware timing validation.
"""
import hashlib
import json
from pathlib import Path
import random
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_patch import BASE, CAVE, thumb_branch
from build_domino_extended import check_entries
from firmware_machine import FirmwareMachine, REGS, SP
from probe_playback_transitions import pinned_images
from thumb_link import compile_thumb, link
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

BLOCKS = (
    (1, "restore_common_parameters", 0x0802EA14, 0x0802EAF4, 0x0802EA04),
    (2, "capture_common_parameters", 0x0802EB1A, 0x0802EBFA, 0x0802EB08),
    (3, "copy_matriceal_fields", 0x08033FB4, 0x0803406A, None),
)
PATCH_SOURCE = ROOT / "patch/code_space_copy_probe.S"
WRAPPER = 0x08002000  # Emulator-only entry below the application image.
MEMORY_START, MEMORY_LENGTH = 0x20003000, 0x10000
LIVE_REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
             UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
             UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
             UC_ARM_REG_R12, UC_ARM_REG_SP)


def build_prototype(image):
    patched = bytearray(image)
    descriptions = []
    for number, label, start, end, entry in BLOCKS:
        linked = link([(PATCH_SOURCE.name, compile_thumb(PATCH_SOURCE, defines=(f"AUDIT_BLOCK={number}",)))],
                      [(start, end)], externals={"audit_memcpy": 0x08063065, "audit_continue": end | 1})
        if len(linked.chunks) != 1 or linked.chunks[0]["address"] != start:
            raise AssertionError("Audit fragment must start at the original block")
        chunk = linked.chunks[0]["data"]
        patched[start - BASE:end - BASE] = chunk + b"\x00\xbf" * ((end - start - len(chunk)) // 2)
        descriptions.append({"name": label, "range": [hex(start), hex(end)],
            "original_bytes": end - start, "prototype_bytes": len(chunk),
            "recoverable_bytes": end - start - len(chunk),
            "free_range_if_adopted": [hex(start + len(chunk)), hex(end)],
            "original_block_sha256": hashlib.sha256(image[start - BASE:end - BASE]).hexdigest(),
            "prototype_block_sha256": hashlib.sha256(chunk).hexdigest(),
            "full_function_entry": hex(entry) if entry else None})
    return bytes(patched), descriptions


def references(image):
    regions = tuple((s, e) for _, _, s, e, _ in BLOCKS)
    check_entries(image, regions)
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    decoder.detail = True
    decoder.skipdata = True
    instructions = list(decoder.disasm(image[:0x08063264 - BASE], BASE))
    instructions += list(decoder.disasm(image[CAVE - BASE:], CAVE))
    entries = {entry for _, _, _, _, entry in BLOCKS if entry}
    calls, interior_branches = [], []
    for instruction in instructions:
        if not instruction.id or not instruction.mnemonic.startswith(("b", "cb")):
            continue
        for op in instruction.operands:
            if op.type != ARM_OP_IMM:
                continue
            if op.imm in entries:
                calls.append({"from": hex(instruction.address), "to": hex(op.imm)})
            for start, end in regions:
                if start < op.imm < end and not start <= instruction.address < end:
                    interior_branches.append({"from": hex(instruction.address), "to": hex(op.imm)})
    # These two instruction encodings happen to look like flash pointers when
    # read as little-endian data. Pin the exact instruction, and reject the
    # exception if any decoded PC-relative load treats its address as data.
    instruction_values = {
        0x080114F4: ("88ea0208", "eor.w", "r8, r8, r2"),
        0x08029512: ("a8eb0208", "sub.w", "r8, r8, r2"),
    }
    decoded = {ins.address: ins for ins in instructions if ins.id}
    literal_loads = set()
    for ins in decoded.values():
        if ins.mnemonic.startswith("ldr"):
            for op in ins.operands:
                if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC:
                    literal_loads.add(((ins.address + 4) & ~3) + op.mem.disp)
    pointers, instruction_collisions = [], []
    for offset in range(0, len(image) - 3, 2):
        value = struct.unpack_from("<I", image, offset)[0] & ~1
        if any(start < value < end for start, end in regions):
            address = BASE + offset
            ins = decoded.get(address)
            expected = instruction_values.get(address)
            if expected and ins and (ins.bytes.hex(), ins.mnemonic, ins.op_str) == expected and address not in literal_loads:
                instruction_collisions.append({"at": hex(address), "value": hex(value),
                    "actual_instruction": f"{ins.mnemonic} {ins.op_str}",
                    "pc_relative_data_references": 0})
            else:
                pointers.append({"at": hex(address), "value": hex(value)})
    if interior_branches or pointers:
        raise AssertionError((interior_branches, pointers))
    return {"external_direct_branches_into_block_interiors": interior_branches,
            "halfword_aligned_word_values_pointing_into_interiors": pointers,
            "reviewed_instruction_encoding_collisions": instruction_collisions,
            "direct_callers_of_complete_parameter_functions": calls,
            "limits": "Static direct branches and stored absolute values only; not a proof about every computed address or interrupt interleaving"}


class CopyMachine(FirmwareMachine):
    def __init__(self, image):
        super().__init__(image)
        self.instructions = 0
        self.minimum_sp = SP
        self.copy_calls = []
        self.hooks.append(self.uc.hook_add(UC_HOOK_CODE, self._observe))

    def _observe(self, uc, address, size, user):
        self.instructions += 1
        self.minimum_sp = min(self.minimum_sp, uc.reg_read(UC_ARM_REG_SP))
        if address == 0x08063064:
            self.copy_calls.append(tuple(uc.reg_read(r) for r in REGS[:3]))


def compare(image, prototype):
    # Exercise separate, self and partially overlapping caller buffers, both
    # directions, aligned/unaligned pointers and unrelated guard bytes.
    positions = [(0x20004000, 0x20008000), (0x20008000, 0x20004000)]
    positions += [(0x20008000, 0x20008000 + delta) for delta in
                  (-512, -64, -8, -1, 0, 1, 4, 8, 32, 64, 288, 512)]
    rows = []
    for seed in (1709, 2741, 4919, 7331):
        initial = random.Random(seed).randbytes(MEMORY_LENGTH)
        for number, label, start, end, entry in BLOCKS:
            for first, second in positions:
                observations = []
                for firmware in (image, prototype):
                    m = CopyMachine(firmware)
                    m.write(MEMORY_START, initial)
                    if entry is None:
                        # Supply r5/r6 exactly as the original caller does. Stop
                        # at the original continuation, before the common tail.
                        m.write(WRAPPER, bytes.fromhex("05460e46") + thumb_branch(WRAPPER + 4, start))
                        m.call(WRAPPER, first, second, stop_at=end)
                    else:
                        m.call(entry, first, second)
                    observations.append({"memory": m.read(MEMORY_START, MEMORY_LENGTH),
                        "registers": tuple(m.uc.reg_read(r) for r in LIVE_REGS),
                        "copy_calls": m.copy_calls, "instructions": m.instructions,
                        "stack": SP - m.minimum_sp})
                old, new = observations
                for key in ("memory", "registers", "copy_calls"):
                    if old[key] != new[key]:
                        raise AssertionError((label, seed, hex(first), hex(second), key))
                rows.append({"block": label, "seed": seed,
                    "first_argument": hex(first), "second_argument": hex(second),
                    "copy_calls": len(old["copy_calls"]), "bytes_per_call": [c[2] for c in old["copy_calls"]],
                    "original_instructions": old["instructions"], "prototype_instructions": new["instructions"],
                    "original_peak_stack": old["stack"], "prototype_peak_stack": new["stack"]})
    return rows


def main():
    image = pinned_images()["unison1"]
    manifest = json.loads((ROOT / "firmware/experimental/oxi_one_6_0_8_unison_1.json").read_text())
    if manifest["image_sha256"] != hashlib.sha256(image).hexdigest():
        raise ValueError("Changed Unison1 manifest")
    free = [tuple(int(v, 16) for v in pair) for pair in manifest["free_ranges"]]
    current_free = sum(b - a for a, b in free)
    if current_free != manifest["free_bytes"] or current_free != 48:
        raise ValueError("Changed free-space accounting")
    # New audit regions must not overlap any existing extension/repair or free slot.
    for _, _, start, end, _ in BLOCKS:
        for section in manifest["sections"]:
            if start < section["address"] + section["data"] and section["address"] < end:
                raise ValueError("Copy audit overlaps existing linked content")
        if any(start < b and a < end for a, b in free):
            raise ValueError("Copy audit double-counts an existing free region")
    refs = references(image)
    prototype, blocks = build_prototype(image)
    results = compare(image, prototype)
    savings = sum(b["recoverable_bytes"] for b in blocks)
    report = {"audit_completed": True, "firmware_image_written": False,
        "source_image_sha256": hashlib.sha256(image).hexdigest(),
        "emulator_only_prototype_sha256": hashlib.sha256(prototype).hexdigest(),
        "scope": __doc__.strip(),
        "sources": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (Path(__file__), PATCH_SOURCE)},
        "current": {"audited_free_bytes": current_free,
                    "halfword_aligned_usable_bytes": sum(max(0, b - ((a + 1) & ~1)) for a, b in free),
                    "largest_free_range_bytes": max(b - a for a, b in free),
                    "free_ranges": manifest["free_ranges"]},
        "demonstrated_prototype": {"blocks": blocks, "additional_bytes": savings,
            "potential_total_free_bytes": current_free + savings,
            "largest_new_free_range_bytes": max(b["recoverable_bytes"] for b in blocks),
            "extra_persistent_ram": 0, "peak_stack_change_bytes": sorted(set(r["prototype_peak_stack"] - r["original_peak_stack"] for r in results)),
            "instruction_change_by_block": {label: sorted(set(r["prototype_instructions"] - r["original_instructions"] for r in results if r["block"] == label))
                for _, label, _, _, _ in BLOCKS},
            "status": "Measured audit prototype; space is not reclaimed in saved Unison1"},
        "reference_audit": refs, "equivalence_cases": len(results), "cases": results,
        "comparisons": ["entire 64 KiB supplied data arena including guards/source/destination",
                        "r0-r12 and SP at original continuation/return", "every actual memcpy argument triple in order"],
        "not_compared": ["dead condition flags after last call", "dead LR inside Matriceal caller whose outer frame owns return",
                         "unused stack bytes below returned SP"],
        "before_adoption": ["Integrate exact image/block guards into a separate candidate builder",
                            "Re-run complete playback/editor/storage/identity regressions with the prototype adopted",
                            "Validate complete Matriceal-copy caller and interrupt/stack margin",
                            "Plan linker placement for the intended feature; total bytes are not one continuous slot"],
        "notes_only_paste": "Potential room is near the previous 0.5 KiB lower estimate, not the 1.5 KiB upper estimate; neither size nor placement of a finished feature is established"}
    destination = ROOT / "analysis/code-space-audit.json"
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"equivalence_cases": len(results), "current_free_bytes": current_free,
                      "demonstrated_additional_bytes": savings,
                      "potential_total": current_free + savings,
                      "blocks": blocks, "report": str(destination)}, indent=2))


if __name__ == "__main__":
    main()
