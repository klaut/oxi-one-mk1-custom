"""Scanned controls, saved rows and playback of Custom25, offline only."""

import sys
import unittest
from collections import Counter
from itertools import product
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices fixture before loading the mode tests.
assert probe_domino_first_play.FirstPlayFixture.watch_domino_flag
import build_custom25 as candidate
import test_voice_editor as editor
import test_voice_playback as playback
from emulate_voice_limits import VoiceLimitEmulator
from test_voice_editor import WIDTH, get, machine, open_page, put, turn
from test_voice_pattern import legacy_copy, load, save


def fill(m, count):
    if m.mode == 1:
        m.call(0x803DEB4, m.seq, 0)
        for p in (7, 0, 4, 1, 2, 3, 5)[:count]:
            m.call(0x8040504, m.seq, 0, p, 0, stack=(1,))
    else:
        m.byte(m.extra + 257, count - 3)
        m.call(0x804441C, m.seq, 0)


def play(m):
    m.start()
    m.output_ticks(12)
    attacks = [e[1:3] for e in m.trace if e[0] == "midi_on"]
    cv = playback.notes(m)
    gates = playback.notes(m, "gate")
    assert cv == gates and m.snapshot()["gate_shadow"] == sum(
        1 << i for i, pitch in enumerate(cv) if pitch is not None
    )
    m.button(21)
    m.output_ticks(12)
    assert Counter(attacks) == Counter(e[1:3] for e in m.trace if e[0] == "midi_off")
    assert m.quiet()
    return attacks, cv


class Editor(playback.EditorRegression):
    """The Custom24 editor suite, with the new page count and wrap point."""

    @classmethod
    def setUpClass(cls):
        # As a standalone test module we must bind the inherited editor
        # fixtures to the candidate explicitly, outside test_voice_qa.
        image = patch.object(editor, "IMAGE", candidate.IMAGE)
        image.start()
        cls.addClassCleanup(image.stop)

    def test_held_step_sorted_notes_skip_click_undo_save_and_reopen(self):
        for mode in editor.MODES:
            for seq in range(4):
                with self.subTest(mode=mode, seq=seq):
                    m = machine(mode, seq)
                    before = save(m)
                    route = m.read(0x20010000, 96)
                    pads = open_page(m)
                    self.assertIn(
                        "Voices 6/6" if mode == 6 else "Voices 1/2", m.title()
                    )
                    self.assertEqual(
                        m.labels(), ["C3", "D#3" if mode == 2 else "E3", "G3", ""]
                    )
                    turn(m, pads, 1, 3)
                    turn(m, pads, 2, 2)
                    self.assertIn("CV2 G2", m.title())
                    self.assertEqual(m.values(), ["Auto", "V3", "V2", ""])
                    turn(m, pads, 0, 2)
                    self.assertEqual(m.values()[0], "V4")
                    turn(m, pads, 0, -1)
                    self.assertEqual(m.values()[0], "V1")
                    m.button(16, pads)
                    self.assertEqual(m.values(), ["Auto", "V3", "V2", ""])
                    turn(m, pads, 3, 7)
                    m.frames(12)
                    row = 0x302 if mode == 1 else 0x230
                    self.assertEqual(get(m), row)
                    after = save(m)
                    self.assertEqual(legacy_copy(after), before)
                    self.assertEqual(m.read(0x20010000, 96), route)
                    self.assertEqual(m.call(0x80364C8, seq), 1)
                    self.assertEqual(save(m), before)
                    self.assertEqual(m.call(0x8036434, seq), 1)
                    self.assertEqual(save(m), after)
                    t = machine(mode, seq)
                    self.assertTrue(load(t, after))
                    open_page(t)
                    self.assertEqual(t.values(), ["Auto", "V3", "V2", ""])
                    t.button(2, pads)
                    if mode != 6:
                        self.assertIn("Voices 2/2", t.title())
                        self.assertEqual(t.labels(), [""] * 4)
                        self.assertEqual(t.values(), [""] * 4)
                        t.button(2, pads)
                    self.assertEqual(t.labels()[0], "Vel")
                    t.frames(12)
                    self.assertEqual(save(t), after)
                    if mode != 6:
                        t.frames(100, pads)
                        self.assertEqual(t.labels()[0], "Vel")


class FixedPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = candidate.IMAGE.read_bytes()
        cls.old = candidate.parent()

    def test_always_two_pages_without_pattern_edits(self):
        for mode in (1, 2):
            for count in range(1 if mode == 1 else 3, WIDTH[mode] + 1):
                for seq in range(4):
                    with self.subTest(mode=mode, count=count, seq=seq):
                        m = machine(mode, seq, image=self.image)
                        fill(m, count)
                        before = save(m)
                        p = open_page(m)
                        for page in (1, 2):
                            offset = (page - 1) * 4
                            last = min(offset + 4, WIDTH[mode])
                            self.assertEqual(
                                m.title(), f"Voices {page}/2 Notes {offset + 1}-{last}"
                            )
                            active = max(0, min(count - offset, 4))
                            names = m.labels()
                            self.assertTrue(all(names[:active]))
                            self.assertEqual(names[active:], [""] * (4 - active))
                            self.assertEqual(
                                m.values(), ["Auto"] * active + [""] * (4 - active)
                            )
                            for k in range(active, 4):
                                turn(m, p, k, 127)
                                turn(m, p, k, -127)
                                m.button(16 + 4 * k, p)
                                self.assertEqual(m.labels(), names)
                                self.assertEqual(m.values()[k], "")
                                self.assertEqual(get(m), 0)
                            m.button(2, p)
                        self.assertEqual(m.labels()[0], "Vel")
                        m.frames(12)
                        self.assertEqual(before, save(m))

    def test_three_notes_on_high_voices(self):
        for mode, seq in product((1, 2), range(4)):
            m = machine(mode, seq, image=self.image)
            original = save(m)
            p = open_page(m)
            for k in range(3):
                turn(m, p, k, 5)
            self.assertEqual(m.values(), ["V5", "V6", "V7", ""])
            m.button(2, p)
            self.assertEqual(m.labels(), [""] * 4)
            self.assertEqual(m.values(), [""] * 4)
            m.frames(12)
            blob = save(m)
            self.assertEqual(legacy_copy(blob), original)
            for image in (self.old, self.image):
                t = machine(mode, seq, image=image)
                self.assertTrue(load(t, blob))
                self.assertEqual(blob, save(t))
                actual, cv = play(t)
                ref, _ = play(machine(mode, seq, image=self.old))
                self.assertEqual(ref, actual)
                self.assertEqual(
                    cv, [None] * 4 + [60, 64 if mode == 1 else 63, 67, None]
                )

    def test_use_sort_and_second_page_release(self):
        for mode, policy in product((1, 2), range(4)):
            m = machine(mode, policy=policy, image=self.image)
            put(m, 0x213)
            before = save(m)
            p = open_page(m)
            for page in (1, 2):
                self.assertIn(f"Voices {page}/2", m.title())
                if policy != 3:
                    self.assertIn("Use SORT", m.title())
                if page == 1:
                    m.button(2, p)
            m.frames(12)
            self.assertEqual(save(m), before)
            m.word(0x200092C8, 2000)
            m.frames(100, p)
            self.assertEqual(m.labels()[0], "Vel")
            m.button(2, p)
            self.assertIn("Voices 1/2", m.title())

    def test_last_note_on_second_page(self):
        for mode, count in [(1, 5), (1, 7), (2, 5), (2, 8)]:
            m = machine(mode, image=self.image)
            fill(m, count)
            before = save(m)
            pads = open_page(m)
            m.button(2, pads)
            turn(m, pads, count - 5, 127)
            self.assertEqual(m.values()[count - 5], f"V{WIDTH[mode]}")
            self.assertIn(f"CV{WIDTH[mode]} G{WIDTH[mode]}", m.title())
            m.frames(12)
            after = save(m)
            self.assertEqual(legacy_copy(after), before)
            self.assertEqual(m.call(0x80364C8, 0), 1)
            self.assertEqual(save(m), before)
            self.assertEqual(m.call(0x8036434, 0), 1)
            self.assertEqual(save(m), after)

    def test_full_capacity_reverse_order_and_reload(self):
        for mode, seq in product((1, 2), range(4)):
            width = WIDTH[mode]
            m = machine(mode, seq, image=self.image)
            fill(m, width)
            before = save(m)
            p = open_page(m)
            for k in range(width):
                if k == 4:
                    m.button(2, p)
                turn(m, p, k % 4, 127)  # highest unused voice
            m.frames(12)
            blob = save(m)
            self.assertEqual(legacy_copy(blob), before)
            t = machine(mode, seq, image=self.image)
            self.assertTrue(load(t, blob))
            actual, cv = play(t)
            ref = machine(mode, seq, image=self.old)
            self.assertTrue(load(ref, before))
            normal, _ = play(ref)
            self.assertEqual(actual, normal)
            self.assertEqual(len(actual), width)
            self.assertEqual(
                cv, sorted((x[1] for x in actual), reverse=True) + [None] * (8 - width)
            )

    def test_release_image_and_output_limits(self):
        self.assertEqual(candidate.verified(), self.image)
        self.assertEqual(len(self.image), len(self.old))
        for image in (self.old, self.image):
            limits = VoiceLimitEmulator(image)
            for mode in (1, 2, 6):
                for gate in (False, True):
                    self.assertEqual(
                        max(limits.run(mode, i, gate=gate) + 1 for i in range(8)),
                        WIDTH[mode],
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
