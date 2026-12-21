"""Try the README bass example on the supplied firmware, with emulated controls."""

import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices panel fixture.
from oxi_syx import Firmware
from test_voice_editor import machine, open_page, turn
from test_voice_pattern import load, save
from voice_pattern_io import decode, legacy_copy


class VoicesExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lock = json.loads((ROOT / "build-lock.json").read_bytes())
        data = (ROOT / f"OXI_ONE_MkI_{lock['release']}.syx").read_bytes()
        if hashlib.sha256(data).hexdigest() != lock["stages"]["custom_24"]["syx_sha256"]:
            raise ValueError("Unexpected firmware")
        cls.image = Firmware.parse(data, "mki").image

    def play(self, seq, pattern, pitches, move_bass=False):
        m = machine(2, seq, image=self.image)
        self.assertTrue(load(m, pattern))
        if move_bass:
            # Leave pair 2 unused and send the same voice to pair 4.
            m.assign([(seq, 0), (255, 0), (seq, 2), (seq, 1)])
        else:
            m.assign([(seq, n) for n in range(3)])
        m.start()
        m.output_ticks(8)
        state = m.snapshot()
        for side in ("cv", "gate"):
            active = state[side + "_active"]
            notes = state[side + "_notes"]
            self.assertEqual([p if on else None for p, on in zip(notes, active)], pitches + [None] * (8 - len(pitches)))
        midi = [e for e in m.semantic_trace() if e[0].startswith("midi")]
        self.assertEqual(len([e for e in midi if e[0] == "midi_on"]), 3)
        m.button(21)
        m.output_ticks(8)
        self.assertTrue(m.quiet())
        # The panel fixture starts a new trace at the Stop press.
        events = midi + [e for e in m.semantic_trace() if e[0].startswith("midi")]
        for kind in ("midi_on", "midi_off"):
            self.assertCountEqual([(e[1] + 1, e[2]) for e in events if e[0] == kind],
                                  [(5, 60), (5, 63), (5, 67)])
        return events

    def test_lowest_chord_note_to_voice_two(self):
        for seq in range(4):
            with self.subTest(sequencer=seq + 1):
                m = machine(2, seq, image=self.image)
                m.assign([(seq, n) for n in range(3)])
                m.byte(m.seq + 0x2E4, 4)  # MIDI channel 5 on the panel.
                before = save(m)
                pads = open_page(m)
                self.assertEqual(m.values(), ["Auto", "Auto", "Auto", ""])
                turn(m, pads, 0, 2)
                self.assertEqual(m.values(), ["V2", "Auto", "Auto", ""])
                self.assertIn("CV2 G2", m.title())
                m.frames(12)
                assigned = save(m)
                self.assertEqual(decode(assigned)[0], 2)
                self.assertEqual(legacy_copy(assigned), before)
                original = self.play(seq, before, [60, 63, 67])
                self.assertEqual(original, self.play(seq, assigned, [63, 60, 67]))
                self.assertEqual(original, self.play(seq, assigned, [63, None, 67, 60], move_bass=True))
                pads = open_page(m)
                m.button(16, pads)
                self.assertEqual(m.values()[0], "Auto")
                m.frames(12)
                self.assertEqual(save(m), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
