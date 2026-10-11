"""Run the playback requirements through the compact articulation path."""
from pathlib import Path
import unittest

import test_domino_extended_playback as playback
from build_domino_extended import build_candidate
from test_domino_harmonizer import HarmonPlayback


class DominoExtendedEmitterTests(playback.DominoExtendedPlaybackTests):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.previous_image, cls.previous_linked = cls.image, cls.linked
        source = (playback.ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.image, cls.linked, cls.report = build_candidate(
            source, include_format=True, include_ui=True, include_playback=True, include_emitter=True)

    def compare_default_outputs(self, expected, actual, prior, context):
        events = list(expected.events)
        if events != actual.events:
            # r7's HARMON comparison overwrites r1 before the root release.
            # Its first MIDI off can name the last evaluated degree instead of
            # the sounding root. Permit exactly that corrected argument.
            self.assertEqual(events[0][0], "midi_off", context)
            self.assertEqual(actual.events[0][0], "midi_off", context)
            self.assertEqual(actual.events[0][2], prior[0], context)
            self.assertEqual(events[0][1::2], actual.events[0][1::2], context)
            events[0] = actual.events[0]
            self.coverage["r7_root_release_corrections"] = self.coverage.get("r7_root_release_corrections", 0) + 1
        self.assertEqual((events, expected.pitches(), expected.gates, bytes(expected.uc.mem_read(expected.seq, 0x638))),
                         (actual.events, actual.pitches(), actual.gates, bytes(actual.uc.mem_read(actual.seq, 0x638))), context)

    def test_real_harmon_tie_releases_sounding_root_instead_of_clobbered_degree(self):
        for leader_mode in (1, 2):
            events = []
            for image, linked in ((self.baseline, None), (self.image, self.linked)):
                e = HarmonPlayback(image, leader_mode=leader_mode)
                if linked: e.call(linked.symbols["domino_extension_init"], e.seq)
                e.step((0, 1, 2, 3), gate=100)
                e.chord((60, 65, 69))
                e.events.clear()
                e.step((0, 1, 2, 3), previous_gate=100, previous_active=True)
                events.append([x[2] for x in e.events if x[0] == "midi_off"])
                e.call(0x08047BC8, e.seq, 0)
                self.assertEqual(e.gates, [0] * 8)
            self.assertEqual(events[0], [1, 64, 67, 72])
            self.assertEqual(events[1], [60, 64, 67, 72])
        self.coverage["harmon_root_release"] = {"leader_modes": ["Poly", "Chord"],
                                               "r7_wrong_midi_off": 1, "correct_sounding_root": 60,
                                               "actual_normalizer_and_harmonizer": True}


if __name__ == "__main__":
    unittest.main()
