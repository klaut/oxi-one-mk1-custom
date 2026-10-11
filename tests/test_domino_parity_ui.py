"""MkII editor instructions compared with the four-encoder MkI adaptation."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_extended import build_candidate
from domino_repeat_reference import MkIIEditorMachine, REF_STEPS, REF_EXTRA
import test_domino_extended_ui as old_ui
from test_domino_extended_ui import ENCODER_BUTTONS
from test_domino_ui import STEPS, EXTRA


class DominoParityUITests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.image, cls.linked, cls.report = build_candidate(
            (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes(),
            include_format=True, include_ui=True, include_playback=True,
            include_emitter=True, optimization="domino_parity")

    def fixture(self):
        previous = old_ui.DominoExtendedUITests()
        previous.image = self.image
        return previous.fixture()

    def edit(self, k, field, delta, reset, *, trigger=False):
        k.byte(EXTRA + 0x20 + trigger, field // 4 + 1)
        encoder = field % 4
        k.byte(ENCODER_BUTTONS + encoder * 4, 128 if reset else 255)
        k.input(row=5 if trigger else 7, encoder=encoder, delta=delta)
        k.byte(ENCODER_BUTTONS + encoder * 4, 255)

    def test_each_existing_note_subpage_field_matches_executed_reference(self):
        cases = 0
        for field in range(16):
            for global_on in (0, 1):
                for delta, reset in ((-128, False), (-1, False), (0, False),
                                     (1, False), (127, False), (0, True)):
                    m, k = MkIIEditorMachine(), self.fixture()
                    acc = bytes((2, 2, 3, 7, 249, 2, 1, 5, 1))
                    global_ = bytes((global_on, 7, 249, 4, 1))
                    m.program(accumulator=acc, repeats=4, duration=3, c0=-2, c1=2,
                              offset=3, glide=7, repeat_random=2, repeat_probability=2)
                    k.write(STEPS + 0x440, bytes((0x24, 1, 0x2e, 0, 0x22, 0)) + acc + bytes((3,)))
                    k.byte(STEPS + 12, 7)
                    m.write(REF_EXTRA + 0x402, global_)
                    k.write(EXTRA + 0x10, global_)
                    m.edit(field, delta, reset)
                    self.edit(k, field, delta, reset)
                    self.assertEqual(k.read(STEPS + 0x446, 9), m.read(REF_STEPS + 18, 9), (field, global_on, delta, reset))
                    self.assertEqual(k.read(EXTRA + 0x10, 5), m.read(REF_EXTRA + 0x402, 5), (field, global_on, delta, reset))
                    self.assertEqual([k.u8(STEPS + 0x440 + x) for x in (0, 2, 15, 4)],
                                     [m.u8(REF_STEPS + x) for x in (15, 17, 10, 13)], (field, delta, reset))
                    self.assertEqual(k.u8(STEPS + 12), m.u8(REF_STEPS + 11))
                    cases += 1
        self.coverage["note_subpage_field_and_history_comparisons"] = cases

    def test_accumulator_zero_edit_resets_only_local_history(self):
        for delta, reset in ((-2, False), (0, True)):
            m, k = MkIIEditorMachine(), self.fixture()
            acc = bytes((2, 2, 3, 7, 249, 2, 1, 5, 1))
            global_ = bytes((1, 7, 249, 4, 1))
            m.program(accumulator=acc)
            k.write(STEPS + 0x446, acc)
            m.write(REF_EXTRA + 0x402, global_)
            k.write(EXTRA + 0x10, global_)
            m.edit(8, delta, reset)
            self.edit(k, 8, delta, reset)
            self.assertEqual(k.read(STEPS + 0x446, 9), m.read(REF_STEPS + 18, 9))
            self.assertEqual(k.read(STEPS + 0x44d, 2), b"\x80\0")
            self.assertEqual(k.read(EXTRA + 0x10, 5), global_)

    def test_trigger_repeat_fields_match_reference(self):
        cases = 0
        for field in range(4):
            for delta, reset in ((-128, False), (127, False), (0, True)):
                m, k = MkIIEditorMachine(), self.fixture()
                m.program()
                m.byte(REF_STEPS + 14, 0x24)
                m.byte(REF_STEPS + 16, 0x2e)
                k.byte(STEPS + 0x441, 0x24)
                k.byte(STEPS + 0x443, 0x2e)
                m.edit(field, delta, reset, trigger=True)
                self.edit(k, field, delta, reset, trigger=True)
                self.assertEqual([k.u8(STEPS + x) for x in (0x441, 0x443)],
                                 [m.u8(REF_STEPS + x) for x in (14, 16)])
                cases += 1
        self.coverage["trigger_repeat_field_comparisons"] = cases


if __name__ == "__main__":
    unittest.main()
