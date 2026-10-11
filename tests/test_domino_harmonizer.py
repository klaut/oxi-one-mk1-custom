"""Actual MkI scale selection, harmonized playback, and RAM save/load checks.

No MIDI/USB device is opened. Pitch normalization and harmonization execute
real firmware; the playback harness still instruments electrical/MIDI output,
and stubs independent modulation, probability and deadline services.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import build, BASE, CAVE, END
from emulate_domino import DominoEmulator, SEQ, STEPS
from firmware_machine import FirmwareMachine
from oxi_syx import Firmware


def selector_fixture(image, follower=1, leader=0, leader_mode=2, mode=6):
    m = FirmwareMachine(image)
    for i in range(4):
        s = SEQ + i * 0x638
        m.byte(s, i)
        m.byte(s + 1, leader_mode if i == leader else mode if i == follower else 0)
        m.byte(s + 0x273, 1)
        m.byte(s + 0x274, 1)
        m.byte(s + 0x272, 60)
        m.word(s + 4, 0x20020000 + i * 0x4000)
        m.word(s + 8, 0x20014000 + i * 0x800)
    return m, SEQ + follower * 0x638


class HarmonPlayback(DominoEmulator):
    def __init__(self, image, *, follower=1, leader=0, leader_mode=2, notes=(60, 64, 67)):
        super().__init__(image, sequence=follower)
        self.leader = SEQ + leader * 0x638
        self.leader_extra = 0x20014000
        self.leader_mode = leader_mode
        self.byte(self.leader, leader)
        self.byte(self.leader + 1, leader_mode)
        self.word(self.leader + 8, self.leader_extra)
        self.byte(self.leader + 0x272, 60)
        self.byte(self.leader + 0x273, 1)
        self.byte(self.seq + 0x272, 60)
        self.byte(self.seq + 0x273, 0)
        self.byte(self.seq + 0x268, leader)
        self.byte(0x20000018 + 0x2A, 2)
        self.chord(notes)

    def chord(self, notes):
        offset, size = (0x1FF, 8) if self.leader_mode == 2 else (0x24, 7)
        self.write(self.leader_extra + offset, bytes(notes) + bytes(size - len(notes)))

    def _hook(self, uc, address, size, user):
        if address not in (0x08047F5C, 0x0803EC44, 0x0803F000):
            super()._hook(uc, address, size, user)


class DominoHarmonizerTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.original = Firmware.parse(cls.source, "mki").image
        cls.r2_syx, cls.r2, cls.r2_manifest = build(cls.source, revision="r2")
        cls.syx, cls.image, cls.manifest = build(cls.source, revision="r3")
        cls.coverage["revision"] = cls.manifest

    def test_guarded_image_changes_and_previous_build_reproducibility(self):
        self.assertEqual(hashlib.sha256(self.r2_syx).hexdigest(),
                         "cd35b4aa856114f842f80e8204ef5fabd7058276f883e6d0894df099f6e14af0")
        selector_bytes = {a + i for a in (0x0804B544, 0x0804B5DC, 0x0804B876, 0x0804B8AC)
                          for i in range(2)}
        changes = {BASE + i for i, (a, b) in enumerate(zip(self.r2, self.image)) if a != b}
        self.assertLessEqual(changes, selector_bytes | set(range(CAVE, END)))
        self.assertEqual(self.image[CAVE - BASE:0x08078414 - BASE],
                         self.r2[CAVE - BASE:0x08078414 - BASE])
        self.assertEqual(len(self.syx), len(self.source))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        payload_end = CAVE + self.manifest["payload_bytes"]
        self.assertLessEqual(payload_end, END)
        self.assertEqual(self.image[payload_end - BASE:], bytes(END - payload_end))

    def test_original_excludes_domino_but_r3_accepts_all_leader_positions(self):
        cases = 0
        for old in (self.original, self.r2):
            m, s = selector_fixture(old)
            m.call(0x0804B850, s, -1, 1)
            self.assertEqual((m.u8(s + 0x273), m.u8(s + 0x274)), (1, 1))
        for follower in range(4):
            for leader in range(4):
                if follower == leader:
                    continue
                for leader_mode in (1, 2):
                    for confirm in (0, 1):
                        m, s = selector_fixture(self.image, follower, leader, leader_mode)
                        m.byte(0x20000049, confirm)
                        m.call(0x0804B850, s, -1, 1)
                        self.assertEqual(m.u8(s + 0x274), 0)
                        if confirm:
                            self.assertEqual(m.u8(s + 0x273), 1)
                            m.call(0x0804B514, s, 0x21, 1, 1)
                        self.assertEqual(m.u8(s + 0x273), 0)
                        self.assertEqual(m.u8(s + 0x268), leader)
                        cases += 1
        self.coverage["select_and_confirm"] = {"cases": cases, "leaders": ["Poly", "Chord"],
            "actual_instructions": ["encoder scale selector", "confirmation selector", "leader validator"],
            "limits": "Function inputs, not physical encoders or OLED output"}

    def test_no_leader_and_invalid_leader_fallback(self):
        for leader_mode in (0, 3, 4, 5, 6):
            m, s = selector_fixture(self.image, leader_mode=leader_mode)
            m.call(0x0804B850, s, -1, 1)
            self.assertEqual(m.u8(s + 0x273), 1)
            self.assertEqual(m.u8(s + 0x274), 1)
        m, s = selector_fixture(self.image)
        m.call(0x0804B850, s, -1, 1)
        m.byte(SEQ + 1, 0)
        m.call(0x0804B41C, s, 0)
        self.assertEqual(m.u8(s + 0x273), 1)
        self.assertEqual(m.u8(s + 0x268), 0)

    def test_other_mode_scale_selectors_match_r2(self, modes=(0, 1, 2, 3, 4, 5)):
        cases = 0
        for mode in modes:
            for scale in (0, 1, 12, 31):
                for confirm in (0, 1):
                    for function, inputs in ((0x0804B850, (-8, -1, 0, 1, 8)),
                                             (0x0804B514, (-3, 0, 1, 12, 31, 32, 33))):
                        for value in inputs:
                            results = []
                            for image in (self.r2, self.image):
                                m, s = selector_fixture(image, mode=mode)
                                m.byte(s + 0x273, scale)
                                m.byte(s + 0x274, scale)
                                m.byte(0x20000049, confirm)
                                args = (s, value, 1) if function == 0x0804B850 else (s, value, 1, 0)
                                result = m.call(function, *args)
                                results.append((result, m.read(s, 0x638)))
                            self.assertEqual(*results, (mode, scale, confirm, function, value))
                            cases += 1
        self.coverage["unchanged_other_modes"] = {"cases": cases, "modes": len(modes)}

    def test_domino_scale_bounds_and_confirmation_match_existing_follower_policy(self):
        cases = 0
        for scale in (0, 1, 12, 31):
            for confirm in (0, 1):
                for function, values in ((0x0804B850, (-8, -1, 0, 1, 8)),
                                          (0x0804B514, (-3, 0, 1, 12, 31, 32, 33))):
                    for value in values:
                        results = []
                        for image, mode in ((self.r2, 0), (self.image, 6)):
                            m, s = selector_fixture(image, mode=mode)
                            m.stub(0x080389D8)  # Undo capture uses the hardware CRC service.
                            m.byte(s + 0x273, scale)
                            m.byte(s + 0x274, scale)
                            m.byte(0x20000049, confirm)
                            args = (s, value, 1) if function == 0x0804B850 else (s, value, 1, 1)
                            m.call(function, *args)
                            results.append(tuple(m.u8(s + offset) for offset in (0x273, 0x274, 0x268)))
                        self.assertEqual(*results, (scale, confirm, function, value))
                        cases += 1
        self.coverage["domino_scale_bounds"] = {"cases": cases,
            "reference": "Existing Mono follower selection, including confirmation and bounds",
            "stubs": ["undo snapshot capture; no selector, bounds, or leader-validation stubs"]}

    def test_real_harmonizer_drives_all_four_midi_and_cv_voices(self):
        cases = 0
        for follower in range(4):
            for leader in range(4):
                if follower == leader:
                    continue
                for leader_mode in (1, 2):
                    for chord, expected in (((60, 64, 67), (60, 64, 67, 72)),
                                             ((62, 65, 69), (62, 65, 69, 74)),
                                             ((60, 65, 69), (60, 65, 69, 72))):
                        for count in range(1, 5):
                            e = HarmonPlayback(self.image, follower=follower, leader=leader,
                                              leader_mode=leader_mode, notes=chord)
                            e.step(tuple(range(count)))
                            self.assertEqual(e.pitches()[:count], list(expected[:count]))
                            self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"],
                                             list(expected[:count]))
                            self.assertEqual(e.gates[:4], [1] * count + [0] * (4 - count))
                            e.call(0x08047BC8, e.seq, 0)
                            self.assertEqual(e.gates, [0] * 8)
                            cases += 1
        self.coverage["real_harmonized_playback"] = {"cases": cases,
            "verified": ["all follower and leader positions", "Poly and Chord leaders",
                         "1-4 notes", "MIDI pitch equals CV pitch", "Stop releases gates"],
            "limits": "Leader note state supplied in RAM; no full scheduler or electrical validation"}

    def test_changed_harmony_during_tie_matches_fresh_step_and_identical_harmony_stays_held(self):
        cases = 0
        for leader_mode in (1, 2):
            for notes in ((0, 1, 2, 3), (0, 2, 1, 3), (0, 255, 2, 3), (0, 11, 12, 24),
                          (0, 126, 127, 25), (0,), (0, 1)):
                for transpose in (-12, 0, 7, 12):
                    for policy in (0, 1):
                        kwargs = {"leader_mode": leader_mode}
                        e = HarmonPlayback(self.image, **kwargs)
                        e.byte(e.seq + 0x2E2, transpose)
                        e.byte(0x20000043, policy)
                        e.step(notes, gate=100)
                        e.events.clear()
                        e.step(notes, gate=100, previous_gate=100, previous_active=True)
                        self.assertFalse(any(x[0] in ("midi_on", "midi_off", "gate") for x in e.events))
                        e.chord((60, 65, 69))
                        e.events.clear()
                        e.step(notes, previous_gate=100, previous_active=True)
                        fresh = HarmonPlayback(self.image, notes=(60, 65, 69), **kwargs)
                        fresh.byte(fresh.seq + 0x2E2, transpose)
                        fresh.byte(0x20000043, policy)
                        fresh.step(notes)
                        self.assertEqual(e.pitches()[:len(notes)], fresh.pitches()[:len(notes)])
                        self.assertEqual(e.gates, fresh.gates)
                        e.call(0x08047BC8, e.seq, 0)
                        self.assertEqual(e.gates, [0] * 8)
                        cases += 1
        self.coverage["harmonized_ties"] = {"cases": cases,
            "verified": ["unchanged harmony holds", "changed harmony matches fresh articulation",
                         "transposition", "octave policies", "holes and MIDI-range edges"]}

    def test_harmonized_tie_note_count_changes_release_unused_voices(self):
        cases = 0
        for leader_mode in (1, 2):
            for before in range(1, 5):
                for after in range(1, 5):
                    e = HarmonPlayback(self.image, leader_mode=leader_mode)
                    e.step(tuple(range(before)), gate=100)
                    e.chord((60, 65, 69))
                    e.step(tuple(range(after)), previous_gate=100, previous_active=True)
                    self.assertEqual(e.pitches()[:after], [60, 65, 69, 72][:after])
                    self.assertEqual(e.gates[:4], [1] * after + [0] * (4 - after))
                    e.call(0x08038EE4, e.seq, 0)
                    self.assertEqual(e.gates, [0] * 8)
                    cases += 1
        self.coverage["harmonized_tie_counts"] = {"cases": cases,
            "verified": ["1-4 note count changes", "unused gates clear", "reset releases gates"]}

    def test_other_scales_and_leg_behavior_match_r2(self):
        cases = 0
        for scale in (1, 2, 12, 31):
            for previous_gate in (2, 50, 99, 100, 101):
                for previous_active in (False, True):
                    for notes in ((0, 4, 7, 12), (0, 5, 9, 14), (2, 5, 9), (0,), (0, 255, 9, 12)):
                        results = []
                        for image in (self.r2, self.image):
                            e = HarmonPlayback(image)
                            e.byte(e.seq + 0x273, scale)
                            e.step((0, 4, 7, 12), gate=previous_gate)
                            e.events.clear()
                            e.step(notes, gate=25, glide=37, velocity=96,
                                   previous_gate=previous_gate, previous_active=previous_active)
                            results.append((e.events, e.pitches(), e.gates,
                                            bytes(e.uc.mem_read(e.seq, 0x638))))
                        self.assertEqual(*results, (scale, previous_gate, previous_active, notes))
                        cases += 1
        self.coverage["unchanged_domino_other_scales"] = {"cases": cases,
            "verified": ["ordinary playback", "TIE", "LEG", "real pitch quantization",
                         "voice-count changes", "holes", "velocity and glide arguments"]}

    def test_harmonized_leg_remains_the_existing_policy(self):
        cases = 0
        for leader_mode in (1, 2):
            for chord in ((60, 64, 67), (60, 65, 69), (62, 65, 69)):
                for notes in ((0, 1, 2, 3), (0,), (0, 2, 1)):
                    results = []
                    for image in (self.r2, self.image):
                        e = HarmonPlayback(image, leader_mode=leader_mode)
                        e.step((0, 1, 2, 3), gate=101)
                        e.chord(chord)
                        e.events.clear()
                        e.step(notes, previous_gate=101, previous_active=True)
                        results.append((e.events, e.pitches(), e.gates,
                                        bytes(e.uc.mem_read(e.seq, 0x638))))
                    self.assertEqual(*results, (leader_mode, chord, notes))
                    cases += 1
        self.coverage["unchanged_harmonized_leg"] = {"cases": cases,
            "reference": "r2 existing playback engine with HARMON supplied directly in RAM"}

    def test_ram_serialization_retains_harmon_and_master_selection(self):
        cases = 0
        for follower in range(4):
            for leader in range(4):
                if follower == leader:
                    continue
                m, s = selector_fixture(self.image, follower, leader)
                steps, blob = 0x20018000, 0x20020000
                m.word(s + 4, steps)
                m.call(0x0804B850, s, -1, 1)
                m.byte(s + 0x268, leader)
                data = bytes((i * 13 + 7) % 128 for i in range(64 * 17))
                m.write(steps, data)
                m.stub(0x08006CE0, 0)
                for address in (0x0805771C, 0x08055588, 0x08055510):
                    m.stub(address)
                m.call(0x080340A8, s, 0, blob, 0)
                m.byte(s + 0x273, 1)
                m.byte(s + 0x274, 1)
                m.byte(s + 0x268, 0)
                m.write(steps, bytes(len(data)))
                m.call(0x080340A8, s, blob, 0, 4)
                self.assertEqual(m.u8(s + 0x273), 0)
                self.assertEqual(m.u8(s + 0x268), leader)
                self.assertEqual(m.read(steps, len(data)), data)
                cases += 1
        self.coverage["ram_save_load"] = {"cases": cases,
            "verified": ["HARMON scale", "chosen master", "all Domino step bytes"],
            "stubs": ["hardware CRC", "display refresh"],
            "limits": "RAM field round trip; not flash storage, CRC, reboot or device persistence"}


if __name__ == "__main__":
    unittest.main()
