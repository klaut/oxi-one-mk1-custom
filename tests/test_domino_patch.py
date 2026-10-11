import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import build, BASE, CAVE, END, thumb_branch
from emulate_voice_limits import VoiceLimitEmulator
from emulate_domino import DominoEmulator, MAP
from oxi_syx import Firmware
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB


class DominoPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_syx = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.original = Firmware.parse(cls.original_syx, "mki").image
        cls.syx, cls.patched, cls.manifest = build(cls.original_syx)

    def test_input_guard(self):
        bad = bytearray(self.original_syx)
        bad[20] ^= 1
        with self.assertRaisesRegex(ValueError, "pinned"):
            build(bytes(bad))
        with self.assertRaisesRegex(ValueError, "pinned"):
            build(self.syx)

    def test_container_and_patch_boundaries(self):
        self.assertEqual(len(self.syx), len(self.original_syx))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.patched)
        changed = {i + BASE for i, (a, b) in enumerate(zip(self.original, self.patched)) if a != b}
        allowed = set()
        for edit in self.manifest["edits"]:
            start = int(edit["address"], 16)
            allowed.update(range(start, start + len(bytes.fromhex(edit["after"]))))
        self.assertLessEqual(changed, allowed)
        self.assertEqual(self.patched[:0x200], self.original[:0x200])  # vector table
        self.assertEqual(self.patched[0x08077FD0 - BASE:CAVE - BASE],
                         self.original[0x08077FD0 - BASE:CAVE - BASE])  # SRAM initializer

    def test_branch_encoding(self):
        dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        for site in (0x08018FCC, 0x0803D044, 0x08047BC8, CAVE):
            for target in (0x08004000, CAVE, 0x08078800):
                for link in (True, False):
                    instruction = next(dis.disasm(thumb_branch(site, target, link=link), site))
                    self.assertEqual(instruction.mnemonic, "bl" if link else "b.w")
                    self.assertEqual(int(instruction.op_str.lstrip("#"), 16), target)

    def test_selectors_all_byte_inputs(self):
        old, new = VoiceLimitEmulator(self.original), VoiceLimitEmulator(self.patched)
        for mode in (0, 1, 2, 3, 4, 5, 7, 8, 127, 255):
            for value in range(256):
                self.assertEqual(new.run(mode, value), old.run(mode, value), (mode, value, "cv"))
                for direction in (-1, 0, 1):
                    self.assertEqual(new.run(mode, value, gate=True, direction=direction),
                                     old.run(mode, value, gate=True, direction=direction),
                                     (mode, value, direction))
        for value in range(256):
            # Domino should have exactly Matriceal's existing four-voice selector behavior.
            self.assertEqual(new.run(6, value), old.run(5, value))
            for direction in (-1, 0, 1):
                self.assertEqual(new.run(6, value, gate=True, direction=direction),
                                 old.run(5, value, gate=True, direction=direction))

    def test_stock_reproduces_reported_bug(self):
        emu = DominoEmulator(self.original)
        emu.step()
        self.assertEqual([e[2] for e in emu.events if e[0] == "midi_on"], [60, 64, 67, 72])
        self.assertEqual([e[2] for e in emu.events if e[0] == "cv_on"], [60])

    def test_chords_one_to_four_voices_and_all_sequencers(self):
        for sequence in range(4):
            for count in range(1, 5):
                notes = (60, 64, 67, 72)[:count]
                emu = DominoEmulator(self.patched, sequence=sequence)
                emu.step(notes)
                self.assertEqual(emu.pitches()[:count], list(notes), (sequence, count))
                self.assertEqual(emu.gates[:4], [1] * count + [0] * (4 - count))
                self.assertEqual([e[2] for e in emu.events if e[0] == "midi_on"], list(notes))
                self.assertEqual([e[2] for e in emu.events if e[0] == "cv_on"], list(notes))

    def test_single_assigned_output_stays_first_voice(self):
        emu = DominoEmulator(self.patched, voices=(0,))
        emu.step()
        self.assertEqual(emu.pitches()[0], 60)
        self.assertEqual(emu.gates, [1] + [0] * 7)

    def test_voice_order_unison_and_sparse_routing(self):
        for notes in ((72, 67, 64, 60), (60, 60, 60, 60), (0, 12, 115, 127)):
            emu = DominoEmulator(self.patched, voices=(3, 1, 0, 2))
            emu.step(notes)
            self.assertEqual(emu.pitches()[:4], [notes[i] for i in (3, 1, 0, 2)])

    def test_release_extra_stop_and_reset_clear_all_voices(self):
        for routine in (0x08047BC8, 0x08038EE4):
            emu = DominoEmulator(self.patched)
            emu.step()
            emu.call(routine, emu.seq, 0)
            self.assertEqual(emu.gates, [0] * 8, hex(routine))
            self.assertEqual(bytes(emu.uc.mem_read(emu.seq + 12, 4)), b"\xff" * 4)
            self.assertEqual(sorted(e[2] for e in emu.events if e[0] == "midi_off"), [60, 64, 67, 72])
        emu = DominoEmulator(self.patched)
        emu.step()
        emu.call(0x08018FB8, emu.seq, 60, 255, 50)
        emu.call(0x08039C84, emu.seq)
        self.assertEqual(emu.gates, [0] * 8)

    def test_legato_branch_and_retrigger(self):
        emu = DominoEmulator(self.patched)
        emu.step((55, 59, 62, 67))
        emu.step((60, 64, 67, 72), previous_gate=100, previous_active=True)
        self.assertEqual(emu.pitches()[:4], [60, 64, 67, 72])
        self.assertEqual(emu.gates[:4], [1] * 4)
        emu.step((60, 64, 67, 72))
        self.assertEqual(emu.pitches()[:4], [60, 64, 67, 72])
        emu.call(0x08047BC8, emu.seq, 1)
        self.assertEqual(emu.gates, [0] * 8)

    def test_velocity_gate_and_glide_reach_every_voice(self):
        for gate, glide, velocity in ((2, 0, 1), (25, 37, 96), (99, 100, 127),
                                      (100, 0, 100), (101, 37, 100)):
            emu = DominoEmulator(self.patched)
            emu.step(gate=gate, glide=glide, velocity=velocity)
            ons = [event for event in emu.events if event[0] == "cv_on"]
            effective_gate = gate if gate < 100 else 50  # stock firmware's envelope convention
            self.assertEqual([e[3:6] for e in ons], [(velocity, effective_gate, glide)] * 4)
            emu.call(0x08047BC8, emu.seq, 0)
            self.assertEqual(emu.gates, [0] * 8)

    def test_other_modes_keep_identical_output_behavior(self):
        for mode in range(6):
            traces = []
            for image in (self.original, self.patched):
                emu = DominoEmulator(image)
                emu.byte(emu.seq + 1, mode)
                emu.byte(emu.seq + 0x4F0, 1)
                for voice in range(4):
                    assigned = voice if mode in (3, 5) else 255
                    emu.call(0x08019528, emu.seq, 60 + voice, 96, 50, stack=(0, assigned))
                for voice in range(4):
                    assigned = voice if mode in (3, 5) else 255
                    emu.call(0x08018FB8, emu.seq, 60 + voice, assigned, 50)
                emu.call(0x08047BC8, emu.seq, 0)
                traces.append((emu.events, emu.pitches(), emu.gates))
            self.assertEqual(traces[0], traces[1], mode)

    def test_same_root_tie_limitation_is_explicitly_preserved(self):
        # Existing MkI behavior: a tied step with an unchanged first note keeps
        # the previous upper notes. r1 deliberately does not redesign ties.
        for image in (self.original, self.patched):
            emu = DominoEmulator(image)
            emu.step((60, 64, 67, 72))
            emu.events.clear()
            emu.step((60, 65, 69, 74), previous_gate=100, previous_active=True)
            self.assertEqual(bytes(emu.uc.mem_read(emu.seq + 12, 4)), bytes((60, 64, 67, 72)))
            self.assertFalse(any(e[0] in ("midi_on", "cv_on") for e in emu.events))

    def test_assignment_cleanup_preserves_four_domino_voices(self):
        for image, expected in ((self.original, [0, 255, 255, 255, 255, 255, 255, 255]),
                                (self.patched, [0, 0, 0, 0, 255, 255, 255, 255])):
            emu = DominoEmulator(image, voices=tuple(range(8)))
            emu.call(0x0801A458, 0)
            self.assertEqual(list(emu.uc.mem_read(MAP, 8)), expected)
            self.assertEqual(list(emu.uc.mem_read(MAP + 48, 8)), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
