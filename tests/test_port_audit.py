"""Execute bounded routines from the exact official MkI/MkII release images.

These are software checks, not complete-device, timing, electrical or UI tests.
All addresses and layouts are specific to MkI 6.0.8 / MkII 2.2.10.
"""
from collections import Counter, deque
from pathlib import Path
import hashlib
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from firmware_machine import FirmwareMachine
from unicorn.arm_const import UC_ARM_REG_R1

SEQ, EXTRA, OUT, INPUT = 0x10001860, 0x20012000, 0x20015000, 0x20013000
RING, COUNT, HEAD, WRAPPED = 0x2000A678, 0x2000AE84, 0x2000AE86, 0x2000AE8C


class PortAuditTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.mki = (ROOT / "firmware/decoded/oxi_one_6_0_8.bin").read_bytes()
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        expected = (
            "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d",
            "ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413",
        )
        for image, digest in zip((cls.mki, cls.mkii), expected):
            if hashlib.sha256(image).hexdigest() != digest:
                raise ValueError("Port audit requires the pinned official decoded firmware images")
        cls.coverage["images"] = {
            "mki_6_0_8_decoded_sha256": hashlib.sha256(cls.mki).hexdigest(),
            "mkii_2_2_10_decoded_sha256": hashlib.sha256(cls.mkii).hexdigest(),
        }

    def machine(self, mkii=False, **kwargs):
        return FirmwareMachine(self.mkii if mkii else self.mki,
                               mki_init=not mkii, **kwargs)

    def palette(self, m, scale, key, full, chord, mkii=False):
        m.word(SEQ + (12 if mkii else 8), EXTRA)
        m.byte(SEQ + 1, 2)
        m.byte(SEQ + (0x2BB if mkii else 0x273), scale)
        m.byte(SEQ + (0x2B0 if mkii else 0x268), key)
        m.byte(SEQ + (0x2BA if mkii else 0x272), 60)
        m.byte(EXTRA + (0x41E if mkii else 0x20A), 60 + key)
        m.byte(EXTRA + (0x41F if mkii else 0x20B), chord)
        m.byte(EXTRA + 0x182, full)
        size = 7 if mkii else 6
        m.write(OUT - 16, b"\xa5" * (16 + 12 * size + 16))
        n = m.call(0x08041DD0 if mkii else 0x08005CD8, SEQ, OUT, 12)
        self.assertLessEqual(n, 12)
        self.assertEqual(m.read(OUT - 16, 16), b"\xa5" * 16)
        self.assertEqual(m.read(OUT + n * size, (12 - n) * size + 16),
                         b"\xa5" * ((12 - n) * size + 16))
        return [m.read(OUT + i * size, size) for i in range(n)]

    def test_palette_bounds_scale_roots_and_transposition(self):
        m = self.machine()
        cases = 0
        for scale in range(32):
            scale_size = m.call(0x0803EF50, scale)
            for full, chord_types in ((0, (0, 17, 14, 31)),
                                      (1, (0, 17, 5, 38, 33, 15))):
                for chord in chord_types:
                    reference = None
                    for key in range(12):
                        rows = self.palette(m, scale, key, full, chord)
                        self.assertTrue(rows, (scale, key, full, chord))
                        for row in rows:
                            self.assertLess(row[0], scale_size)
                            self.assertEqual(row[4], 0)
                            self.assertLessEqual(row[5], 5)
                        if reference is None:
                            reference = rows
                        self.assertEqual(rows, reference, (scale, key, full, chord))
                        cases += 1
        self.coverage["chord_palette_bounds_and_key_invariance"] = {
            "cases": cases, "scale_ids": [0, 31], "keys": 12,
            "no_stubs": True,
            "limits": "Checks candidate records, not pad gestures or resulting audio.",
        }

    def test_palette_shared_tables_against_mkii(self):
        a, b = self.machine(), self.machine(mkii=True)
        matches = differences = filtered = 0
        observed_differences = Counter()
        for scale in range(32):
            for key in range(12):
                for full, types in ((0, (0, 17, 14, 31)),
                                    (1, (0, 17, 5, 38, 33, 15))):
                    for chord in types:
                        rows = self.palette(a, scale, key, full, chord)
                        other = self.palette(b, scale, key, full, chord, mkii=True)
                        # MkII stores an additional signed pitch offset; MkI
                        # deliberately filters out non-scale roots. Ignore
                        # octave-only offsets for this candidate-type comparison.
                        shared = [r[:1] + r[2:] for r in other
                                  if (r[1] if r[1] < 128 else r[1] - 256) % 12 == 0]
                        filtered += len(shared) != len(other)
                        if (full, chord) in ((0, 17), (1, 17), (1, 38)):
                            # New MkII chord types replace one suggestion in
                            # these tables. Record the difference, do not call
                            # this musical or full-feature equivalence.
                            self.assertEqual(len(rows), len(shared))
                            self.assertNotEqual(rows, shared)
                            differences += 1
                            observed_differences[f"full={full},chord={chord}"] += 1
                        else:
                            self.assertEqual(rows, shared, (scale, key, full, chord))
                            matches += 1
        self.coverage["chord_palette_comparison"] = {
            "matching_normalized_cases": matches,
            "cases_with_known_chord_table_differences": differences,
            "cases_omitting_out_of_scale_roots": filtered,
            "difference_groups": dict(observed_differences),
            "no_stubs": True,
            "limits": "Record comparison normalizes pitch offsets; not full output equivalence.",
        }

    def test_palette_no_previous_chord(self):
        m = self.machine()
        self.palette(m, 2, 0, 1, 0)
        m.byte(EXTRA + 0x20A, 255)
        m.write(OUT - 16, b"\xa5" * 104)
        self.assertEqual(m.call(0x08005CD8, SEQ, OUT), 0)
        self.assertEqual(m.read(OUT - 16, 104), b"\xa5" * 104)

    def test_chord_family_classifier_common_vocabulary(self):
        a, b = self.machine(), self.machine(mkii=True)
        count = 0
        for full, chord_range in ((0, range(33)), (1, range(50))):
            for chord in chord_range:
                self.assertEqual(a.call(0x08044338, chord, full),
                                 b.call(0x08041CF4, chord, full), (full, chord))
                count += 1
        self.coverage["chord_family_classifier"] = {"common_inputs_matching_mkii": count}

    def recognize(self, m, notes, pending=255):
        m.write(INPUT, bytes(256))
        m.byte(INPUT, len(notes))
        for i, note in enumerate(notes):
            m.byte(INPUT + i * 12 + 3, note)
            m.byte(INPUT + i * 12 + 12, 1)
            m.byte(INPUT + 0x70 + i, i)
        m.write(OUT - 16, b"\xa5" * 56)
        m.call(0x0800D0C8, INPUT, pending, OUT, 0, stack=(1,))
        self.assertEqual(m.read(OUT - 16, 16), b"\xa5" * 16)
        self.assertEqual(m.read(OUT + 24, 16), b"\xa5" * 16)
        return m.read(OUT, 24).split(b"\0", 1)[0][3:].decode("ascii")

    def test_chord_recognition_musical_fixtures(self):
        m = self.machine()
        qualities = {
            "maj": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10),
            "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
            "dim": (0, 3, 6), "aug": (0, 4, 8),
            "sus2": (0, 2, 7), "sus4": (0, 5, 7),
            "m7-5": (0, 3, 6, 10),
        }
        cases = 0
        for key in range(12):
            root = 48 + key
            name = m.cstring(m.call(0x0803EE20, root, 0, 1))
            for suffix, intervals in qualities.items():
                notes = [root + n for n in intervals]
                for order in (notes, notes[::-1]):
                    self.assertEqual(self.recognize(m, order), name + suffix)
                    cases += 1
        self.assertEqual(self.recognize(m, [64, 67, 72]), "Cmaj/E")
        self.assertEqual(self.recognize(m, [60, 60, 64, 67, 72]), "Cmaj")
        self.assertEqual(self.recognize(m, [60, 64], pending=67), "Cmaj")
        self.assertEqual(self.recognize(m, []), "---")
        self.assertEqual(self.recognize(m, [60]), "Note: C3")
        self.assertEqual(self.recognize(m, [60, 62, 64, 65, 67, 69, 71, 72]), "C  8n")
        self.coverage["chord_recognition"] = {
            "cases": cases + 6, "qualities": list(qualities), "keys": 12,
            "input_orders": 2, "no_stubs": True,
            "limits": "Display routine with synthetic held notes; external MIDI ingress untested.",
        }

    def test_capture_ring_and_statistics(self):
        m = self.machine()
        m.write(RING - 16, b"\xa5" * 16)
        m.write(RING + 2048, b"\xa5" * 12)
        retained = deque(maxlen=128)
        snapshots = 0
        for i in range(401):
            if i:
                event = bytearray(16)
                event[0:4] = bytes(((i - 1) % 2, (i - 1) % 128, 96, 2))
                struct.pack_into("<ii", event, 4, (i - 1) * 17, (i - 1) * 29)
                m.write(INPUT, event)
                m.call(0x08027A38, INPUT)
                retained.append(bytes(event))
                self.assertEqual(m.u16(COUNT), min(i, 128))
                self.assertEqual(m.u16(HEAD), i % 128)
                self.assertEqual(m.u8(WRAPPED), int(i > 128))
            if i in (0, 1, 2, 63, 127, 128, 129, 255, 400):
                m.write(OUT - 16, b"\xa5" * 56)
                m.call(0x08029F20, OUT)
                self.assertEqual(m.u16(OUT), len(retained))
                self.assertEqual(m.u16(OUT + 2), sum(x[0] == 0 for x in retained))
                if retained:
                    earliest = struct.unpack_from("<i", retained[0], 4)[0]
                    latest = struct.unpack_from("<i", retained[-1], 4)[0]
                    self.assertEqual(m.u32(OUT + 8), earliest)
                    self.assertEqual(m.u32(OUT + 12), latest)
                    self.assertEqual(m.u32(OUT + 16), latest - earliest)
                    self.assertEqual(m.u8(OUT + 20), (latest - earliest + 95) // 96)
                    start = m.u16(HEAD) if i > 128 else 0
                    actual = [m.read(RING + ((start + j) % 128) * 16, 16)
                              for j in range(len(retained))]
                    self.assertEqual(actual, list(retained))
                self.assertEqual(m.read(OUT - 16, 16), b"\xa5" * 16)
                self.assertEqual(m.read(OUT + 24, 16), b"\xa5" * 16)
                snapshots += 1
        self.assertEqual(m.read(RING - 16, 16), b"\xa5" * 16)
        self.assertEqual(m.read(RING + 2048, 12), b"\xa5" * 12)
        self.coverage["midi_capture_ring"] = {
            "events_written": 400, "statistics_snapshots": snapshots,
            "capacity_events": 128, "no_stubs": True,
            "limits": "Does not test capture-to-pattern quantization or MIDI arrival timing.",
        }

    def test_capture_reset(self):
        m = self.machine()
        m.write(RING, b"\xa5" * 2048)
        m.write(0x2000A5F4, b"\xa5" * 80)
        for a in (COUNT, HEAD):
            m.half(a, 127)
        for a in (WRAPPED, 0x2000A644, 0x2000AF99):
            m.byte(a, 9)
        m.word(0x2000AE7C, 0x12345678)
        m.word(0x2000A108, 0x76543210)
        m.call(0x08029FD8)
        self.assertEqual(m.read(RING, 2048), bytes(2048))
        self.assertEqual(m.read(0x2000A5F4, 80), bytes(80))
        for a in (COUNT, HEAD):
            self.assertEqual(m.u16(a), 0)
        for a in (WRAPPED, 0x2000A644, 0x2000AF99):
            self.assertEqual(m.u8(a), 0)
        self.assertEqual(m.u32(0x2000AE78), 0x12345678)
        self.assertEqual(m.u32(0x2000AE80), 0x12345678)
        self.assertEqual(m.u32(0x2000AE88), 0x76543210)
        self.coverage["midi_capture_reset"] = {"ring_active_notes_counters_and_clock_baselines": "pass"}

    def test_bpm_nudge_bounds_restore_and_debounce(self):
        m = self.machine(peripheral_ram=True)
        m.stub(0x08047724, name="scheduler_refresh")
        cases = 0
        for tempo in (200, 201, 1199, 1200, 1201, 2999, 3000):
            for direction in (-1, 1):
                m.half(0x20000014, tempo)
                m.word(0x200092C8, 1000)
                m.word(0x2000AF60, 0)
                m.events.clear()
                m.call(0x0802A0DA, direction)
                expected = min(3000, max(200, tempo + direction))
                self.assertEqual(m.u16(0x20000014), expected)
                self.assertEqual(len(m.events), int(expected != tempo))
                if expected != tempo:
                    self.assertEqual(m.u32(0x40000C2C), 25000000 // expected)
                # Exactly the same time and the deadline are blocked.
                for now in (1000, 1100):
                    m.word(0x200092C8, now)
                    m.call(0x0802A0DA, direction)
                    self.assertEqual(m.u16(0x20000014), expected)
                m.word(0x200001E0, 1200)
                m.call(0x0802A0DA, 0)
                self.assertEqual(m.u16(0x20000014), 1200)
                cases += 1
        self.coverage["bpm_nudge"] = {
            "tempo_direction_cases": cases,
            "verified": ["0.1 BPM steps", "20 to 300 BPM bounds", "restore", "100 ms debounce"],
            "stubs": ["scheduler refresh 0x08047724"],
            "limits": "Timer register is test RAM; actual clock timing and button gestures untested.",
        }

    def test_disable_pick_and_place_keeps_chord_generation(self):
        m = self.machine()
        m.word(SEQ + 8, EXTRA)
        m.byte(SEQ + 1, 2)
        m.byte(SEQ + 0x272, 48)
        m.byte(SEQ + 0x273, 2)
        cases = 0
        for key in range(12):
            m.byte(SEQ + 0x268, key)
            for octave in (0, 12):
                reference = None
                for disabled in (0, 1):
                    m.write(INPUT, bytes(32))
                    m.byte(0x20000051, disabled)
                    m.byte(SEQ + 0x5E4, 255)
                    m.byte(SEQ + 0x5E6, 255)
                    m.call(0x0800D76C, SEQ, INPUT, 2, 52 + key + octave,
                           stack=(0, 0, 0, OUT))
                    self.assertEqual(m.u8(SEQ + 0x5E4), 255 if disabled else 2)
                    self.assertEqual(m.u8(SEQ + 0x5E6), 255 if disabled else octave)
                    self.assertEqual(m.u8(EXTRA + 0x20D), 2)
                    if reference is None:
                        reference = m.read(INPUT, 32)
                    self.assertEqual(m.read(INPUT, 32), reference)
                    cases += 1
        self.coverage["disable_pick_and_place"] = {
            "cases": cases, "no_stubs": True,
            "verified": "Setting suppresses placement state while preserving generated chord notes.",
            "limits": "Chord keyboard path; physical gestures and external-input path untested.",
        }

    def test_mod_mapping_selected_lane_isolation(self):
        m = self.machine()
        m.stub(0x08055510, name="display_refresh")
        cases = 0
        targets = {14: (0x188, 1), 15: (0x190, 12), 16: (0x110, 3),
                   17: (0x120, 5), 18: (0x128, 31)}
        for mode in range(7):
            for lane in range(4 if mode == 5 else 8):
                for destination, (offset, value) in targets.items():
                    m.write(SEQ, bytes(0x638))
                    m.byte(SEQ + 1, mode)
                    m.write(SEQ + 0x118, bytes([96]) * 8)
                    m.write(SEQ + 0x128, bytes([63]) * 8)
                    before = m.read(SEQ, 0x638)
                    m.call(0x0802F804, SEQ, destination, 64, 0,
                           stack=(0 if destination == 14 else value, lane))
                    after = m.read(SEQ, 0x638)
                    self.assertEqual(after[offset + lane], value)
                    allowed = {offset + lane}
                    if destination == 16:
                        allowed.add(0x118 + lane)
                    actual_changes = {i for i, (a, b) in enumerate(zip(before, after)) if a != b}
                    self.assertLessEqual(actual_changes, allowed, (mode, lane, destination))
                    cases += 1
        self.coverage["mod_mapping_dispatch"] = {
            "cases": cases, "destinations": ["enable", "offset", "division", "start", "end"],
            "modes": 7, "lanes": "8, or 4 in Matriceal",
            "stubs": ["display refresh 0x08055510"],
            "limits": "Target dispatcher with supplied lane; MIDI matching and complete MAP UI untested.",
        }

    def test_mod_mapping_lane_selector_bounds(self):
        m = self.machine()
        m.stub(0x08063144)  # Screen text only; keep selector arithmetic real.
        m.stub(0x0806320A)
        cases = 0
        for mode in (0, 1, 2, 4, 6):
            m.byte(SEQ + 1, mode)
            for destination in range(14, 19):
                for initial in range(8):
                    for delta in (-20, -1, 1, 20):
                        m.byte(INPUT + 3, initial)
                        m.byte(INPUT + 10, destination)
                        m.byte(INPUT + 13, 0)
                        m.call(0x08030A28, SEQ, 0, 0, INPUT)
                        m.call(0x08030A28, SEQ, delta, 0, INPUT)
                        m.call(0x08030A28, SEQ, 0, 128, INPUT)
                        self.assertEqual(m.u8(INPUT + 3), min(7, max(0, initial + delta)))
                        cases += 1
        self.coverage["mod_mapping_lane_selector"] = {
            "cases": cases, "stubs": ["screen formatting"],
            "limits": "Numeric selector in Mono/Poly/Chord/Stochastic/Domino; track-based selectors excluded.",
        }

    def test_low_battery_dispatch_requests_save(self):
        m = self.machine(peripheral_ram=True)
        for argument in (0, 1):
            # Enter with the monitor's accumulated low-battery flag already set.
            # Stop at shutdown, before any storage or power-control operation.
            m.byte(0x2000A0CC, 0)
            m.word(0x40020810, 2)
            m.word(0x200092C8, 0)
            m.word(0x20000198, 1)
            m.byte(0x2000A10C, 255)
            reason = m.call(0x08018214, argument, stop_at=0x080180C8)
            self.assertEqual(reason, 0)
            self.assertEqual(m.uc.reg_read(UC_ARM_REG_R1), 1)
        self.coverage["low_battery_dispatch"] = {
            "cases": 2, "verified": "Accumulated low-battery flag requests shutdown with save enabled.",
            "stop_boundary": "0x080180c8; shutdown/storage not executed",
            "limits": "No ADC, battery, flash-write, power hold-up, or reboot recovery verification.",
        }

    def test_user_chord_assignment_and_long_hold_clear(self):
        m = self.machine()
        m.word(SEQ + 8, EXTRA)
        m.byte(SEQ + 1, 2)
        m.byte(SEQ + 0x273, 2)
        m.byte(SEQ + 0x272, 60)
        m.byte(EXTRA + 0x182, 1)
        m.byte(EXTRA + 0x209, 1)
        m.byte(0x100015CC, 2)
        m.stub(0x080554EC, lambda machine, a: INPUT + 16 * a[0])
        for address in (0x0805771C, 0x0805FC04, 0x080229B8, 0x08022614):
            m.stub(address)
        m.stub(0x0802AB18, name="note_preview_boundary")
        cases = 0
        for slot in range(12):
            for row, expected_type_offset in enumerate((17, 19, 20)):
                m.write(EXTRA + 0x184, b"\xff" * 120)
                for offset, value in ((0x20A, 60), (0x208, 60), (0x20B, 0),
                                      (0x20C, 17), (0x20D, 0), (0x20E, 0)):
                    m.byte(EXTRA + offset, value)
                # Held user slot plus held first palette column, 400 ms.
                m.write(INPUT, bytes((slot, 7, 0, 0, 144, 1)) + bytes(10))
                m.write(INPUT + 16, bytes((0, row, 0, 0, 144, 1)) + bytes(10))
                m.call(0x0800E1E8, SEQ)
                expected = bytearray(b"\xff" * 120)
                expected[slot * 10:slot * 10 + 7] = bytes((0, 0, expected_type_offset, 0, 0, 1, 0))
                self.assertEqual(m.read(EXTRA + 0x184, 120), bytes(expected))
                self.assertEqual(m.u8(INPUT + 12), 3)
                # Existing long-hold clear route, not a claim about SHIFT+Clear.
                m.half(INPUT + 4, 1600)
                m.call(0x0800E1E8, SEQ)
                expected[slot * 10:slot * 10 + 10] = b"\xff" + bytes(9)
                self.assertEqual(m.read(EXTRA + 0x184, 120), bytes(expected))
                self.assertEqual(m.u8(INPUT + 12), 4)
                cases += 1
        self.coverage["user_chord_assignment"] = {
            "assign_clear_pairs": cases, "slots": 12, "palette_rows": 3,
            "stubs": ["synthetic pad-list lookup", "display and toast", "note preview boundary"],
            "limits": "Checks held slot/palette assignment and long-hold clear; SHIFT+Clear and physical timing untested.",
        }

    def test_poly_step_record_notes_and_counter(self):
        cases = 0
        notes = (60, 64, 67, 72, 76, 79, 84)
        steps = 0x20018000
        for index in (0, 31, 127):
            for size in range(1, 8):
                m = self.machine()
                m.word(SEQ + 4, steps)
                m.word(SEQ + 8, EXTRA)
                m.byte(SEQ + 1, 1)
                m.byte(SEQ + 0x273, 1)
                m.byte(SEQ + 0x272, 60)
                m.byte(SEQ + 0x5E3, index)
                m.byte(EXTRA + 0x33, 7)
                m.byte(0x200092C4, 26)
                m.byte(0x2000706D, 0)
                for j in range(128):
                    m.write(steps + j * 62, bytes(range(7)) + b"\xff" * 7 + bytes(48))
                m.write(steps - 16, b"\xa5" * 16)
                m.write(steps + 128 * 62, b"\xa5" * 16)
                for address in (0x0805771C, 0x08055588, 0x08022614, 0x08055510, 0x080389D8):
                    m.stub(address)
                m.write(INPUT, bytes(128))
                m.byte(INPUT, 1)
                m.byte(INPUT + 0x6E, 1)
                for note in notes[:size]:
                    m.byte(INPUT + 14, note)
                    m.byte(INPUT + 15, note)
                    m.byte(INPUT + 17, 96)
                    m.call(0x08024694, SEQ, 0, note, INPUT, stack=(255,))
                    self.assertEqual(m.u8(SEQ + 0x5E3), index)
                step = steps + index * 62
                actual = []
                for voice in range(7):
                    degree = m.u8(step + 7 + voice)
                    if degree != 255:
                        octave = m.u8(step + 0x15 + voice)
                        actual.append(60 + degree + (octave if octave < 128 else octave - 256) * 12)
                        self.assertEqual(m.u8(step + 0xE + voice), 96)
                self.assertEqual(sorted(actual), sorted(notes[:size]))
                self.assertEqual(m.u8(step + 0x3D), size)
                m.call(0x08024694, SEQ, 1, notes[size - 1], INPUT, stack=(255,))
                self.assertEqual(m.u8(SEQ + 0x5E3), min(index + 1, 127))
                self.assertEqual(m.read(steps - 16, 16), b"\xa5" * 16)
                self.assertEqual(m.read(steps + 128 * 62, 16), b"\xa5" * 16)
                cases += 1
        self.coverage["poly_step_record"] = {
            "cases": cases, "chord_sizes": [1, 7], "step_indices": [0, 31, 127],
            "stubs": ["display and toast", "undo snapshot boundary 0x080389d8"],
            "limits": "Note-writing and last-release advancement with synthetic held-note state; live ingress untested.",
        }

    def test_domino_and_user_chord_serialized_fields(self):
        steps, blob = 0x20018000, 0x20020000
        for mode in (6, 2):
            m = self.machine()
            m.word(SEQ + 4, steps)
            m.word(SEQ + 8, EXTRA)
            m.byte(SEQ + 1, mode)
            m.byte(SEQ + 0x273, 1)
            m.byte(SEQ + 0x272, 60)
            data = bytes((i * 13 + 7) % 128 for i in range(64 * 17))
            slots = bytes((i * 3 + 4) % 128 for i in range(120))
            m.write(steps, data)
            m.write(EXTRA + 0x184, slots)
            m.write(blob - 16, b"\xa5" * (8192 + 32))
            # Isolate field serialization from the hardware CRC peripheral.
            # This deliberately does not validate checksums, flash storage,
            # malformed-input handling, or real project persistence.
            m.stub(0x08006CE0, 0)
            for address in (0x0805771C, 0x08055588, 0x08055510):
                m.stub(address)
            words = m.call(0x080340A8, SEQ, 0, blob, 0)
            self.assertLessEqual(words * 4, 8192)
            self.assertEqual(m.read(blob - 16, 16), b"\xa5" * 16)
            self.assertEqual(m.read(blob + 8192, 16), b"\xa5" * 16)
            m.write(steps, bytes(len(data)))
            m.write(EXTRA + 0x184, bytes(120))
            m.call(0x080340A8, SEQ, blob, 0, 4)
            if mode == 6:
                self.assertEqual(m.read(steps, len(data)), data)
            else:
                self.assertEqual(m.read(EXTRA + 0x184, 120), slots)
        self.coverage["serialized_fields"] = {
            "verified": ["64 complete Domino step records", "12 complete User Chord slots"],
            "stubs": ["hardware CRC function returns 0", "display refresh"],
            "limits": "RAM encode/decode field preservation only; not CRC, filesystem, reboot or project-save validation.",
        }


if __name__ == "__main__":
    unittest.main()
