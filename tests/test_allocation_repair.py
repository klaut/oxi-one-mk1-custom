"""Unison repair and capacity compaction on Custom19; no device I/O.

Reuse the complete Unison1 behavioral acceptance on the newly integrated bytes.
The new capacity function is additionally compared byte-for-byte with the
original native updater under supported/unsupported modes and assignment maps.
"""
import hashlib
import json
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_allocation_repair import build_repair, SOURCE, SOURCE_IMAGE_SHA, BASE, CAPACITY
from test_unison_candidate import UnisonCandidateTests
from firmware_machine import FirmwareMachine
from oxi_syx import Firmware


class AllocationRepairTests(UnisonCandidateTests):
    @classmethod
    def setUpClass(cls):
        cls.parent_syx = SOURCE.read_bytes()
        cls.parent = Firmware.parse(cls.parent_syx, "mki").image
        cls.syx, cls.image, cls.report = build_repair(cls.parent_syx)
        cls.coverage = {"baseline": "Custom19", "image_sha256": cls.report["image_sha256"]}

    def test_exact_build_container_and_unchanged_parent_custom12(self):
        self.assertEqual(build_repair(self.parent_syx), (self.syx, self.image, self.report))
        self.assertEqual(hashlib.sha256(SOURCE.with_suffix(".bin").read_bytes()).hexdigest(), SOURCE_IMAGE_SHA)
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.syx), len(self.parent_syx))
        self.assertEqual(len(self.image), len(self.parent))
        for bad in (self.syx, self.parent_syx[:-1], Firmware("mkii", self.parent).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified Custom19"):
                build_repair(bad)
        ranges = [tuple(int(x, 16) for x in r) for r in self.report["permitted_allocation_regions"]]
        changed = [BASE + i for i, (a, b) in enumerate(zip(self.parent, self.image)) if a != b]
        self.assertTrue(all(any(a <= x < b for a, b in ranges) for x in changed))
        sections = sorted((s["address"], s["address"] + s["data"]) for s in self.report["sections"])
        for (_, end), (start, _) in zip(sections, sections[1:]):
            self.assertLessEqual(end, start)
        free = [tuple(int(x, 16) for x in r) for r in self.report["free_ranges"]]
        self.assertEqual(sum(b - a for a, b in free), 61)
        self.assertTrue(all(b <= c or a >= d for a, b in free for c, d in sections))
        # Every already-tested Domino section stays at its exact address/bytes.
        before = json.loads(SOURCE.with_suffix(".json").read_text())
        for section in before["sections"]:
            start = section["address"] - BASE
            self.assertEqual(self.image[start:start + section["data"]],
                             self.parent[start:start + section["data"]])
        self.coverage["build"] = {"Custom19_Domino_sections_unchanged": len(before["sections"]),
            "changed_bytes": len(changed), "capacity_compaction": self.report["capacity_compaction"],
            "free_bytes": 61, "new_RAM": 0, "MkI_round_trip": True}

    def test_capacity_updater_exact_native_state_and_canaries(self):
        rng = random.Random(0xA110C19)
        machines = [FirmwareMachine(b) for b in (self.parent, self.image)]
        map_address, record_address = 0x20010000, 0x20009834
        cases = []
        for owner in range(4):
            for kind in range(2):
                for type_ in (0, 1, 2, 3, 127, 255):
                    for voice in (0, 1, 2, 3, 4, 5, 6, 7, 8, 85, 127, 128, 255):
                        mapping = bytearray(b"\xff" * 96)
                        port = (owner * 3 + voice) % 8
                        mapping[kind * 48 + port] = owner
                        mapping[kind * 48 + 8 + port] = type_
                        mapping[kind * 48 + 16 + port] = voice
                        cases.append((bytes(mapping), [0, 1, 2, 6]))
        for _ in range(128):
            mapping = bytearray(rng.randbytes(96))
            for kind in range(2):
                for port in range(8):
                    mapping[kind * 48 + port] = rng.choice((0, 1, 2, 3, 255))
                    mapping[kind * 48 + 8 + port] = rng.randrange(5)
                    mapping[kind * 48 + 16 + port] = rng.choice((*range(9), 85, 255))
            cases.append((bytes(mapping), [rng.choice((*range(9), 255)) for _ in range(4)]))
        for index, (mapping, modes) in enumerate(cases):
            seeded = bytearray(rng.randbytes(160))
            for kind in range(2):
                for seq in range(4):
                    seeded[8 + kind * 72 + seq * 18 + 16] = rng.randrange(9)
            observed = []
            for m in machines:
                m.word(0x20006c78, map_address)
                m.write(map_address, mapping)
                m.write(record_address, seeded)
                for seq, mode in enumerate(modes):
                    m.byte(0x10001860 + seq * 0x638 + 1, mode)
                m.call(CAPACITY[0])
                once = m.read(record_address, 160)
                m.call(CAPACITY[0])
                self.assertEqual(m.read(record_address, 160), once, index)
                self.assertEqual(m.read(map_address, 96), mapping)
                self.assertEqual(once[:8], seeded[:8])
                self.assertEqual(once[-8:], seeded[-8:])
                observed.append(once)
            self.assertEqual(observed[0], observed[1], (index, modes, mapping.hex()))
        self.coverage["capacity_native_equivalence"] = {
            "cases": len(cases), "paired_and_independent_CV_gate_assignments": True,
            "types_voices_invalid_assignments_and_unsupported_modes": True,
            "all_144_allocator_bytes_and_canaries_match": True,
            "unchanged_capacity_preserves_state": True, "ABI_checked": True}


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(AllocationRepairTests))
    report = {"successful": result.wasSuccessful(), "tests_run": result.testsRun,
        "image_sha256": AllocationRepairTests.report["image_sha256"],
        "output_syx_sha256": AllocationRepairTests.report["output_syx_sha256"],
        "coverage": AllocationRepairTests.coverage,
        "failures": [{"test": str(t), "traceback": e} for t, e in result.failures + result.errors],
        "limits": __doc__.strip(), "hardware_verified": False}
    (ROOT / "analysis/allocation-repair-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(not result.wasSuccessful())
