"""Compare Custom12 with the saved Opt1 candidate using identical fresh fixtures.

Reports reached Thumb instructions, byte placement and buffer allocation. No
device timing, CPU utilization or hardware storage performance is inferred.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from benchmark_firmware import workload_pass, measured
from build_optimized_candidate import OUTPUT, BASELINE_SHA256
from oxi_syx import Firmware
from probe_unison_release import pinned_images
from probe_domino_extension_memory import probe
from test_domino_voice_mode import storage_machine
from firmware_machine import SP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP


def storage_pass(image, sections):
    rows = {}
    for mode, name in enumerate(("Mono", "Poly", "Chord", "Multitrack", "Stochastic", "Matriceal", "Domino")):
        machine, seq, steps, extra = storage_machine(image, mode=mode)
        machine.write(steps, bytes(i % 96 for i in range(7936)))
        machine.write(extra, bytes(i % 8 for i in range(1200)))
        machine.write(0x20010000, b"\x5a" * 8192)
        lowest_sp = [SP]

        def observe_stack(uc, pc, size, user):
            lowest_sp[0] = min(lowest_sp[0], uc.reg_read(UC_ARM_REG_SP))

        machine.uc.hook_add(UC_HOOK_CODE, observe_stack)
        length = []
        row = measured(machine, lambda: length.append(machine.call(0x080340A8, seq, steps, 0x20010000, 0)), sections)
        row["peak_stack_bytes"] = SP - lowest_sp[0]
        row["serialized_length"] = length[0]
        row["whole_output_buffer_sha256"] = hashlib.sha256(machine.read(0x20010000, 8192)).hexdigest()
        row["source_state_sha256"] = hashlib.sha256(
            machine.read(seq, 0x638) + machine.read(steps, 7936) + machine.read(extra, 1200)).hexdigest()
        rows[f"custom_12/storage/save_{name}"] = row
    return rows


def observable(row):
    return {key: value for key, value in row.items() if key not in (
        "instructions", "by_linked_section", "per_call_min", "per_call_max", "peak_stack_bytes")}


def main():
    images = pinned_images()
    candidate_syx = OUTPUT.read_bytes()
    candidate = Firmware.parse(candidate_syx, "mki").image
    candidate_manifest = json.loads(OUTPUT.with_suffix(".json").read_text())
    assert hashlib.sha256(candidate_syx).hexdigest() == candidate_manifest["output_syx_sha256"]
    assert hashlib.sha256(candidate).hexdigest() == candidate_manifest["image_sha256"]
    assert candidate == OUTPUT.with_suffix(".bin").read_bytes()
    baseline_manifest = json.loads((ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.json").read_text())
    baseline_report = json.loads((ROOT / "analysis/firmware-efficiency-baseline.json").read_text())
    results = {}
    for name, image, manifest in (("custom12", images["custom_12"], baseline_manifest),
                                   ("opt1", candidate, candidate_manifest)):
        linked = SimpleNamespace(symbols={key: int(value, 16) for key, value in manifest["symbols"].items()})
        fixture_images = dict(images, custom_12=image)
        passes = []
        for _ in range(2):
            rows = workload_pass(fixture_images, linked, manifest["sections"])
            rows.update(storage_pass(image, manifest["sections"]))
            passes.append(rows)
        assert passes[0] == passes[1], f"Nonrepeatable {name} benchmark"
        results[name] = passes[0]
    # The existing baseline is independently recreated before comparison.
    for key, row in baseline_report["workloads"].items():
        assert json.loads(json.dumps(results["custom12"][key])) == row, f"Baseline drift: {key}"
    changes = {}
    for key, before in results["custom12"].items():
        after = results["opt1"][key]
        assert observable(before) == observable(after), f"Changed output or state: {key}"
        if key.startswith("custom_12/"):
            changes[key.removeprefix("custom_12/")] = {
                "custom12_instructions": before["instructions"],
                "opt1_instructions": after["instructions"],
                "delta": after["instructions"] - before["instructions"],
                "percent_change": round((after["instructions"] / before["instructions"] - 1) * 100, 3),
                "observable_outputs_equal": True}
            if "peak_stack_bytes" in before:
                changes[key.removeprefix("custom_12/")].update({
                    "custom12_peak_stack_bytes": before["peak_stack_bytes"],
                    "opt1_peak_stack_bytes": after["peak_stack_bytes"]})
    baseline_sizes = Counter()
    candidate_sizes = Counter()
    for row in baseline_manifest["sections"]: baseline_sizes[row["object"]] += row["data"]
    for row in candidate_manifest["sections"]: candidate_sizes[row["object"]] += row["data"]
    baseline_ram = probe(ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin",
                         hashlib.sha256(images["custom_12"]).hexdigest())
    candidate_ram = probe(OUTPUT.with_suffix(".bin"), candidate_manifest["image_sha256"])
    assert baseline_ram["buffers"] == candidate_ram["buffers"]
    report = {
        "successful": True, "date": "2026-10-05",
        "metric": "Reached Thumb instructions, not cycles or elapsed device time",
        "fresh_passes_per_image": 2, "workloads_per_pass": len(results["custom12"]),
        "original_33_workload_baseline_reproduced_exactly": True,
        "all_observable_outputs_equal": True,
        "custom12_syx_sha256": BASELINE_SHA256,
        "opt1_syx_sha256": candidate_manifest["output_syx_sha256"],
        "opt1_image_sha256": candidate_manifest["image_sha256"],
        "flash": {
            "payload_bytes_unchanged": len(candidate),
            "custom12_linked_sections": sum(baseline_sizes.values()),
            "opt1_linked_sections": sum(candidate_sizes.values()),
            "recovered_bytes": sum(baseline_sizes.values()) - sum(candidate_sizes.values()),
            "custom12_audited_free_bytes": baseline_report["flash"]["audited_free_bytes"],
            "opt1_audited_free_bytes": candidate_manifest["free_bytes"],
            "custom12_largest_free_block": baseline_report["flash"]["largest_audited_free_range"],
            "opt1_largest_free_block": max(int(b, 16) - int(a, 16) for a, b in candidate_manifest["free_ranges"]),
            "opt1_reserved_block": candidate_manifest["contiguous_code_reserve"],
            "changes_by_object": {name: candidate_sizes[name] - size for name, size in baseline_sizes.items()
                                  if candidate_sizes[name] != size},
            "limits": "Only previously audited replacement regions, including the reserved free block; both images use a 16-byte identity slot"},
        "ram": {"allocation_unchanged": True, "recovered_heap_bytes": 0,
                "custom12_boot_buffers": baseline_ram, "opt1_boot_buffers": candidate_ram,
                "copy_records_stack_frame_bytes": {"custom12": 16, "opt1": 24},
                "copy_records_frame_evidence": "Executed function prologues: push {r4-r6,lr} versus push {r4-r8,lr}; no other SP adjustment in either helper",
                "limits": "Save-workload stack peaks are recorded per row; no full-device stack high-water or interrupt concurrency measurement. No new cache or queue state."},
        "storage": {"domino_format": 10, "domino_record_bytes": 2767,
                    "all_seven_mode_save_buffers_identical": True,
                    "limits": "Serialized bytes and instruction work only; CRC/physical flash substituted"},
        "changes": changes, "workloads": results,
        "limits": baseline_report["limits"],
    }
    report["limits"]["measurement"] = "Identical bounded fixtures run twice per image; stub entries are counted. No peripheral latency, interrupt scheduling, wall-clock timing or hardware test."
    (ROOT / "analysis/firmware-optimization-benchmark.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: {report['workloads_per_pass']} workloads per image, two identical passes, matching outputs")
    print(json.dumps(report["flash"], indent=2))
    for key, row in changes.items():
        if row["delta"]:
            print(f"{key}: {row['custom12_instructions']} -> {row['opt1_instructions']} ({row['percent_change']:+.3f}%)")


if __name__ == "__main__":
    main()
