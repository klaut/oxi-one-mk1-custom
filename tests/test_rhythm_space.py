"""Fast guards and all-mode differential checks against the released Custom22."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_rhythm_space import (BASE, END, FREE, INDEX, RESUME, TABLE,
    baseline, build, compact, region)
from native_mode_qa import NativeModeFixture, MODE_NAMES
from oxi_mode_patterns import make_pattern
from probe_poly_seventh import exercise
from probe_domino_first_play import FirstPlayFixture


class RhythmSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = baseline()
        cls.new, cls.manifest = build(cls.old)

    def test_exact_layout_and_deterministic_build(self):
        self.assertEqual(build(self.old), (self.new, self.manifest))
        self.assertEqual(len(self.old), len(self.new))
        for a,b in [(BASE, INDEX), (RESUME,TABLE), (END,BASE+len(self.old))]:
            self.assertEqual(region(self.old,a,b), region(self.new,a,b))
        self.assertEqual(region(self.new,FREE,END), bytes(16640))
        self.assertEqual(self.manifest["free_bytes"], 16722)
        self.assertEqual(self.manifest["new_range_end_exclusive"], [hex(FREE),hex(END)])

    def test_fail_closed(self):
        for address in (INDEX, TABLE, FREE, END):
            data = bytearray(self.old)
            data[address-BASE] ^= 1
            with self.assertRaises(ValueError):
                build(bytes(data))
        with self.assertRaises(ValueError):
            compact(region(self.new,TABLE,END))

    def test_poly_seventh_on_scanned_grid(self):
        self.assertTrue(FirstPlayFixture.watch_domino_flag)
        for seq in range(4):
            self.assertEqual(exercise(self.old,seq,NativeModeFixture),
                             exercise(self.new,seq,NativeModeFixture))

    def test_existing_pattern_bytes(self):
        for mode, name in enumerate(MODE_NAMES):
            for seq in range(4):
                with self.subTest(mode=name, seq=seq):
                    a, _ = make_pattern(mode, seq, self.old)
                    b, _ = make_pattern(mode, seq, self.new)
                    self.assertEqual(a,b)

    def test_playback_and_stop(self):
        for mode, name in enumerate(MODE_NAMES):
            for seq in range(4):
                for policy in range(4):
                    with self.subTest(mode=name, seq=seq, allocation=policy):
                        machines = [NativeModeFixture(fw,mode,seq,policy)
                                    for fw in (self.old,self.new)]
                        for event in ("start",1250,1501,2000,2501,3000,3501,4000,4501,
                                      5000,5501,6000,6501,7000,"stop",8000):
                            states = []
                            for m in machines:
                                m.trace.clear()
                                if event == "start":
                                    m.start()
                                    self.assertTrue(any(e[0] == "midi_on" for e in m.trace))
                                elif event == "stop":
                                    m.button(21)
                                else:
                                    m.tick(event)
                                # The stock output worker can wait several calls
                                # before transferring a changed gate. Compare the
                                # whole transfer history as well as settled RAM.
                                m.output_ticks(128 if event == "stop" else 8)
                                if event in ("stop",8000):
                                    self.assertTrue(m.quiet())
                                    self.assertFalse(any(e[0]=="midi_on" for e in m.trace))
                                states.append((m.semantic_trace(),tuple(m.gate_transfers),
                                               m.output_state(),m.sequencer_state()))
                            self.assertEqual(states[0],states[1], (name,seq,policy,event))


if __name__ == "__main__":
    unittest.main(verbosity=2)
