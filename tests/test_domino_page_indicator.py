"""Packaged r10 submenu navigation must not toggle normal page indicators.

Runs actual scanner, aging, UI dispatch and page-LED rendering instructions.
The LED result is the firmware's output buffer, not an electrical measurement.
"""
import hashlib
from pathlib import Path
import unittest

from test_domino_extended_ui import ScannedDominoUIFixture, EXTRA

ROOT = Path(__file__).resolve().parents[1]
NORMAL_PAGE = 0x20009345
PAGE_LEDS = 0x20009ECC + 0x2D


class DominoPageIndicatorTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.images = {}
        for revision, digest in (
            ("r9", "ae5ef60e03e4c7c5bc2d50efff8795020fa780b673fd25e0d365648c919d33f3"),
            ("r10", "07b0adaffb191e318ebe8d1f59540f8837c4de8515b85ab2e2958fdf1facf273"),
        ):
            image = (ROOT / f"firmware/experimental/oxi_one_6_0_8_domino_cv_{revision}.bin").read_bytes()
            if hashlib.sha256(image).hexdigest() != digest:
                raise ValueError(f"Page-indicator comparison requires the pinned {revision} image")
            cls.images[revision] = image

    def fixture(self, revision, sequencer=0, normal_page=0, stopped=1):
        m = ScannedDominoUIFixture(self.images[revision], sequencer, real_page_leds=True)
        m.byte(NORMAL_PAGE, normal_page)
        m.byte(m.seq + 0x10E, normal_page)
        m.byte(m.seq + 0x2D5, stopped)
        m.frames(10)
        return m

    @staticmethod
    def normal_state(m):
        m.call(0x08060280)  # Actual page-indicator rendering, no LED stub.
        return (m.u8(NORMAL_PAGE), m.u8(m.seq + 0x10E), m.read(PAGE_LEDS, 8))

    def test_r10_submenus_preserve_normal_page_and_indicators_then_restore_normal_button_use(self):
        self.check_submenu_page_indicators("r10")

    def check_submenu_page_indicators(self, revision):
        gestures = controls = 0
        for sequence in range(4):
            for normal_page in (0, 4):
                for stopped in (0, 1):
                    m = self.fixture(revision, sequence, normal_page, stopped)
                    baseline = self.normal_state(m)
                    pages = [0, 0]
                    slots = set()
                    for attempt in range(15):
                        row = (7, 5, 6, 4, 3, 2)[attempt % 6]
                        pads = ((attempt % 16, row),)
                        lane = int(row < 6)
                        m.frames(100, pads)
                        slots.update(m.active_slots())
                        self.assertEqual(self.normal_state(m), baseline, "step held")
                        pages[lane] = (pages[lane] + 1) % (3 if lane else 5)
                        m.frames(24, pads, (2,))
                        self.assertEqual(list(m.read(EXTRA + 0x20, 2)), pages)
                        self.assertEqual(self.normal_state(m), baseline, "16 held")
                        m.frames(12, pads)
                        self.assertEqual(self.normal_state(m), baseline, "16 released")
                        m.frames(12)
                        self.assertEqual(self.normal_state(m), baseline, "step released")
                        gestures += 1
                    self.assertEqual(slots, set(range(15)))
                    for expected_page in (normal_page ^ 4, normal_page):
                        m.frames(24, panels=(2,))
                        m.frames(12)
                        state = self.normal_state(m)
                        self.assertEqual(state[:2], (expected_page, expected_page))
                        if expected_page == normal_page:
                            self.assertEqual(state, baseline)
                        else:
                            self.assertNotEqual(state[2], baseline[2])
                        controls += 1
        self.coverage[f"{revision}_indicator_isolation"] = {
            "submenu_gestures": gestures, "ordinary_button_controls": controls,
            "sequencers": 4, "active_pad_slots": 15, "lane_rows": 6,
            "both_initial_toggle_states": True, "stopped_and_running_flags": True,
            "normal_page_and_indicator_buffer_unchanged": True,
            "real_page_led_renderer": "0x08060280",
            "limits": "Raw scan samples supplied; LED buffer verified, physical light and clock unmeasured",
        }

    def test_r9_missed_pad_reproduces_normal_page_and_indicator_toggle(self):
        cases = 0
        for row in (7, 5):
            for normal_page in (0, 4):
                m = self.fixture("r9", normal_page=normal_page)
                pads = ((0, row),)
                m.frames(100, pads)
                m.frames(12)
                m.frames(100, pads)
                self.assertEqual(m.active_slots(), [1])
                before = self.normal_state(m)
                m.frames(24, pads, (2,))
                m.frames(12, pads)
                after = self.normal_state(m)
                self.assertEqual(after[:2], (normal_page ^ 4, normal_page ^ 4))
                self.assertNotEqual(after[2], before[2])
                self.assertEqual(m.u8(EXTRA + 0x20 + (row < 6)), 0)
                cases += 1
        self.coverage["r9_indicator_failure"] = {
            "cases": cases, "missed_slot": 1,
            "normal_page_and_indicator_toggle_reproduced": True,
            "submenu_did_not_advance": True,
        }


if __name__ == "__main__":
    unittest.main(verbosity=2)
