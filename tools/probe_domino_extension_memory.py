"""Bounded, offline check of the buffers available for a Domino step extension.

Executes the real boot initializer and memset instructions only up to the first
following subsystem call. This establishes buffer allocation, not that a new
layout is safe in every editor, scheduler, copy, undo or persistence path.
Does not discover or communicate with a device.
"""
from pathlib import Path
import hashlib
import json

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

from firmware_machine import FirmwareMachine

ROOT = Path(__file__).resolve().parents[1]
START, STOP = 0x080572F4, 0x08057412
SEQ_BASE, SEQ_STRIDE = 0x10001860, 0x638
STEP_BASES = (0x1000DFCC, 0x1000C0CC, 0x1000A1CC, 0x100082CC)
EXTRA_BASE, STEP_SIZE, EXTRA_SIZE = 0x1000700C, 0x1F00, 0x4B0
IMAGES = (
    ("official-6.0.8", "firmware/decoded/oxi_one_6_0_8.bin",
     "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
    ("r7", "firmware/experimental/oxi_one_6_0_8_domino_cv_r7.bin",
     "54f04a3b2999e24694775251e9c588f4515fc4e7a5711e9a568420311eb829bc"),
)


def probe(path, digest):
    image = path.read_bytes()
    if hashlib.sha256(image).hexdigest() != digest:
        raise ValueError(f"Probe requires the pinned image: {path.name}")
    machine = FirmwareMachine(image)
    machine.write(0x10000000, b"\xa5" * 0x10000)
    calls = []

    def observe_memset(uc, pc, size, user):
        calls.append(tuple(uc.reg_read(r) for r in
                           (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)))

    machine.hooks.append(machine.uc.hook_add(
        UC_HOOK_CODE, observe_memset, begin=0x080630B4, end=0x080630B4))
    machine.call(START, stop_at=STOP)
    buffers = []
    for index, expected_steps in enumerate(STEP_BASES):
        seq = SEQ_BASE + index * SEQ_STRIDE
        expected_extra = EXTRA_BASE + index * EXTRA_SIZE
        assert machine.u32(seq + 4) == expected_steps
        assert machine.u32(seq + 8) == expected_extra
        for address, length in ((expected_steps, STEP_SIZE), (expected_extra, EXTRA_SIZE)):
            assert calls.count((address, 0, length)) == 1
            assert machine.read(address, length) == bytes(length)
        buffers.append({"sequencer": index + 1, "sequence_address": hex(seq),
                        "step_address": hex(expected_steps), "step_allocation_bytes": STEP_SIZE,
                        "domino_record_bytes": 64 * 17,
                        "space_after_domino_records_bytes": STEP_SIZE - 64 * 17,
                        "extra_address": hex(expected_extra), "extra_allocation_bytes": EXTRA_SIZE})
    # These buffers occupy one contiguous region; check both outer boundaries.
    assert machine.u8(EXTRA_BASE - 1) == 0xA5
    assert machine.u8(STEP_BASES[0] + STEP_SIZE) == 0xA5
    assert len(calls) == 13  # one status array, four sequencers, eight buffers
    assert machine.u32(0x2000A150) == SEQ_BASE
    assert not machine.stubs
    return {"image_sha256": digest, "real_memset_calls": len(calls), "buffers": buffers}


def main():
    results = {label: probe(ROOT / path, digest) for label, path, digest in IMAGES}
    assert results["official-6.0.8"]["buffers"] == results["r7"]["buffers"]
    report = {
        "successful": True,
        "scope": "Bounded bootstrap execution with no stubs or device I/O",
        "entry": hex(START), "stop_before": hex(STOP),
        "limits": "Allocation only; not permission to reuse every byte without auditing all consumers",
        "results": results,
    }
    output = ROOT / "analysis/domino-extension-memory.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: both images allocate four {STEP_SIZE}-byte step buffers and four {EXTRA_SIZE}-byte extra buffers")
    print(f"Report: {output}")


if __name__ == "__main__":
    main()
