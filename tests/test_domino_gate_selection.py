"""Slow/fast physical-input models for the Custom19 Gate selector.

The real Thumb encoder decoder and UI execute on supplied quadrature history.
Separate fixtures keep scanning, undo and RAM serialization live. Electrical
encoder samples, OLED output and physical storage remain unverified boundaries.
"""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_custom19 import (build_custom19, build_from_official, SOURCE, SOURCE_IMAGE_SHA,
    GATE_ADDRESS, GATE_CAPACITY, LABEL, sha)
from build_custom_release import BASE, LABEL_ADDRESS, LABEL_CAPACITY
from build_domino_patch import build
from oxi_syx import Firmware
from probe_domino_ui_retention import RetentionFixture
from probe_domino_first_play import SERIALIZED
from test_domino_ui import DominoMenuFixture, STEPS, STEP, ENCODERS, NOTE_EDITOR
from test_domino_legato import DominoLegatoTests, DominoLegatoRegressionTests
from test_domino_extended_ui import GRID_EVENT, ENCODER_BUTTONS
from test_domino_voice_mode import record
import test_domino_ui as original_ui
import test_domino_extended_ui as extended_ui


def gate_label(value):
    return {100: "TIE", 101: "LEG"}.get(value, str(value))


def decoded_edit(image, sequence, gate, clockwise, elapsed, reversed_direction=False):
    m = DominoMenuFixture(image, sequence, real_encoder=True)
    m.write(STEPS, STEP)
    m.byte(STEPS+7, gate)
    m.byte(0x20000298+2, int(clockwise != reversed_direction))
    m.write(0x2000029C+4, bytes((2, 0) if clockwise else (0, 2)))
    m.word(0x200092C8, 1000)
    m.word(0x2001D27C+8, 1000-elapsed)
    m.input(row=7, held=1)
    return m


class GateSelectionMenuTests(original_ui.DominoMenuTests):
    """Retain all original encoder checks with the explicitly revised Gate contract."""
    def test_held_pad_and_encoder_edit_correct_note_or_rhythm_field(self):
        cases = 0
        for image in self.images.values():
            for sequence in range(4):
                for row in (5, 7):
                    for encoder in range(4):
                        for delta in (-1, 1):
                            m = DominoMenuFixture(image, sequence)
                            m.write(STEPS, STEP)
                            m.input(row=row, held=1, encoder=encoder, delta=delta)
                            expected = bytearray(STEP)
                            offsets = (((6,), (1, 2, 3, 4), (7,), (9,))[encoder]
                                       if row == 7 else ((8,) if encoder == 3 else ()))
                            for offset in offsets:
                                expected[offset] = (expected[offset]+delta) & 255
                            self.assertEqual(m.read(STEPS, 17), bytes(expected))
                            self.assertEqual(m.read(ENCODERS, 4), bytes(4))
                            cases += 1
            for gate, delta, expected in ((99, 1, 100), (99, 5, 100),
                    (100, 1, 101), (100, -1, 99), (100, -5, 99),
                    (101, 1, 101), (101, -1, 100)):
                m = DominoMenuFixture(image)
                m.write(STEPS, STEP)
                m.byte(STEPS+7, gate)
                m.input(row=7, held=1, encoder=2, delta=delta)
                self.assertEqual(m.u8(STEPS+7), expected)
                self.assertEqual(m.values()[2], gate_label(expected))
                cases += 1
            for elapsed in (14, 15, 24, 25, 69, 70, 100):
                m = decoded_edit(image, 0, 99, True, elapsed)
                self.assertEqual(m.u8(STEPS+7), 100)
                self.assertEqual(m.values()[2], "TIE")
                cases += 1
        self.coverage["encoder_edits"] = {"cases": cases,
            "numeric_and_other_controls_retained": True,
            "revised_contract": "99 reaches TIE at every native encoder speed"}


class Custom19RegressionTests(DominoLegatoRegressionTests):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_custom19(SOURCE.read_bytes())
        _, cls.r7, cls.manifest = build(cls.source, revision="r7")
        cls.linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in cls.report["symbols"].items()})
        cls.custom = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.coverage = {}

    def test_original_modes_entry_live_keyboard_scales_ties_and_storage(self):
        with patch.object(original_ui, "DominoMenuTests", GateSelectionMenuTests):
            super().test_original_modes_entry_live_keyboard_scales_ties_and_storage()

    def test_subpage_navigation_and_existing_original_editors(self):
        with patch.object(extended_ui, "DominoExtendedUITests", GateSelectionExtendedUITests):
            super().test_subpage_navigation_and_existing_original_editors()


class GateSelectionExtendedUITests(extended_ui.DominoExtendedUITests):
    """Preserve the 336 boundary/reset cases with independent Gate expectations."""
    def test_compact_base_editors_preserve_boundary_values_and_encoder_resets(self):
        cases = revised = 0
        for count in (1, 2, 4):
            for field in range(4):
                for delta in (-127, -5, -1, 0, 1, 5, 127):
                    for reset in (False, True):
                        for lane in (0, 1):
                            gate = (2, 99, 100, 101)[cases % 4]
                            results = []
                            for image in (self.r7, self.image):
                                m = DominoMenuFixture(image)
                                m.word(0x20009470, 0x08068ED0)
                                m.word(0x20006F54, GRID_EVENT)
                                m.byte(GRID_EVENT, 255)
                                for button in range(4):
                                    m.word(0x20006E54+button*4, ENCODER_BUTTONS+button*4)
                                m.call(0x08044148, m.seq, 0)
                                m.byte(m.seq+0x273, 1)
                                m.byte(m.seq+0x272, 60)
                                m.write(STEPS, record((0, 4, 7, 12)[:count]))
                                m.byte(STEPS+6, (1, 75, 127, 129, 255)[cases % 5])
                                m.byte(STEPS+7, gate)
                                m.byte(STEPS+8+lane, (-100, -1, 0, 74, 75, 76, 77, 78)[cases % 8])
                                if reset:
                                    m.byte(ENCODER_BUTTONS+field*4, 128)
                                m.input(row=7 if lane else 5, encoder=field, delta=delta)
                                calls = [(e[0], e[1] if e[0] == "undo_snapshot" else None)
                                         for e in m.events]
                                title = m.title()
                                if image == self.image:
                                    self.assertTrue(title.endswith(" 1/5" if lane else " 1/3"), title)
                                    title = title[:-4]
                                results.append((m.read(STEPS, 0x440), m.read(m.seq, 0x638),
                                                m.labels(), m.values(), title, calls))
                            old, new = results
                            if lane and field == 2 and delta:
                                # Compare all bytes/fields and display calls. Only the
                                # selected Gate and its native undo request can differ.
                                wanted = (min(101, gate+1) if delta > 0 else gate-1) if gate >= 99 and not (
                                    gate == 99 and delta < 0) else max(2, min(99, gate+delta))
                                expected_steps = bytearray(old[0])
                                expected_steps[7] = 50 if reset else wanted
                                expected_values = list(old[3])
                                expected_values[2] = gate_label(expected_steps[7])
                                self.assertEqual(new[:5], (bytes(expected_steps), old[1], old[2],
                                                         expected_values, old[4]))
                                old_snapshots = [e for e in old[5] if e[0] == "undo_snapshot"]
                                new_snapshots = [e for e in new[5] if e[0] == "undo_snapshot"]
                                old_native_request = int((gate == 99 and delta > 4)
                                                         or (gate > 99 and delta < -4))
                                new_native_request = int(gate >= 99 and wanted != gate
                                                         and not (gate == 99 and delta < 0))
                                self.assertEqual(new_snapshots, [("undo_snapshot", m.seq)] * (
                                    len(old_snapshots)-old_native_request+new_native_request))
                                self.assertEqual([e for e in old[5] if e[0] != "undo_snapshot"],
                                                 [e for e in new[5] if e[0] != "undo_snapshot"])
                                revised += 1
                            else:
                                self.assertEqual(old, new, (count, field, delta, reset, lane))
                            cases += 1
        self.coverage["base_editor_boundaries"] = {"cases": cases,
            "exact_r7_comparisons": cases-revised, "explicit_gate_contract_cases": revised,
            "all_buffer_bytes_other_fields_and_display_calls_compared": True,
            "native_undo_requests_counted": True, "encoder_resets_include_simultaneous_turn": True,
            "includes_velocity_mute_bit_and_probability": True}


class Custom19RetainedTests(DominoLegatoTests):
    builder = staticmethod(build_from_official)
    label = LABEL


class GateSelectionTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.syx, cls.image, cls.report = build_custom19(SOURCE.read_bytes())
        cls.coverage = {}

    def old_image(self):
        image = SOURCE.with_suffix(".bin").read_bytes()
        self.assertEqual(sha(image), SOURCE_IMAGE_SHA)
        return image

    def test_pinned_custom18_reproduces_the_owners_slow_turn_failure(self):
        rows = []
        for sequence in range(4):
            for gate, clockwise in ((99, True), (100, True), (101, False), (100, False)):
                m = decoded_edit(self.old_image(), sequence, gate, clockwise, 100)
                self.assertEqual(m.u8(STEPS+7), gate)
                self.assertEqual(m.values()[2], gate_label(gate))
                rows.append({"sequencer": sequence+1, "gate": gate,
                             "clockwise": clockwise, "slow_input_ignored": True})
        self.coverage["custom18_negative_control"] = rows

    def test_native_decoder_every_speed_direction_and_special_boundary(self):
        cases = 0
        for sequence in range(4):
            for elapsed, speed in ((14, 8), (15, 4), (24, 4), (25, 2), (69, 2), (70, 1), (100, 1)):
                for reverse in (False, True):
                    for clockwise in (False, True):
                        delta = (1 if reverse else speed) * (1 if clockwise else -1)
                        for gate in (98, 99, 100, 101):
                            if gate < 99 or (gate == 99 and delta < 0):
                                expected = max(2, min(99, gate+delta))
                            else:
                                expected = min(101, gate+(1 if delta > 0 else -1))
                            m = decoded_edit(self.image, sequence, gate, clockwise, elapsed, reverse)
                            self.assertEqual(m.u8(STEPS+7), expected,
                                (sequence, elapsed, reverse, gate, delta))
                            self.assertEqual(m.values()[2], gate_label(expected))
                            self.assertEqual(m.entries, [NOTE_EDITOR])
                            self.assertEqual(m.read(ENCODERS, 4), bytes(4))
                            cases += 1
        self.coverage["native_encoder_decoder"] = {"cases": cases, "sequencers": 4,
            "elapsed_ticks": [14, 15, 24, 25, 69, 70, 100], "direction_reversals": True,
            "slow_and_fast_TIE_LEG_reachable": True,
            "one_event_cannot_skip_TIE": True, "numeric_98_stops_at_99": True,
            "limits": "Supplied quadrature history/ticks; physical knob and OLED retest pending"}

    def test_all_numeric_gates_and_signed_byte_deltas_match_custom18(self):
        old, new = [DominoMenuFixture(image) for image in (self.old_image(), self.image)]
        cases = 0
        for gate in range(100):
            for delta in range(-128, 128):
                if gate == 99 and delta > 0:
                    continue
                a = old.call(GATE_ADDRESS, old.seq, gate, delta)
                b = new.call(GATE_ADDRESS, new.seq, gate, delta)
                self.assertEqual(a, b, (gate, delta))
                old.events.clear()
                new.events.clear()
                cases += 1
        self.coverage["numeric_gate_equivalence"] = {"cases": cases,
            "gate_range": [0, 99], "signed_delta_range": [-128, 127],
            "intentional_exception": "positive movement from 99 enters TIE"}

    def test_every_special_delta_is_one_state_and_preserves_native_undo_and_ABI(self):
        m = DominoMenuFixture(self.image)
        cases = 0
        for gate in (99, 100, 101):
            for delta in range(-128, 128):
                if gate == 99 and delta < 0:
                    continue
                expected = gate if not delta else min(101, gate+(1 if delta > 0 else -1))
                m.events.clear()
                # FirmwareMachine.call initializes and verifies r4-r11 and SP.
                self.assertEqual(m.call(GATE_ADDRESS, m.seq, gate, delta), expected)
                snapshots = [e for e in m.events if e[0] == "undo_snapshot"]
                self.assertEqual(len(snapshots), int(expected != gate))
                cases += 1
        self.coverage["special_gate_bounds_and_ABI"] = {"cases": cases,
            "one_native_undo_request_per_transition": True,
            "zero_delta_and_LEG_upper_clamp_unchanged": True,
            "callee_saved_registers_preserved": True}

    def test_scanned_slow_edits_create_undo_and_redo_in_both_directions(self):
        edits = ((49, 99), (1, 100), (1, 101), (-1, 100), (-1, 99))
        restorations = 0
        for sequence in range(4):
            m = RetentionFixture(self.image, sequence)
            pad = (0, 7)
            m.reopen(pad)
            for index, (delta, expected) in enumerate(edits, 1):
                m.word(0x200092C8, index*1000)
                m.byte(ENCODERS+2, delta)
                m.frame((pad,))
                self.assertEqual(m.u8(m.steps+7), expected)
                self.assertEqual(m.values()[2], gate_label(expected))
            m.frames(12)
            for entry, gates in ((0x080364C8, (100, 101, 100, 99, 50)),
                                  (0x08036434, (99, 100, 101, 100, 99))):
                for gate in gates:
                    self.assertEqual(m.call(entry, sequence), 1)
                    self.assertEqual(m.u8(m.steps+7), gate)
                    restorations += 1
        self.coverage["slow_scanned_edit_undo"] = {"edits": edits, "sequencers": 4,
            "restorations": restorations, "undo_history_created_by_real_editor": True}

    def test_slow_selected_TIE_and_LEG_reopen_reset_copy_and_RAM_load(self):
        cases = 0
        for sequence in range(4):
            for wanted in (100, 101):
                m = RetentionFixture(self.image, sequence)
                pad = (0, 7)
                m.reopen(pad)
                for delta in (49, *([1]*(wanted-99))):
                    m.byte(ENCODERS+2, delta)
                    m.frame((pad,))
                m.reopen(pad)
                self.assertEqual(m.values()[2], gate_label(wanted))
                self.assertTrue(m.call(0x080340A8, m.seq, 0, SERIALIZED, 0))
                m.frames(12, (pad,), (24,))
                m.frames(12, (pad,))
                self.assertEqual(m.u8(m.steps+7), 50)
                self.assertTrue(m.call(0x080340A8, m.seq, SERIALIZED, 0, 4))
                m.call(0x08049760, m.seq, 0, 1, 0, stack=(255, 1))
                self.assertEqual(m.u8(m.steps+17+7), wanted)
                m.call(0x08047BC8, m.seq, 0)
                m.reopen(pad)
                self.assertEqual(m.values()[2], gate_label(wanted))
                cases += 1
        self.coverage["slow_selection_retention"] = {"cases": cases,
            "selected_without_injecting_gate": True, "reopen_reset_copy_RAM_load_pass": True,
            "physical_storage_and_power_cycle_verified": False}

    def test_exact_function_label_isolation_reproducibility_and_model_guards(self):
        old = self.old_image()
        allowed = ((GATE_ADDRESS, GATE_ADDRESS+GATE_CAPACITY),
                   (LABEL_ADDRESS, LABEL_ADDRESS+LABEL_CAPACITY))
        changed = [BASE+i for i, (a, b) in enumerate(zip(old, self.image)) if a != b]
        self.assertTrue(changed)
        self.assertTrue(all(any(lo <= address < hi for lo, hi in allowed) for address in changed))
        self.assertEqual(len(old), len(self.image))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        again, image, report = build_custom19(SOURCE.read_bytes())
        self.assertEqual((again, image, report), (self.syx, self.image, self.report))
        modified = bytearray(SOURCE.read_bytes())
        modified[100] ^= 1
        for invalid in (bytes(modified), Firmware("mkii", old).encode(), self.syx,
                        (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()):
            with self.assertRaisesRegex(ValueError, "exact tested MkI Custom18"):
                build_custom19(invalid)
        self.coverage["isolation_and_guards"] = {"changed_bytes": len(changed),
            "allowed_regions": [list(map(hex, pair)) for pair in allowed],
            "playback_routing_storage_native_encoder_and_other_modes_byte_identical": True,
            "wrong_model_modified_official_and_already_built_inputs_rejected": True,
            "reproducible": True}
