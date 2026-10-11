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

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from probe_domino_ui_retention import RetentionFixture, DIGEST
from test_domino_ui import ENCODERS
from test_domino_voice_mode import record
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

LEGACY_DIGEST = "54f04a3b2999e24694775251e9c588f4515fc4e7a5711e9a568420311eb829bc"
SERIALIZED = 0x20022000  # Outside the project fixture and CV/undo buffers.


class FirstPlayFixture(RetentionFixture):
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


def check_case(image, legacy_image, sequence, origin, tied):
    m = FirstPlayFixture(image, sequence)
    if origin == "r7_import":
        legacy = FirstPlayFixture(legacy_image, sequence)
        assert legacy.call(0x080340A8, legacy.seq, 0, SERIALIZED, 0)
        assert legacy.read(SERIALIZED, 2) == bytes((6, 9))
        m.write(SERIALIZED, legacy.read(SERIALIZED, 8192))
        assert m.call(0x080340A8, m.seq, SERIALIZED, 0, 4)
    m.flag_writes.clear()
    trigger = (0, 5)
    m.reopen(trigger)
    for _ in range(2):
        m.page_forward(trigger)
    assert m.title().endswith("Motion 3/3") and m.values()[1] == "Off"
    m.word(0x200092C8, 1000)
    if tied:
        m.byte(ENCODERS + 1, 1)
        m.frame((trigger,))
    assert m.values()[1] == ("On" if tied else "Off")
    assert bool(m.u8(m.steps) & 4) == tied
    m.frames(12)
    before = m.read(m.steps, 0x440)
    assert m.u8(0x20006E19) == 0
    m.frames(12, panels=(25,))
    m.frames(12)
    assert m.play_entries and m.start_entries == 1 and m.u8(0x20006E19) == 2
    assert m.read(m.steps, 0x440) == before
    m.arm_first_clock()
    m.tick(1000)
    assert m.midi("midi_on") == [60, 64, 67]
    assert m.gates == [1, 1, 1, 0, 0, 0, 0, 0]
    assert m.u32(m.seq + 0x94) == (0xFFFFFFFF if tied else 1500)
    m.tick(1001)
    assert not m.midi("midi_on") and not m.midi("midi_off")
    m.tick(1501)
    assert m.midi("midi_off") == ([] if tied else [60, 64, 67])
    assert m.gates == ([1, 1, 1, 0, 0, 0, 0, 0] if tied else [0] * 8)
    assert m.read(m.steps, 0x440) == before
    m.reopen(trigger)
    assert m.title().endswith("Motion 3/3")
    assert m.values()[1] == ("On" if tied else "Off")
    m.call(0x08047BC8, m.seq, 0)
    assert m.gates == [0] * 8 and m.read(m.steps, 0x440) == before
    m.reopen(trigger)
    for _ in range(2):
        m.page_forward(trigger)
    assert m.title().endswith("Motion 3/3")
    assert m.values()[1] == ("On" if tied else "Off")
    return {"sequencer": sequence + 1, "pattern_origin": origin,
            "tie_setting": tied, "transport_start_calls": m.start_entries,
            "first_chord": [60, 64, 67],
            "held_past_normal_gate": tied, "stop_releases_all": True,
            "setting_and_original_records_retained": True,
            "flag_writes": m.flag_writes}


def main():
    image = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
    legacy = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r7.bin").read_bytes()
    assert hashlib.sha256(image).hexdigest() == DIGEST
    assert hashlib.sha256(legacy).hexdigest() == LEGACY_DIGEST
    results = []
    for sequence in range(4):
        for origin in ("initialized", "r7_import"):
            for tied in (False, True):
                results.append(check_case(image, legacy, sequence, origin, tied))
    output = ROOT / "analysis/domino-r11-first-play-retention.json"
    report = {"successful": True, "image_sha256": DIGEST,
              "legacy_image_sha256": LEGACY_DIGEST,
              "tool_source": "tools/probe_domino_first_play.py",
              "tool_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "scope": __doc__.strip(), "cases": results,
              "first_edits_tested": sum(case["tie_setting"] for case in results),
              "tie_off_controls": sum(not case["tie_setting"] for case in results),
              "clock_limit": "First deadline and interval are supplied after the real Play handler; no timer interrupt or clock-jitter claim.",
              "lost_tie_reproduced": False}
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: {len(results)} first-edit/Play/clock cases; {output}")


if __name__ == "__main__":
    main()
