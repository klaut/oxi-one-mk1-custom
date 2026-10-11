"""Audit existing Domino MIDI transposition; does not modify firmware.

Runs setup input, parsed MIDI dispatch, channel matching, transposition and real
pitch conversion. MIDI is injected after transport decoding; MIDI mappings,
ordinary keyboard preview/recording and display refresh are explicit stubs. Playback retains the
existing probability/modulation/deadline and electrical-output instrumentation.
The octave tests deliberately reproduce an unresolved official/r3 defect.
"""
from pathlib import Path
import hashlib
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from emulate_domino import DominoEmulator, SEQ, STEPS, REGS
from oxi_syx import Firmware
from test_domino_ui import DominoMenuFixture


class TransposePlayback(DominoEmulator):
    def __init__(self, image, *, sequence=0, scale=1, option=2, channel=0, mode=6, filtering=1):
        super().__init__(image, sequence=sequence)
        self.input_events = []
        for i in range(4):
            s = SEQ + i * 0x638
            self.byte(s, i)
            self.byte(s + 1, 6)
            self.byte(s + 0x2E1, 0)
            self.byte(s + 0x2E4, 255)  # Other sequencers do not match this MIDI channel.
        self.byte(self.seq + 1, mode)
        self.byte(self.seq + 0x273, scale)
        self.byte(self.seq + 0x272, 60)
        self.byte(self.seq + 0x2E1, option)
        self.byte(self.seq + 0x2E4, channel)
        self.midi_buffer = self.read_word(0x0802680C)
        config = self.read_word(0x08026810)
        self.byte(config + 3, 0)  # MIDI Thru disabled in this fixture.
        self.byte(config + 6, filtering)
        self.byte(self.read_word(0x08026814), sequence)
        # An empty edit range keeps the Mono comparison's unused pattern empty.
        # Domino's transpose application does not enter this pattern-edit loop.
        self.write(self.seq + 0xED, bytes([1]) * 8)
        self.write(self.seq + 0xF5, bytes(8))

    def _hook(self, uc, address, size, user):
        if address in (0x08047F5C, 0x0803F000, 0x0803EC44):
            return  # Execute actual normalization, scale conversion and harmonizer.
        if address in (0x08032468, 0x08032370):
            self._ret(0)  # No custom MIDI note mappings consume the input.
            return
        if address in (0x0805771C, 0x0802AB18, 0x0802A534):
            if address != 0x0805771C:
                self.input_events.append((address, *(uc.reg_read(r) for r in REGS)))
            self._ret()
            return
        super()._hook(uc, address, size, user)

    def note_on(self, channel, note):
        self.write(self.midi_buffer, bytes((0x90 | channel, note, 100)))
        self.call(0x08026500, 0)

    def note_off(self, channel, note):
        self.write(self.midi_buffer, bytes((0x80 | channel, note, 0)))
        self.call(0x08026500, 0)

    def transpose(self):
        return int.from_bytes(self.uc.mem_read(self.seq + 0x2E2, 1), "little", signed=True)


class DominoTransposeTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.images = {
            "official_6_0_8": Firmware.parse(
                (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes(), "mki").image,
            "experimental_r3": (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r3.bin").read_bytes(),
        }
        assert hashlib.sha256(cls.images["experimental_r3"]).hexdigest() == (
            "6e3f19e0b2d7276c664ba2d5cb54a65c49b43ed77994142def6be9262c5cb5f5")
        cls.coverage["scope"] = {
            "images": {k: hashlib.sha256(v).hexdigest() for k, v in cls.images.items()},
            "executed": ["setup dispatcher and editor", "parsed MIDI event and note-on/off dispatch",
                         "channel matching", "transpose conversion", "Domino playback",
                         "scale normalization and quantization", "CV routing and Stop"],
            "stubs": ["custom MIDI note mappings", "ordinary keyboard preview/recording branches", "display refresh",
                      "existing probability/modulation/deadline and output instrumentation"],
            "limits": "No USB/TRS/BLE ingress, full scheduler, physical controls, timing or voltage check",
        }

    def test_setup_option_is_editable_and_displays_off_same_and_channels(self):
        cases = 0
        for image in self.images.values():
            for sequence in range(4):
                m = DominoMenuFixture(image, sequencer=sequence)
                for setting in range(18):
                    if setting == 0:
                        m.byte(0x200092C4, 0x14)
                        m.call(0x080081A4, m.seq, 255)  # Initial menu paint, before any input.
                    else:
                        m.input(page=0x14, encoder=3, delta=1)
                    self.assertEqual(m.u8(m.seq + 0x2E1), setting)
                    self.assertEqual(m.labels()[3], "Trnsp")
                    self.assertEqual(m.values()[3], "OFF" if setting == 0 else
                                     "Same" if setting == 1 else f"Ch{setting - 1}")
                    cases += 1
                m.input(page=0x14, encoder=3, delta=1)
                self.assertEqual(m.u8(m.seq + 0x2E1), 17)
                m.input(page=0x14, encoder=3, delta=-30)
                self.assertEqual(m.u8(m.seq + 0x2E1), 0)
                cases += 2
        self.coverage["setup_options"] = {"cases": cases, "result": "OFF, Same, Ch1-Ch16 selectable"}

    def test_midi_channel_selection_rejection_latch_and_return_to_base(self):
        cases = 0
        for name, image in self.images.items():
            for sequence in range(4):
                for channel in range(16):
                    for policy in ("off", "same", "explicit"):
                        option = 0 if policy == "off" else 1 if policy == "same" else channel + 2
                        output_channel = (channel + 5) % 16 if policy == "explicit" else channel
                        e = TransposePlayback(image, sequence=sequence, option=option,
                                              channel=output_channel)
                        e.note_on((channel + 1) % 16, 62)
                        self.assertEqual(e.transpose(), 0)
                        e.input_events.clear()
                        e.note_on(channel, 62)
                        expected = 0 if policy == "off" else 2
                        self.assertEqual(e.transpose(), expected, (name, sequence, channel, policy))
                        if policy != "off":
                            self.assertEqual(e.input_events, [])  # No preview/recording dispatch.
                        e.note_off(channel, 62)
                        self.assertEqual(e.transpose(), expected)
                        e.note_on(channel, 60)
                        self.assertEqual(e.transpose(), 0)
                        for i in range(4):
                            if i != sequence:
                                self.assertEqual(e.uc.mem_read(SEQ + i * 0x638 + 0x2E2, 1), b"\0")
                        cases += 1
        self.coverage["midi_selection"] = {"cases": cases,
            "configuration": "MIDI channel filtering enabled",
            "verified": ["all 16 channels and four sequencers", "Same and explicit channel",
                         "OFF and wrong channel do not transpose", "Note Off retains offset",
                         "base note restores zero", "other sequencers remain unchanged"]}

    def test_filtered_and_unfiltered_input_routes(self):
        cases = 0
        for image in self.images.values():
            for sequence in range(4):
                for filtering in (0, 1):
                    for option in (0, 1, 2):
                        for incoming_channel in (0, 1):
                            e = TransposePlayback(image, sequence=sequence, option=option,
                                                  channel=0, filtering=filtering)
                            e.note_on(incoming_channel, 62)
                            accepts = (option == 2 and incoming_channel == 0) or (
                                option == 1 and (filtering == 0 or incoming_channel == 0))
                            self.assertEqual(e.transpose(), 2 if accepts else 0)
                            e.step((0, 4, 7, 12))
                            self.assertEqual([event[2] for event in e.events if event[0] == "midi_on"],
                                             [62, 66, 69, 74] if accepts else [60, 64, 67, 72])
                            cases += 1
        self.coverage["filtering_routes"] = {"cases": cases,
            "result": "Explicit Ch1 works with filtering on or off; OFF never transposes",
            "Same": "With filtering off, the selected sequencer accepts all incoming channels"}

    def test_accepted_notes_transpose_actual_domino_midi_and_cv_playback(self):
        cases = 0
        for name, image in self.images.items():
            for sequence in range(4):
                for scale, degrees, examples in (
                    (1, (0, 4, 7, 12), {62: (62, 66, 69, 74), 65: (65, 69, 72, 77)}),
                    (2, (0, 2, 4, 7), {62: (62, 65, 69, 74), 65: (65, 69, 72, 77)}),
                ):
                    for gate in (50, 100):
                        for count in range(1, 5):
                            for note, expected in examples.items():
                                e = TransposePlayback(image, sequence=sequence, scale=scale)
                                e.step(degrees[:count], gate=gate)
                                stored = bytes(e.uc.mem_read(STEPS, 17))
                                e.note_on(0, note)
                                self.assertEqual(bytes(e.uc.mem_read(STEPS, 17)), stored)
                                e.events.clear()
                                e.step(degrees[:count], previous_gate=gate, previous_active=True)
                                self.assertEqual([event[2] for event in e.events if event[0] == "midi_on"],
                                                 list(expected[:count]))
                                cv_count = 1 if name == "official_6_0_8" else count
                                self.assertEqual(e.pitches()[:cv_count], list(expected[:cv_count]))
                                self.assertEqual(e.gates[:4], [1] * cv_count + [0] * (4 - cv_count))
                                e.call(0x08047BC8, e.seq, 0)
                                self.assertEqual(e.gates, [0] * 8)
                                cases += 1
        self.coverage["playback"] = {"cases": cases,
            "verified": ["Chromatic and Major musical examples", "one through four notes",
                         "normal and TIE transitions", "stored Domino steps unchanged", "Stop release"],
            "official_CV": "Only Voice 1, the previously established official limitation",
            "patched_CV": "All four voices track the transposed MIDI pitches"}

    def test_existing_octave_loss_is_reproduced_with_mono_positive_control(self):
        cases = 0
        for name, image in self.images.items():
            for scale in range(1, 32):
                for note in (48, 60, 72):
                    domino = TransposePlayback(image, scale=scale)
                    mono = TransposePlayback(image, scale=scale, mode=0)
                    domino.note_on(0, note)
                    mono.note_on(0, note)
                    self.assertEqual(domino.transpose(), 0)
                    self.assertEqual((mono.transpose() > 0) - (mono.transpose() < 0),
                                     (note > 60) - (note < 60))
                    cases += 1
            examples = []
            for note, actual, intended in ((48, 0, -12), (50, 2, -10), (59, 11, -1),
                                           (60, 0, 0), (62, 2, 2), (72, 0, 12), (74, 2, 14)):
                domino = TransposePlayback(image)
                mono = TransposePlayback(image, mode=0)
                domino.note_on(0, note)
                mono.note_on(0, note)
                self.assertEqual(domino.transpose(), actual)
                self.assertEqual(mono.transpose(), intended)
                domino.step((0, 4, 7, 12))
                sounding = [event[2] for event in domino.events if event[0] == "midi_on"]
                self.assertEqual(sounding, [60 + actual, 64 + actual, 67 + actual, 72 + actual])
                examples.append({"input_note": note, "Domino_offset": actual,
                                 "Mono_offset": intended, "Domino_notes": sounding})
                cases += 1
            self.coverage.setdefault("octave_loss_examples", {})[name] = examples
        self.coverage["octave_loss"] = {"cases": cases, "scales": 31,
            "result": "UNRESOLVED: Domino discards the octave component; Mono retains it",
            "affected": ["official 6.0.8", "experimental r3"],
            "cause": "0x080245d0 returns Domino octave degrees in one output; 0x080483ac reads the other"}


if __name__ == "__main__":
    unittest.main(verbosity=2)
