"""All-mode scale access and real Chord generation in experimental r5.

Runs pinned Thumb selectors, names, chord functions, voicings and RAM save/load.
Output playback instruments MIDI/GPIO/CV release and stubs independent clock,
probability and modulation services. No device, flash, electrical or timing test.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import build, BASE, CAVE, END
from firmware_machine import FirmwareMachine
from oxi_syx import Firmware
from test_domino_harmonizer import selector_fixture
from test_port_audit import SEQ, EXTRA, INPUT, OUT
from test_voice_allocation import AllocationEmulator
from emulate_domino import STEPS as PLAYBACK_STEPS

STEPS = 0x20018000
SCALE_TABLE = 0x08076DE4
MODE_NAMES = ("Mono", "Poly", "Chord", "Multitrack", "Stochastic", "Matriceal", "Domino")


class ChordFixture(FirmwareMachine):
    def __init__(self, image):
        super().__init__(image)
        self.word(SEQ + 4, STEPS)
        self.word(SEQ + 8, EXTRA)
        self.byte(SEQ + 1, 2)
        self.byte(SEQ + 0x272, 48)
        self.byte(SEQ + 0x273, 2)
        self.byte(EXTRA + 0x181, 255)  # No added bass note.
        self.byte(EXTRA + 0x183, 1)    # Root-position defaults; no automatic voicing.
        self.write(STEPS, b"\xff" * (128 * 20))

    def configure(self, scale, bank=1, key=0):
        self.byte(SEQ + 0x273, scale)
        self.byte(SEQ + 0x274, scale)
        self.byte(SEQ + 0x268, key)
        self.byte(EXTRA + 0x182, bank)

    def scale_notes(self, scale):
        t = SCALE_TABLE + scale * 20
        return tuple(self.read(t + 4, self.u8(t + 16)))

    def keyboard(self, degree, variation=0, voicing=0, stretch=0, octave=0):
        scale, key = self.u8(SEQ + 0x273), self.u8(SEQ + 0x268)
        notes = self.scale_notes(scale)
        root = 48 + key + 12 * (degree // len(notes)) + notes[degree % len(notes)] + octave
        self.write(INPUT - 16, b"\xa5" * 16 + b"\xff" * 8 + b"\xa5" * 16)
        self.write(OUT, bytes(32))
        # The keyboard quantizer supplies a degree within one octave and an
        # absolute input pitch; stored grid degrees can span the next octave.
        self.call(0x0800D76C, SEQ, INPUT, degree % len(notes), root,
                  stack=(variation, voicing, stretch, OUT))
        return tuple(v for v in self.read(INPUT, 8) if v != 255), self.cstring(OUT)

    def step(self, degree, variation=0, voicing=0, stretch=0, octave=0):
        record = bytearray(20)
        record[:8] = b"\xff" * 8
        record[8:12] = bytes((degree, 96, octave & 255, 50))
        self.write(STEPS, record)
        self.byte(EXTRA + 1, variation)
        self.byte(EXTRA + 0x81, voicing)
        self.byte(EXTRA + 0x101, stretch)
        self.call(0x080457CC, SEQ, 0)
        return tuple(v for v in self.read(STEPS, 8) if v != 255)


class ChordPlayback(AllocationEmulator):
    def _hook(self, uc, address, size, user):
        if address in (0x080370CC, 0x08047F5C):
            return  # Generate the actual chord and normalize real scale degrees.
        super()._hook(uc, address, size, user)

    def generated_step(self, scale, bank, degree, key=0):
        self.byte(self.seq + 0x273, scale)
        self.byte(self.seq + 0x268, key)
        self.byte(EXTRA + 0x181, 255)
        self.byte(EXTRA + 0x182, bank)
        self.byte(EXTRA + 0x183, 1)
        self.write(PLAYBACK_STEPS, bytes(60))
        self.write(PLAYBACK_STEPS, b"\xff" * 8)
        self.byte(PLAYBACK_STEPS + 8, degree)
        self.byte(PLAYBACK_STEPS + 9, 96)
        self.byte(PLAYBACK_STEPS + 11, 50)
        self.write(PLAYBACK_STEPS + 40, b"\xff" * 9)
        self.byte(self.seq + 0x106, 0)
        self.byte(self.seq + 0xE5, 2)
        for voice in range(8):
            self.call(0x08037C58, self.seq, voice)
        return tuple(v for v in self.uc.mem_read(PLAYBACK_STEPS, 8) if v != 255)


class ChordScaleTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.stock = Firmware.parse(cls.source, "mki").image
        cls.r4_syx, cls.r4, _ = build(cls.source, revision="r4")
        cls.syx, cls.image, cls.manifest = build(cls.source, revision="r5")
        cls.coverage["revision"] = cls.manifest

    def test_guarded_changes_fit_original_packets_and_r4_is_reproducible(self):
        self.assertEqual(hashlib.sha256(self.r4_syx).hexdigest(),
                         "810a3f975fd72927d27777483b473dbcea079a125584aa9695d87543a45799b9")
        self.assertEqual(len(self.source), len(self.syx))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertLessEqual(CAVE + self.manifest["payload_bytes"], END)
        allowed = set(range(CAVE + 884, END))
        for a, length in ((0x0804B8E0, 2), (0x0804B8E4, 2), (0x0804B5AA, 2),
                          (0x080457F6, 2), (0x08037146, 2), (0x0801158A, 2),
                          (0x0801258C, 2), (0x0801263A, 2), (0x08045A86, 2),
                          (0x080487B6, 2),
                          (0x080451A4, 4), (0x0803718C, 4), (0x0800D812, 2),
                          (0x08010348, 2), (0x080126D4, 2), (0x08037186, 4),
                          (0x08045800, 2), (0x080458A4, 2), (0x08045F6C, 2)):
            allowed.update(range(a, a + length))
        for scale in range(13, 32):
            row = SCALE_TABLE + scale * 20
            count = self.stock[row + 16 - BASE]
            allowed.update(range(row + 4 + count, row + 16))
        changed = {BASE + i for i, (a, b) in enumerate(zip(self.r4, self.image)) if a != b}
        self.assertLessEqual(changed, allowed)
        self.assertEqual(self.image[0x08077FD0 - BASE:CAVE - BASE],
                         self.stock[0x08077FD0 - BASE:CAVE - BASE])

    def test_all_modes_select_every_named_scale_with_confirmation_on_and_off(self):
        cases = 0
        original_limits = {}
        for mode in range(7):
            m, s = selector_fixture(self.r4, mode=mode)
            m.call(0x0804B850, s, 63, 1)
            original_limits[MODE_NAMES[mode]] = m.u8(s + 0x274)
            for confirm in (0, 1):
                m, s = selector_fixture(self.image, mode=mode)
                m.stub(0x08006CE0)  # Hardware CRC used by undo capture on confirm.
                m.byte(0x20000049, confirm)
                m.write(m.u32(s + 4), b"\xff" * 0x2000)
                for scale in range(1, 32):
                    before = m.u8(s + 0x273)
                    m.call(0x0804B850, s, int(scale != 1), 1)
                    self.assertEqual(m.u8(s + 0x274), scale, (mode, confirm, scale))
                    self.assertEqual(m.u8(s + 0x273), before if confirm else scale)
                    if confirm:
                        m.call(0x0804B514, s, 33, 1, 1)
                    self.assertEqual(m.u8(s + 0x273), scale)
                    # A separate direct-selection path must accept this ID too.
                    m.call(0x0804B514, s, scale, 1, 0)
                    self.assertEqual(m.u8(s + 0x273), scale)
                    cases += 1
                m.call(0x0804B850, s, 63, 0)
                self.assertEqual(m.u8(s + 0x274), 31)
        self.assertEqual(original_limits, {n: 12 if n == "Chord" else 31 for n in MODE_NAMES})
        m, s = selector_fixture(self.image, mode=2)
        m.call(0x0804B850, s, -63, 0)
        self.assertEqual(m.u8(s + 0x273), 1)  # Chord remains a leader, not HARMON follower.
        for invalid in (0, -1, 32, 34, 255):
            m.call(0x0804B514, s, invalid, 1, 0)
            self.assertEqual(m.u8(s + 0x273), 1)
        self.coverage["all_mode_selectors"] = {"cases": cases, "r4_upper_limits": original_limits,
            "r5_upper_limits": {n: 31 for n in MODE_NAMES}, "named_scales": 31,
            "exclusion": "HARMON is a separate follower function; Chord remains a leader",
            "stubs": ["hardware CRC used by confirmation undo capture"],
            "limits": "Selector functions, not physical Shift/encoder gestures"}

    def test_extra_scale_defaults_are_in_scale_on_keyboard_and_stored_steps(self):
        m = ChordFixture(self.image)
        cases = 0
        for scale in range(13, 32):
            allowed = m.scale_notes(scale)
            for bank in (0, 1):
                for key in range(12):
                    m.configure(scale, bank, key)
                    for degree in range(12):
                        live, title = m.keyboard(degree)
                        self.assertTrue(live, (scale, bank, key, degree))
                        self.assertTrue(title)
                        self.assertTrue(all((v - key) % 12 in allowed for v in live),
                                        (scale, bank, key, degree, live))
                        self.assertEqual(m.read(INPUT - 16, 16), b"\xa5" * 16)
                        self.assertEqual(m.read(INPUT + 8, 16), b"\xa5" * 16)
                        self.assertEqual(m.step(degree), live, (scale, bank, key, degree))
                        m.call(0x08010304, SEQ, degree, 0, 0)
                        self.assertEqual(tuple(v for v in m.read(m.u32(0x08010434), 8) if v != 255), live)
                        name = m.call(0x08045884, SEQ, 0, 0)
                        self.assertTrue(name)
                        self.assertIn(m.cstring(name), title)
                        cases += 1
        self.coverage["default_chords"] = {"keyboard_and_stored_step_pairs": cases,
            "keys": 12, "degrees": "0..11, including retained high roots from Chromatic patterns",
            "banks": ["Basic", "Full"], "no_stubs": True,
            "verified": ["every default tone belongs to the scale", "live and stored chord equality",
                         "step preview matches", "chord name reflects actual selected type", "bounded note writes"],
            "policy": "Prefer existing major/minor, dim/aug in Full, suspended, sixth, fifth, octave"}

    def test_musical_examples_variations_voicings_and_persian_octave(self):
        m = ChordFixture(self.image)
        examples = {13: (48, 51, 55), 14: (48, 52, 56), 22: (48, 53, 55),
                    23: (48, 50, 55), 25: (48, 51, 54), 27: (48, 52, 55)}
        for scale, expected in examples.items():
            m.configure(scale)
            self.assertEqual(m.keyboard(0)[0], expected)
        m.configure(13)
        self.assertEqual(m.keyboard(0, variation=1)[0], (48, 51, 57))  # Intentional min6 outside Blues.
        m.configure(24)
        self.assertEqual(m.call(0x0803EF6C, 24, 7), 13)
        self.assertEqual(m.keyboard(7)[0][0], 61)
        for scale in range(13, 32):
            notes = m.scale_notes(scale)
            for degree in range(12):
                self.assertEqual(m.call(0x0803EF6C, scale, degree),
                                 notes[degree % len(notes)] + (degree // len(notes)) * 12)
        cases = 0
        for scale in range(13, 32):
            for bank in (0, 1):
                m.configure(scale, bank)
                for variation in (-32, -1, 0, 1, 17, 49):
                    for voicing in (0, 1, 5, 11):
                        live, _ = m.keyboard(2, variation, voicing)
                        self.assertTrue(live)
                        self.assertTrue(all(0 <= n <= 127 for n in live))
                        self.assertEqual(m.step(2, variation, voicing), live)
                        cases += 1
        self.coverage["variations_and_examples"] = {"variation_voicing_pairs": cases,
            "default_C_examples_MIDI": examples,
            "intentional_outside_note": "C Blues minor +1 variation selects min6, including A",
            "corrected_octave_repeats": {"Persian": {"7": [15, 13], "8": [17, 16]},
                                         "Romanian": {"8": [17, 14]}},
            "completed_table_tails": "All 19 added scales repeat their unchanged pitch set through degree 11"}

    def test_modulation_wraps_extra_scales_by_their_actual_size(self):
        m = ChordFixture(self.image)
        delta = [0]
        m.stub(0x080433EC, lambda machine, args: delta[0] if args[1] == 0x12 else 0)
        m.byte(SEQ + 0x106, 0)
        m.byte(SEQ + 0xE5, 0)
        cases = 0
        for scale in range(13, 32):
            ns = m.scale_notes(scale)
            for bank in (0, 1):
                m.configure(scale, bank)
                for degree in range(12):
                    for amount in (-17, -8, -1, 1, 5, 8, 17):
                        m.step(degree)
                        delta[0] = amount
                        m.call(0x080370CC, SEQ, 0)
                        actual = tuple(v for v in m.read(STEPS, 8) if v != 255)
                        octave, new_degree = divmod(degree + amount, len(ns))
                        expected = m.step(new_degree, octave=octave * 12)
                        self.assertEqual(actual, expected, (scale, bank, degree, amount))
                        cases += 1
        self.coverage["root_modulation"] = {"cases": cases, "scale_sizes": [5, 6, 7, 8],
            "stubs": ["modulation source values"], "real": "degree wrapping, chord type, pitches and voicing"}

    def test_confirmation_converts_existing_roots_including_the_eight_note_octave(self):
        m, reference = ChordFixture(self.image), ChordFixture(self.image)
        m.stub(0x08006CE0)
        m.byte(0x20000049, 1)
        cases = 0
        for scale in range(13, 32):
            ns = m.scale_notes(scale)
            for bank in (0, 1):
                for root in range(12):
                    for variation in (0, 1, -1):
                        m.configure(1, bank)
                        m.step(root, variation)
                        # Chromatic mode normalizes its stored 16-choice variation.
                        stored_variation = m.u8(EXTRA + 1)
                        m.call(0x0804B850, SEQ, scale - 1, 1)
                        self.assertEqual(m.u8(SEQ + 0x273), 1)
                        self.assertEqual(m.u8(STEPS + 8), root)
                        m.call(0x0804B514, SEQ, 33, 1, 1)
                        converted = next(i for i, n in enumerate((*ns, 12)) if n >= root)
                        self.assertEqual(m.u8(STEPS + 8), converted)
                        self.assertEqual(m.u8(SEQ + 0x273), scale)
                        m.call(0x080457CC, SEQ, 0)
                        actual = tuple(v for v in m.read(STEPS, 8) if v != 255)
                        reference.configure(scale, bank)
                        self.assertEqual(actual, reference.step(converted, stored_variation),
                                         (scale, bank, root, variation, converted))
                        self.assertTrue(m.call(0x08045884, SEQ, 0, 0))
                        cases += 1
                    # Without confirmation, stock selection deliberately keeps
                    # stored degrees. High chromatic roots still need a fresh
                    # chord type in the newly selected scale.
                    m.configure(1, bank)
                    m.step(root, 1)
                    stored_variation = m.u8(EXTRA + 1)
                    m.byte(0x20000049, 0)
                    m.call(0x0804B850, SEQ, scale - 1, 1)
                    self.assertEqual(m.u8(STEPS + 8), root)
                    self.assertEqual(m.u8(SEQ + 0x273), scale)
                    m.call(0x080457CC, SEQ, 0)
                    actual = tuple(v for v in m.read(STEPS, 8) if v != 255)
                    reference.configure(scale, bank)
                    self.assertEqual(actual, reference.step(root, stored_variation))
                    m.byte(0x20000049, 1)
                    cases += 1
        self.coverage["confirmed_pattern_conversion"] = {"cases": cases,
            "source": "all twelve chromatic roots and three type variations in both banks",
            "octave_edge": "B converted to SpainPhry becomes next-octave C (stored degree 8)",
            "stubs": ["hardware CRC used by undo"],
            "verified": ["pending state leaves pattern intact", "converted root", "regenerated chord", "chord name",
                         "unconfirmed switching retains valid playback at all twelve stored roots"]}

    def test_global_and_held_step_chord_editors_accept_extra_scales(self):
        from test_domino_ui import DominoMenuFixture, MENU
        cases = 0
        for scale in range(13, 32):
            for bank in (0, 1):
                m = ChordFixture(self.image)
                m.configure(scale, bank)
                m.step(0)
                buttons, button_values, delta = 0x20017000, 0x20017020, 0x20017040
                for i in range(4):
                    m.word(buttons + i * 4, button_values + i)
                m.byte(delta + 1, 1)
                m.call(0x08048774, SEQ, buttons, delta)
                self.assertEqual(m.u8(EXTRA + 1), 1)
                self.assertEqual([m.cstring(m.u32(MENU + x)) for x in (16, 28, 40, 52)],
                                 ["Sprd", "Type", "Voic", "Bass"])
                for root in (0, 8, 11):
                    for page in (0, 1):
                        ui = DominoMenuFixture(self.image, mode=2)
                        ui.byte(ui.seq + 0x273, scale)
                        ui.byte(ui.seq + 0x272, 48)
                        ui.byte(EXTRA + 0x182, bank)
                        ui.byte(EXTRA + 0x181, 255)
                        ui.write(STEPS, b"\xff" * (128 * 20))
                        ui.write(STEPS, bytes([255] * 8 + [root, 96, 0, 50] + [0] * 8))
                        ui.byte(ui.seq + 0x5E4, 255)
                        ui.byte(0x20009346, page)
                        ui.input(row=7, col=0, held=100, encoder=1, delta=1)
                        if page == 0:
                            self.assertNotIn("support", ui.title())
                            self.assertEqual(ui.u8(STEPS + 10), 12)
                            self.assertEqual(ui.labels(), ["Vel", "Oct", "Gate", "Bank"])
                        else:
                            self.assertEqual(ui.u8(EXTRA + 1), 1)
                            center = ui.cstring(ui.u32(0x200000DC + 12))
                            self.assertNotIn("SCALE", center)
                            self.assertTrue(center)
                        self.assertEqual(ui.u8(STEPS + 8), root)
                        cases += 1
        # The old unsupported-scale branch is an executed negative control.
        old = ChordFixture(self.r4)
        old.configure(13)
        old.step(0)
        for i in range(4):
            old.word(0x20017000 + i * 4, 0x20017020 + i)
        old.byte(0x20017041, 1)
        old.call(0x08048774, SEQ, 0x20017000, 0x20017040)
        self.assertEqual(old.cstring(old.u32(MENU)), "Scale Not Supported")
        self.assertEqual(old.u8(EXTRA + 1), 0)
        self.coverage["editors"] = {"held_step_cases": cases, "global_type_edits": 38,
            "real": ["post-scan input dispatcher", "held-pad gestures", "type editor", "text formatting"],
            "stubs": ["hardware scan/event aging", "unpressed Shift recognizers", "undo snapshot", "OLED presentation"],
            "limits": "Internal scan row/page fixtures; physical navigation and OLED appearance unverified"}

    def test_original_twelve_scales_keep_live_stored_and_modulated_chords(self):
        a, b = ChordFixture(self.r4), ChordFixture(self.image)
        delta = [0]
        for m in (a, b):
            m.stub(0x080433EC, lambda machine, args: delta[0] if args[1] == 0x12 else 0)
        cases = 0
        for scale in range(1, 13):
            for bank in (0, 1):
                for voice_leading in (0, 1):
                    for m in (a, b):
                        m.configure(scale, bank, 5)
                        m.byte(EXTRA + 0x183, voice_leading)
                    for degree in range(8):
                        for variation, voicing, octave in ((0, 0, 0), (-1, 1, -12), (7, 5, 12)):
                            self.assertEqual(a.keyboard(degree, variation, voicing, octave=octave),
                                             b.keyboard(degree, variation, voicing, octave=octave))
                            self.assertEqual(a.step(degree, variation, voicing, octave=octave),
                                             b.step(degree, variation, voicing, octave=octave))
                            for amount in (-8, 1, 8):
                                delta[0] = amount
                                for m in (a, b):
                                    m.call(0x080370CC, SEQ, 0)
                                self.assertEqual(a.read(STEPS, 20), b.read(STEPS, 20))
                            cases += 1
        self.coverage["original_scale_regression"] = {"live_stored_modulated_cases": cases,
            "scales": [1, 12], "reference": "r4", "automatic_voicing": [0, 1]}

    def test_generated_chords_reach_midi_and_cv_and_stop_releases(self):
        cases = 0
        for scale in range(13, 32):
            for bank in (0, 1):
                for sequence in range(4):
                    e = ChordPlayback(self.image, 2, 0, sequence=sequence)
                    degree = (sequence * 2) % 8
                    notes = e.generated_step(scale, bank, degree)
                    self.assertTrue(notes)
                    self.assertEqual(tuple(event[2] for event in e.events if event[0] == "midi_on"), notes)
                    self.assertEqual(tuple(e.pitches()[:len(notes)]), notes)
                    self.assertEqual(e.gates[:4], [1] * len(notes) + [0] * (4 - len(notes)))
                    e.call(0x08047BC8, e.seq, 0)
                    self.assertEqual(e.gates, [0] * 8)
                    cases += 1
        self.coverage["generated_output"] = {"cases": cases, "sequencers": 4,
            "real": ["chord generation", "per-voice playback", "CV allocator", "Stop"],
            "instrumented": ["MIDI", "gate GPIO", "CV release"],
            "stubs": ["independent modulation", "probability", "clock deadline"],
            "limits": "No scheduler, DAC, cable, MIDI transport or physical timing verification"}

    def test_extra_scales_and_chord_data_survive_ram_serialization(self):
        m = ChordFixture(self.image)
        for address in (0x08006CE0, 0x0805771C, 0x08055588, 0x08055510):
            m.stub(address)
        blob = 0x20020000
        cases = 0
        for scale in range(13, 32):
            m.configure(scale, scale % 2, scale % 12)
            notes = m.step(3, variation=1, voicing=2, stretch=1)
            saved_step = m.read(STEPS, 20)
            m.call(0x080340A8, SEQ, 0, blob, 0)
            m.configure(1, 0, 0)
            m.write(STEPS, bytes(128 * 20))
            m.write(EXTRA, bytes(0x220))
            m.call(0x080340A8, SEQ, blob, 0, 4)
            self.assertEqual(m.u8(SEQ + 0x273), scale)
            self.assertEqual(m.u8(SEQ + 0x268), scale % 12)
            self.assertEqual(m.u8(EXTRA + 0x182), scale % 2)
            self.assertEqual(m.read(STEPS + 8, 12), saved_step[8:])
            self.assertEqual((m.u8(EXTRA + 1), m.u8(EXTRA + 0x81), m.u8(EXTRA + 0x101)), (1, 2, 1))
            m.call(0x080457CC, SEQ, 0)
            self.assertEqual(tuple(v for v in m.read(STEPS, 8) if v != 255), notes)
            cases += 1
        self.coverage["ram_serialization"] = {"cases": cases,
            "verified": ["scale", "key", "bank", "root", "variation", "voicing", "stretch", "regenerated pitches"],
            "stubs": ["hardware CRC", "display refresh"],
            "limits": "RAM fields, not flash writes, power-cycle persistence or older-firmware compatibility"}

    def test_r4_keyboard_and_prior_domino_repairs_on_r5(self):
        from test_domino_live_keyboard import DominoLiveKeyboardTests
        prior = DominoLiveKeyboardTests()
        prior.source, prior.stock = self.source, self.stock
        prior.syx, prior.image, prior.manifest = self.syx, self.image, self.manifest
        prior.r3_syx, prior.r3, _ = build(self.source, revision="r3")
        prior.coverage = {}
        prior.selector_modes = (0, 1, 3, 4, 5)  # Chord's expanded limit is tested above.
        methods = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(prior))
                   if name != "test_guarded_container_and_r3_reproducibility"]
        for name in methods:
            with self.subTest(prior_check=name):
                getattr(prior, name)()
        self.coverage["candidate_regressions"] = {"reused_r4_checks": methods,
            "results": prior.coverage}


if __name__ == "__main__":
    unittest.main(verbosity=2)
