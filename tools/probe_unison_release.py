"""Offline CV-02 investigation in pinned official MkI and Custom12 images.

Runs the real allocator, release envelope, gate shadow writer, periodic output
worker and sequencer Stop paths. Calibration selection and physical transfers
are substituted. An optional register intervention tests one repair hypothesis;
it never edits firmware bytes or creates an installable image.
"""
from collections import Counter
import hashlib
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from test_voice_allocation import AllocationEmulator
from emulate_domino import REGS, SEQ, EXTRA, STEPS
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

IMAGES = {
    "official_6_0_8": ("firmware/decoded/oxi_one_6_0_8.bin",
        "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
    "custom_12": ("firmware/experimental/oxi_one_6_0_8_custom_12.bin",
        "2fbc141e40b2a7131015c321142efc4f6d1a48ac933066b5005173355c4505f6"),
}
PREFIX = (("on", 60), ("on", 64), ("on", 67), ("on", 72),
          ("off", 67), ("off", 72), ("on", 57), ("on", 69))
FINAL_RELEASES = (60, 64, 57, 69)
ALLOCATORS = (0x2000983C, 0x20009884)


def pinned_images():
    result = {}
    for name, (relative, expected) in IMAGES.items():
        data = (ROOT / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected input image: {relative}")
        result[name] = data
    return result


class UnisonMachine(AllocationEmulator):
    def __init__(self, image, mode, allocation, *, sequence=0,
                 voices=(0, 1, 2, 3), active_fallback=False):
        self.active_fallback = active_fallback
        self.instructions = 0
        self.interventions = 0
        self.fallbacks = []
        self.boundaries = Counter()
        self.transfer_bytes = []
        self.sequence = sequence
        self.output_count = len(voices)
        super().__init__(image, mode, allocation, sequence=sequence, voices=voices)
        self.gate_shadow = self.read_word(0x08016A94)

    def read(self, address, count):
        return bytes(self.uc.mem_read(address, count))

    def _hook(self, uc, address, size, user):
        self.instructions += 1
        args = tuple(uc.reg_read(r) for r in REGS)
        if address in (0x0801936E, 0x08019492):
            # Both stock paths select order[active_count], without checking
            # whether that slot's note is still marked active (bit 7).
            base_reg, index_reg = ((UC_ARM_REG_R0, UC_ARM_REG_R2)
                                   if address == 0x0801936E else
                                   (UC_ARM_REG_R2, UC_ARM_REG_R1))
            base = uc.reg_read(base_reg)
            expected = ALLOCATORS[address == 0x08019492] + self.sequence * 18
            if base != expected:
                raise AssertionError(f"Unexpected fallback record {base:#x}")
            index = uc.reg_read(index_reg) - base
            record = self.read(base, 18)
            slot = record[8 + index]
            observation = {"path": "cv" if address == 0x0801936E else "gate",
                "pc": hex(address), "active_count": record[17],
                "order": list(record[8:16]), "selected_slot": slot,
                "selected_note": record[slot] & 127,
                "selected_active": bool(record[slot] & 128)}
            if self.active_fallback:
                selected = next((i for i, s in enumerate(record[8:16])
                                 if record[s] & 128), None)
                if selected is None:
                    raise AssertionError("Positive count with no active fallback")
                uc.reg_write(index_reg, base + selected)
                observation["hypothesis_slot"] = record[8 + selected]
                observation["hypothesis_note"] = record[record[8 + selected]] & 127
                self.interventions += 1
            self.fallbacks.append(observation)
        if address == 0x080169B8:
            self.boundaries["real_envelope_release"] += 1
            return  # Execute the actual float math and state release.
        if address == 0x08016A44:
            self.boundaries["real_gate_shadow_write"] += 1
            self.events.append(("gate", *args[:3]))
            self.gates[args[1]] = args[0] ^ (args[2] == 1)
            return  # Execute the actual RAM bitmask update.
        if address in (0x08025FC0, 0x0801F1D4, 0x08022F94):
            labels = {0x08025FC0: "calibration_selection_off",
                      0x0801F1D4: "physical_dac_transfer",
                      0x08022F94: "physical_gate_transfer"}
            self.boundaries[labels[address]] += 1
            if address == 0x08022F94:
                self.transfer_bytes.append(self.read(args[0], 1)[0])
            self._ret(0)
            return
        if address == 0x08029910:
            return  # Execute live-note cleanup when reached by Stop.
        super()._hook(uc, address, size, user)

    def snapshot(self):
        allocators = []
        for address in ALLOCATORS:
            record = self.read(address + self.sequence * 18, 18)
            allocators.append({"slots": list(record[:8]),
                "order": list(record[8:16]), "capacity": record[16],
                "active_count": record[17],
                "active_notes": [n & 127 for n in record[:8] if n & 128]})
        return {"cv_notes": self.pitches()[:self.output_count],
            "cv_active": [self.read(0x10000000 + port * 108 + 22, 1)[0]
                          for port in range(self.output_count)],
            "gate_shadow": self.read(self.gate_shadow, 1)[0],
            "gate_notes": [struct.unpack("<h", self.read(0x10000362 + port * 4, 2))[0]
                           for port in range(self.output_count)],
            "gate_active": [self.read(0x10000360 + port * 4, 1)[0]
                            for port in range(self.output_count)],
            "allocators": allocators}

    def output_ticks(self, count):
        before = self.instructions
        for _ in range(count):
            self.call(0x08018778)
        return self.instructions - before

    def release_prefix(self, transpose=0):
        for action, note in PREFIX:
            getattr(self, action)(note + transpose)

    def stop_sequence(self):
        self.call(0x08038EE4, self.seq)


def example_trace(image, *, active_fallback=False):
    machine = UnisonMachine(image, 1, 2, active_fallback=active_fallback)
    trace = []
    for action, note in PREFIX + tuple(("off", n) for n in FINAL_RELEASES):
        getattr(machine, action)(note)
        trace.append({"action": action, "note": note, **machine.snapshot()})
    worker_instructions = machine.output_ticks(128)
    after_worker = machine.snapshot()
    machine.stop_sequence()
    return {"events": trace, "fallbacks": machine.fallbacks,
        "after_128_output_worker_calls": after_worker,
        "output_worker_instructions": worker_instructions,
        "after_sequence_stop": machine.snapshot(),
        "boundaries": dict(machine.boundaries),
        "last_gate_transfer_byte": machine.transfer_bytes[-1] if machine.transfer_bytes else None,
        "register_interventions": machine.interventions}


if __name__ == "__main__":
    import json
    print(json.dumps({name: example_trace(data) for name, data in pinned_images().items()}, indent=2))
