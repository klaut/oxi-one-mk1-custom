"""Execute the integrated pitch hooks and original MkI MIDI/CV routing.

Output and unrelated modulation/timing services use the established explicit
fixtures. The extension, its call sites, scale/harmonizer (where specified),
voice routing, and tie adapter execute real instructions in the bounded image.
This is not physical timing, voltage, boot or complete scheduler validation.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_extended import build_candidate
from build_domino_patch import build
from emulate_domino import DominoEmulator, STEPS, EXTRA, SEQ
from firmware_machine import FirmwareMachine
from test_domino_extended_core import octets, SEQ as REF_SEQ, EXTRA as REF_EXTRA, STEPS as REF_STEPS


class ExtendedPlayback(DominoEmulator):
    percent = 0
    raw_random = 0
    flow = 0
    note_probability = 1
    real_pitch = False

    def _hook(self, uc, address, size, user):
        if address == 0x08055A6C:
            self._ret(self.percent)
        elif address == 0x08055AA0:
            self._ret(self.raw_random)
        elif address == 0x080554C4:
            self._ret(self.flow)
        elif address == 0x08036B98:
            self._ret(self.note_probability)
        elif self.real_pitch and address in (0x08047F5C, 0x0803EC44, 0x0803F000):
            pass
        else:
            super()._hook(uc, address, size, user)

    def settings(self, accumulator, global_=(0, 7, 0, -128, 0), *, index=0):
        self.write(STEPS + 0x440 + index * 16 + 6, octets(accumulator))
        self.write(EXTRA + 0x10, octets(global_))

    def signed(self, address, length=1):
        return int.from_bytes(self.uc.mem_read(address, length), "little", signed=True)


class DominoExtendedPlaybackTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.baseline, _ = build(source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(
            source, include_format=True, include_ui=True, include_playback=True)
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()

    def fixture(self, sequence=0):
        e = ExtendedPlayback(self.image, sequence=sequence)
        e.call(self.linked.symbols["domino_extension_init"], e.seq)
        return e

    def compare_default_outputs(self, expected, actual, prior, context):
        self.assertEqual((expected.events, expected.pitches(), expected.gates, bytes(expected.uc.mem_read(expected.seq, 0x638))),
                         (actual.events, actual.pitches(), actual.gates, bytes(actual.uc.mem_read(actual.seq, 0x638))), context)

    def test_default_controls_preserve_r7_output_and_sequence_state(self):
        cases = 0
        for sequence in range(4):
            for count in range(1, 5):
                for voice_mode in (0, 1):
                    a, b = DominoEmulator(self.baseline, sequence=sequence), self.fixture(sequence)
                    for e in (a, b): e.byte(EXTRA + 1, voice_mode)
                    old = (60, 64, 67, 72)[:count]
                    for notes, gate, previous_gate, active in (
                        (old, 50, 50, False), (old, 100, 50, True),
                        (old, 100, 100, True), ((60, 65, 69, 74)[:count], 50, 100, True),
                        (old, 101, 50, True), (old, 25, 101, True),
                    ):
                        prior = bytes(a.uc.mem_read(a.seq + 12, 4))
                        for e in (a, b):
                            e.events.clear()
                            e.step(notes, gate=gate, previous_gate=previous_gate, previous_active=active)
                        self.compare_default_outputs(a, b, prior, (sequence, count, voice_mode, gate, previous_gate))
                        cases += 1
        self.coverage["default_compatibility"] = {"event_and_sequence_comparisons": cases,
                                                "sequencers": 4, "voice_counts": [1, 2, 3, 4],
                                                "includes_poly_mono_tie_leg": True}

    def test_all_accumulator_modes_drive_every_voice_and_match_reference_state(self):
        events = 0
        for mode in range(7):
            for trigger_type in range(4):
                for global_enabled in (0, 1):
                    for increment in (-7, -1, 1, 7):
                        e = self.fixture(sequence=mode % 4)
                        accumulator = (increment, trigger_type, mode, 7, -7, 0, 0, -128, 0)
                        global_ = (global_enabled, 7, -7, -128, 0)
                        e.settings(accumulator, global_)
                        reference = FirmwareMachine(self.mkii, mki_init=False)
                        reference.byte(REF_SEQ + 1, 6)
                        reference.word(REF_SEQ + 8, REF_STEPS)
                        reference.word(REF_SEQ + 12, REF_EXTRA)
                        reference.write(REF_STEPS + 18, octets(accumulator))
                        reference.write(REF_EXTRA + 0x402, octets(global_))
                        reference.stub(0x08030E84, 0)
                        for percent in (0, 60, 61, 80, 81, 99, 0, 0):
                            e.percent = percent
                            reference.stub(0x0807AE58, percent)
                            expected = reference.call(0x0805E8F4, REF_SEQ, 0, 0, 1)
                            if expected & 0x80000000: expected -= 1 << 32
                            e.events.clear()
                            e.step((40, 44, 47, 52), previous_active=True)
                            self.assertEqual(e.pitches()[:4], [n + expected for n in (40, 44, 47, 52)])
                            self.assertEqual([event[2] for event in e.events if event[0] == "midi_on"],
                                             [n + expected for n in (40, 44, 47, 52)])
                            self.assertEqual(bytes(e.uc.mem_read(STEPS + 0x446, 9)), reference.read(REF_STEPS + 18, 9))
                            self.assertEqual(bytes(e.uc.mem_read(EXTRA + 0x10, 5)), reference.read(REF_EXTRA + 0x402, 5))
                            events += 1
        self.coverage["accumulator_output"] = {"note_events": events, "voices_per_event": 4,
                                               "reference": "Actual MkII accumulator instructions; zero modulation"}

    def test_probability_and_pitch_random_components_match_mkii(self):
        actual, expected = FirmwareMachine(self.image), FirmwareMachine(self.mkii, mki_init=False)
        probability_cases = random_cases = 0
        for lane in (0, 1):
            for cycle in range(12):
                actual.half(SEQ + 0x5A8 + lane * 2, cycle)
                expected.half(REF_SEQ + 0xB08 + lane * 2, cycle)
                for flow in (0, 1):
                    actual.stub(0x080554C4, flow)
                    expected.stub(0x0807C888, flow)
                    for percent in (0, 10, 11, 25, 26, 50, 51, 75, 76, 99):
                        actual.stub(0x08055A6C, percent)
                        expected.stub(0x0807AE58, percent)
                        for code in range(16):
                            self.assertEqual(actual.call(self.linked.symbols["domino_probability"], SEQ, lane, code),
                                             expected.call(0x08067A88, REF_SEQ, lane, code),
                                             (lane, cycle, flow, percent, code))
                            probability_cases += 1
        for extent in range(-7, 8):
            for percent in (0, 49, 50, 99):
                actual.stub(0x08055A6C, percent)
                expected.stub(0x0807AE58, percent)
                for raw in (0, 1, 7, 127, 254, 255):
                    actual.stub(0x08055AA0, raw)
                    expected.stub(0x0807ADF8, raw)
                    self.assertEqual(actual.call(self.linked.symbols["domino_note_random"], extent),
                                     expected.call(0x080653C0, 50, extent), (extent, percent, raw))
                    random_cases += 1
        self.coverage["probability_random_reference"] = {"probability_cases": probability_cases,
                                                         "pitch_range_cases": random_cases,
                                                         "boundary": "Injected identical random samples; actual conditional logic"}

    def test_tied_accumulated_chord_holds_pitch_and_changed_chord_advances(self):
        cases = 0
        for count in range(1, 5):
            e = self.fixture()
            e.settings((2, 0, 0, 7, 0, 0, 0, -128, 0))
            notes = (40, 44, 47, 52)[:count]
            e.step(notes)
            e.step(notes, gate=100, previous_active=True)
            self.assertEqual(e.pitches()[:count], [n + 2 for n in notes])
            e.events.clear()
            e.step(notes, gate=100, previous_gate=100, previous_active=True)
            self.assertEqual(e.pitches()[:count], [n + 2 for n in notes])
            self.assertFalse(any(event[0] in ("midi_on", "midi_off", "cv_on", "cv_off", "gate") for event in e.events))
            self.assertEqual(e.signed(STEPS + 0x44D), 2)
            changed = tuple(n + 1 for n in notes)
            e.events.clear()
            e.step(changed, previous_gate=100, previous_active=True)
            self.assertEqual(e.pitches()[:count], [n + 4 for n in changed])
            cases += 1
        self.coverage["accumulated_ties"] = {"cases": cases,
                                            "policy": "Hold the sounding offset on a tied identical chord; advance on a new chord"}

    def test_random_shift_is_uniform_and_failed_note_probability_still_updates_accumulator(self):
        e = self.fixture()
        e.settings((1, 0, 0, 7, 0, 0, 0, -128, 0))
        e.byte(STEPS + 0x444, 0x70)
        e.raw_random = 5
        e.step((40, 44, 47, 52))
        self.assertEqual(e.pitches()[:4], [45, 49, 52, 57])
        e.note_probability = 0
        e.events.clear()
        e.step((40, 44, 47, 52), previous_active=True)
        self.assertFalse(any(event[0] == "midi_on" for event in e.events))
        self.assertEqual(e.signed(STEPS + 0x44D), 1)
        e.note_probability = 1
        e.step((40, 44, 47, 52), previous_active=True)
        self.assertEqual(e.pitches()[:4], [47, 51, 54, 59])
        self.coverage["independent_probability"] = {"accumulator_advances_on_suppressed_note": True,
                                                    "uniform_random_shift": True}

    def test_offset_runs_before_real_scale_and_harmonizer_including_tied_upper_voices(self):
        scale_cases = harmon_cases = 0
        for scale in range(1, 32):
            for shift in (-7, -1, 1, 7):
                actual, expected = self.fixture(), ExtendedPlayback(self.baseline)
                actual.settings((0, 0, 6, 28, -28, 0, 0, shift, 0))
                for e in (actual, expected):
                    e.real_pitch = True
                    e.byte(e.seq + 0x273, scale)
                    e.byte(e.seq + 0x272, 60)
                    e.byte(e.seq + 0x2E2, 7)
                actual.step((14, 15, 16, 17))
                expected.step(tuple(n + shift for n in (14, 15, 16, 17)))
                self.assertEqual((actual.pitches(), actual.gates), (expected.pitches(), expected.gates))
                self.assertEqual([x[2] for x in actual.events if x[0] == "midi_on"],
                                 [x[2] for x in expected.events if x[0] == "midi_on"])
                scale_cases += 1

        def harmony(e, leader_mode, chord):
            e.real_pitch = True
            e.byte(SEQ, 0)
            e.byte(SEQ + 1, leader_mode)
            e.word(SEQ + 8, 0x20014000)
            e.byte(SEQ + 0x272, 60)
            e.byte(SEQ + 0x273, 1)
            e.byte(e.seq + 0x272, 60)
            e.byte(e.seq + 0x273, 0)
            e.byte(e.seq + 0x268, 0)
            e.byte(0x20000042, 2)
            offset, count = (0x1FF, 8) if leader_mode == 2 else (0x24, 7)
            e.write(0x20014000 + offset, bytes(chord) + bytes(count - len(chord)))

        for leader_mode in (1, 2):
            for shift in (3, 6, 9):
                for count in (2, 4):
                    actual = self.fixture(sequence=1)
                    actual.settings((0, 0, 6, 28, -28, 0, 0, shift, 0))
                    harmony(actual, leader_mode, (60, 64, 67))
                    notes = tuple(range(count))
                    actual.step(notes, gate=100)
                    before = actual.pitches()[:count]
                    actual.events.clear()
                    actual.step(notes, gate=100, previous_gate=100, previous_active=True)
                    self.assertFalse(any(x[0] in ("midi_on", "midi_off", "cv_on", "cv_off", "gate")
                                         for x in actual.events))
                    harmony(actual, leader_mode, (60, 65, 69))
                    actual.events.clear()
                    actual.step(notes, previous_gate=100, previous_active=True)
                    expected = ExtendedPlayback(self.baseline, sequence=1)
                    harmony(expected, leader_mode, (60, 65, 69))
                    expected.step(tuple(n + shift for n in notes))
                    self.assertEqual(actual.pitches()[0], before[0])  # Forces the upper-voice tie check.
                    self.assertNotEqual(actual.pitches()[1], before[1])
                    self.assertEqual((actual.pitches(), actual.gates), (expected.pitches(), expected.gates))
                    self.assertEqual([x[2] for x in actual.events if x[0] == "midi_on"],
                                     [x[2] for x in expected.events if x[0] == "midi_on"])
                    harmon_cases += 1
        self.coverage["real_pitch_pipeline"] = {"scale_cases": scale_cases, "scales": 31,
                                                "harmonized_tie_cases": harmon_cases,
                                                "unchanged_root_changed_upper_voices": True}


if __name__ == "__main__":
    unittest.main()
