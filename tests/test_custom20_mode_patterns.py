"""All-mode native RAM transfer and strict host protocol controls, without I/O."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from native_mode_qa import pinned_images, MODE_NAMES, FIRST_NOTES
from oxi_mode_patterns import (make_pattern, prepare_receiver, ram_frame,
                               validate_frame, validate_pattern, encode, crc_words)
from test_oxi_remote_pattern import feed


class Custom20ModePatternTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.images = pinned_images()
        cls.coverage = {}

    def test_all_modes_same_serialized_bytes_and_fragmented_native_loads(self):
        cases = []
        for mode, name in enumerate(MODE_NAMES):
            blobs = [make_pattern(mode, image=self.images[k])[0] for k in ("custom19", "custom20")]
            self.assertEqual(*blobs)
            blob = blobs[1]
            for sequence in range(4):
                for chunk in (3, 64, 4096):
                    with self.subTest(mode=name, sequence=sequence, chunk=chunk):
                        m = prepare_receiver(self.images["custom20"], (mode + 1) % 7, sequence)
                        m.start()
                        wire = ram_frame(blob, sequence)
                        self.assertEqual(validate_frame(wire), (sequence, blob))
                        feed(m, wire, chunk)
                        self.assertTrue(any(e[:3] == ("reply", 5, 0x53) for e in m.events))
                        self.assertEqual(m.u8(m.seq + 1), mode)
                        self.assertEqual(m.u8(m.seq + 0x2E4), sequence)
                        self.assertEqual(m.u8(0x20006E19), 0)
                        m.output_ticks()
                        self.assertTrue(m.quiet())
                        m.mode = mode
                        m.trace.clear()
                        m.start()
                        self.assertEqual([e[2] for e in m.trace if e[0] == "midi_on"],
                                         list(FIRST_NOTES[mode]))
                        m.button(21)
                        m.output_ticks()
                        self.assertTrue(m.quiet())
                        cases.append({"mode": name, "sequencer": sequence + 1,
                                      "chunk_bytes": chunk, "pattern_bytes": len(blob)})
        self.coverage["native_transfers"] = {"cases": cases, "identical_to_Custom19_serialization": True,
            "started_in_a_different_sounding_mode": True, "old_outputs_released": True,
            "MIDI_routing_preserved": True, "expected_playback_and_Stop_after_load": True,
            "persistent_write_boundaries_forbidden": True}

    def test_host_rejects_persistent_commands_bad_lengths_checksums_and_noncanonical_frames(self):
        cases = 0
        for mode in range(7):
            blob, _ = make_pattern(mode, image=self.images["custom20"])
            valid = ram_frame(blob, 2)
            for command in (*range(11), 12, 13, 0x52):
                bad = bytearray(valid)
                bad[7] = command
                with self.assertRaises(ValueError):
                    validate_frame(bytes(bad))
                cases += 1
            for offset in (0, 1, 2, 3, 20, len(blob) - 1):
                bad = bytearray(blob)
                bad[offset] ^= 1
                with self.assertRaises(ValueError):
                    validate_pattern(bytes(bad))
                cases += 1
            for bad in (blob[:-1], blob + b"\0", blob + bytes(4)):
                with self.assertRaises(ValueError):
                    validate_pattern(bad)
                cases += 1
            for sequence in (-1, 4, 127, 255, True):
                with self.assertRaises(ValueError):
                    ram_frame(blob, sequence)
                cases += 1
        self.coverage["host_rejections"] = cases


if __name__ == "__main__":
    unittest.main(verbosity=2)
