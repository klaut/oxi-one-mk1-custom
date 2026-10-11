"""Custom20 resource checks with an explicit repaired-Unison output contract.

Reuse the historical workload and resource fixtures without changing their
source. Only the known final-release snapshot may differ from Custom12, and
its complete corrected observable state must match the contract below.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import benchmark_domino_parity as prior
from unison_acceptance import RepairMachine

REPAIRED_WORKLOAD = "custom_12/poly_alloc2/final_4_releases"


def compare_observables(key, old, new):
    before, after = prior.observable(old), prior.observable(new)
    if key != REPAIRED_WORKLOAD:
        assert before == after, f"Unexpected workload output change: {key}"
        return True
    original = before["result"]
    assert original["gate_shadow"] == 4
    assert original["cv_notes"] == original["gate_notes"] == [-1,-1,64,-1]
    assert original["cv_active"] == original["gate_active"] == [0,0,1,0]
    expected = deepcopy(before)
    expected["result"].update(cv_notes=[-1]*4, gate_notes=[-1]*4,
        cv_active=[0]*4, gate_active=[0]*4, gate_shadow=0)
    assert after == expected, "Unison final release must clear only the known stale output"
    return False


def benchmark(image, manifest, candidate_label="custom20"):
    images = prior.pinned_images()
    baseline = images["custom_12"]
    original_manifest = json.loads((prior.ROOT/"firmware/experimental/oxi_one_6_0_8_domino_cv_r11.json").read_text())
    refs = prior.references(baseline)
    copies = prior.compare(baseline,image)
    callers = []
    for seed in (1709,2741,4919,7331):
        old,new = prior.complete_matriceal_copy(baseline,seed),prior.complete_matriceal_copy(image,seed)
        assert old["memory"] == new["memory"]
        assert old["copy_calls"] == new["copy_calls"]
        callers.append({"seed":seed,"entry":"0x080337a0","compared_arena_bytes":0x18000,
            "complete_memory_and_copy_call_order_equal":True,
            "custom12_instructions":old["instructions"],f"{candidate_label}_instructions":new["instructions"],
            "custom12_stack_bytes":old["peak_stack_bytes"],f"{candidate_label}_stack_bytes":new["peak_stack_bytes"]})
    results = {}
    with patch.object(prior.workloads,"measured",prior.measured_stack), \
         patch.object(prior.workloads,"UnisonMachine",RepairMachine):
        for label,firmware,placement in (("custom12",baseline,original_manifest),(candidate_label,image,manifest)):
            linked = SimpleNamespace(symbols={k:int(v,16) for k,v in placement["symbols"].items()})
            sections = list(placement["sections"])
            for block in placement.get("copy_block_compaction",()):
                sections.append({"address":int(block["range"][0],16),"data":block["replacement_bytes"],
                                 "section":"compacted_copy_block"})
            passes = []
            for _ in range(2):
                rows = prior.workloads.workload_pass(dict(images,custom_12=firmware),linked,sections)
                rows.update(prior.storage_pass(firmware,sections))
                passes.append(rows)
            assert passes[0] == passes[1], f"Nonrepeatable {label} measurement"
            results[label] = passes[0]
    assert REPAIRED_WORKLOAD in results[candidate_label]
    changes = {}
    for key,old in results["custom12"].items():
        new = results[candidate_label][key]
        equal = compare_observables(key,old,new)
        if key.startswith("custom_12/"):
            changes[key.removeprefix("custom_12/")] = {
                "custom12_instructions":old["instructions"],f"{candidate_label}_instructions":new["instructions"],
                "instruction_delta":new["instructions"]-old["instructions"],
                "observable_outputs_equal":equal,
                **({"custom12_stack_bytes":old["peak_stack_bytes"],f"{candidate_label}_stack_bytes":new["peak_stack_bytes"]}
                   if "peak_stack_bytes" in old else {})}
    with tempfile.TemporaryDirectory(prefix="oxi-custom20-ram-") as directory:
        path = Path(directory)/"candidate.bin"
        path.write_bytes(image)
        ram = prior.probe(path,hashlib.sha256(image).hexdigest())
    old_ram = prior.probe(prior.ROOT/"firmware/experimental/oxi_one_6_0_8_custom_12.bin",hashlib.sha256(baseline).hexdigest())
    assert ram["buffers"] == old_ram["buffers"]
    return {"successful":True,"metric":"Reached Thumb instructions, not cycles or wall time",
        "image_sha256":hashlib.sha256(image).hexdigest(),
        "workloads_per_image_per_pass":len(results[candidate_label]),"identical_fresh_passes_per_image":2,
        "other_workload_observables_equal":True,
        "intentional_output_difference":{ "workload":REPAIRED_WORKLOAD,
            "contract":"All final CV/Gate activity clears; every other observable field remains identical"},
        "resource_scope":"Default playback, 1/4/15-attack planning, repeat attacks, idle/active output, UI, seven-mode saves; SORT measured separately",
        "copy_block_equivalence":{"cases":len(copies),"results":copies,
            "reference_audit":refs,"complete_matriceal_caller":callers},
        "ram":{"unchanged_allocations":True,"additional_heap_bytes":0,"bootstrap":ram},
        "flash":{key:manifest[key] for key in ("image_bytes","syx_bytes","linked_section_bytes",
            "copy_block_code_bytes","total_new_code_and_data_bytes","free_bytes","free_ranges")},
        "changes":changes,"workloads":results,
        "limits":"Bounded fixtures with supplied clocks, scans, source values and hardware/CRC boundaries. No interrupt/main-loop interleaving, complete boot, physical storage, voltage, gate timing or whole-device stack high-water measurement."}
