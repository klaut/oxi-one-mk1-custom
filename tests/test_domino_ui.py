"""MkI Domino menu reachability and editing from post-scan input events.

Runs the complete input dispatcher and the actual pad gesture, encoder activity,
editor, and text-formatting instructions. Hardware scans, unrelated panel-button
gestures, undo capture, and final OLED presentation are explicit stubs. This does
not establish physical pad orientation, hold duration in milliseconds, or a
screen drawn by the device. Addresses are pinned to MkI 6.0.8 and its r2 patch.
The optional real_scan fixture runs the actual scanner and pad aging with
caller-supplied electrical samples and peripheral completion.
"""
from pathlib import Path
import hashlib
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from firmware_machine import FirmwareMachine
from unicorn import UC_HOOK_CODE

SEQ_BASE, EXTRA, STEPS = 0x10001860, 0x20012000, 0x20018000
PADS, ENCODERS, MENU = 0x100014CC, 0x20006E64, 0x2000006C
NOTE_EDITOR, RHYTHM_EDITOR = 0x0800F594, 0x08044038
STEP = bytes((3, 60, 64, 67, 72, 4, 75, 50, 0, 0)) + bytes(7)


class DominoMenuFixture(FirmwareMachine):
    def __init__(self, image, sequencer=0, mode=6, *, real_encoder=False, real_scan=False):
        super().__init__(image, peripheral_ram=real_scan)
        self.seq = SEQ_BASE + sequencer * 0x638
        self.word(0x2000A150, self.seq)
        self.byte(self.seq, sequencer)
        self.byte(self.seq + 1, mode)
        self.word(self.seq + 4, STEPS)
        self.word(self.seq + 8, EXTRA)
        self.byte(0x200000F8, 6)  # Sequencer application state.
        self.write(0x20006E1C, b"\xff" * 33)  # No panel-button event.
        self.byte(0x20006DE2, 255)  # No selected modifier/encoder button.
        for i in range(4):
            self.word(0x20006E54 + i * 4, 0x20006E1C + i)
        self.word(0x20006F54, 0x20006E20)
        self.word(0x20006F5C, 0x20006E20)

        # Deliver one completed scan batch, preserving the injected event queue.
        self.stub(0x08060788)  # Encoder electrical samples, independent of pad scanning.
        if not real_scan:
            self.stub(0x080062BC, 8)
            self.stub(0x080060F4)
        if not real_encoder:
            self.stub(0x08060660)
        # These recognize a separate panel Shift button, not the tested pads.
        for address in (0x08055C20, 0x08055AE8, 0x08055BE8):
            self.stub(address)
        self.stub(0x0802259C, name="display_prepare")
        self.stub(0x08022564, name="display_commit")
        self.stub(0x08038B90, name="undo_snapshot")
        self.entries = []
        for address in (NOTE_EDITOR, RHYTHM_EDITOR):
            self.hooks.append(self.uc.hook_add(
                UC_HOOK_CODE,
                lambda uc, pc, size, user: self.entries.append(pc),
                begin=address, end=address))

    def input(self, *, row=None, col=0, held=100, released=False,
              encoder=None, delta=0, page=0):
        self.entries.clear()
        self.events.clear()
        self.write(PADS, bytes(0x101))
        self.write(ENCODERS, bytes(4))
        self.byte(0x200092C4, page)
        self.byte(0x2000991D, 0)
        if row is not None:
            self.write(PADS, bytes((col, row, 127 if released else 0, 0)))
            self.half(PADS + 4, held)
            self.byte(PADS + 0x100, 1)
        if encoder is not None:
            self.byte(ENCODERS + encoder, delta)
        self.call(0x0805A8BC)

    def title(self):
        return self.cstring(self.u32(MENU))

    def labels(self):
        return [self.cstring(self.u32(MENU + off)) for off in (16, 28, 40, 52)]

    def values(self):
        return [self.cstring(MENU + off) for off in (20, 32, 44, 56)]


class DominoMenuTests(unittest.TestCase):
    coverage = {}
    page_counters = False

    @classmethod
    def setUpClass(cls):
        cls.images = {}
        for name, path, digest in (
            ("official", "firmware/decoded/oxi_one_6_0_8.bin",
             "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
            ("r2", "firmware/experimental/oxi_one_6_0_8_domino_cv_r2.bin",
             "94fbd160a4cd1d3396b600ac23a26b705b0dd62e8c18ae1ee9bf49841177d5da"),
        ):
            image = (ROOT / path).read_bytes()
            if hashlib.sha256(image).hexdigest() != digest:
                raise ValueError(f"Menu audit requires the pinned {name} image")
            cls.images[name] = image
        cls.coverage["scope"] = {
            "images": list(cls.images),
            "real_instructions": ["input dispatcher", "pad gestures", "encoder activity",
                                  "note editor", "rhythm editor", "setup editor",
                                  "text formatting"],
            "stubs": ["hardware scans/event aging", "unpressed panel Shift gestures",
                      "undo snapshot", "OLED preparation/presentation"],
            "limits": "Synthetic post-scan inputs; no physical gesture or OLED verification",
        }

    def test_hold_reaches_note_and_rhythm_editors_for_every_lane_pad(self):
        cases = 0
        for image in self.images.values():
            for sequencer in range(4):
                m = DominoMenuFixture(image, sequencer)
                m.write(STEPS, STEP * 64)
                for row in range(2, 8):
                    for col in range(16):
                        note = row >= 6
                        step = col + ((7 if note else 5) - row) * 16
                        before = m.read(STEPS, 64 * 17)
                        m.input(row=row, col=col)
                        self.assertEqual(m.entries, [NOTE_EDITOR if note else RHYTHM_EDITOR])
                        suffix = f" 1/{5 if note else 3}" if self.page_counters else ""
                        self.assertTrue(m.title().endswith(
                            f"{'Note' if note else 'Trig'} Step {step + 1}{suffix}"))
                        self.assertEqual(m.labels(), ["Vel", "Note", "Gate", "Prob"]
                                         if note else ["-", "-", "-", "Prob"])
                        self.assertEqual(m.read(STEPS, 64 * 17), before)
                        self.assertEqual(m.u8(PADS + 12), 2)
                        if note:
                            self.assertEqual(m.u16(EXTRA + 2), step)
                        cases += 1
        self.coverage["hold_reachability"] = {
            "cases": cases, "sequencers": 4, "note_pads": 32, "rhythm_pads": 64,
            "note_fields": ["Vel", "Note", "Gate", "Prob"],
            "rhythm_fields": ["Prob"],
            "row_numbers": "Internal scan coordinates, not a verified physical orientation",
        }

    def test_short_press_does_not_open_editor_but_long_hold_does(self):
        cases = 0
        for image in self.images.values():
            for row in (5, 7):
                for held, released in ((1, False), (71, False), (72, False),
                                       (100, False), (20, True)):
                    m = DominoMenuFixture(image)
                    m.write(STEPS, STEP)
                    m.input(row=row, held=held, released=released)
                    self.assertEqual(bool(m.entries), held >= 72 and not released)
                    cases += 1
        self.coverage["hold_threshold"] = {
            "cases": cases, "opens_at_counter": 72,
            "limits": "Counter units are firmware scan passes, not milliseconds",
        }

    def test_held_pad_and_encoder_edit_correct_note_or_rhythm_field(self):
        cases = 0
        for image in self.images.values():
            for sequencer in range(4):
                for row in (5, 7):
                    for encoder in range(4):
                        for delta in (-1, 1):
                            m = DominoMenuFixture(image, sequencer)
                            m.write(STEPS, STEP)
                            m.input(row=row, held=1, encoder=encoder, delta=delta)
                            expected = bytearray(STEP)
                            if row == 7:
                                offsets = ((6,), (1, 2, 3, 4), (7,), (9,))[encoder]
                            else:
                                offsets = (8,) if encoder == 3 else ()
                            for offset in offsets:
                                expected[offset] = (expected[offset] + delta) & 255
                            self.assertEqual(m.read(STEPS, 17), bytes(expected))
                            self.assertEqual(m.entries, [NOTE_EDITOR if row == 7 else RHYTHM_EDITOR])
                            self.assertEqual(m.read(ENCODERS, 4), bytes(4))
                            cases += 1
        # The actual gate editor's larger clockwise input changes 99 to TIE.
        # A small increment at 99 is deliberately capped there.
        for image in self.images.values():
            for gate, delta, expected, label in (
                (99, 1, 99, "99"), (99, 5, 100, "TIE"),
                (100, 1, 100, "TIE"), (100, -5, 99, "99"),
                (101, 1, 101, "LEG"),
            ):
                m = DominoMenuFixture(image)
                m.write(STEPS, STEP)
                m.byte(STEPS + 7, gate)
                m.input(row=7, held=1, encoder=2, delta=delta)
                self.assertEqual(m.u8(STEPS + 7), expected)
                self.assertEqual(m.values()[2], label)
                cases += 1
        decoder_cases = 0
        for image in self.images.values():
            for elapsed in (14, 15, 24, 25, 69, 70, 100):
                m = DominoMenuFixture(image, real_encoder=True)
                m.write(STEPS, STEP)
                m.byte(STEPS + 7, 99)
                m.write(0x20000298, bytes(4))
                m.write(0x2000029C, bytes(8))
                m.byte(0x20000298 + 2, 1)  # Previous clockwise direction.
                m.write(0x2000029C + 4, b"\x02\x00")  # Encoder 3 transition.
                m.word(0x200092C8, 1000)
                m.word(0x2001D27C + 8, 1000 - elapsed)
                m.input(row=7, held=1)
                self.assertEqual(m.u8(STEPS + 7), 100 if elapsed < 15 else 99)
                self.assertEqual(m.values()[2], "TIE" if elapsed < 15 else "99")
                decoder_cases += 1
        self.coverage["encoder_edits"] = {
            "cases": cases,
            "additional_real_encoder_decoder_cases": decoder_cases,
            "note_encoders": ["velocity", "transpose stored notes", "gate", "note probability"],
            "rhythm_encoder": "Fourth encoder: rhythm probability",
            "gate_99_to_tie": "Fast clockwise decoder path generates +8 and reaches TIE from 99",
            "limits": "Post-scan encoder history and clock values; physical speed/timing unverified",
        }

    def test_setup_page_three_omits_domino_voice_control_with_poly_positive_control(self):
        cases = 0
        for image in self.images.values():
            for sequencer in range(4):
                for mode in (1, 6):
                    for delta in (-1, 1):
                        m = DominoMenuFixture(image, sequencer, mode)
                        m.byte(EXTRA + 0x33, 4)
                        m.byte(EXTRA + 0x34, 4)
                        m.input(page=0x15, encoder=0, delta=delta)
                        self.assertIn(f"SEQ{sequencer + 1} Setup  3 /3", m.title())
                        self.assertEqual(m.labels(),
                                         ["nVoice" if mode == 1 else "-", "-", "Instr", "Color"])
                        self.assertEqual(m.u8(EXTRA + 0x34), 4 + delta if mode == 1 else 4)
                        self.assertEqual(m.entries, [])
                        cases += 1
        self.coverage["setup_page_three"] = {
            "cases": cases, "domino_fields": ["-", "-", "Instr", "Color"],
            "poly_positive_control": "nVoice field changes from 4 to 3 or 5",
            "conclusion": "MkI setup editor has no equivalent Domino voice control",
        }


if __name__ == "__main__":
    unittest.main()
