"""Run extra Chord scheduler checks on the decoded release, entirely offline."""

import sys
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices fixture before loading the mode tests.
assert probe_domino_first_play.FirstPlayFixture.watch_domino_flag
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_PC
import build_custom24 as fw
from voice_qa_clock import ClockedVoices
from test_voice_playback import put, save, load


class Strum(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rom = fw.verified()
        cls.control = fw.parent()

    def test_lengths_inversions_and_edits(self):
        # Independent control runs the old native generator one step at a time.
        for seq in range(4):
            ref = ClockedVoices(self.control, 2, seq)
            m = ClockedVoices(self.rom, 2, seq)
            expected = []
            for j, (typ, inv, extra) in enumerate(
                ((0, 0, 0), (2, 2, 0), (5, 1, 0), (0, 0, 5), (0, 1, 0), (0, 0, 2))
            ):
                for t in (ref, m):
                    t.byte(t.extra + j + 1, typ)
                    t.byte(t.extra + j + 129, inv)
                    t.byte(t.extra + j + 257, extra)
                    t.byte(t.steps + 20 * j + 19, -8)
                ref.byte(ref.seq + 0x106, j)
                ref.call(0x80370CC, ref.seq, j)
                pitches = [p for p in ref.read(ref.steps + j * 20, 8) if p != 255]
                self.assertEqual(len(pitches), [3, 4, 5, 8, 3, 5][j])
                expected.extend(reversed(pitches))
                m.write(m.steps + j * 20, b"\x01" * 8)
                put(m, 0x231, j)
            events, _ = m.play([m.seq], 60, 14900, [seq] * 8, poll_ticks=5)
            self.assertEqual(
                [p for _, k, c, p, v in events if k == "on" and c == seq], expected
            )

    def test_modulation_across_zero(self):
        # Supply only the strum modulation return. Keep every other source native.
        for base, delta in [(10, -30), (-10, 30), (10, -10)]:
            m = ClockedVoices(self.rom, 2, 0)
            m.byte(m.steps + 39, base)
            m.write(m.steps + 20, bytes([1, 0, 0, 50, 75, 255, 255, 255]))

            def supply(uc, addr, size, user):
                if uc.reg_read(UC_ARM_REG_R1) == 22:
                    uc.reg_write(UC_ARM_REG_R0, delta & 0xFFFFFFFF)
                    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

            m.uc.hook_add(UC_HOOK_CODE, supply, begin=0x80433EC, end=0x80433EC)
            events, _ = m.play([m.seq], 60, 4700, [0] * 8, poll_ticks=10)
            actual = [
                (p, t) for t, k, c, p, v in events if k == "on" and c == 0 and t >= 2400
            ]
            self.assertEqual(
                [p for p, t in actual],
                [68, 64, 61] if base + delta < 0 else [61, 64, 68],
            )
            self.assertEqual(actual[-1][1] - actual[0][1], 50 * abs(base + delta))

    def test_discard_on_new_schedule_and_arp(self):
        for seq in range(4):
            m = ClockedVoices(self.rom, 2, seq)
            m.byte(m.seq + 0x106, 1)
            m.byte(m.steps + 39, -20)
            m.write(m.extra + 624, b"X" * 16)
            m.call(0x803B358, m.seq)
            self.assertEqual(m.read(m.extra + 622, 2), b"\x01\xa5")
            self.assertEqual(m.read(m.steps + 20, 3), bytes([61, 64, 68]))
            m.byte(m.steps + 36, 0)
            m.call(0x803B358, m.seq)
            self.assertEqual(m.read(m.extra + 622, 2), bytes(2))
            m.byte(m.steps + 36, 1)
            m.byte(m.seq + 0x5E8, 1)
            m.write(m.steps + 20, b"\xff" * 8)
            m.call(0x803B358, m.seq)
            self.assertEqual(m.read(m.steps + 20, 8), b"\xff" * 8)
            self.assertEqual(m.read(m.extra + 622, 18), bytes(2) + b"X" * 16)

    def test_ties_repeats_and_probability(self):
        for kind in ("tie", "repeat", "reject", "accept"):
            with self.subTest(kind=kind):
                m = ClockedVoices(self.rom, 2, 0)
                for j in range(3):
                    m.byte(m.steps + 20 * j + 19, -10)
                    put(m, 0x231, j)
                if kind == "tie":
                    m.byte(m.steps + 11, 100)
                    m.byte(m.steps + 28, 0)
                elif kind == "repeat":
                    m.byte(m.steps + 36, 2)
                else:
                    m.byte(m.steps + 37, -50)
                    m.stub(0x08055A6C, 99 if kind == "reject" else 0)
                events, _ = m.play([m.seq], 60, 7200, [0] * 8, poll_ticks=10)
                attacks = [p for t, k, c, p, v in events if k == "on"]
                middle = {"repeat": 2, "tie": 0, "reject": 0, "accept": 1}[kind]
                self.assertEqual(
                    attacks, [67, 63, 60] + [68, 64, 61] * middle + [69, 65, 62]
                )
                first_off = min(t for t, k, c, p, v in events if k == "off")
                self.assertEqual(first_off > 2500, kind == "tie")

    def test_not_stored(self):
        for idx in range(4):
            m = ClockedVoices(self.rom, 2, idx)
            put(m, 0x231, 1)
            m.byte(m.steps + 39, -20)
            original = save(m)
            m.byte(m.seq + 0x106, 1)
            m.call(0x803B358, m.seq)
            self.assertEqual(m.read(m.extra + 622, 2), b"\x01\xa5")
            self.assertEqual(save(m), original)
            other = ClockedVoices(self.rom, 2, idx)
            self.assertTrue(load(other, original))
            self.assertEqual(save(other), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
