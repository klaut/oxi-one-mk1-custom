"""Execute real step copy, clipboard, and undo/redo entry points.

Uses the original bounded clipboard allocator and undo ring in their original
RAM ranges. The physical scan/OLED notifications and hardware CRC are replaced;
copying, snapshot serialization, restoration, and bounds execute Thumb code.
"""
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_extended import build_candidate
from build_domino_patch import build
from test_domino_voice_mode import storage_machine, record
from test_domino_extended_format import DEFAULT
from test_domino_extended_storage import STEP_BASES

STAGING = 0x2003C000
CONTROL, INDIRECT, PAD_EVENT = 0x2003D000, 0x2003D010, 0x2003D020
CLIPBOARD, HEADER = 0x20006C80, 0x10006E84


def fixture(image, sequence=0):
    m, seq, _, _ = storage_machine(image, sequence)
    for i in range(4):
        s = 0x10001860 + i * 0x638
        m.word(s + 4, STEP_BASES[i])
        m.word(s + 8, 0x1000700C + i * 0x4B0)
    steps, extra = m.u32(seq + 4), m.u32(seq + 8)
    for address in (0x0805FF7C, 0x08022614, 0x080229B8): m.stub(address)
    m.call(0x08005084)  # Real boot initialization of the bounded clipboard.
    m.write(0x2001CFAC, bytes(44))
    m.write(0x2001CFD8, b"\xff" * 9)
    m.byte(0x20000278, 0)
    m.word(INDIRECT, seq)
    m.byte(0x200000F8, 6)
    m.byte(0x200092C4, 0)
    m.word(0x20006F54, PAD_EVENT)
    return m, seq, steps, extra


def pad(m, index):
    m.write(0x20006F50, bytes((index % 16, 5 - index // 16)))
    m.byte(PAD_EVENT, 128)
    m.byte(CONTROL, 0)


def settings(index):
    return bytes((2 + index % 14, 2 + (index + 3) % 14, 0xF7, 0x7F, 0x27, 0xF4,
                  index % 25, index % 4, index % 7, index % 29, -(index % 29) & 255,
                  index % 16, index % 2, 128, 0, index % 46))


class DominoExtendedEditTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.baseline, _ = build(source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(
            source, include_format=True, include_ui=True, include_playback=True, include_emitter=True)

    def test_step_and_page_copy_preserve_old_fields_and_carry_settings_without_history(self):
        generator = random.Random(0xC0D081)
        cases = 0
        for sequence in range(4):
            old, so, po, eo = fixture(self.baseline, sequence)
            new, sn, pn, en = fixture(self.image, sequence)
            data = generator.randbytes(0x840)
            for m, p in ((old, po), (new, pn)): m.write(p, data)
            for source, destination in ((0, 63), (63, 0), (15, 16), (16, 47), (31, 32)):
                for mods in (0, 1, 2):
                    before = new.read(pn, 0x840)
                    for m, s in ((old, so), (new, sn)):
                        m.call(0x08049760, s, source, destination, 0, stack=(255, mods))
                    self.assertEqual(old.read(po, 0x440), new.read(pn, 0x440))
                    expected = bytearray(before[0x440:])
                    start = destination * 16
                    expected[start:start + 16] = before[0x440 + source * 16:0x450 + source * 16]
                    expected[start + 13:start + 15] = b"\x80\0"
                    self.assertEqual(new.read(pn + 0x440, 0x400), expected)
                    cases += 1
            # Guarded no-ops must not reset the source or copy beyond 64 steps.
            for source, destination in ((0, 0), (-1, 0), (0, -1), (64, 0), (0, 64)):
                before = new.read(pn, 0x1F00)
                new.call(0x08049760, sn, source, destination, 0, stack=(255, 1))
                self.assertEqual(new.read(pn, 0x1F00), before)
        self.coverage["step_copy"] = {"legacy_field_comparisons": cases,
            "preserves_optional_mod_copy": True, "reset_copied_accumulator_history": True}

    def test_real_clipboard_capture_and_paste_keep_independent_settings(self):
        for sequence in range(4):
            m, s, p, e = fixture(self.image, sequence)
            m.call(0x08044148, s, 0)
            source, destination = 19, 45
            note = record((1, 4, 8, 12))
            m.write(p + source * 17, note)
            m.write(p + 0x440 + source * 16, settings(source))
            pad(m, source)
            m.call(0x0804FF7C, 0, CONTROL, 1, 0, stack=(INDIRECT,))
            self.assertEqual(m.u32(CLIPBOARD + 0x150), 1)
            self.assertEqual(m.u32(CLIPBOARD + 8), 0xE40 - 33)
            blob = m.u32(CLIPBOARD + 16)
            self.assertEqual(m.read(blob, 33), note + settings(source))
            # Paste uses the captured values even after the source is edited.
            m.write(p + source * 17, bytes(17))
            m.write(p + 0x440 + source * 16, DEFAULT)
            pad(m, destination)
            m.call(0x0804E61C, 0, CONTROL, 1, 0, stack=(INDIRECT,))
            self.assertEqual(m.read(p + destination * 17, 17), note)
            self.assertEqual(m.read(p + 0x440 + destination * 16, 16), settings(source))
        self.coverage["clipboard_ui"] = {"sequencers": 4, "capture": "0x0804ff7c",
            "paste": "0x0804e61c", "source_edits_do_not_change_clipboard": True}

    def test_64_step_clipboard_capacity_and_paste_bounds(self):
        m, s, p, e = fixture(self.image)
        m.call(0x08044148, s, 0)
        expected_notes, expected_settings = bytearray(), bytearray()
        for index in range(64):
            n = record((index,))
            x = settings(index)
            expected_notes.extend(n)
            expected_settings.extend(x)
            m.write(p + index * 17, n)
            m.write(p + 0x440 + index * 16, x)
            length = m.call(0x08049524, s, STAGING, index, 0)
            self.assertEqual(length, 33)
            self.assertEqual(m.call(0x080550A4, s, index, 0, 255, stack=(STAGING, length)), 1)
        self.assertEqual(m.u32(CLIPBOARD + 0x150), 64)
        self.assertEqual(m.u32(CLIPBOARD + 8), 0xE40 - 64 * 33)
        m.call(0x08044148, s, 0)
        pad(m, 0)
        m.call(0x0804E61C, 0, CONTROL, 1, 0, stack=(INDIRECT,))
        self.assertEqual(m.read(p, 0x440), expected_notes)
        self.assertEqual(m.read(p + 0x440, 0x400), expected_settings)
        # Pasting near the end skips destinations outside the 64-step pattern.
        m.call(0x08044148, s, 0)
        m.write(p + 0x840, b"\xa5" * 0x16C0)
        pad(m, 63)
        m.call(0x0804E61C, 0, CONTROL, 1, 0, stack=(INDIRECT,))
        self.assertEqual(m.read(p + 63 * 17, 17), expected_notes[:17])
        self.assertEqual(m.read(p + 0x830, 16), expected_settings[:16])
        self.assertEqual(m.read(p + 0x840, 0x16C0), b"\xa5" * 0x16C0)
        self.coverage["clipboard_capacity"] = {"steps": 64, "bytes_used": 2112,
            "original_capacity": 3648, "end_of_pattern_guard": True}

    def test_actual_undo_redo_ring_restores_settings_and_clears_transients(self):
        for sequence in range(4):
            m, s, p, e = fixture(self.image, sequence)
            m.call(0x08044148, s, 0)
            states = []
            for version in range(3):
                m.write(p, record((version, version + 4, version + 7)) * 64)
                m.write(p + 0x440, settings(version + 3) * 64)
                m.write(e + 0x10, bytes((version % 2, 7 + version, -version & 255, 128, 0)))
                states.append((m.read(p, 0x840), m.read(e + 0x10, 3)))
                if version < 2: m.call(0x080389D8, s)
            for entry, expected in ((0x080364C8, 1), (0x080364C8, 0),
                                    (0x08036434, 1), (0x08036434, 2)):
                m.write(e + 0x20, b"\xa5" * 0x188)
                self.assertEqual(m.call(entry, sequence), 1)
                self.assertEqual((m.read(p, 0x840), m.read(e + 0x10, 3)), states[expected])
                self.assertEqual(m.read(e + 0x20, 0x188), bytes(0x188))
            self.assertEqual(m.call(0x08036434, sequence), 0)
        self.coverage["undo_redo"] = {"sequencers": 4, "restorations": 16,
            "snapshot": "0x080389d8", "undo": "0x080364c8", "redo": "0x08036434",
            "actual_8KiB_cache_swap": True, "queues_cleared": True}

    def test_mod_shift_uses_domino_stride_and_preserves_all_other_fields(self):
        cases = 0
        for mod in range(4):
            for first, last in ((0, 63), (15, 32), (62, 63), (0, 0)):
                for direction in (0, 3):
                    m, s, p, e = fixture(self.image)
                    m.call(0x08044148, s, 0)
                    m.stub(0x080389D8)
                    m.stub(0x0802E78C, 1)
                    m.stub(0x0802E7B0, mod)
                    m.byte(s + mod + 0x120, first)
                    m.byte(s + mod + 0x128, last)
                    for index in range(64):
                        m.byte(p + index * 17 + 13 + mod, index)
                        m.write(p + 0x440 + index * 16, settings(index))
                    expected = bytearray(m.read(p, 0x1F00))
                    order = list(range(first, last + 1))
                    rotated = order[1:] + order[:1] if direction == 0 else order[-1:] + order[:-1]
                    for destination, source in zip(order, rotated): expected[destination * 17 + 13 + mod] = source
                    m.call(0x08049CF4, s, direction, 0)
                    self.assertEqual(m.read(p, 0x1F00), expected, (mod, first, last, direction))
                    cases += 1
        # The same compact branch serves Mono and Chord; retain their bytes.
        comparisons = 0
        for mode in (0, 2):
            for mod in range(4):
                for direction in (0, 3):
                    outputs = []
                    for image in (self.baseline, self.image):
                        m, s, p, e = fixture(image)
                        m.byte(s + 1, mode)
                        m.stub(0x080389D8)
                        m.stub(0x0802E78C, 1)
                        m.stub(0x0802E7B0, mod)
                        m.byte(s + mod + 0x120, 11)
                        m.byte(s + mod + 0x128, 127)
                        m.write(p, bytes(i % 251 for i in range(0x1F00)))
                        m.call(0x08049CF4, s, direction, 0)
                        outputs.append(m.read(p, 0x1F00))
                    self.assertEqual(*outputs)
                    comparisons += 1
        self.coverage["mod_shift"] = {"domino_cases": cases, "other_mode_comparisons": comparisons,
            "preserves_notes_and_extension": True, "original_gesture": "0x08049cf4"}


if __name__ == "__main__":
    unittest.main()
