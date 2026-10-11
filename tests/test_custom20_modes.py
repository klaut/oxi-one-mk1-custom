"""Broader regression acceptance on the pinned Custom20 candidate."""
from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from native_mode_qa import NativeModeFixture, MODE_NAMES, FIRST_NOTES, pinned_images


class Custom20ModeTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.images = pinned_images()
        cls.coverage = {}

    def notes(self, m):
        return [e[2] for e in m.trace if e[0] == "midi_on"]

    def balanced(self, trace):
        active = Counter()
        for e in trace:
            if e[0] == "midi_on":
                self.assertTrue(0 <= e[1] <= 15 and 0 <= e[2] <= 127 and 1 <= e[3] <= 127)
                active[e[1:3]] += 1
            elif e[0] == "midi_off":
                self.assertGreater(active[e[1:3]], 0, e)
                active[e[1:3]] -= 1
        self.assertFalse(+active, active)

    def test_all_seven_modes_lru_low_exact_playback_state_and_stop_against_custom19(self):
        cases = []
        for mode, name in enumerate(MODE_NAMES):
            for sequence in range(4):
                for allocation in (0, 1):
                    with self.subTest(mode=name, sequence=sequence, allocation=allocation):
                        machines = [NativeModeFixture(self.images[k], mode, sequence, allocation)
                                    for k in ("custom19", "custom20")]
                        traces = [[], []]
                        for event in ("start", 1250, 1501, 2000, 2501, 3000, 3501,
                                      4000, 4501, 5000, 5501, 6000, 6501, 7000, "stop"):
                            states = []
                            for i, m in enumerate(machines):
                                m.trace.clear()
                                if event == "start":
                                    m.start()
                                    self.assertEqual(self.notes(m), list(FIRST_NOTES[mode]))
                                elif event == "stop":
                                    m.button(21)
                                    m.output_ticks()
                                    self.assertEqual(m.u8(0x20006E19), 0)
                                    self.assertTrue(m.quiet())
                                else:
                                    m.tick(event)
                                traces[i].extend(m.semantic_trace())
                                states.append((m.semantic_trace(), m.output_state(), m.sequencer_state()))
                            self.assertEqual(states[0], states[1], (name, sequence, allocation, event))
                        for trace in traces:
                            self.balanced(trace)
                        m = machines[1]
                        m.trace.clear()
                        for when in (7001, 8000, 10000):
                            m.tick(when)
                        self.assertFalse(self.notes(m))
                        self.assertTrue(m.quiet())
                        cases.append({"mode": name, "sequencer": sequence + 1,
                                      "allocation": allocation,
                                      "attacks": sum(e[0] == "midi_on" for e in traces[1])})
        self.coverage["legacy_playback"] = {"cases": cases, "compared":
            ["ordered MIDI and gate events", "all 8 CV and gate state records",
             "complete sequencer, steps and extra RAM", "scanned Stop and post-Stop silence"]}

    def test_all_modes_all_policies_pause_restart_and_balanced_midi(self):
        cases = []
        for mode, name in enumerate(MODE_NAMES):
            for sequence in range(4):
                # Resume may retain mode history. In particular Stochastic's
                # second attack sequence is not a fresh-start replay. Obtain
                # both MIDI contracts from the unchanged installed baseline.
                reference = NativeModeFixture(self.images["custom19"], mode, sequence)
                reference.byte(0x20000038, 1)
                reference_midi = []
                for boundary in ("pause", "stop"):
                    reference.trace.clear()
                    reference.start()
                    reference_midi.append([e for e in reference.semantic_trace()
                                           if e[0].startswith("midi_")])
                    reference.button(25 if boundary == "pause" else 21)
                    reference.output_ticks()
                    for when in (1251, 1501, 3000):
                        reference.tick(when)
                for allocation in range(4):
                    with self.subTest(mode=name, sequence=sequence, allocation=allocation):
                        m = NativeModeFixture(self.images["custom20"], mode, sequence, allocation)
                        m.byte(0x20000038, 1)
                        trace = []
                        for phase, boundary in enumerate(("pause", "stop")):
                            m.trace.clear()
                            m.start()
                            self.assertEqual([e for e in m.semantic_trace() if e[0].startswith("midi_")],
                                             reference_midi[phase])
                            trace.extend(m.semantic_trace())
                            if allocation == 3 and mode in (1, 2):
                                notes = sorted(FIRST_NOTES[mode])
                                self.assertEqual(m.pitches()[:len(notes)], notes)
                            m.button(25 if boundary == "pause" else 21)
                            trace.extend(m.semantic_trace())
                            self.assertEqual(m.u8(0x20006E19), 4 if boundary == "pause" else 0)
                            m.output_ticks()
                            self.assertTrue(m.quiet())
                            m.trace.clear()
                            for when in (1251, 1501, 3000):
                                m.tick(when)
                            self.assertFalse(self.notes(m))
                        self.balanced(trace)
                        cases.append({"mode": name, "sequencer": sequence + 1,
                                      "allocation": allocation})
        self.coverage["pause_restart"] = {"cases": cases,
            "policies": ["LRU", "LOW", "Unison", "SORT"],
            "scanned_pause_stop_and_restart": True, "MIDI_pairs_balanced": True}

    def test_sort_leaves_other_five_modes_exactly_equivalent_to_lru(self):
        cases = 0
        for mode in (0, 3, 4, 5, 6):
            for sequence in range(4):
                machines = [NativeModeFixture(self.images["custom20"], mode, sequence, p)
                            for p in (0, 3)]
                for event in ("start", 1501, 3000, "stop"):
                    states = []
                    for m in machines:
                        m.trace.clear()
                        if event == "start":
                            m.start()
                        elif event == "stop":
                            m.button(21)
                            m.output_ticks()
                            self.assertTrue(m.quiet())
                        else:
                            m.tick(event)
                        states.append((m.semantic_trace(), m.output_state(), m.sequencer_state()))
                    self.assertEqual(*states, (mode, sequence, event))
                cases += 1
        self.coverage["unaffected_SORT_modes"] = {"cases": cases, "exact_playback_and_RAM": True}

    def test_four_simultaneous_mixed_modes_all_slots_and_policies(self):
        cases = []
        for rotation in range(7):
            modes = [(rotation + index) % 7 for index in range(4)]
            for allocation in range(4):
                with self.subTest(modes=modes, allocation=allocation):
                    def fixture(label, policy):
                        result = NativeModeFixture(self.images[label], modes[0], allocation=policy)
                        for sequence, mode in enumerate(modes):
                            result.select(sequence)
                            result.initialize_mode(mode)
                        result.assign([(s, rank) for s in range(4) for rank in (0, 1)])
                        result.select(0)
                        result.button(25)
                        for sequence, mode in enumerate(modes):
                            result.select(sequence)
                            result.mode = mode
                            result.arm_first_clock()
                        # Play itself can produce a Stochastic attack. Keep
                        # that event when the first clock replaces its note.
                        result.tick(1000)
                        return result
                    reference = fixture("custom19", min(allocation, 2) if allocation != 3 else 0)
                    m = fixture("custom20", allocation)
                    trace, old_trace = m.semantic_trace(), reference.semantic_trace()
                    self.assertEqual([e for e in trace if e[0].startswith("midi_")],
                                     [e for e in old_trace if e[0].startswith("midi_")])
                    for sequence, mode in enumerate(modes):
                        self.assertTrue(any(e[:2] == ("midi_on", sequence) for e in trace))
                    m.button(21)
                    trace += m.semantic_trace()
                    m.output_ticks()
                    self.assertTrue(m.quiet())
                    self.balanced(trace)
                    for sequence in range(4):
                        m.select(sequence)
                        self.assertEqual(m.read(m.seq + 12, 8), b"\xff" * 8)
                    m.trace.clear()
                    for when in (1251, 1501, 3000):
                        m.tick(when)
                    self.assertFalse(self.notes(m))
                    self.assertTrue(m.quiet())
                    cases.append({"modes": [MODE_NAMES[i] for i in modes], "allocation": allocation})
        self.coverage["mixed_simultaneous_modes"] = {"cases": cases,
            "every_mode_on_each_of_four_slots": True, "all_eight_outputs_mapped": True,
            "scanned_Stop_quiet_and_MIDI_balanced": True}


if __name__ == "__main__":
    unittest.main(verbosity=2)
