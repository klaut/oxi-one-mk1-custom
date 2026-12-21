# Voices uses a separate copy of the first-clock fixture. The historical
# Custom18 audit pins the original file. Only the Domino write observer
# is optional here because Unicorn changes Poly stores under that observer.
"""Probe r11's first trigger-Tie edit through scanned Play and clock service.

Uses supplied electrical samples and clock values, real pad/button aging,
editor/undo instructions, Play dispatch and the top-level clock/release service.
Checks initialized patterns and real r7 RAM serialization/import, with Tie-Off
controls. Timer/peripheral services, independent modulation/probability,
display, MIDI/GPIO output and hardware CRC boundaries remain substituted.
This is bounded software evidence, not a boot, flash or complete main-loop test.
"""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from probe_domino_ui_retention import RetentionFixture, DIGEST
from test_domino_ui import ENCODERS
from test_domino_voice_mode import record
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

LEGACY_DIGEST = "54f04a3b2999e24694775251e9c588f4515fc4e7a5711e9a568420311eb829bc"
SERIALIZED = 0x20022000  # Outside the project fixture and CV/undo buffers.


class FirstPlayFixture(RetentionFixture):
    watch_domino_flag = True

    def stub(self, address, *args, **kwargs):
        if address == 0x08055C20:
            return  # Execute the original panel press recognizer, including Play.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence):
        super().__init__(image, sequence)
        self.word(0x20006F04, 0x40000C00)  # Timer handle; registers are test RAM.
        self.word(0x20006F88, 0x20020000)  # Supplied empty project/UI state.
        self.stub(0x0801C004)  # Peripheral timer enable.
        for index in range(4):
            seq = 0x10001860 + index * 0x638
            self.byte(seq, index)
            self.byte(seq + 1, 6)
            self.byte(seq + 0x273, 1)
            self.byte(seq + 0x2D5, index != sequence)
            if index != sequence:
                self.call(0x08044148, seq, 0)
        self.write(self.steps, record((0, 4, 7)) * 64)
        self.half(self.seq + 0x44, 1000)
        self.byte(self.seq + 0xF6, 1)
        self.byte(self.seq + 0x260, 1)
        self.write(self.seq + 12, b"\xff" * 8)
        self.word(self.seq + 0x94, 0xFFFFFFFF)
        for address in (0x08025E8C, 0x08060834, 0x08026290):
            self.stub(address)  # Serial flush and unrelated hardware services.
        for address in (0x080433EC, 0x08037500, 0x0803F744, 0x0803F700):
            self.stub(address)  # Independent modulation/held-note arbitration.
        self.stub(0x08036B98, 1)  # Deterministic successful probability.
        self.flag_writes = []
        self.play_entries = 0
        self.start_entries = 0
        if self.watch_domino_flag:
            self.hooks.append(self.uc.hook_add(
                UC_HOOK_MEM_WRITE, self._flag_write,
                begin=self.steps, end=self.steps))
        self.hooks.append(self.uc.hook_add(
            UC_HOOK_CODE, self._play_entry,
            begin=0x0804D338, end=0x0804D338))
        self.hooks.append(self.uc.hook_add(
            UC_HOOK_CODE, self._start_entry,
            begin=0x0802B64C, end=0x0802B64C))

    def _flag_write(self, uc, access, address, size, value, user):
        self.flag_writes.append({"pc": hex(uc.reg_read(UC_ARM_REG_PC)),
                                 "size": size, "value": value & 255})

    def _play_entry(self, uc, address, size, user):
        self.play_entries += 1

    def _start_entry(self, uc, address, size, user):
        self.start_entries += 1

    def arm_first_clock(self):
        # Supply a deterministic external clock interval and first deadline.
        for offset, value in ((0x106, 0), (0x107, 0), (0xE6, 63),
                              (0x258, 1), (0x260, 1)):
            self.byte(self.seq + offset, value)
        self.half(self.seq + 0x44, 1000)
        self.word(self.seq + 0x74, 1000)
        self.byte(0x20000018, 1)

    def tick(self, when):
        self.events.clear()
        self.word(0x200092C8, when)
        self.word(0x2000A108, when)
        self.call(0x0802C7A8, instruction_limit=200000)
