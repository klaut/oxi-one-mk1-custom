"""Custom21 resource checks, including actual assignment and load boundaries."""
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP

from benchmark_custom20 import benchmark as base_benchmark
from audit_custom20 import sorted_resources
from probe_playback_transitions import TransitionFixture, SERIALIZED, MAP
from native_mode_qa import NativeModeFixture
from test_domino_ui import PADS
from firmware_machine import SP


def measured(machine, action):
    data = {"instructions":0,"peak_stack_bytes":0}
    def observe(uc,pc,size,user):
        data["instructions"] += 1
        data["peak_stack_bytes"] = max(data["peak_stack_bytes"],SP-uc.reg_read(UC_ARM_REG_SP))
    hook = machine.uc.hook_add(UC_HOOK_CODE,observe)
    try:
        action()
    finally:
        machine.uc.hook_del(hook)
    return data


def transition_pass(image):
    rows = {}
    for side in ("idle","cv","gate","fifteen"):
        m = TransitionFixture(image)
        m.assign([(0,0)]*8)
        m.program((0,),tied=True)
        m.start()
        if side == "idle":
            m.write(PADS,bytes(0x101))
        elif side == "fifteen":
            # Supplied post-scan records measure the bounded handler's maximum
            # buffer workload; this is not a fifteen-key electrical scan claim.
            m.write(PADS,bytes(0x101))
            for column in range(15):
                m.write(PADS+column*16,bytes((column,6,0,0)))
                m.half(PADS+column*16+4,1)
                m.byte(PADS+0xf0+column,column)
            m.byte(PADS+0x100,15)
        else:
            m.write(PADS,bytes(0x101))
            m.write(PADS,bytes((0 if side=="cv" else 8,6,0,0)))
            m.half(PADS+4,1)
            m.byte(PADS+0x100,1)
        rows["assignment_"+side] = measured(m,lambda:m.call(0x08019f68))
        rows["assignment_"+side]["owners"] = (m.read(MAP,8)+m.read(MAP+48,8)).hex()
        if side == "fifteen":
            assert rows["assignment_"+side]["owners"] == (bytes((1,))*15+b"\0").hex()
        rows["assignment_"+side]["output"] = m.snapshot()
    donor = TransitionFixture(image)
    donor.program()
    donor.call(0x080340a8,donor.seq,0,SERIALIZED,0)
    blob = donor.read(SERIALIZED,8192)
    for old_mode in (4,5,6):
        m = NativeModeFixture(image,old_mode)
        m.byte(m.extra+0x2f,10 if old_mode != 6 else 0)
        m.write(m.extra+0x30,bytes((10,))*4)
        m.write(SERIALIZED,blob)
        m.trace.clear()
        rows[f"load_mode_{old_mode}_to_domino"] = measured(m,lambda:m.call(0x080340a8,m.seq,SERIALIZED,m.steps,4))
        rows[f"load_mode_{old_mode}_to_domino"]["midi_releases"] = [e[2] for e in m.trace if e[0]=="midi_off"]
    return rows


def benchmark(image, manifest, parent, *, previous_image=None):
    revision = manifest["revision"]
    result = base_benchmark(image, manifest, candidate_label=revision)
    result["sorted_allocation"] = sorted_resources(image)
    rows = {}
    for label,firmware in (("custom20",parent),(revision,image)):
        a,b = transition_pass(firmware),transition_pass(firmware)
        assert a == b, f"Nonrepeatable {label} transition workload"
        rows[label] = a
    for name,row in rows[revision].items():
        before = rows["custom20"][name]
        assert row["peak_stack_bytes"] <= before["peak_stack_bytes"]+64
        if name.startswith("assignment_"):
            assert row["owners"] == before["owners"]
            if name == "assignment_idle": assert row["output"] == before["output"]
            if name == "assignment_fifteen":
                assert row["output"]["cv_active"] == [0]*8
                assert row["output"]["gate_active"] == [0]*7+[1]
                assert row["output"]["gate_shadow"] == 128
        elif name != "load_mode_6_to_domino":
            assert before["midi_releases"] == [10,10]
            assert row["midi_releases"] == []
    result["transition_workloads"] = {"rows":rows,"identical_fresh_passes":2,
        "additional_stack_bound_bytes":64,"new_persistent_RAM_bytes":0,
        "metric":"Reached instructions and bounded stack depth, not cycles, CPU percentage or physical jitter"}
    if previous_image is not None:
        current = result["sorted_allocation"]
        previous = sorted_resources(previous_image)
        assert sorted_resources(image) == current
        assert sorted_resources(previous_image) == previous
        for old, new in zip(previous["workloads"], current["workloads"], strict=True):
            assert new["peak_stack_bytes"] <= old["peak_stack_bytes"]
            assert new["max_event_instructions"] < old["max_event_instructions"]
            assert sum(new["event_instructions"]) < sum(old["event_instructions"])
        result["custom21_sorted_allocation"] = previous
        result["worker_instructions"] = {}
        for policy in (0, 3):
            # Include the cost of the output boundary even when SORT is idle.
            for label, firmware in (("custom21", previous_image), (revision, image)):
                machine = NativeModeFixture(firmware, 1, 0, policy)
                row = measured(machine, lambda: machine.call(0x08018778))
                result["worker_instructions"][f"{label}_policy_{policy}"] = row
    return result
