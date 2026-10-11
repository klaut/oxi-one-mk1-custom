"""Execute versioned Domino storage, reset, and compatibility boundaries.

Uses the complete MkI serializer, common loader, initializer and copy routines.
The hardware CRC service is replaced consistently with zlib; this does not test
SD/flash writes, device reboot, a bootloader, or electrical behavior.
"""
from pathlib import Path
import random
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_extended import build_candidate
from build_domino_patch import build
from test_domino_voice_mode import storage_machine, record, BLOB

LEGACY_LENGTH, LENGTH = 0x6C7, 0xACF
DEFAULT = bytes((1, 1, 0, 0, 0, 0, 0, 0, 0, 7, 0, 0, 0, 128, 0, 0))


def checksum(machine):
    words = (machine.u16(BLOB + 2) + 3) // 4
    machine.word(BLOB + words * 4, zlib.crc32(machine.read(BLOB, words * 4)))


class DominoExtendedFormatTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.r7, _ = build(cls.source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(cls.source, include_format=True)

    def test_real_initializer_defaults_and_allocation_boundaries(self):
        for sequence in range(4):
            for policy in (0, 1, 2):
                m, seq, steps, extra = storage_machine(self.image, sequence)
                m.write(steps, b"\xa5" * 0x1F00)
                m.write(extra, b"\xa5" * 0x4B0)
                m.call(0x08044148, seq, policy)
                self.assertEqual(m.read(steps + 0x440, 0x400), DEFAULT * 64)
                self.assertEqual(m.read(steps + 0x840, 0x16C0), b"\xa5" * 0x16C0)
                self.assertEqual(m.read(extra + 0x10, 5), bytes((0, 7, 0, 128, 0)))
                self.assertEqual(m.read(extra + 9, 7), b"\xa5" * 7)
                self.assertEqual(m.read(extra + 0x15, 11), b"\xa5" * 11)
                self.assertEqual(m.read(extra + 0x20, 0x188), bytes(0x188))
                self.assertEqual(m.read(extra + 0x1A8, 0x308), b"\xa5" * 0x308)
        self.coverage["initialization"] = {"cases": 12, "original_allocations_respected": True}

    def test_settings_survive_real_save_load_operations_and_transients_reset(self):
        generator = random.Random(0xDE010)
        cases = 0
        for sequence in range(4):
            for save_op in (0, 1):
                for load_op in (2, 3, 4, 5, 6):
                    m, seq, steps, extra = storage_machine(self.image, sequence)
                    m.call(0x08044148, seq, 0)
                    notes = record((0, 4, 7, 12)) * 64
                    m.write(steps, notes)
                    m.byte(extra + 1, 1)
                    extensions = bytearray()
                    for index in range(64):
                        extensions.extend(bytes((
                            0x21, 0x34, 0xF7, 0x79, 0x7F, 0xF0,
                            generator.randint(-24, 24) & 255, index % 4, index % 7,
                            index % 29, -(index % 29) & 255, index % 16, index % 2,
                            index, index % 2, generator.randint(-45, 45) & 255)))
                    m.write(steps + 0x440, extensions)
                    m.write(extra + 0x10, bytes((1, 28, 228, 12, 1)))
                    before = m.read(steps, 0x840), m.read(extra, 0x1A8)
                    words = m.call(0x080340A8, seq, 0, BLOB, save_op)
                    self.assertEqual(words, (LENGTH + 3) // 4 + 1)
                    self.assertEqual(m.read(BLOB, 2), bytes((6, 10)))
                    self.assertEqual(m.u16(BLOB + 2), LENGTH)
                    self.assertEqual(m.read(BLOB + LEGACY_LENGTH, 8), b"DEX1\x01\x1c\xe4\x01")
                    self.assertEqual((m.read(steps, 0x840), m.read(extra, 0x1A8)), before)
                    m.write(steps, bytes(0x840))
                    m.write(extra + 0x10, b"\xa5" * 0x198)
                    self.assertNotEqual(m.call(0x080340A8, seq, BLOB, 0, load_op), 0)
                    expected = bytearray(extensions)
                    for index in range(64):
                        expected[index * 16 + 13:index * 16 + 15] = b"\x80\0"
                    self.assertEqual(m.read(steps, 0x440), notes)
                    self.assertEqual(m.read(steps + 0x440, 0x400), expected)
                    self.assertEqual(m.read(extra + 0x10, 5), bytes((1, 28, 228, 128, 0)))
                    self.assertEqual(m.read(extra + 0x20, 0x188), bytes(0x188))
                    self.assertEqual(m.u8(extra + 1), 1)
                    cases += 1
        self.coverage["round_trips"] = {"cases": cases, "settings_per_step": 14,
                                       "transient_bytes_reset": 2, "steps": 64,
                                       "save_operations": [0, 1], "load_operations": [2, 3, 4, 5, 6]}

    def test_legacy_patterns_get_defaults_and_old_firmware_rejects_new_records(self):
        legacy = storage_machine(self.r7)
        current = storage_machine(self.image)
        a, sa, pa, ea = legacy
        b, sb, pb, eb = current
        a.write(pa, record((0, 7)) * 64)
        a.byte(ea + 1, 1)
        a.call(0x080340A8, sa, 0, BLOB, 0)
        b.write(BLOB, a.read(BLOB, 8192))
        b.write(pb + 0x440, b"\xa5" * 0x400)
        b.write(eb + 0x10, b"\xa5" * 5)
        self.assertNotEqual(b.call(0x080340A8, sb, BLOB, 0, 4), 0)
        self.assertEqual(b.read(pb, 0x440), a.read(pa, 0x440))
        self.assertEqual(b.read(pb + 0x440, 0x400), DEFAULT * 64)
        self.assertEqual(b.read(eb + 0x10, 5), bytes((0, 7, 0, 128, 0)))
        self.assertEqual(b.u8(eb + 1), 1)
        b.call(0x080340A8, sb, 0, BLOB, 0)
        a.write(BLOB, b.read(BLOB, 8192))
        a.write(pa, b"\xa5" * 0x440)
        self.assertEqual(a.call(0x080340A8, sa, BLOB, 0, 4), 0)
        self.assertEqual(a.read(pa, 0x440), b"\xa5" * 0x440)
        self.coverage["compatibility"] = {"r7_loads_with_defaults": True,
                                           "r7_rejects_new_steps_without_overwriting_steps": True}

    def test_malformed_new_headers_rejected_before_pattern_state_changes(self):
        m, seq, steps, extra = storage_machine(self.image)
        m.call(0x08044148, seq, 0)
        m.call(0x080340A8, seq, 0, BLOB, 0)
        saved = m.read(BLOB, 8192)
        state = m.read(seq, 0x638), m.read(steps, 0x1F00), m.read(extra, 0x4B0)
        variants = [(1, 11), (2, 0), (3, 0), (LEGACY_LENGTH, 0),
                    (LEGACY_LENGTH + 1, 0), (LEGACY_LENGTH + 2, 0),
                    (LEGACY_LENGTH + 3, 0), (LEGACY_LENGTH + 7, 2)]
        for offset, value in variants:
            for op in (2, 3, 4, 5, 6):
                m.write(BLOB, saved)
                m.byte(BLOB + offset, value)
                checksum(m)
                self.assertEqual(m.call(0x080340A8, seq, BLOB, 0, op), 0)
                self.assertEqual((m.read(seq, 0x638), m.read(steps, 0x1F00), m.read(extra, 0x4B0)), state)
        # An altered setting with an old checksum is rejected by the stock CRC path.
        m.write(BLOB, saved)
        m.byte(BLOB + LEGACY_LENGTH + 8, 0x22)
        self.assertEqual(m.call(0x080340A8, seq, BLOB, 0, 4), 0)
        self.assertEqual((m.read(seq, 0x638), m.read(steps, 0x1F00), m.read(extra, 0x4B0)), state)
        self.coverage["rejection"] = {"malformed_header_cases": 40, "corrupted_setting_cases": 1}

    def test_out_of_range_imports_clamp_and_other_modes_keep_identical_bytes(self):
        m, seq, steps, extra = storage_machine(self.image)
        m.call(0x08044148, seq, 0)
        m.call(0x080340A8, seq, 0, BLOB, 0)
        m.write(BLOB + LEGACY_LENGTH + 4, bytes((255, 127, 128)))
        # Count 0, duration 16, signed nibble -8, invalid accumulator controls.
        bad = bytes((0xF0, 0xF0, 0x88, 0x88, 0x88, 0x88, 127, 127, 127, 127, 128, 127, 127, 0, 255, 127))
        m.write(BLOB + LEGACY_LENGTH + 8, bad * 64)
        checksum(m)
        self.assertNotEqual(m.call(0x080340A8, seq, BLOB, 0, 4), 0)
        expected = bytes((0xE1, 0xE1, 0x99, 0x99, 0x98, 0x98, 24, 3, 6, 28, 228, 15, 1, 128, 0, 45))
        self.assertEqual(m.read(steps + 0x440, 0x400), expected * 64)
        self.assertEqual(m.read(extra + 0x10, 5), bytes((1, 28, 228, 128, 0)))
        for mode in range(6):
            for op in (0, 1):
                results = []
                for image in (self.r7, self.image):
                    a, s, p, e = storage_machine(image, mode=mode)
                    a.write(p, bytes(i % 256 for i in range(0x1F00)))
                    a.write(e, b"\x11" * 0x4B0)
                    words = a.call(0x080340A8, s, 0, BLOB, op)
                    results.append((words, a.read(BLOB, 8192)))
                self.assertEqual(results[0], results[1], (mode, op))
        self.coverage["other_modes"] = {"full_buffer_comparisons": 12, "mode_count": 6}


if __name__ == "__main__":
    unittest.main()
