"""Replay the integrated firmware suite plus pre-multiplex checks on the QA copy."""

from itertools import product
import json
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import test_voice_playback as pb
import test_rhythm_space as rhythm
from test_voice_playback import MODES, SWAP, put, save, load, notes, off, midi, sequence
from voice_qa_clock import ClockedVoices
from build_rhythm_space import baseline
import build_voice_qa as qa
from voice_midi_check import setup, trace


def setUpModule():
    image, manifest = qa.build(qa.parent())
    if image != qa.IMAGE.read_bytes() or manifest != json.loads(qa.RECORD.read_bytes()):
        raise AssertionError("Stale test copy")
    # Test helpers read addresses from the unmodified playback symbol table.
    # Both removed stores are in place, outside the linked playback code.
    change = patch.multiple(
        pb, IMAGE=qa.IMAGE, RECORD=qa.RECORD, build=qa.build, parent=qa.parent
    )
    change.start()
    unittest.addModuleCleanup(change.stop)


class EditorRegression(pb.EditorRegression):
    pass


class Playback(pb.Playback):
    pass


class Regression(pb.Regression):
    def test_playback_and_stop(self):
        # Compare all outputs and all sequencer RAM with the same initial
        # dormant global bound. Test nonzero settings separately below.
        class ZeroUpper(rhythm.NativeModeFixture):
            def __init__(self, image, mode, seq, policy):
                super().__init__(image, mode, seq, policy)
                if mode == 6:
                    self.byte(self.extra + 17, 0)

        with patch.object(rhythm, "NativeModeFixture", ZeroUpper):
            super().test_playback_and_stop()


class NewChecks(unittest.TestCase):
    def test_domino_global_musical_result_and_fresh_restart(self):
        # Each step has its own +1 and local upper 7. Global Wrap upper 2
        # should give C, C#, D, C ... rather than eight first visits to C.
        for seq in range(4):
            for image, assigned, corrected in (
                (baseline(), False, False),
                (qa.playback.IMAGE.read_bytes(), True, False),
                (qa.IMAGE.read_bytes(), False, True),
                (qa.IMAGE.read_bytes(), True, True),
            ):
                m = ClockedVoices(image, 6, seq)
                m.program((0,))
                m.write(m.extra + 16, bytes([1, 2, 0]))
                for j in range(8):
                    m.write(m.steps + 0x446 + 16 * j, bytes((1, 0, 0, 7, 0, 0, 0)))
                    if assigned:
                        put(m, 4, j)
                before = save(m)
                self.assertTrue(load(m, before))
                for _ in range(2):
                    ev, obs = m.play([m.seq], 60, 19999, [seq] * 8)
                    expected = [60 + i % 3 if corrected else 60 for i in range(8)]
                    self.assertEqual([p for t, k, c, p, v in ev if k == "on"], expected)
                    voice = 3 if assigned else 0
                    self.assertEqual(
                        [
                            next(cv[voice] for t, cv, mask in obs if t == at)
                            for at, k, *_ in ev
                            if k == "on"
                        ],
                        expected,
                    )
                    self.assertEqual(
                        m.read(m.extra + 16, 5),
                        bytes([1, 2, 0, 128, 0] if corrected else [0, 0, 0, 128, 0]),
                    )
                    self.assertEqual(save(m) == before, corrected)

    def test_domino_boundaries_and_repeat_state(self):
        for seq, enabled, upper, lo in product(range(4), (0, 1), (0, 7, 28), (0, -28)):
            m = pb.machine(6, seq=seq)
            m.program((0, 4, 7, 11), note_repeats=4)
            put(m, 0x1234)
            m.write(m.steps + 0x446, bytes([1, 2, 0, 7, 0, 0, 0]))
            settings = bytes([enabled, upper, lo & 255])
            m.write(m.extra + 16, settings)
            original = save(m)
            self.assertTrue(load(m, original))
            m.start()
            for t in (1126, 1251, 1376, 1501, 1626, 1751, 1876):
                m.tick(t)
                m.output_ticks(8)
                self.assertEqual(m.read(m.extra + 16, 3), settings)
            m.button(21)
            m.output_ticks(8)
            self.assertTrue(m.quiet())
            self.assertEqual(save(m), original)

    def test_static_midi_routing_and_releases(self):
        for mode, seq, channel, route in product(MODES, range(4), range(16), range(3)):
            m = pb.machine(mode, SWAP[mode], seq)
            m.byte(m.seq + 0x2E4, channel)
            m.write(m.seq + 0x2E6, bytes([route]) * 8)
            m.start()
            a = midi(m)
            self.assertEqual(len(a), 3)
            self.assertTrue(
                all(
                    (k, c, v, r) == ("midi_on", channel, 75, route)
                    for k, c, p, v, r in a
                )
            )
            m.button(21)
            self.assertCountEqual(
                midi(m), [("midi_off", channel, p, route) for _, _, p, _, _ in a]
            )
            m.output_ticks(8)
            self.assertTrue(m.quiet())

    def test_setup_and_known_unlatched_release_on_direct_override(self):
        # Diagnostic. A direct write to the current channel does not go
        # through the settings page and is not a normal user gesture.
        for mode in MODES:
            for seq in range(4):
                self.assertEqual(
                    setup(baseline(), mode, seq),
                    setup(qa.IMAGE.read_bytes(), mode, seq),
                )
            self.assertEqual(
                trace(baseline(), mode), trace(qa.IMAGE.read_bytes(), mode)
            )

    def test_mixed_capacity_permutations(self):
        # Isolate allocation from scheduling by injecting Poly and Chord
        # lane attacks. Use scanned Play in Domino to establish its deadline.
        rng = random.Random(0xC220)
        for mode in (1, 2, 6):
            m = pb.machine(mode)
            if mode == 1:
                for p in (1, 2, 3, 5):
                    m.call(0x08040504, m.seq, 0, p, 0, stack=(1,))
                pitches = [67, 60, 64, 61, 62, 63, 65]
            elif mode == 2:
                m.byte(m.extra + 257, 5)
                m.call(0x080457CC, m.seq, 0)
                pitches = list(m.read(m.steps, 8))
            else:
                m.program((0, 4, 7, 11))
                pitches = [60, 64, 67, 71]
            m.byte(m.seq + 0x106, 0)
            for i in range(1200 if mode != 6 else 300):
                n = rng.randint(1, len(pitches))
                m.assign([(0, v) for v in range(n)])
                order = rng.sample(range(len(pitches)), len(pitches))
                voices = rng.sample(range(1, len(pitches) + 1), len(pitches))
                row = [rng.choice([v, 0]) for v in voices]
                if not any(row):
                    row[0] = 1
                put(m, sum(v << (4 * j) for j, v in enumerate(row)))
                req = dict(zip(sorted(pitches) if mode == 2 else pitches, row))
                if mode != 6:
                    for lane in order:
                        sequence(m, pitches[lane], lane)
                else:
                    m.byte(m.seq + 0x107, 0)
                    m.byte(m.seq + 0xE6, 63)
                    m.start()
                expect = pb.NONE.copy()
                for p, v in req.items():
                    if v and v <= n:
                        expect[v - 1] = p
                wait = [p for p, v in req.items() if not v]
                if mode != 6:
                    wait.sort()
                for j in range(n):
                    if expect[j] is None and wait:
                        expect[j] = wait.pop(0)

                def check():
                    assert notes(m) == notes(m, "gate") == expect, (
                        mode,
                        i,
                        n,
                        order,
                        pitches,
                        row,
                        expect,
                        notes(m),
                        notes(m, "gate"),
                    )

                check()
                m.output_ticks(8)
                check()
                for p in rng.sample(pitches, len(pitches)):
                    off(m, p)
                    if p in wait:
                        wait.remove(p)
                    if p in expect:
                        expect[expect.index(p)] = wait.pop(0) if wait else None
                    check()
                if mode == 6:
                    m.button(21)
                assert m.quiet() and not m.u32(m.extra + 528)


if __name__ == "__main__":
    unittest.main(verbosity=2)
