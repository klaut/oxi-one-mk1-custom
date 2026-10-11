"""Transport/load acceptance and explicit inherited live-assignment findings.

Run: .venv/bin/python tests/test_playback_transitions.py
The known-bug characterization is separate from the passing acceptance cases;
a successful test run does NOT mean live reassignment is repaired.
"""
import hashlib
import itertools
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import probe_playback_transitions as fixture_module
from probe_playback_transitions import TransitionFixture, pinned_images, SERIALIZED, MAP


class PlaybackTransitionTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.images = pinned_images()
        cls.candidates = {k: v for k, v in cls.images.items() if k != "official"}

    def assert_quiet(self, m):
        s = m.snapshot()
        self.assertEqual(s["cv_active"], [0] * 8)
        self.assertEqual(s["gate_active"], [0] * 8)
        self.assertEqual(s["gate_shadow"], 0)
        self.assertEqual(s["queues"], [[0, 0], [0, 0]])
        for allocator in s["allocators"]:
            self.assertEqual(allocator[17], 0)
            self.assertFalse(any(note & 128 for note in allocator[:8]))

    def test_scanned_stop_and_restart_clear_ties_and_repeat_queues(self):
        cases = 0
        for label, image in self.candidates.items():
            for sequence, allocation, articulation in itertools.product(range(4), range(3), ("plain", "tie", "repeat")):
                with self.subTest(image=label, sequence=sequence, allocation=allocation, articulation=articulation):
                    m = TransitionFixture(image, sequence, allocation)
                    m.program(tied=articulation == "tie",
                              note_repeats=4 if articulation == "repeat" else 1,
                              trigger_repeats=4 if articulation == "repeat" else 1)
                    saved = m.read(m.steps, 0x840)
                    m.start()
                    self.assertEqual(m.midi("midi_on"), [60, 64, 67])
                    self.assertEqual(m.snapshot()["gate_shadow"], 7)
                    if articulation == "repeat":
                        self.assertEqual(m.snapshot()["queues"], [[3, 0], [3, 0]])
                    m.button(21)
                    self.assertEqual(m.u8(0x20006E19), 0)
                    self.assertGreater(m.boundaries["0x804d6ec"], 0)
                    self.assertEqual(m.boundaries["0x8038ee4"], 4)
                    self.assertEqual(sorted(e[2] for e in m.trace if e[0] == "midi_off"), [60, 64, 67])
                    for now in (1126, 1251, 1501, 1751, 3000):
                        m.tick(now)
                        self.assertFalse(m.midi("midi_on"))
                    m.output_ticks()
                    self.assert_quiet(m)
                    self.assertEqual(m.read(m.steps, 0x840), saved)
                    m.start()
                    self.assertEqual(m.midi("midi_on"), [60, 64, 67])
                    m.button(21)
                    m.output_ticks()
                    self.assert_quiet(m)
                    cases += 1
        self.coverage["scanned_stop_restart"] = {"cases": cases, "passed": True,
            "panel_indices": {"play": 25, "stop": 21}, "four_sequencer_reset_entries_per_stop": True,
            "pending_repeats_do_not_resume_after_stop": True, "saved_steps_unchanged": True}

    def test_scanned_pause_resume_cancels_old_queues(self):
        cases = 0
        for label, image in self.candidates.items():
            for sequence, tied in itertools.product(range(4), (False, True)):
                m = TransitionFixture(image, sequence)
                m.byte(0x20000038, 1)  # Existing Play-button Pause preference.
                m.program(tied=tied, note_repeats=1 if tied else 4, trigger_repeats=1 if tied else 4)
                m.start()
                m.button(25)
                self.assertEqual(m.u8(0x20006E19), 4)
                self.assertEqual(m.boundaries["0x8047bc8"], 4)
                m.output_ticks()
                self.assert_quiet(m)
                for now in (1251, 1751, 3000):
                    m.tick(now)
                    self.assertFalse(m.midi("midi_on"))
                m.start()
                self.assertEqual(m.midi("midi_on"), [60, 64, 67])
                m.button(21)
                m.output_ticks()
                self.assert_quiet(m)
                cases += 1
        self.coverage["scanned_pause_resume"] = {"cases": cases, "passed": True,
            "preference": "Play-button Pause (RAM setting 1)", "old_queues_cancelled": True}

    def test_scanned_stop_clears_four_simultaneously_running_sequencers(self):
        cases = 0
        for image in self.candidates.values():
            for tied in (False, True):
                m = TransitionFixture(image)
                m.assign([(s, v) for s in range(4) for v in (0, 1)])
                for s in range(4):
                    m.select(s)
                    m.byte(m.seq + 0x2D5, 0)
                    m.byte(m.seq + 0x272, 60)
                    m.byte(m.seq + 0xF6, 1)
                    m.write(m.seq + 12, b"\xff" * 8)
                    m.program((s, s + 7), tied=tied, note_repeats=1 if tied else 4,
                              trigger_repeats=1 if tied else 4)
                m.button(25)
                for s in range(4):
                    m.select(s)
                    m.arm_first_clock()
                m.tick(1000)
                self.assertEqual(m.midi("midi_on"), [60, 67, 61, 68, 62, 69, 63, 70])
                self.assertEqual(m.snapshot()["gate_shadow"], 255)
                m.button(21)
                m.output_ticks()
                for s in range(4):
                    m.select(s)
                    self.assert_quiet(m)
                for now in (1251, 1501, 1751, 3000):
                    m.tick(now)
                    self.assertFalse(m.midi("midi_on"))
                cases += 1
        self.coverage["simultaneous_transport"] = {"cases": cases, "passed": True,
            "running_sequencers": 4, "active_cv_and_gate_ports": 8}

    def test_scanned_stop_while_keyboard_pads_remain_held(self):
        cases = 0
        pads = ((0, 0), (4, 0), (7, 0), (0, 1))
        for label, image in self.candidates.items():
            for sequence, allocation in itertools.product(range(4), range(3)):
                if label == "custom12" and allocation == 2:
                    continue  # The historical CV-02 control has its own test below.
                m = TransitionFixture(image, sequence, allocation)
                m.button(25)
                m.frames(12, pads)
                m.output_ticks(1)
                self.assertEqual(m.u8(m.seq + 0x4F0), 4)
                self.assertEqual(m.snapshot()["gate_shadow"], 15)
                m.button(21, pads)
                m.output_ticks()
                self.assertEqual(m.u8(m.seq + 0x4F0), 0)
                self.assert_quiet(m)
                m.frames(12)  # Releasing the physical samples after Stop stays quiet.
                m.output_ticks()
                self.assert_quiet(m)
                cases += 1
        self.coverage["held_keyboard_stop"] = {"cases": cases, "passed": True,
            "keys_held_through_stop": [60, 64, 67, 72], "held_list_and_both_allocators_cleared": True}

    def test_custom12_unison_historical_stop_control_reproduces_cv02(self):
        cases = 0
        pads = ((0, 0), (4, 0), (7, 0), (0, 1))
        for sequence in range(4):
            m = TransitionFixture(self.images["custom12"], sequence, allocation=2)
            m.button(25)
            m.frames(12, pads)
            m.output_ticks(1)
            m.button(21, pads)
            m.output_ticks()
            s = m.snapshot()
            self.assertEqual(s["transport"], 0)
            self.assertEqual(m.u8(m.seq + 0x4F0), 0)
            self.assertEqual(s["cv_active"], [0, 1, 1, 0, 0, 0, 0, 0])
            self.assertEqual(s["gate_shadow"], 6)
            self.assertEqual([a[17] for a in s["allocators"]], [0, 0])
            cases += 1
        self.coverage["custom12_historical_cv02"] = {"reproductions": cases,
            "acceptance_passed": False, "image": "custom12",
            "behavior": "Scanned Stop while four keys remain held leaves ports 2/3 active in Unison",
            "unison1_same_cases_passed": True,
            "classification": "Additional transport-ingress evidence for the existing CV-02 repair, not a new Unison1 defect"}

    def test_pattern_import_boundaries_cancel_old_queues_and_play_new_notes(self):
        cases = 0
        for label, image in self.candidates.items():
            donor = TransitionFixture(image)
            donor.program((2, 5, 9))
            self.assertGreater(donor.call(0x080340A8, donor.seq, 0, SERIALIZED, 0), 0)
            blob = donor.read(SERIALIZED, 8192)
            for sequence, op, tied in itertools.product(range(4), (2, 3, 4, 6), (False, True)):
                with self.subTest(image=label, sequence=sequence, operation=op, tied=tied):
                    m = TransitionFixture(image, sequence)
                    m.program(tied=tied, note_repeats=1 if tied else 4,
                              trigger_repeats=1 if tied else 4)
                    m.start()
                    m.write(SERIALIZED, blob)
                    self.assertGreater(m.call(0x080340A8, m.seq, SERIALIZED, m.steps, op), 0)
                    self.assertEqual(m.snapshot()["queues"], [[0, 0], [0, 0]])
                    if op in (2, 6):
                        self.assertEqual(m.boundaries["0x8047bc8"], 1)
                        self.assert_quiet(m)
                    else:
                        # Same-mode 3/4 retain the sounding note and its release
                        # deadline; don't invent an immediate-silence contract.
                        self.assertEqual(list(m.read(m.seq + 12, 3)), [60, 64, 67])
                    m.tick(1251)
                    self.assertFalse(m.midi("midi_on"))
                    if not tied:
                        self.assert_quiet(m)
                    m.arm_first_clock()
                    m.tick(1000)
                    self.assertEqual(m.midi("midi_on"), [62, 65, 69])
                    self.assertEqual(m.snapshot()["cv_notes"][:3], [62, 65, 69])
                    m.tick(1501)
                    self.assertEqual(m.midi("midi_off"), [62, 65, 69])
                    m.output_ticks()
                    self.assert_quiet(m)
                    m.button(21)
                    self.assert_quiet(m)
                    cases += 1
        self.coverage["pattern_import"] = {"cases": cases, "passed": True,
            "entry": "0x080340a8", "load_operations": [2, 3, 4, 6],
            "old_notes": [60, 64, 67], "new_notes": [62, 65, 69],
            "same_mode_3_4_preserve_note_until_release_or_next_trigger": True,
            "limits": "RAM serializer/importer boundary, not the file chooser, flash I/O or quantized pattern-selection ingress"}

    def test_invalid_same_mode_import_preserves_running_pattern(self):
        cases = 0
        for image in self.candidates.values():
            for sequence in range(4):
                m = TransitionFixture(image, sequence)
                m.program(tied=True)
                m.call(0x080340A8, m.seq, 0, SERIALIZED, 0)
                m.byte(SERIALIZED + 20, m.u8(SERIALIZED + 20) ^ 1)
                m.start()
                before = (m.read(m.steps, 0x840), m.snapshot())
                self.assertEqual(m.call(0x080340A8, m.seq, SERIALIZED, m.steps, 4), 0)
                self.assertEqual((m.read(m.steps, 0x840), m.snapshot()), before)
                m.button(21)
                self.assert_quiet(m)
                cases += 1
        self.coverage["bad_checksum"] = {"cases": cases, "passed": True,
            "operation": 4, "running_pattern_and_outputs_retained": True,
            "limits": "Software checksum substitute, not the hardware CRC peripheral"}

    def test_live_reassignment_characterizes_inherited_stale_output(self):
        findings = []
        controls = 0
        for label, image in self.images.items():
            for old, new in itertools.permutations(range(4), 2):
                for side in ("cv", "gate"):
                    with self.subTest(image=label, old=old, new=new, output=side):
                        column, map_offset = (0, 0) if side == "cv" else (8, 48)
                        m = TransitionFixture(image, old)
                        m.program(tied=True)
                        m.start()
                        m.assignment_scan(column, 7 - new)
                        self.assertEqual(m.u8(MAP + map_offset), new)
                        self.assertGreater(m.boundaries["0x8019f68"], 0)
                        m.output_ticks()
                        after_edit = m.snapshot()
                        m.button(21)
                        for now in (1501, 3000):
                            m.tick(now)
                            self.assertFalse(m.midi("midi_on"))
                        m.output_ticks()
                        after_stop = m.snapshot()
                        self.assertEqual(after_stop[side + "_active"][0], 1)
                        self.assertEqual(after_stop[side + "_notes"][0], 60)
                        self.assertEqual(after_stop["gate_shadow"], int(side == "gate"))
                        findings.append({"image": label, "old_owner": old + 1,
                            "new_owner": new + 1, "output": side, "port": 1,
                            "active_after_edit": after_edit[side + "_active"][0],
                            "active_after_global_stop": after_stop[side + "_active"][0],
                            "retained_note": 60, "gate_shadow_after_stop": after_stop["gate_shadow"],
                            "last_gate_transfer_byte": m.gate_transfers[-1],
                            "later_top_level_clock_ticks": [1501, 3000]})
                        # Verify the practical boundary: stop BEFORE reassigning.
                        m = TransitionFixture(image, old)
                        m.program(tied=True)
                        m.start()
                        m.button(21)
                        m.assignment_scan(column, 7 - new)
                        m.output_ticks()
                        self.assertEqual(m.u8(MAP + map_offset), new)
                        self.assert_quiet(m)
                        controls += 1
        self.coverage["live_assignment"] = {"acceptance_passed": False,
            "defect": "CV-05: changing an active output's owner can orphan its old note; later global Stop misses that output",
            "reproductions": len(findings), "observations": findings,
            "stop_before_assignment_controls_passed": controls,
            "firmware_modified": False,
            "scope": "Supplied assignment-screen state 11, real grid scan/aging/full UI dispatcher, real output worker and scanned Stop",
            "hardware_reproduced": False}


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PlaybackTransitionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"test_execution_successful": result.wasSuccessful(),
        "all_transition_acceptance_passed": False,
        "test_methods": result.testsRun,
        "images": {k: hashlib.sha256(v).hexdigest() for k, v in PlaybackTransitionTests.images.items()},
        "sources": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (Path(__file__), Path(fixture_module.__file__))},
        "scope": fixture_module.__doc__.strip(),
        "results": PlaybackTransitionTests.coverage,
        "failures": [name.id() for name, _ in result.failures],
        "errors": [name.id() for name, _ in result.errors],
        "known_unrepaired_defects": ["CV-05 live reassignment"]}
    destination = ROOT / "analysis/playback-transitions.json"
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Report: {destination}; live assignment remains a known failing behavior")
    sys.exit(not result.wasSuccessful())
