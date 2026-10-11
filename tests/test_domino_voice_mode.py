"""r7 Mono/Poly entry, post-scan controls, compatible storage and regressions.

These are bounded firmware executions. Scan/OLED/LED, independent playback
services and external MIDI/GPIO are substituted by the existing fixtures.
Storage tests use a deterministic software checksum service, not the hardware
CRC peripheral or flash. No physical device interface is opened.
"""
import hashlib
from pathlib import Path
import random
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_patch import BASE, CAVE, END, DOMINO_INLINE, build, thumb_branch
from firmware_machine import FirmwareMachine
from test_domino_ui import DominoMenuFixture, EXTRA, STEPS, MENU
from test_domino_live_keyboard import LiveKeyboardFixture
from test_domino_harmonizer import selector_fixture

BLOB = 0x20010000
PAD = 0x20011000
VOICE_MARKER_OFFSET = 0x489 + 0xBC


def record(notes, *, active=True, size=17):
    return (bytes((3 if active else 1,)) + bytes(n & 255 for n in notes)
            + b"\xff" * (4 - len(notes))
            + bytes((len(notes), 75, 50, 0, 0, 1)) + bytes(size - 11))


def storage_machine(image, sequence=0, mode=6):
    m, s = selector_fixture(image, follower=sequence, leader=(sequence + 1) % 4,
                            mode=mode)
    m.write(s + 12, b"\xff" * 8)  # Initialized, stopped sequencer: no sounding notes.
    # Deliberately use an address outside the four sequencers' pattern buffers.
    m.stub(0x08006CE0, lambda m, a: zlib.crc32(m.read(a[0], a[1] * 4)),
           name="substitute_checksum")
    for address in (0x0805771C, 0x08055588, 0x08055510):
        m.stub(address)
    return m, s, m.u32(s + 4), m.u32(s + 8)


def mkii_note_editor(image, mono, notes, added, *, active=True):
    m = FirmwareMachine(image, mki_init=False)
    s = 0x10001860
    m.byte(s + 1, 6)
    m.word(s + 8, STEPS)
    m.word(s + 12, EXTRA)
    m.byte(EXTRA + 0x40C, 0 if mono else 1)
    m.write(STEPS, record(notes, active=active, size=27))
    # Execute the actual MkII append/remove/replace routine; supply its step
    # and converted pitch, and omit undo, LED and OLED presentation services.
    for address in (0x0806FB58, 0x08036AAC, 0x08045ABC, 0x08086A54, 0x0801ACFC):
        m.stub(address)
    m.stub(0x0804643A, 0)
    m.stub(0x080462DC, 60 + added)
    m.stub(0x08067288, lambda m, a: m.word(a[2], added))
    m.stub(0x080083B8, 50)
    m.call(0x080465B4, s, 0, 0)
    return m.read(STEPS, 6)


class DominoVoiceModeTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.r6_syx, cls.r6, cls.r6_manifest = build(cls.source, revision="r6")
        cls.syx, cls.image, cls.manifest = build(cls.source, revision="r7")
        cls.mkii = (ROOT / "firmware/decoded/oxi_one_mkii_2_2_10.bin").read_bytes()
        if hashlib.sha256(cls.mkii).hexdigest() != "ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413":
            raise ValueError("Voice comparison requires the pinned MkII 2.2.10 image")
        cls.coverage["revision"] = cls.manifest
        cls.coverage["scope"] = {
            "real_instructions": ["MkI post-scan dispatcher and gesture helpers",
                                  "setup editor and text formatting", "pitch conversion",
                                  "step append/remove/replace and held-chord capture",
                                  "MkII append/remove/replace reference routine",
                                  "MkI pattern serialization and validation"],
            "substitutes": ["hardware scan/aging", "OLED/LED output", "undo capture",
                            "software checksum in place of hardware CRC",
                            "MkII step/pitch inputs and display services"],
            "limits": "No physical input/OLED, flash, bootloader, timing or electrical validation",
        }

    def test_guarded_changes_fit_existing_blocks_and_keep_r6_payload(self):
        from oxi_syx import Firmware
        self.assertEqual(hashlib.sha256(self.r6_syx).hexdigest(),
                         "7aa495139f5ac0c7bb4fa18eee80b1468472dc8c4349afa4e4d0e9a7f71d2505")
        self.assertEqual(len(self.syx), len(self.source))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(self.image[CAVE - BASE:END - BASE], self.r6[CAVE - BASE:END - BASE])
        allowed = {a for start, end in DOMINO_INLINE.values() for a in range(start, end)}
        for address, size in ((0x080083F2, 4), (0x080316CE, 6), (0x080441CA, 4),
                              (0x080442CC, 4), (0x0805C948, 4)):
            allowed.update(range(address, address + size))
        changes = {BASE + i for i, (a, b) in enumerate(zip(self.r6, self.image)) if a != b}
        self.assertLessEqual(changes, allowed)
        for address, label, link in (
            (0x080083F2, "domino_voice_setup", False),
            (0x080316CE, "domino_save_voice", False),
            (0x080442CC, "domino_voice_add", True),
            (0x0805C948, "domino_voice_capture_limit", True),
        ):
            self.assertEqual(self.image[address - BASE:address - BASE + 4],
                             thumb_branch(address, int(self.manifest["symbols"][label], 16), link=link))
        for invalid in (self.syx, self.r6_syx):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build(invalid, revision="r7")
        # No existing branch enters the middle of either reclaimed block.
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        from capstone.arm import ARM_OP_IMM
        cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        cs.detail = True
        cs.skipdata = True
        for ins in cs.disasm(self.r6[:0x080649C8 - BASE], BASE):
            if ins.id and ins.mnemonic.startswith(("b", "cb")):
                for op in ins.operands:
                    if op.type == ARM_OP_IMM:
                        for start, end in DOMINO_INLINE.values():
                            if start <= op.imm < end and not start <= ins.address < end:
                                self.assertEqual(op.imm, start)
        self.coverage["integrity"] = {
            "r6_reproducible": True, "r6_to_r7_changed_bytes": len(changes),
            "unchanged": ["image and container length", "model identifier", "initialized SRAM",
                          "r6 padding payload", "step-record and pattern layout"],
            "code_regions": [[hex(a), hex(b)] for a, b in DOMINO_INLINE.values()],
        }

    def test_setup_option_encoder_bounds_reset_and_other_modes(self):
        cases = 0
        for seq in range(4):
            for mono in (0, 1):
                for delta in (-128, -8, -1, 1, 8, 127):
                    m = DominoMenuFixture(self.image, seq)
                    m.byte(EXTRA + 1, mono)
                    m.write(STEPS, record((0, 4, 7)) * 64)
                    before = m.read(STEPS, 64 * 17)
                    m.input(page=0x15, encoder=0, delta=delta)
                    expected = int(delta < 0)
                    self.assertEqual(m.labels(), ["Voice", "-", "Instr", "Color"])
                    self.assertEqual(m.values()[0], "Mono" if expected else "Poly")
                    self.assertEqual(m.u8(EXTRA + 1), expected)
                    self.assertEqual(m.read(STEPS, 64 * 17), before)
                    # The actual setup handler's encoder-button default.
                    m.byte(0x20006E64, 0)
                    m.byte(0x20006E1C, 0x80)
                    m.call(0x080081A4, m.seq, 255)
                    self.assertEqual(m.u8(EXTRA + 1), 0)
                    self.assertEqual(m.values()[0], "Poly")
                    cases += 1
        other_cases = 0
        for mode in range(6):
            for encoder in range(4):
                for delta in (-1, 1):
                    observed = []
                    for image in (self.r6, self.image):
                        m = DominoMenuFixture(image, mode=mode)
                        m.byte(EXTRA + 0x33, 4)
                        m.byte(EXTRA + 0x34, 4)
                        m.input(page=0x15, encoder=encoder, delta=delta)
                        observed.append((m.read(m.seq, 0x638), m.read(EXTRA, 0x400),
                                         m.read(MENU, 0x80)))
                    self.assertEqual(*observed)
                    other_cases += 1
        self.coverage["setup"] = {"domino_cases": cases, "other_mode_comparisons": other_cases,
                                  "page": "Setup 3/3, first encoder", "default": "Poly",
                                  "counterclockwise": "Mono", "clockwise_or_press": "Poly",
                                  "existing_steps_unchanged": True}

    def test_note_entry_matches_mkii_remove_replace_and_four_note_limit(self):
        cases = 0
        for mono in (0, 1):
            for active in (False, True):
                for count in range(5):
                    notes = (0, 4, 7, 12)[:count]
                    for added in (0, 4, 7, 9, 12):
                        expected = mkii_note_editor(self.mkii, mono, notes, added, active=active)
                        for seq in range(4):
                            m = LiveKeyboardFixture(self.image, seq)
                            m.byte(EXTRA + 1, mono)
                            m.write(STEPS, record(notes, active=active))
                            m.write(PAD, bytes((added % 12, added // 12)) + bytes(14))
                            m.call(0x08044244, m.seq, PAD, 0)
                            self.assertEqual(m.read(STEPS, 6), expected,
                                             (mono, active, notes, added, seq))
                            if active and count < 4 and added not in notes:
                                self.assertEqual(m.read(STEPS + 6, 2), bytes((75, 50)))
                            cases += 1
        self.coverage["mkii_entry_comparison"] = {
            "cases": cases, "reference": "MkII 2.2.10 function 0x080465b4",
            "compared": ["active flags", "four stored pitches", "note count"],
            "preserved": ["remove existing pitch", "four-note cap", "active-step velocity/gate"],
            "limits": "MkII pitch/step inputs supplied; not complete MkII UI or hardware",
        }

    def test_actual_pad_gestures_for_all_note_steps_and_chord_capture(self):
        cases = 0
        for seq in range(4):
            for mono in (0, 1):
                for step in range(32):
                    m = LiveKeyboardFixture(self.image, seq)
                    m.byte(EXTRA + 1, mono)
                    initial = record((0,)) * 64
                    m.write(STEPS, initial)
                    col, row = step % 16, 7 - step // 16
                    # Held note step followed by a released E keyboard pad.
                    m.scan([(col, row, 30, False), (4, 0, 20, True)])
                    target = STEPS + step * 17
                    expected_notes = (4,) if mono else (0, 4)
                    self.assertEqual(m.read(target, 17), record(expected_notes))
                    self.assertEqual(m.read(STEPS, step * 17), initial[:step * 17])
                    self.assertEqual(m.read(target + 17, (63 - step) * 17), initial[(step + 1) * 17:])
                    cases += 1
                    for count in range(1, 5):
                        chord = (0, 4, 7, 12)[:count]
                        # The sorted post-scan list puts the released step first.
                        pads = [(col, row, 20, True)]
                        pads += [(n % 12, n // 12, 30, False) for n in chord]
                        m.scan(pads)
                        selected = chord[:1] if mono else chord
                        self.assertEqual(m.read(target, 17), record(selected))
                        cases += 1
        self.coverage["pad_entry"] = {"cases": cases, "sequencers": 4, "note_steps": 32,
                                      "chord_sizes": [1, 2, 3, 4],
                                      "paths": ["hold step and tap a key", "hold keys and tap a step"],
                                      "limits": "Sorted post-scan events; pad orientation/timing unverified"}

    def test_compact_serialization_matches_stock_bytes_and_validation(self):
        rng = random.Random(7008)
        cases = 0
        for seed in range(32):
            sequence = seed % 4
            data = rng.randbytes(64 * 17)
            parameters = rng.randbytes(0x64)
            saved, loaded = [], []
            for image in (self.r6, self.image):
                m, s, steps, extra = storage_machine(image, sequence)
                m.write(steps, data)
                # The sparsely stored word groups, including arbitrary float bits.
                m.write(s + 0x140, parameters)
                m.byte(extra, seed % 2)
                m.byte(extra + 1, 0)
                words = m.call(0x080340A8, s, 0, BLOB, seed % 2)
                saved.append(m.read(BLOB, words * 4))
                m.write(steps, bytes(len(data)))
                m.write(s + 0x140, bytes(0x64))
                m.call(0x080340A8, s, BLOB, 0, 4)
                self.assertEqual(m.read(steps, len(data)), data)
                loaded.append((m.read(s, 0x638), m.read(extra, 9)))
            self.assertEqual(*saved)
            self.assertEqual(*loaded)
            cases += 1
        # Every encoded role byte goes through the same signed validation.
        for value in range(256):
            results = []
            for image in (self.r6, self.image):
                m, s, _, _ = storage_machine(image)
                m.write(s + 0x140, bytes([value]) * 4)
                m.call(0x080340A8, s, 0, BLOB, 0)
                m.call(0x080340A8, s, BLOB, 0, 4)
                results.append(m.read(s + 0x140, 4))
            self.assertEqual(*results, value)
            cases += 1
        self.coverage["serializer_equivalence"] = {
            "cases": cases, "random_complete_record_sets": 32,
            "all_role_byte_values": 256, "poly_save_bytes_identical_to_r6": True,
            "scope": "Complete 64-step data plus sparse parameters and stock role validation",
            "limits": "RAM serialization with a substitute checksum; not flash/physical CRC",
        }

    def test_voice_storage_legacy_round_trips_and_checksum_rejection(self):
        cases = 0
        for sequence in range(4):
            for mono in (0, 1):
                for save_op in (0, 1):
                    for load_op in (2, 3, 4, 5, 6):
                        m, s, steps, extra = storage_machine(self.image, sequence)
                        data = record((0, 4, 7, 12)) * 64
                        m.write(steps, data)
                        m.byte(extra + 1, mono)
                        m.call(0x080340A8, s, 0, BLOB, save_op)
                        self.assertEqual(m.u8(BLOB + VOICE_MARKER_OFFSET), 0xA5 if mono else 0)
                        m.byte(extra + 1, 1 - mono)
                        m.write(steps, bytes(len(data)))
                        m.call(0x080340A8, s, BLOB, 0, load_op)
                        self.assertEqual(m.u8(extra + 1), mono)
                        self.assertEqual(m.read(steps, len(data)), data)
                        # Corrupt only the setting marker without updating the checksum.
                        m.byte(BLOB + VOICE_MARKER_OFFSET, m.u8(BLOB + VOICE_MARKER_OFFSET) ^ 1)
                        m.byte(extra + 1, 1 - mono)
                        result = m.call(0x080340A8, s, BLOB, 0, 4)
                        self.assertEqual(result, 0)
                        self.assertEqual(m.u8(extra + 1), 1 - mono)
                        cases += 1
        # An unmodified r6 file resets stale RAM to Poly; r6 ignores the new
        # marker and still restores the same musical contents from an r7 file.
        for source, dest, mono, expected in ((self.r6, self.image, 0, 0),
                                           (self.image, self.r6, 1, 0x7B)):
            a, sa, pa, ea = storage_machine(source)
            b, sb, pb, eb = storage_machine(dest)
            a.write(pa, record((0, 4, 7)) * 64)
            a.byte(ea + 1, mono)
            a.call(0x080340A8, sa, 0, BLOB, 0)
            b.write(BLOB, a.read(BLOB, 8192))
            b.byte(eb + 1, 0x7B)
            b.call(0x080340A8, sb, BLOB, 0, 4)
            self.assertEqual(b.u8(eb + 1), expected)
            self.assertEqual(b.read(pb, 64 * 17), a.read(pa, 64 * 17))
            cases += 1
        # Unrecognized values in this formerly reserved byte choose Poly.
        m, s, _, e = storage_machine(self.image)
        m.call(0x080340A8, s, 0, BLOB, 0)
        crc_words = (m.u16(BLOB + 2) + 3) // 4
        for marker in range(256):
            m.byte(BLOB + VOICE_MARKER_OFFSET, marker)
            m.word(BLOB + crc_words * 4, zlib.crc32(m.read(BLOB, crc_words * 4)))
            m.byte(e + 1, 0x7B)
            m.call(0x080340A8, s, BLOB, 0, 4)
            self.assertEqual(m.u8(e + 1), int(marker == 0xA5))
        self.coverage["voice_persistence"] = {
            "round_trip_cases": cases, "reserved_marker_values": 256,
            "load_operations": [2, 3, 4, 5, 6], "save_operations": [0, 1],
            "new_format_bytes": 0, "reserved_offset": hex(VOICE_MARKER_OFFSET),
            "legacy_compatibility": "r6 loads musical data; saves there discard the new setting",
            "checksum_rejection": "Corruption rejected using a substituted deterministic checksum",
        }

    def test_reset_defaults_and_other_mode_saved_data(self):
        resets = 0
        for sequence in range(4):
            for clear_policy in (0, 1, 2):
                results = []
                for image in (self.r6, self.image):
                    m, s, steps, extra = storage_machine(image, sequence)
                    m.write(extra, b"\x7b" * 12)
                    m.call(0x08044148, s, clear_policy)
                    results.append((m.read(s, 0x638), m.read(steps, 64 * 17),
                                    m.read(extra, 12)))
                self.assertEqual(results[0][:2], results[1][:2])
                self.assertEqual(results[1][2], results[0][2][:1] + b"\0" + results[0][2][2:])
                resets += 1
        other = 0
        for mode in range(6):
            for sequence in range(4):
                outputs = []
                for image in (self.r6, self.image):
                    m, s, _, extra = storage_machine(image, sequence, mode)
                    m.byte(extra + 1, 1)
                    words = m.call(0x080340A8, s, 0, BLOB, 0)
                    outputs.append(m.read(BLOB, words * 4))
                self.assertEqual(*outputs, (mode, sequence))
                other += 1
        self.coverage["initialization_and_other_modes"] = {
            "reset_cases": resets, "other_mode_save_comparisons": other,
            "reset_default": "Poly", "other_mode_bytes_identical_to_r6": True,
        }

    def test_live_keyboard_stays_polyphonic_in_both_entry_modes(self):
        cases = 0
        for sequence in range(4):
            for mono in (0, 1):
                m = LiveKeyboardFixture(self.image, sequence)
                m.byte(EXTRA + 1, mono)
                m.press((60, 64, 67))
                self.assertEqual(m.midi("midi_on"), [60, 64, 67])
                self.assertEqual(m.pitches()[:3], [60, 64, 67])
                self.assertEqual(m.gates[:4], [1, 1, 1, 0])
                m.release((64,))
                self.assertEqual(m.gates[:4], [1, 0, 1, 0])
                m.release((60, 67))
                self.assertEqual(m.gates, [0] * 8)
                self.assertEqual(m.u8(EXTRA + 1), mono)
                cases += 1
        self.coverage["live_keyboard"] = {"cases": cases,
            "behavior": "Voice option affects step entry; free live keyboard retains r6 polyphony"}

    def test_r6_midi_playback_and_r5_regressions_on_r7(self):
        from test_domino_transpose_repair import DominoTransposeRepairTests
        previous = DominoTransposeRepairTests()
        previous.setUpClass()
        previous.syx, previous.manifest = self.syx, self.manifest
        previous.image = self.image
        previous.coverage = {}
        selected = [name for name in dir(previous) if name.startswith("test_")
                    and name != "test_exact_in_place_change_preserves_r5_payload_and_container"]
        for name in selected:
            getattr(previous, name)()
        self.coverage["previous_behavior"] = {"r6_checks_reexecuted_on_r7": selected,
                                              "nested_r5_regressions": True,
                                              "results_on_r7": previous.coverage}


if __name__ == "__main__":
    unittest.main()
