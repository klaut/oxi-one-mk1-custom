"""Offline checks for Domino panel edits and staggered Chord attacks."""

from pathlib import Path
from itertools import product
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_rhythm_space import baseline
from build_voice_qa import IMAGE, RECORD, parent, build
from test_voice_playback import machine, put, save, load, turn
from voice_qa_clock import ClockedVoices
import json


class Performance(unittest.TestCase):
    corrected_strum = False

    @classmethod
    def setUpClass(cls):
        cls.old = baseline()
        cls.new, record = build(parent())
        if cls.new != IMAGE.read_bytes() or record != json.loads(RECORD.read_bytes()):
            raise AssertionError("Stale image")

    def test_global_from_panel_through_serialization_and_play(self):
        pads = ((0, 7),)

        def acc_opts(m):
            m.frames(100, pads)
            for _ in range(4):
                m.button(2, pads)
            self.assertEqual(m.labels()[3], "Global")

        for seq, patched in product(range(4), (False, True)):
            image = self.new if patched else self.old
            m = machine(6, seq=seq, image=image)
            acc_opts(m)
            self.assertEqual(m.values()[3], "Off")
            turn(m, pads, 3, 1)
            self.assertEqual(m.values()[3], "On")
            m.frames(12)
            blob = save(m)
            t = machine(6, seq=seq, image=image)
            self.assertTrue(load(t, blob))
            t.start()
            t.button(21)
            t.output_ticks(8)
            self.assertTrue(t.quiet())
            acc_opts(t)
            self.assertEqual(t.values()[3], "On" if patched else "Off")
            t.frames(12)
            after = save(t)
            self.assertEqual(
                after[0x6CB:0x6CE], bytes([1, 7, 0] if patched else [0, 0, 0])
            )
            self.assertEqual(after == blob, patched)

    def test_chord_strum_stop_and_pitch_ownership(self):
        # Native Chord strum at step+19. Let the sequencer decide which
        # attacks happen. Compare their actual time, pitch and release.
        cases = (0x231, 0x312, 0x123)
        by_pitch = {
            60 + i + d: ((row >> (4 * j)) & 15) - 1
            for i, row in enumerate(cases)
            for j, d in enumerate((0, 3, 7))
        }
        for seq, param, stop in product(
            range(4), (-40, -20, 20, 40), (730, 4300, 7000)
        ):
            traces = []
            for patched in (False, True):
                m = ClockedVoices(self.new if patched else self.old, 2, seq)
                for j, row in enumerate(cases):
                    m.byte(m.steps + 20 * j + 19, param)
                    if patched:
                        put(m, row, j)
                if self.corrected_strum and param < 0 and not patched:
                    # The old scheduler can advance while lane zero is pending
                    # and read stale notes. Supply a clean independent control.
                    m.byte(m.extra, 0)
                    for j in range(3):
                        m.byte(m.seq + 0x106, j)
                        m.call(0x080370CC, m.seq, j)
                    m.byte(m.seq + 0x106, 0)
                events, samples = m.play([m.seq], 60, stop, [seq] * 8)
                if self.corrected_strum and param < 0:
                    attacks = [p for t, k, c, p, v in events if k == "on"]
                    self.assertEqual(
                        attacks, [67, 63, 60, 68, 64, 61, 69, 65, 62][: len(attacks)]
                    )

                traces.append(events)
                self.assertTrue(events)
                if stop == 7000:
                    self.assertGreater(len({t for t, k, *_ in events if k == "on"}), 2)
                if not patched:
                    continue
                self.assertTrue(any(mask for t, cv, mask in samples))
                for t, cv, mask in samples:
                    for i, pitch in enumerate(cv):
                        if pitch is not None:
                            self.assertEqual(by_pitch[pitch], i, (seq, param, t, cv))
            self.assertEqual(*traces)


if __name__ == "__main__":
    unittest.main(verbosity=2)
