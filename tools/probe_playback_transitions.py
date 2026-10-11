"""Bounded playback transitions with real scanned transport and output state.

The scanner/aging, button recognizers, transport, pattern serializer/importer,
repeat queues, allocator, CV envelope math, gate shadow and output worker run
their firmware instructions. Electrical samples, external clock deadlines,
calibration selection, transfers, display and independent modulation retain
explicit substitutes. Pattern files are RAM buffers with a software checksum.
This is not a boot, flash-storage, complete-main-loop or electrical test.
"""
from collections import Counter
from pathlib import Path
import hashlib
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from probe_domino_first_play import FirstPlayFixture, SERIALIZED
from probe_unison_release import ALLOCATORS
from test_domino_live_keyboard import MAP
from test_domino_ui import PADS
from test_domino_voice_mode import record
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

IMAGES = {
    "official": ("firmware/decoded/oxi_one_6_0_8.bin",
        "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
    "custom12": ("firmware/experimental/oxi_one_6_0_8_custom_12.bin",
        "2fbc141e40b2a7131015c321142efc4f6d1a48ac933066b5005173355c4505f6"),
    "unison1": ("firmware/experimental/oxi_one_6_0_8_unison_1.bin",
        "5c91de8a1b189a3109b9f4b4f92ee012bcd08728ef733aa607d47d251bd8311f"),
}


def pinned_images():
    result = {}
    for label, (path, digest) in IMAGES.items():
        data = (ROOT / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Changed {label} input")
        result[label] = data
    return result


class TransitionFixture(FirstPlayFixture):
    def stub(self, address, *args, **kwargs):
        if address in (0x08055C20, 0x08055AE8, 0x08055BE8,
                       0x08016A44, 0x080169B8):
            return  # Real button recognition, gate bits and CV release math.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence=0, allocation=0):
        super().__init__(image, sequence)
        self.sequence = sequence
        self.trace = []
        self.boundaries = Counter()
        self.gate_shadow = self.u32(0x08016A94)
        self.gate_transfers = []
        self.byte(0x20000030, allocation)
        self.stub(0x08025FC0, name="calibration_selection_off")
        self.stub(0x0801F1D4, name="physical_dac_transfer")
        self.stub(0x08022F94, self._transfer, name="physical_scan_or_gate_transfer")
        for index in range(4):
            for base in ALLOCATORS:
                self.write(base + index * 18,
                           bytes(8) + bytes(range(7, -1, -1)) + bytes((0, 0)))
        self.call(0x08019E2C)
        for address in (0x0802907C, 0x08028FF8):
            kind = "midi_on" if address == 0x0802907C else "midi_off"
            self.stub(address, lambda m, a, kind=kind: m.trace.append((kind, *a)), name=kind)
        for address in (0x08016A44, 0x080169B8, 0x0804D6EC, 0x0802B5D8,
                        0x08038EE4, 0x08047BC8, 0x08019F68, 0x08019E2C):
            self.hooks.append(self.uc.hook_add(UC_HOOK_CODE, self._observe,
                                               begin=address, end=address))

    def _observe(self, uc, address, size, user):
        self.boundaries[hex(address)] += 1
        args = tuple(uc.reg_read(r) for r in
                     (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if address == 0x08016A44:
            self.trace.append(("gate", *args))
            self.gates[args[1]] = args[0] ^ (args[2] == 1)

    @staticmethod
    def _transfer(machine, args):
        if args[0] == machine.gate_shadow:
            machine.gate_transfers.append(machine.u8(args[0]))

    def output_ticks(self, count=128):
        for _ in range(count):
            self.call(0x08018778)
        if count:
            assert self.gate_transfers[-1] == self.u8(self.gate_shadow)

    def button(self, index, pads=()):
        self.trace.clear()
        self.frames(12, pads, panels=(index,))
        self.frames(12, pads)

    def select(self, index):
        self.sequence = index
        self.seq = 0x10001860 + index * 0x638
        self.steps, self.extra = self.u32(self.seq + 4), self.u32(self.seq + 8)
        self.word(0x2000A150, self.seq)
        self.byte(0x2000706D, index)

    def program(self, notes=(0, 4, 7), *, tied=False, note_repeats=1,
                trigger_repeats=1):
        self.write(self.steps, record(notes) * 64)
        for i in range(64):
            if tied:
                self.byte(self.steps + i * 17, self.u8(self.steps + i * 17) | 4)
            self.byte(self.steps + 0x440 + i * 16, note_repeats)
            self.byte(self.steps + 0x441 + i * 16, trigger_repeats)

    def start(self):
        self.button(25)
        assert self.u8(0x20006E19) == 2
        self.arm_first_clock()
        self.tick(1000)

    def snapshot(self):
        return {
            "transport": self.u8(0x20006E19),
            "cv_active": [self.u8(0x10000000 + p * 108 + 22) for p in range(8)],
            "cv_notes": self.pitches(),
            "gate_active": [self.u8(0x10000360 + p * 4) for p in range(8)],
            "gate_notes": [struct.unpack("<h", self.read(0x10000362 + p * 4, 2))[0]
                           for p in range(8)],
            "gate_shadow": self.u8(self.gate_shadow),
            "queues": [list(self.read(self.extra + 0x40 + lane * 180, 2))
                       for lane in range(2)],
            "allocators": [list(self.read(base + self.sequence * 18, 18))
                           for base in ALLOCATORS],
        }

    def assign(self, cv, gates=None):
        """Initial fixture assignments; live edits use the original UI handler."""
        gates = cv if gates is None else gates
        self.write(MAP, b"\xff" * 96)
        for entries, offsets in ((cv, (0, 8, 16, 24, 32, 40)),
                                 (gates, (48, 56, 64, 72))):
            for port, (owner, voice) in enumerate(entries):
                for offset, value in zip(offsets, (owner, 0, voice, 0, 0, 0)):
                    self.byte(MAP + offset + port, value)
                self.byte(0x10000000 + port * 108 + 0x30, 50)
        self.call(0x08019E2C)

    def assignment_pad(self, column, row):
        """One supplied post-scan pad through the original assignment handler."""
        self.trace.clear()
        self.write(PADS, bytes(0x101))
        self.write(PADS, bytes((column, row, 0, 0)))
        self.half(PADS + 4, 1)
        self.byte(PADS + 0xF0, 0)
        self.byte(PADS + 0x100, 1)
        return self.call(0x08019F68)

    def assignment_scan(self, column, row):
        """Supply the assignment screen, then execute scan through UI return."""
        self.trace.clear()
        self.byte(0x200000F8, 11)  # Existing CV/Gate assignment screen.
        self.frames(12, ((column, row),))
        self.frames(12)
