"""Whole-chord TIE regression checks for the second Domino patch revision.

MkI tests run the real playback and patched output routines. MkII checks run
its real Domino decision and emission routines with output calls instrumented.
Neither path boots a device or establishes electrical/timing behavior.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import build, BASE, CAVE, END
from emulate_domino import DominoEmulator, STEPS
from firmware_machine import FirmwareMachine
from oxi_syx import Firmware


class CountFixtureEmulator(DominoEmulator):
    """Allow deliberately malformed stored counts at the playback boundary."""

    forced_count = None

    def _hook(self, uc, address, size, user):
        if address == 0x0803B5E0 and self.forced_count is not None:
            current, previous = self.forced_count
            self.byte(STEPS + 5, current)
            self.byte(STEPS + 22, previous)
        super()._hook(uc, address, size, user)


class MkIIDominoFixture:
    SEQ, EXTRA, STEPS = 0x20004000, 0x20008000, 0x2000A000

    def __init__(self, image):
        self.m = m = FirmwareMachine(image, mki_init=False)
        s = self.SEQ
        m.byte(s + 1, 6)
        m.word(s + 8, self.STEPS)
        m.word(s + 12, self.EXTRA)
        m.byte(s + 0x803, 1)
        m.byte(s + 0x810, 2)
        m.byte(s + 699, 1)
        m.write(s + 24, b"\xff" * 8)
        # Deterministic musical helpers and absent display/scheduler services.
        for address in (0x0805D496, 0x08067A88, 0x0805E8F4, 0x08031F8A,
                        0x08030E84, 0x080654EC, 0x080653C0, 0x0806547C,
                        0x0805D252, 0x08067B1C, 0x0806555C, 0x080604EC,
                        0x08042100, 0x08047320, 0x0805FF14, 0x08061790):
            m.stub(address, 0)
        m.stub(0x08067DEC, 1)  # probability succeeds
        m.stub(0x08067210, lambda m, a: a[1])  # identity pitch fixture
        m.stub(0x08067350, lambda m, a: a[1])
        m.stub(0x08067BA8, 1000)  # deadline fixture
        m.stub(0x080366B0, 1)  # bypass independent repeat scheduling
        for address, name in ((0x0802569C, "midi_off"), (0x08025638, "midi_on"),
                              (0x0800BB78, "cv_on"), (0x0800C114, "cv_off")):
            m.stub(address, 0, name=name)

    def step(self, notes, *, previous=(), gate=50, previous_gate=50):
        m, s, t = self.m, self.SEQ, self.STEPS
        m.write(t, bytes(54))
        m.byte(t, 2)
        m.write(t + 1, bytes(notes))
        m.byte(t + 5, len(notes))
        m.byte(t + 6, 96)
        m.byte(t + 7, gate)
        m.byte(t + 27, 2 if previous else 0)
        m.write(t + 28, bytes(previous))
        m.byte(t + 32, len(previous))
        m.byte(t + 34, previous_gate)
        m.byte(s + 0x14C, 0)
        m.byte(s + 0x11A, 1)
        m.call(0x08047A94, s, 0, 0)


class DominoTieTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.original_syx = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.original = Firmware.parse(cls.original_syx, "mki").image
        cls.r1_syx, cls.r1, cls.r1_manifest = build(cls.original_syx)
        cls.r2_syx, cls.r2, cls.manifest = build(cls.original_syx, revision="r2")
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        if hashlib.sha256(cls.mkii).hexdigest() != (
                "ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413"):
            raise ValueError("MkII comparison requires the pinned 2.2.10 image")
        cls.coverage["revision"] = cls.manifest

    def test_r2_adds_only_the_guarded_tie_hook_and_payload(self):
        self.assertEqual(hashlib.sha256(self.r1_syx).hexdigest(),
                         "f041d80870ccc9e159b9d085d5759eec5d40c3c2f70365d0467e52302634ca68")
        r1_end = CAVE + self.r1_manifest["payload_bytes"]
        r2_end = CAVE + self.manifest["payload_bytes"]
        changed_from_r1 = {BASE + i for i, (a, b) in enumerate(zip(self.r1, self.r2)) if a != b}
        self.assertLessEqual(changed_from_r1, set(range(0x0803D638, 0x0803D63C)) |
                             set(range(r1_end, r2_end)))
        self.assertEqual(self.r2[:0x200], self.original[:0x200])
        self.assertEqual(self.r2[0x08077FD0 - BASE:CAVE - BASE],
                         self.original[0x08077FD0 - BASE:CAVE - BASE])
        self.assertLessEqual(r2_end, END)
        self.assertEqual(self.r2[r2_end - BASE:], bytes(END - r2_end))
        self.assertEqual(len(self.r2_syx), len(self.original_syx))
        self.assertEqual(Firmware.parse(self.r2_syx, "mki").image, self.r2)
        with self.assertRaisesRegex(ValueError, "pinned"):
            build(self.r1_syx, revision="r2")
        with self.assertRaisesRegex(ValueError, "revision"):
            build(self.original_syx, revision="unknown")

    def test_same_first_note_tie_replaces_changed_chords_and_releases(self):
        cases = 0
        for sequence in range(4):
            for old_count in range(1, 5):
                old = (60, 64, 67, 72)[:old_count]
                for new_count in range(1, 5):
                    new = (60, 65, 69, 74)[:new_count]
                    e = DominoEmulator(self.r2, sequence=sequence)
                    e.step(old, gate=100)
                    e.events.clear()
                    e.step(new, previous_gate=100, previous_active=True)
                    self.assertEqual(bytes(e.uc.mem_read(e.seq + 12, 4)),
                                     bytes(new) + b"\xff" * (4 - new_count))
                    self.assertEqual(e.pitches()[:new_count], list(new))
                    self.assertEqual(e.gates[:4], [1] * new_count + [0] * (4 - new_count))
                    for kind, expected in (("midi_off", old), ("midi_on", new)):
                        self.assertEqual([x[2] for x in e.events if x[0] == kind],
                                         [] if old == new else list(expected))
                    e.call(0x08047BC8, e.seq, 0)
                    self.assertEqual(e.gates, [0] * 8)
                    cases += 1
        self.coverage["same_root_count_transitions"] = {"cases": cases, "sequencers": 4,
                                                        "old_counts": [1, 4], "new_counts": [1, 4]}

    def test_identical_ties_extend_without_retriggering(self):
        cases = 0
        for sequence in range(4):
            for count in range(1, 5):
                notes = (60, 64, 67, 72)[:count]
                for next_gate in (2, 50, 99, 100, 101):
                    e = DominoEmulator(self.r2, sequence=sequence)
                    e.step(notes, gate=100)
                    e.events.clear()
                    e.step(notes, gate=next_gate, previous_gate=100, previous_active=True)
                    self.assertFalse(any(x[0] in ("midi_on", "midi_off", "cv_on", "cv_off", "gate")
                                         for x in e.events))
                    self.assertEqual(e.pitches()[:count], list(notes))
                    self.assertEqual(e.gates[:4], [1] * count + [0] * (4 - count))
                    self.assertEqual(e.uc.mem_read(e.seq + 0x1C, 1), bytes([next_gate]))
                    self.assertEqual(e.read_word(e.seq + 0x94), 1000)
                    cases += 1
        self.coverage["identical_tie_continuation"] = {"cases": cases, "next_gate_values": [2, 50, 99, 100, 101]}

    def test_pitch_order_unisons_holes_and_extremes(self):
        cases = 0
        old = (60, 64, 67, 72)
        for voices in ((0, 1, 2, 3), (3, 1, 0, 2), (0,)):
            for new in ((60, 64, 67, 74), (60, 67, 64, 72), (60, 60, 60, 60),
                        (60, 0, 127, 12), (60, 255, 69, 74), (60,)):
                e = DominoEmulator(self.r2, voices=voices)
                e.step(old, gate=100)
                e.events.clear()
                e.step(new, previous_gate=100, previous_active=True)
                for port, voice in enumerate(voices):
                    active = voice < len(new) and new[voice] != 255
                    self.assertEqual(e.gates[port], int(active))
                    if active:
                        self.assertEqual(e.pitches()[port], new[voice])
                self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"],
                                 [n for n in new if n != 255])
                e.call(0x08038EE4, e.seq, 0)
                self.assertEqual(e.gates, [0] * 8)
                cases += 1
        self.coverage["pitch_and_assignment_edges"] = {"cases": cases}

    def test_untied_and_leg_behavior_remains_identical_to_r1(self):
        cases = 0
        old = (60, 64, 67, 72)
        for previous_gate in (2, 50, 99, 100, 101):
            for previous_active in (False, True):
                for new in ((60, 65, 69, 74), (62, 65, 69), old):
                    # These are the intentional changed TIE cases, covered above.
                    if previous_gate == 100 and previous_active and new[0] == old[0] and new != old:
                        continue
                    results = []
                    for image in (self.r1, self.r2):
                        e = DominoEmulator(image)
                        e.step(old, gate=previous_gate)
                        e.events.clear()
                        e.step(new, gate=25, glide=37, velocity=96,
                               previous_gate=previous_gate, previous_active=previous_active)
                        results.append((e.events, e.pitches(), e.gates,
                                        bytes(e.uc.mem_read(e.seq, 0x638))))
                    self.assertEqual(results[0], results[1], (previous_gate, previous_active, new))
                    cases += 1
        self.coverage["unchanged_r1_behavior"] = {"cases": cases, "includes_LEG_101": True}

    def test_count_comparison_is_bounded_to_four_pitch_fields(self):
        cases = 0
        old = (60, 64, 67, 72)
        new = (60, 65, 69, 74)
        for old_count, new_count in ((0, 0), (0, 1), (1, 0), (4, 5), (5, 4),
                                     (5, 5), (255, 255), (255, 4), (4, 255)):
            e = CountFixtureEmulator(self.r2)
            e.forced_count = (old_count, 0)
            e.step(old, gate=100)
            e.events.clear()
            e.forced_count = (new_count, old_count)
            e.step(new, previous_gate=100, previous_active=True)
            n = max(1, min(new_count, 4))
            self.assertEqual(e.pitches()[:n], list(new[:n]))
            self.assertEqual(e.gates[:4], [1] * n + [0] * (4 - n))
            self.assertLessEqual(len([x for x in e.events if x[0] == "cv_on"]), 4)
            cases += 1
        self.coverage["malformed_stored_counts"] = {"cases": cases, "counts": [0, 1, 4, 5, 255]}

    def test_mkii_confirms_tie_replacement_and_shared_leg_limitation(self):
        cases = 0
        old = (60, 64, 67, 72)
        for previous_gate in (100, 101):
            for new in ((60, 65, 69, 74), (60,), (60, 64, 67), old):
                a = DominoEmulator(self.r2)
                b = MkIIDominoFixture(self.mkii)
                a.step(old, gate=previous_gate, velocity=96)
                b.step(old, gate=previous_gate)
                a.events.clear()
                b.m.events.clear()
                a.step(new, previous_gate=previous_gate, previous_active=True, velocity=96)
                b.step(new, previous=old, previous_gate=previous_gate)
                self.assertEqual(bytes(a.uc.mem_read(a.seq + 12, 4)), b.m.read(b.SEQ + 24, 4))
                for kind in ("midi_on", "midi_off", "cv_on", "cv_off"):
                    self.assertEqual([x[2] for x in a.events if x[0] == kind],
                                     [x[2] for x in b.m.events if x[0] == kind], (previous_gate, new, kind))
                cases += 1
        self.coverage["mkii_comparison"] = {
            "cases": cases, "TIE_100": "replaces changed chord; identical chord extends",
            "LEG_101": "both models retain previous upper notes when the first note is unchanged",
            "boundary": "MkII output calls instrumented; no actual DAC/GPIO or full scheduler",
        }


if __name__ == "__main__":
    unittest.main(verbosity=2)
