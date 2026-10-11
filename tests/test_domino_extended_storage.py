"""Whole-buffer equivalence for code reclaimed by the Domino extension.

Runs the actual complete MkI serializer, including formatting and copy routines.
The CRC peripheral is replaced by the same deterministic software checksum in
both machines. This checks RAM serialization, not device flash or reboot.
"""
from pathlib import Path
import random
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import BASE, CAVE, END, DOMINO_INLINE, assemble, build
from build_domino_extended import SAVE_REGIONS, UNUSED_SAVE_REGIONS, COPY_REGIONS, build_candidate, check_entries
from firmware_machine import FirmwareMachine
from thumb_link import link

OUTPUT = 0x20010000
STEP_BASES = (0x1000DFCC, 0x1000C0CC, 0x1000A1CC, 0x100082CC)


class DominoExtendedStorageTests(unittest.TestCase):
    coverage = {}
    modes = range(7)

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.baseline, _ = build(cls.source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(cls.source)

    def test_complete_save_bytes_match_for_all_modes_and_save_operations(self):
        generator = random.Random(0xD08108)
        cases = 0
        for mode in self.modes:
            for operation in (0, 1):
                for sequence in range(4):
                    for sample in range(4):
                        seq = 0x10001860 + sequence * 0x638
                        steps = STEP_BASES[sequence]
                        extra = 0x1000700C + sequence * 0x4B0
                        seq_data = generator.randbytes(0x638)
                        steps_data = generator.randbytes(0x1F00)
                        extra_data = generator.randbytes(0x4B0)
                        outputs = []
                        for image in (self.baseline, self.image):
                            machine = FirmwareMachine(image)
                            machine.write(seq, seq_data)
                            machine.byte(seq, sequence)
                            machine.byte(seq + 1, mode)
                            machine.word(seq + 4, steps)
                            machine.word(seq + 8, extra)
                            machine.write(steps, steps_data)
                            machine.write(extra, extra_data)
                            machine.write(OUTPUT, b"\x5a" * 0x2000)
                            before = (machine.read(seq, 0x638), machine.read(steps, 0x1F00),
                                      machine.read(extra, 0x4B0))
                            machine.stub(0x08006CE0, lambda m, a: zlib.crc32(m.read(a[0], a[1] * 4)))
                            length = machine.call(0x080340A8, seq, steps, OUTPUT, operation)
                            self.assertEqual((machine.read(seq, 0x638), machine.read(steps, 0x1F00),
                                              machine.read(extra, 0x4B0)), before)
                            outputs.append((length, machine.read(OUTPUT, 0x2000)))
                        self.assertEqual(outputs[0], outputs[1], (mode, operation, sequence, sample))
                        cases += 1
        self.coverage["save_equivalence"] = {
            "complete_buffer_comparisons": cases, "bytes_per_buffer": 8192,
            "modes": len(self.modes), "save_operations": [0, 1], "sequencers": 4,
            "state": "Randomized source bytes and nonzero destination padding; source RAM unchanged",
            "limits": "CRC hardware replaced; no flash or complete-system scheduling",
        }

    def test_linked_sections_fit_only_reviewed_save_regions_and_r7_padding(self):
        _, symbols, _, inline = assemble(revision="r7")
        allowed = set()
        for start, end in SAVE_REGIONS + UNUSED_SAVE_REGIONS:
            allowed.update(range(start, end))
        for start, end, _ in COPY_REGIONS:
            allowed.update(range(start, end))
        for name, (start, end) in DOMINO_INLINE.items():
            unused = symbols["domino_save_voice"] if name == ".text.domino_save" else start + len(inline[name])
            allowed.update(range(unused, end))
        changed = {BASE + offset for offset, (old, new) in
                   enumerate(zip(self.baseline, self.image)) if old != new}
        self.assertLessEqual(changed, allowed)
        self.assertEqual(len(self.image), END - BASE)
        self.assertEqual(self.image[CAVE - BASE:], self.baseline[CAVE - BASE:])
        for chunk in self.linked.chunks:
            self.assertLessEqual(set(range(chunk["address"], chunk["address"] + len(chunk["data"]))), allowed)
        check_entries(self.baseline)
        self.coverage["placement"] = self.report

    def test_complete_load_state_matches_r7_for_every_mode(self):
        from test_domino_voice_mode import storage_machine
        cases = 0
        for mode in self.modes:
            for sequence in range(4):
                writer, s, p, e = storage_machine(self.baseline, sequence, mode)
                # Nonzero, bounded values exercise record copying and clamping.
                writer.write(p, bytes((i * 3) % 96 for i in range(0x1F00)))
                writer.write(e, bytes(i % 8 for i in range(0x4B0)))
                writer.call(0x080340A8, s, p, OUTPUT, 0)
                blob = writer.read(OUTPUT, 8192)
                for operation in (2, 3, 4, 5, 6):
                    results = []
                    for image in (self.baseline, self.image):
                        m, s, p, e = storage_machine(image, sequence, mode)
                        m.write(OUTPUT, blob)
                        result = m.call(0x080340A8, s, OUTPUT, 0, operation)
                        results.append((result, m.read(s, 0x638), m.read(p, 0x1F00), m.read(e, 0x4B0)))
                    self.assertEqual(results[0], results[1], (mode, sequence, operation))
                    cases += 1
        self.coverage["load_equivalence"] = {"complete_ram_comparisons": cases, "modes": len(self.modes),
                                             "load_operations": [2, 3, 4, 5, 6]}

    def test_linker_rejects_overlapping_or_insufficient_ranges(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            link([], [(0x1000, 0x1100), (0x1080, 0x1200)])
        from thumb_link import compile_thumb
        object_ = compile_thumb(ROOT / "patch/domino_extended.c")
        with self.assertRaisesRegex(ValueError, "No patch range"):
            link([("core", object_)], [(0x08080000, 0x08080004)])

    def test_old_version_branches_preserve_full_load_state(self):
        from test_domino_voice_mode import storage_machine, BLOB
        from test_domino_extended_format import checksum
        cases = 0
        for mode, maximum in ((0, 9), (1, 11), (2, 10), (4, 9), (5, 9)):
            writer, s, p, e = storage_machine(self.baseline, mode=mode)
            writer.write(p, bytes(i % 96 for i in range(0x1F00)))
            writer.write(e, bytes(i % 8 for i in range(0x4B0)))
            writer.call(0x080340A8, s, 0, BLOB, 0)
            blob = writer.read(BLOB, 8192)
            for version in (*range(1, maximum + 1), 255):
                results = []
                for image in (self.baseline, self.image):
                    m, s, p, e = storage_machine(image, mode=mode)
                    m.write(BLOB, blob)
                    m.byte(BLOB + 1, version)
                    checksum(m)
                    result = m.call(0x080340A8, s, BLOB, 0, 4)
                    results.append((result, m.read(s, 0x638), m.read(p, 0x1F00), m.read(e, 0x4B0)))
                self.assertEqual(results[0], results[1], (mode, version))
                cases += 1
        self.coverage["version_branches"] = {"comparisons": cases,
                                             "scope": "All older version branches with bounded synthetic payloads; not real historical file round trips"}


if __name__ == "__main__":
    unittest.main()
