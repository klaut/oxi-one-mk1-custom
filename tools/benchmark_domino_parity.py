"""Measure Parity1's bounded instruction/stack work and adopted copy blocks.

Counts are reached Thumb instructions, including fixture boundaries. They are
not cycles, jitter, CPU utilization or a whole-device stack margin.
"""
import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import benchmark_firmware as workloads
from benchmark_optimization import storage_pass, observable
from audit_code_space import compare, references, CopyMachine
from firmware_machine import SP
from probe_unison_release import pinned_images
from probe_domino_extension_memory import probe
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP


def measured_stack(machine, action, sections=()):
    # FirmwareMachine and the older DominoEmulator use different fixture
    # stack tops. Measure the reached interval, not a shared absolute address.
    low, high = [0xFFFFFFFF], [0]
    def observe(uc, pc, size, user):
        sp = uc.reg_read(UC_ARM_REG_SP)
        low[0], high[0] = min(low[0], sp), max(high[0], sp)
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    row = ORIGINAL_MEASURED(machine, action, sections)
    machine.uc.hook_del(hook)
    row["peak_stack_bytes"] = high[0] - low[0]
    return row


ORIGINAL_MEASURED = workloads.measured


def complete_matriceal_copy(image, seed):
    m = CopyMachine(image)
    arena, length = 0x20010000, 0x18000
    m.write(arena, random.Random(seed).randbytes(length))
    seqs = (0x20010000, 0x20011000)
    for i, seq in enumerate(seqs):
        m.write(seq, bytes(0x638))
        m.write(seq, bytes((i, 5)))
        m.word(seq + 4, 0x20014000 + i * 0x2000)
        m.word(seq + 8, 0x20018000 + i * 0x1000)
        m.write(seq + 12, b"\xff" * 8)
        m.byte(seq + 0x273, 1)
    # Execute the complete copy caller, all memcpy calls and both common-
    # parameter functions. Unrelated undo, UI, scale selection and output
    # initialization are supplied boundaries, identical in both images.
    for address in (0x080389D8, 0x08047BC8, 0x08022614, 0x0804B514,
                    0x0804C344, 0x08047AB0, 0x08031044):
        m.stub(address)
    m.call(0x080337A0, *seqs)
    return {"memory": m.read(arena, length), "copy_calls": m.copy_calls,
            "instructions": m.instructions, "peak_stack_bytes": SP - m.minimum_sp}


def benchmark(image, manifest, candidate_label="parity1"):
    images = pinned_images()
    baseline = images["custom_12"]
    original_manifest = json.loads((ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.json").read_text())
    refs = references(baseline)
    copies = compare(baseline, image)
    callers = []
    for seed in (1709, 2741, 4919, 7331):
        old, new = complete_matriceal_copy(baseline, seed), complete_matriceal_copy(image, seed)
        assert old["memory"] == new["memory"]
        assert old["copy_calls"] == new["copy_calls"]
        callers.append({"seed": seed, "entry": "0x080337a0", "compared_arena_bytes": 0x18000,
            "complete_memory_and_copy_call_order_equal": True,
            "custom12_instructions": old["instructions"], f"{candidate_label}_instructions": new["instructions"],
            "custom12_stack_bytes": old["peak_stack_bytes"], f"{candidate_label}_stack_bytes": new["peak_stack_bytes"]})
    results = {}
    with patch.object(workloads, "measured", measured_stack):
        for label, firmware, placement in (("custom12", baseline, original_manifest),
                                             (candidate_label, image, manifest)):
            linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in placement["symbols"].items()})
            sections = list(placement["sections"])
            for block in placement.get("copy_block_compaction", ()):
                sections.append({"address": int(block["range"][0], 16), "data": block["replacement_bytes"],
                                 "section": "compacted_copy_block"})
            passes = []
            for _ in range(2):
                rows = workloads.workload_pass(dict(images, custom_12=firmware), linked, sections)
                rows.update(storage_pass(firmware, sections))
                passes.append(rows)
            assert passes[0] == passes[1], f"Nonrepeatable {label} measurement"
            results[label] = passes[0]
    changes = {}
    for key, old in results["custom12"].items():
        new = results[candidate_label][key]
        assert observable(old) == observable(new), f"Changed default workload output: {key}"
        if key.startswith("custom_12/"):
            changes[key.removeprefix("custom_12/")] = {
                "custom12_instructions": old["instructions"], f"{candidate_label}_instructions": new["instructions"],
                "instruction_delta": new["instructions"] - old["instructions"],
                "default_observable_results_equal": True,
                **({"custom12_stack_bytes": old["peak_stack_bytes"], f"{candidate_label}_stack_bytes": new["peak_stack_bytes"]}
                   if "peak_stack_bytes" in old else {})}
    with tempfile.TemporaryDirectory(prefix="oxi-parity-ram-") as directory:
        path = Path(directory) / "candidate.bin"
        path.write_bytes(image)
        ram = probe(path, hashlib.sha256(image).hexdigest())
    old_ram = probe(ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin", hashlib.sha256(baseline).hexdigest())
    assert ram["buffers"] == old_ram["buffers"]
    return {"successful": True, "metric": "Reached Thumb instructions, not cycles or wall time",
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "workloads_per_image_per_pass": len(results[candidate_label]), "identical_fresh_passes_per_image": 2,
        "default_workload_observables_equal": True,
        "resource_scope": "Default playback, 1/4/15-attack planning, repeat attacks, idle/active output, UI, seven-mode saves; new musical behavior validated separately",
        "copy_block_equivalence": {"cases": len(copies), "results": copies,
            "reference_audit": refs, "complete_matriceal_caller": callers},
        "ram": {"unchanged_allocations": True, "additional_heap_bytes": 0, "bootstrap": ram},
        "flash": {key: manifest[key] for key in ("image_bytes", "syx_bytes", "linked_section_bytes",
            "copy_block_code_bytes", "total_new_code_and_data_bytes", "free_bytes", "free_ranges")},
        "changes": changes, "workloads": results,
        "limits": "Bounded fixtures with supplied clocks, scans, source values and hardware/CRC boundaries. No interrupt/main-loop interleaving, complete boot, physical storage, voltage, gate timing or whole-device stack high-water measurement."}


if __name__ == "__main__":
    from build_domino_parity import OUTPUT
    result = benchmark(OUTPUT.with_suffix(".bin").read_bytes(), json.loads(OUTPUT.with_suffix(".json").read_text()))
    (ROOT / "analysis/domino-parity-benchmark.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("successful", "workloads_per_image_per_pass", "flash")}, indent=2))
