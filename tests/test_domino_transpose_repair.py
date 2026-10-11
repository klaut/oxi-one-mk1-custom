"""Execute the r6 octave repair and compare the unchanged r5 behavior.

Pure transpose conversion uses the actual helpers and pattern dispatcher, with
an empty edit range and only display refresh stubbed. MIDI/playback tests use
the existing explicit ingress/output and scheduler boundaries. No device I/O.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import BASE, CAVE, END, build, thumb_branch
from firmware_machine import FirmwareMachine
from oxi_syx import Firmware
from test_domino_transpose import TransposePlayback, SEQ, STEPS

SCALE_TABLE = 0x08076DE4
TRANSPOSE_START = 0x08048422
TRANSPOSE_END = 0x0804843E


def scale_notes(image, scale):
    row = SCALE_TABLE + scale * 20 - BASE
    return tuple(image[row + 4:row + 4 + image[row + 16]])


def degree_for_note(notes, note, base, key):
    octave, pitch_class = divmod(note - base - key, 12)
    # Stock policy rounds an input between scale notes upward.
    degree = next(i for i, pitch in enumerate((*notes, 12)) if pitch >= pitch_class)
    return octave * len(notes) + degree


def transpose_value(machine, sequence=SEQ):
    return int.from_bytes(machine.read(sequence + 0x2E2, 1), "little", signed=True)


def converter(image, mode, scale, *, base=60, key=0):
    m = FirmwareMachine(image)
    m.byte(SEQ, 0)
    m.byte(SEQ + 1, mode)
    m.byte(SEQ + 0x273, scale)
    m.byte(SEQ + 0x272, base)
    m.byte(SEQ + 0x268, key)
    m.write(SEQ + 0xED, bytes([1]) * 8)
    m.write(SEQ + 0xF5, bytes(8))
    m.stub(0x0805771C)  # Screen refresh only; no musical helpers replaced.
    return m


class DominoTransposeRepairTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.stock = Firmware.parse(cls.source, "mki").image
        cls.r5_syx, cls.r5, cls.r5_manifest = build(cls.source, revision="r5")
        cls.syx, cls.image, cls.manifest = build(cls.source, revision="r6")
        cls.coverage["revision"] = cls.manifest

    def test_exact_in_place_change_preserves_r5_payload_and_container(self):
        self.assertEqual(hashlib.sha256(self.r5_syx).hexdigest(),
                         "d48b5b2f05f1cbf39171813fecfa78b4d8c9160d2936fe21533b4ba2bc711a93")
        self.assertEqual(len(self.source), len(self.syx))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(self.image[CAVE - BASE:END - BASE], self.r5[CAVE - BASE:END - BASE])
        self.assertEqual(self.manifest["payload_bytes"], 1240)
        self.assertEqual(self.manifest["symbols"], self.r5_manifest["symbols"])
        changed = {BASE + i for i, (old, new) in enumerate(zip(self.r5, self.image)) if old != new}
        self.assertEqual(changed, set(range(TRANSPOSE_START, TRANSPOSE_END)))
        self.assertEqual(self.manifest["changed_image_bytes"], 1348)
        self.assertEqual(self.image[0x0804842A - BASE:0x0804842E - BASE],
                         thumb_branch(0x0804842A, 0x0803EF50, link=True))
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        decoded = list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(
            self.image[TRANSPOSE_START - BASE:TRANSPOSE_END - BASE], TRANSPOSE_START))
        self.assertEqual([(i.mnemonic, i.op_str) for i in decoded if i.mnemonic in ("beq", "bl", "b")],
                         [("beq", "#0x80483e6"), ("bl", "#0x803ef50"), ("b", "#0x80483e8")])
        for wrong in (self.r5_syx, self.syx):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build(wrong, revision="r6")
        self.coverage["integrity"] = {
            "r5_reproducible": True, "r5_to_r6_changed_bytes": len(changed),
            "unchanged": ["r5 payload and symbols", "image length and packet count",
                          "vectors", "initialized SRAM", "pattern layouts", "shared pitch helpers"],
            "block": [hex(TRANSPOSE_START), hex(TRANSPOSE_END)],
        }

    def test_all_named_scales_keys_and_midi_notes_keep_signed_octave_degrees(self):
        cases = 0
        configurations = [(60, key) for key in range(12)] + [(base, key)
                          for base in (0, 108) for key in (0, 11)]
        for scale in range(1, 32):
            notes = scale_notes(self.image, scale)
            for base, key in configurations:
                m = converter(self.image, 6, scale, base=base, key=key)
                for note in range(128):
                    m.call(0x080483AC, SEQ, note)
                    self.assertEqual(transpose_value(m), degree_for_note(notes, note, base, key),
                                     (scale, base, key, note))
                    cases += 1
        examples = []
        old, new = converter(self.r5, 6, 1), converter(self.image, 6, 1)
        for note, before, after in ((48, 0, -12), (50, 2, -10), (59, 11, -1),
                                   (60, 0, 0), (62, 2, 2), (72, 0, 12), (74, 2, 14)):
            old.call(0x080483AC, SEQ, note)
            new.call(0x080483AC, SEQ, note)
            self.assertEqual(transpose_value(old), before)
            self.assertEqual(transpose_value(new), after)
            examples.append({"input": note, "r5_offset": before, "r6_offset": after})
        self.coverage["signed_conversion"] = {
            "cases": cases, "scales": 31, "midi_notes": "0-127",
            "configurations": configurations, "examples": examples,
            "policy": "Signed scale degrees, retaining stock upward quantization between scale notes",
            "stubs": ["screen refresh"], "pattern_edit_range": "empty",
        }

    def test_other_modes_and_harmon_bypass_are_identical_to_r5(self):
        cases = 0
        for mode in range(6):
            for scale in range(1, 32):
                old, new = converter(self.r5, mode, scale), converter(self.image, mode, scale)
                for base, key, inputs in ((60, 0, range(128)),
                                         (0, 11, (0, 1, 11, 12, 59, 60, 72, 126, 127)),
                                         (108, 11, (0, 1, 11, 12, 59, 60, 72, 126, 127))):
                    for m in (old, new):
                        m.byte(SEQ + 0x272, base)
                        m.byte(SEQ + 0x268, key)
                    for note in inputs:
                        old.call(0x080483AC, SEQ, note)
                        new.call(0x080483AC, SEQ, note)
                        self.assertEqual(new.read(SEQ, 0x638), old.read(SEQ, 0x638),
                                         (mode, scale, base, key, note))
                        cases += 1
        for mode in (0, 1, 3, 4, 5, 6):  # Chord cannot select HARMON.
            old, new = converter(self.r5, mode, 0), converter(self.image, mode, 0)
            for m in (old, new):
                m.byte(SEQ + 0x2E2, 5)
            for note in range(128):
                old.call(0x080483AC, SEQ, note)
                new.call(0x080483AC, SEQ, note)
                self.assertEqual(transpose_value(new), 5)
                self.assertEqual(new.read(SEQ, 0x638), old.read(SEQ, 0x638))
                cases += 1
        self.coverage["unchanged_modes"] = {
            "cases": cases, "modes": ["Mono", "Poly", "Chord", "Multitrack", "Stochastic", "Matriceal"],
            "result": "Complete sequencer RAM matches r5 after conversion; HARMON bypass unchanged",
            "pattern_edit_range": "empty", "stubs": ["screen refresh"],
        }

    def test_midi_octaves_reach_all_playback_voices_and_stop_releases_them(self):
        cases = 0
        for sequence in range(4):
            for scale, degrees in ((1, (0, 4, 7, 12)), (2, (0, 2, 4, 7)), (13, (0, 1, 4, 6))):
                notes = scale_notes(self.image, scale)
                for key in (0, 5):
                    for gate in (50, 100):
                        for count in range(1, 5):
                            for input_note in (24, 48, 59, 60, 62, 72, 96):
                                e = TransposePlayback(self.image, sequence=sequence, scale=scale)
                                e.byte(e.seq + 0x268, key)
                                e.step(degrees[:count], gate=gate)
                                stored = bytes(e.uc.mem_read(STEPS, 17))
                                e.note_on(0, input_note + key)
                                shift = degree_for_note(notes, input_note + key, 60, key)
                                self.assertEqual(e.transpose(), shift)
                                self.assertEqual(bytes(e.uc.mem_read(STEPS, 17)), stored)
                                e.note_off(0, input_note + key)
                                self.assertEqual(e.transpose(), shift)
                                e.step(degrees[:count], previous_gate=gate, previous_active=True)
                                expected = [60 + key + 12 * ((degree + shift) // len(notes))
                                            + notes[(degree + shift) % len(notes)]
                                            for degree in degrees[:count]]
                                sounding = set()
                                for event in e.events:
                                    if event[0] == "midi_on":
                                        sounding.add(event[2])
                                    elif event[0] == "midi_off":
                                        sounding.discard(event[2])
                                self.assertEqual(sorted(sounding), sorted(expected),
                                                 (sequence, scale, key, gate, count, input_note))
                                self.assertEqual(e.pitches()[:count], expected)
                                self.assertEqual(e.gates[:4], [1] * count + [0] * (4 - count))
                                e.events.clear()
                                e.call(0x08047BC8, e.seq, 0)
                                self.assertEqual(e.gates, [0] * 8)
                                self.assertTrue(set(expected) <= {v[2] for v in e.events if v[0] == "midi_off"})
                                cases += 1
        self.coverage["octave_playback"] = {
            "cases": cases, "scales": ["Chromatic", "Major", "Blues"],
            "verified": ["all four sequencers", "one through four voices", "upward and downward octaves",
                         "negative intervals", "TIE and normal transitions", "Note Off keeps transpose",
                         "stored steps unchanged", "MIDI/CV pitch agreement", "Stop releases MIDI and gates"],
            "limits": "Parsed MIDI input; hardware I/O and unrelated scheduler services instrumented as in the prior audit",
        }

    def test_midi_routing_and_existing_setup_checks_on_r6(self):
        from test_domino_transpose import DominoTransposeTests
        prior = DominoTransposeTests()
        prior.images = {"experimental_r6": self.image}
        prior.coverage = {}
        methods = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(prior))
                   if name != "test_existing_octave_loss_is_reproduced_with_mono_positive_control"]
        for name in methods:
            with self.subTest(prior_check=name):
                getattr(prior, name)()
        cases = 0
        for sequence in range(4):
            for filtering in (0, 1):
                for option in (0, 1, 2):
                    for channel in (0, 1):
                        e = TransposePlayback(self.image, sequence=sequence, filtering=filtering,
                                              option=option, channel=0)
                        accepts = (option == 2 and channel == 0) or (
                            option == 1 and (filtering == 0 or channel == 0))
                        for note in (48, 59, 72, 60):
                            e.note_on(channel, note)
                            self.assertEqual(e.transpose(), note - 60 if accepts else 0)
                            e.note_off(channel, note)
                            self.assertEqual(e.transpose(), note - 60 if accepts else 0)
                            for other in range(4):
                                if other != sequence:
                                    self.assertEqual(bytes(e.uc.mem_read(SEQ + other * 0x638 + 0x2E2, 1)), b"\0")
                            cases += 1
        self.coverage["midi_routing"] = {
            "octave_cases": cases, "reused_checks": methods, "previous_results_on_r6": prior.coverage,
            "verified": ["OFF", "Same", "explicit channels", "filtering on/off", "wrong-channel rejection",
                         "Note Off latches transpose", "base note resets offset", "sequencer isolation"],
        }

    def test_chord_scales_keyboard_and_prior_repairs_on_r6(self):
        from test_chord_scales import ChordScaleTests
        prior = ChordScaleTests()
        prior.source, prior.stock = self.source, self.stock
        prior.syx, prior.image, prior.manifest = self.syx, self.image, self.manifest
        prior.r4_syx, prior.r4, _ = build(self.source, revision="r4")
        prior.coverage = {}
        methods = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(prior))
                   if name != "test_guarded_changes_fit_original_packets_and_r4_is_reproducible"]
        for name in methods:
            with self.subTest(prior_check=name):
                getattr(prior, name)()
        self.coverage["candidate_regressions"] = {
            "reused_r5_checks": methods, "results_on_r6": prior.coverage,
        }


if __name__ == "__main__":
    unittest.main(verbosity=2)
