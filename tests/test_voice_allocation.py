"""Reproduce the legacy Chord/Poly CV allocation report in MkI 6.0.8.

The actual allocation, note-release, settings and per-voice playback instructions
run. This does not boot a device or test its DAC, timing or complete UI workflow.
Tests which assert the observed limitation are reproductions, not evidence of a
fix. The existing Domino candidate must retain the same Chord/Poly behavior.
"""
import hashlib
from itertools import permutations
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from emulate_domino import DominoEmulator, EXTRA, STEPS
from firmware_machine import FirmwareMachine

ALLOC_SETTING = 0x20000030
NAMES = ("LRU", "LOW", "Unison")


class AllocationEmulator(DominoEmulator):
    """Reuse peripheral instrumentation, with real Poly pitch conversion."""

    def __init__(self, image, mode, allocation, *, sequence=0, voices=(0, 1, 2, 3)):
        super().__init__(image, sequence=sequence, voices=voices)
        self.byte(self.seq + 1, mode)
        self.byte(ALLOC_SETTING, allocation)
        self.byte(self.seq + 0x272, 60)
        self.byte(self.seq + 0x273, 1)  # chromatic
        self.byte(EXTRA + 0x33, 7)
        # Derive allocator capacity from actual assignments, using stock code.
        self.call(0x08019E2C)

    def _hook(self, uc, address, size, user):
        if address in (0x080370CC, 0x08055A6C, 0x080161F0):
            # Chord generation is supplied as a fixture, probability succeeds,
            # and the settings renderer is omitted. Allocation is never stubbed.
            self._ret(0)
        elif address in (0x0803F000, 0x0803EC44, 0x08037500):
            # Execute real quantization and held-note checks, unlike the
            # deterministic helpers used in the narrower Domino patch tests.
            return
        else:
            super()._hook(uc, address, size, user)

    def on(self, note):
        self.call(0x08019528, self.seq, note, 96, 50, stack=(0, 255))

    def off(self, note):
        self.call(0x08018FB8, self.seq, note, 255, 50)

    def first_chord_step(self, notes):
        self.write(STEPS, bytes(60))
        self.write(STEPS, bytes(notes) + b"\xff" * (8 - len(notes)))
        self.byte(STEPS + 9, 96)
        self.byte(STEPS + 11, 50)
        self.write(STEPS + 40, b"\xff" * 8)
        self.byte(self.seq + 0x106, 0)
        self.byte(self.seq + 0xE5, 2)  # previous, empty step
        for voice in range(8):
            self.call(0x08037C58, self.seq, voice)

    def first_poly_step(self, notes):
        self.write(STEPS, bytes(124))
        self.write(STEPS + 7, b"\xff" * 7)
        for voice, note in enumerate(notes):
            self.byte(STEPS + 7 + voice, note % 12)
            self.byte(STEPS + 14 + voice, 96)
            self.byte(STEPS + 21 + voice, note // 12 - 5)
            self.byte(STEPS + 28 + voice, 50)
        self.byte(STEPS + 61, 1)
        self.byte(self.seq + 0x106, 0)
        self.byte(self.seq + 0xE5, 1)
        for voice in range(7):
            self.call(0x08037540, self.seq, voice)


class VoiceAllocationTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        paths = {
            "official_6_0_8": ROOT / "firmware/decoded/oxi_one_6_0_8.bin",
            "experimental_domino_r1": ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r1.bin",
        }
        digests = {
            "official_6_0_8": "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d",
            "experimental_domino_r1": "32ddedc27cd14f22ca1fbc69c2ab1a2b81d55a2eb5c370f408bef4ba9018b211",
        }
        cls.images = {label: path.read_bytes() for label, path in paths.items()}
        for label, data in cls.images.items():
            if hashlib.sha256(data).hexdigest() != digests[label]:
                raise ValueError("Voice allocation audit requires its pinned images")
        cls.coverage["images"] = digests
        cls.coverage["source_report"] = (
            "https://legacy.oxiinstruments.com/forum/d/1754-voice-allocation-in-chordpoly-with-cv"
        )

    def test_setting_has_three_choices_and_no_pitch_rank_mode(self):
        cases = 0
        for image in self.images.values():
            m = FirmwareMachine(image)
            m.stub(0x080161F0, 0, name="settings_renderer")
            self.assertEqual([m.cstring(m.u32(0x2000018C + i * 4)) for i in range(3)],
                             list(NAMES))
            for initial in range(3):
                for delta in (-10, -1, 0, 1, 10):
                    m.byte(0x20006E48, initial)
                    m.byte(0x20006E4B, 24)
                    m.call(0x08016488, delta, 128)
                    self.assertEqual(m.u8(ALLOC_SETTING), min(2, max(0, initial + delta)))
                    cases += 1
        self.coverage["setting"] = {"cases": cases, "choices": list(NAMES)}

    def test_retained_notes_prevent_fixed_pitch_order_in_every_mode(self):
        cases = 0
        for image in self.images.values():
            for mode in (1, 2):
                for allocation in range(3):
                    for sequence in range(4):
                        e = AllocationEmulator(image, mode, allocation, sequence=sequence)
                        for note in (60, 64, 67, 72):
                            e.on(note)
                        self.assertEqual(e.pitches()[:4], [60, 64, 67, 72])
                        for note in (67, 72):
                            e.off(note)
                        # Hold C and E; add the lower A and upper A.
                        for note in (57, 69):
                            e.on(note)
                        self.assertEqual(e.pitches()[:4], [60, 64, 57, 69])
                        self.assertEqual(e.gates[:4], [1] * 4)
                        self.assertNotEqual(e.pitches()[0], 57)
                        cases += 1
        self.coverage["retained_note_reproduction"] = {
            "cases": cases, "modes": ["Poly", "Chord"], "allocations": list(NAMES),
            "initial_output_notes": [60, 64, 67, 72],
            "held_notes": [60, 64], "new_notes": [57, 69],
            "observed_output_notes": [60, 64, 57, 69],
            "desired_pitch_order": [57, 60, 64, 69],
            "boundary": "Direct actual CV note-on/off calls, not a complete sequencer tie gesture",
        }

    def test_arrival_order_is_preserved_instead_of_pitch_rank(self):
        cases = 0
        for image in self.images.values():
            for mode in (1, 2):
                for allocation in range(3):
                    for order in permutations((60, 64, 67, 71)):
                        e = AllocationEmulator(image, mode, allocation)
                        for note in order:
                            e.on(note)
                        self.assertEqual(e.pitches()[:4], list(order))
                        cases += 1
        self.coverage["arrival_order"] = {"cases": cases, "orders_per_combination": 24}

    def test_single_output_low_is_lowest_onset_priority_not_chord_root(self):
        cases = 0
        for image in self.images.values():
            for mode in (1, 2):
                for allocation in range(3):
                    for order in permutations((60, 64, 67, 71)):
                        e = AllocationEmulator(image, mode, allocation, voices=(0,))
                        for note in order:
                            e.on(note)
                        expected = min(order) if allocation == 1 else order[-1]
                        self.assertEqual(e.pitches()[0], expected)
                        cases += 1
                # C major in first inversion: E is lowest, C is the chord root.
                e = AllocationEmulator(image, mode, 1, voices=(0,))
                for note in (64, 67, 72):
                    e.on(note)
                self.assertEqual(e.pitches()[0], 64)
                e.off(64)
                self.assertEqual(e.gates[0], 0)
                self.assertEqual(e.pitches()[0], 64)
                # It does not restore the higher held notes it declined to allocate.
                cases += 1
        self.coverage["single_voice_priority"] = {
            "cases": cases, "LOW": "minimum note during these note-on fixtures",
            "LRU_and_Unison": "last note during these note-on fixtures",
            "C_major_first_inversion": {"notes": [64, 67, 72], "LOW_output": 64},
            "release_lowest_while_others_held": "gate closes; no higher-note restoration",
        }

    def test_chord_and_poly_playback_exhibit_voice_stealing(self):
        cases = 0
        observed = []
        for label, image in self.images.items():
            for mode in (1, 2):
                for allocation in range(3):
                    for count in (1, 3, 4):
                        e = AllocationEmulator(image, mode, allocation, voices=tuple(range(count)))
                        notes = (60, 64, 67, 71)
                        if mode == 1:
                            e.first_poly_step(notes)
                        else:
                            e.first_chord_step(notes)
                        expected = list(notes[:count])
                        if count < 4 and allocation != 1:
                            expected[0] = 71
                        self.assertEqual(e.pitches()[:count], expected)
                        self.assertEqual(e.gates[:count], [1] * count)
                        self.assertEqual([event[2] for event in e.events if event[0] == "midi_on"],
                                         list(notes))
                        observed.append({"image": label, "mode": mode,
                                         "allocation": NAMES[allocation],
                                         "assigned_outputs": count, "output_notes": expected})
                        cases += 1
        self.coverage["per_voice_playback"] = {
            "cases": cases, "input_notes": [60, 64, 67, 71], "observed": observed,
            "boundary": "Real per-voice playback and CV allocation; Chord generation supplied",
        }

    def test_unison_release_anomaly_is_reproduced_separately(self):
        cases = 0
        for image in self.images.values():
            for mode in (1, 2):
                for sequence in range(4):
                    e = AllocationEmulator(image, mode, 2, sequence=sequence)
                    for note in (60, 64, 67, 72):
                        e.on(note)
                    for note in (67, 72):
                        e.off(note)
                    for note in (57, 69):
                        e.on(note)
                    for note in (60, 64, 57):
                        e.off(note)
                    # The fallback has selected E (64), which was already
                    # released, for output 3. Only A (69) is still allocated.
                    self.assertEqual(e.pitches()[:4], [69, 69, 64, 69])
                    e.off(69)
                    for allocator in (0x2000983C, 0x20009884):
                        self.assertEqual(e.uc.mem_read(allocator + sequence * 18 + 17, 1), b"\0")
                    self.assertEqual(e.gates[:4], [0, 0, 1, 0])
                    self.assertEqual(e.uc.mem_read(0x10000000 + 2 * 0x6C + 0x16, 1), b"\x01")
                    cases += 1
        self.coverage["unison_release_anomaly"] = {
            "cases": cases, "release_order": [60, 64, 57, 69],
            "final_output_notes": [69, 69, 64, 69], "final_gate_writes": [0, 0, 1, 0],
            "final_allocator_active_counts": [0, 0],
            "status": "Reproduced in bounded routing calls; full scheduler and hardware pending",
        }


if __name__ == "__main__":
    unittest.main(verbosity=2)
