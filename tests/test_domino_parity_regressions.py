"""Existing MkI controls, storage, routing and lifecycle on Parity1."""
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_parity import build_parity, LABEL, DATE
from build_optimized_candidate import build_optimized, OUTPUT as OPT_OUTPUT
from build_unison_candidate import build_unison, OUTPUT as UNISON_OUTPUT
from build_domino_patch import build
from oxi_syx import Firmware
import test_firmware_optimization as optimization
import test_domino_extended_regressions as integrated
import test_domino_extended_ui as ui
import test_domino_extended_storage as storage
import test_domino_extended_edit as edit
import test_domino_extended_emitter as emitter
import test_domino_extended_format as format_tests
import test_domino_voice_mode as voice_mode
import test_domino_transpose_repair as transpose
import test_chord_scales as scales
import test_domino_live_keyboard as keyboard
import test_domino_harmonizer as harmon
import test_domino_ties as ties
import test_domino_ui as original_ui
import test_domino_patch as original_patch
import test_custom_release as identity
import test_playback_transitions as transitions
from probe_playback_transitions import TransitionFixture, SERIALIZED


class DominoParityRegressionTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_parity(cls.source)
        _, cls.r7, cls.manifest = build(cls.source, revision="r7")
        cls.custom = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in cls.report["symbols"].items()})

    previous = optimization.FirmwareOptimizationTests.previous
    checks = optimization.FirmwareOptimizationTests.checks

    def test_original_modes_entry_live_keyboard_scales_ties_and_storage(self):
        previous = self.previous(integrated.DominoExtendedRegressionTests)
        self.coverage["integrated"] = self.checks(previous, exclude=(
            "test_guarded_complete_build_preserves_mki_container_and_initializers",
            "test_full_image_pad_and_encoder_dispatch",
            "test_original_tie_count_boundaries_and_step_editor_behaviors",
            "test_r7_entry_and_nested_r1_through_r6_playback_regressions",
            "test_full_image_storage_and_legacy_format_boundaries"))
        # Flatten the older nested suites so only two changed contracts are
        # excluded: a stubbed finite TIE deadline and MkI's old LEG off order.
        # Both now have complete MkII clock comparisons in the parity suite.
        groups = ((voice_mode.DominoVoiceModeTests, (
            "test_guarded_changes_fit_existing_blocks_and_keep_r6_payload",
            "test_compact_serialization_matches_stock_bytes_and_validation",
            "test_voice_storage_legacy_round_trips_and_checksum_rejection",
            "test_r6_midi_playback_and_r5_regressions_on_r7")),
            (transpose.DominoTransposeRepairTests, (
            "test_exact_in_place_change_preserves_r5_payload_and_container",
            "test_chord_scales_keyboard_and_prior_repairs_on_r6")),
            (scales.ChordScaleTests, (
            "test_guarded_changes_fit_original_packets_and_r4_is_reproducible",
            "test_r4_keyboard_and_prior_domino_repairs_on_r5")),
            (keyboard.DominoLiveKeyboardTests, (
            "test_guarded_container_and_r3_reproducibility",
            "test_existing_playback_harmonizer_and_other_modes_regressions")),
            (harmon.DominoHarmonizerTests, (
            "test_guarded_image_changes_and_previous_build_reproducibility",
            "test_harmonized_leg_remains_the_existing_policy",
            "test_other_scales_and_leg_behavior_match_r2")),
            (ties.DominoTieTests, (
            "test_r2_adds_only_the_guarded_tie_hook_and_payload",
            "test_identical_ties_extend_without_retriggering",
            "test_pitch_order_unisons_holes_and_extremes",
            "test_untied_and_leg_behavior_remains_identical_to_r1")))
        for type_, excluded in groups:
            old = type_()
            old.setUpClass()
            old.image, old.syx = self.image, self.syx
            if type_ is ties.DominoTieTests:
                old.r2 = self.image
            if type_ is harmon.DominoHarmonizerTests:
                method = old.test_other_mode_scale_selectors_match_r2
                # Chord's additional scales intentionally differ from r2 and
                # have their own exhaustive tests above.
                old.test_other_mode_scale_selectors_match_r2 = lambda: method(modes=(0, 1, 3, 4, 5))
            names = [n for n in unittest.defaultTestLoader.getTestCaseNames(type_) if n not in excluded]
            with self.subTest(suite=type_.__name__):
                self.coverage[type_.__name__] = previous.run_previous(old, names)
        old = original_ui.DominoMenuTests()
        old.images, old.page_counters = {"parity1": self.image}, True
        names = [n for n in unittest.defaultTestLoader.getTestCaseNames(type(old)) if n !=
            "test_setup_page_three_omits_domino_voice_control_with_poly_positive_control"]
        self.coverage["original_editors"] = previous.run_previous(old, names)
        old = original_patch.DominoPatchTests()
        old.original = Firmware.parse(self.source, "mki").image
        old.patched = self.image
        self.coverage["routing"] = previous.run_previous(old, [
            "test_chords_one_to_four_voices_and_all_sequencers",
            "test_single_assigned_output_stays_first_voice",
            "test_voice_order_unison_and_sparse_routing",
            "test_release_extra_stop_and_reset_clear_all_voices",
            "test_velocity_gate_and_glide_reach_every_voice",
            "test_other_modes_keep_identical_output_behavior",
            "test_assignment_cleanup_preserves_four_domino_voices"])

    def test_format_guards_and_transient_reset_with_output_boundaries_substituted(self):
        original = format_tests.storage_machine
        def fixture(*args, **kwargs):
            result = original(*args, **kwargs)
            # This format-only fixture deliberately fills all transient RAM
            # with A5; give its synthetic repeat ownership output boundaries.
            # Actual gate/MIDI cleanup has separate active-note lifecycle tests.
            for address in (0x08018FB8, 0x08028FF8):
                result[0].stub(address)
            return result
        with patch.object(format_tests, "storage_machine", fixture):
            self.coverage["format"] = self.checks(self.previous(format_tests.DominoExtendedFormatTests))

    def test_subpage_navigation_and_existing_original_editors(self):
        previous = self.previous(ui.DominoExtendedUITests)
        self.coverage["ui"] = self.checks(previous, exclude=(
            # Parity1 uses the executed MkII Upper reset and history behavior.
            # Replaced by all 16 field comparisons in test_domino_parity_ui.
            "test_accumulator_bounds_modes_global_selection_and_encoder_defaults",))

    def test_complete_storage_copy_clipboard_undo_and_redo(self):
        self.coverage["storage"] = self.checks(self.previous(storage.DominoExtendedStorageTests,
            baseline=self.custom), names=["test_complete_save_bytes_match_for_all_modes_and_save_operations",
            "test_complete_load_state_matches_r7_for_every_mode",
            "test_old_version_branches_preserve_full_load_state"])
        original = edit.fixture
        def fixture(*args, **kwargs):
            result = original(*args, **kwargs)
            # This byte-restoration test fills transients with A5, including
            # the new active-note mask. Its output routing is uninitialized.
            # Keep serialization/ring execution real and supply only outputs;
            # sounding undo/redo is checked separately with initialized routes.
            for address in (0x08018FB8, 0x08028FF8):
                result[0].stub(address)
            return result
        with patch.object(edit, "fixture", fixture):
            self.coverage["edit"] = self.checks(self.previous(edit.DominoExtendedEditTests))

    def test_real_harmon_preserves_previously_fixed_upper_voice_change(self):
        previous = self.previous(emitter.DominoExtendedEmitterTests)
        self.coverage["harmon"] = self.checks(previous, names=[
            "test_real_harmon_tie_releases_sounding_root_instead_of_clobbered_degree"])

    def sounding_repeat(self, machine, when=1000):
        machine.word(machine.seq + 0x74, 0xFFFFFFFF)
        # Service the initial gate deadline before the second attack, as in
        # the complete-clock comparisons. Confirm actual initialized gates.
        machine.tick(when + 126)
        machine.tick(when + 251)
        self.assertEqual(machine.u8(machine.extra + 0x2f), 7)
        machine.output_ticks()
        self.assertEqual(machine.snapshot()["gate_shadow"], 7)

    def test_undo_and_redo_release_sounding_repeat_chords(self):
        cases = 0
        for sequence in range(4):
            m = TransitionFixture(self.image, sequence)
            m.call(0x08005084)
            m.program((2, 5, 9), note_repeats=4)
            m.call(0x080389D8, m.seq)
            m.program((0, 4, 7), note_repeats=4)
            m.start()
            for entry, when, sounding, restored in (
                    (0x080364C8, 1000, [60, 64, 67], [2, 5, 9]),
                    (0x08036434, 2000, [62, 65, 69], [0, 4, 7])):
                if when != 1000:
                    m.arm_first_clock()
                    m.word(m.seq + 0x74, when)
                    m.tick(when)
                self.sounding_repeat(m, when)
                m.trace.clear()
                self.assertEqual(m.call(entry, sequence), 1)
                self.assertEqual([x[2] for x in m.trace if x[0] == "midi_off"], sounding)
                self.assertEqual(list(m.read(m.steps + 1, 3)), restored)
                self.assertEqual(m.u8(m.extra + 0x2f), 0)
                m.output_ticks()
                self.assertEqual(m.snapshot()["gate_shadow"], 0)
                cases += 1
        self.coverage["sounding_repeat_undo_redo"] = cases

    def test_scanned_transport_and_load_regressions(self):
        # Use the Custom12 label only for the historical Unison exclusion in
        # the shared fixture: the separate Unison1 changes are not merged here.
        previous = self.previous(transitions.PlaybackTransitionTests,
            images={"custom12": self.image}, candidates={"custom12": self.image})
        self.coverage["lifecycle"] = self.checks(previous, names=[
            "test_scanned_stop_and_restart_clear_ties_and_repeat_queues",
            "test_scanned_pause_resume_cancels_old_queues",
            "test_scanned_stop_clears_four_simultaneously_running_sequencers",
            "test_scanned_stop_while_keyboard_pads_remain_held",
            "test_pattern_import_boundaries_cancel_old_queues_and_play_new_notes",
            "test_invalid_same_mode_import_preserves_running_pattern"])

    def test_loading_releases_sounding_repeats_before_resetting_queue_ownership(self):
        donor = TransitionFixture(self.image)
        donor.program((2, 5, 9))
        self.assertGreater(donor.call(0x080340A8, donor.seq, 0, SERIALIZED, 0), 0)
        blob = donor.read(SERIALIZED, 8192)
        cases = 0
        for sequence in range(4):
            for op in (2, 3, 4, 6):
                m = TransitionFixture(self.image, sequence)
                m.program(note_repeats=4)
                m.start()
                self.sounding_repeat(m)
                m.trace.clear()
                m.write(SERIALIZED, blob)
                self.assertGreater(m.call(0x080340A8, m.seq, SERIALIZED, m.steps, op), 0)
                self.assertEqual(m.u8(m.extra + 0x2f), 0)
                self.assertEqual([x[2] for x in m.trace if x[0] == "midi_off"], [60, 64, 67])
                m.output_ticks()
                self.assertEqual(m.snapshot()["gate_shadow"], 0)
                cases += 1
        self.coverage["active_repeat_load_cleanup"] = cases

    def test_native_mute_and_cross_mode_import_release_active_repeats(self):
        cases = 0
        for sequence in range(4):
            m = TransitionFixture(self.image, sequence)
            m.program(note_repeats=4)
            m.start()
            self.sounding_repeat(m)
            m.call(0x0804B37C, m.seq, 0)
            self.assertEqual(m.u8(m.seq + 0x2d5), 1)
            self.assertEqual(m.read(m.extra + 0x20, 0x188), bytes(0x188))
            m.output_ticks()
            self.assertEqual(m.snapshot()["gate_shadow"], 0)
            for t in (1501, 2000):
                m.tick(t)
                self.assertFalse(m.midi("midi_on"))
            m.call(0x0804B37C, m.seq, 0)
            self.assertEqual(m.u8(m.seq + 0x2d5), 0)
            self.assertEqual(m.u8(m.extra + 0x2f), 0)
            cases += 1
            for mode in (0, 1, 2):
                donor, s, steps, _ = voice_mode.storage_machine(self.image, mode=mode)
                self.assertGreater(donor.call(0x080340A8, s, 0, SERIALIZED, 0), 0)
                m = TransitionFixture(self.image, sequence)
                m.program(note_repeats=4)
                m.start()
                self.sounding_repeat(m)
                m.write(SERIALIZED, donor.read(SERIALIZED, 8192))
                m.trace.clear()
                self.assertGreater(m.call(0x080340A8, m.seq, SERIALIZED, m.steps, 4), 0)
                self.assertEqual(m.u8(m.seq + 1), mode)
                self.assertEqual([x[2] for x in m.trace if x[0] == "midi_off"], [60, 64, 67])
                m.output_ticks()
                self.assertEqual(m.snapshot()["gate_shadow"], 0)
                cases += 1
        self.coverage["native_mute_and_mode_change_cleanup"] = cases

    def test_identity_menu_and_version_reply_fit_existing_buffers(self):
        previous = self.previous(identity.CustomReleaseTests,
            source=(ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes(),
            spec={"label": LABEL, "date": DATE, "app_label": True})
        self.coverage["identity"] = self.checks(previous, names=[
            "test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
            "test_actual_version_reply_branch_selects_matching_payload_and_length",
            "test_real_response_encoder_sends_full_label_with_correct_framing"])

    def test_historical_builds_remain_byte_exact(self):
        optimization.FirmwareOptimizationTests.test_historical_r8_through_r11_and_custom_releases_remain_exact(self)
        for name, builder, source, output in (("opt1", build_optimized, self.source, OPT_OUTPUT),
                ("unison1", build_unison, OPT_OUTPUT.read_bytes(), UNISON_OUTPUT)):
            syx, image, _ = builder(source)
            self.assertEqual(syx, output.read_bytes())
            self.assertEqual(image, output.with_suffix(".bin").read_bytes())
            self.coverage["unchanged_historical_builds"][name] = hashlib.sha256(syx).hexdigest()

    def test_final_build_guards_and_flash_accounting(self):
        from build_custom_release import BASE, LABEL_ADDRESS, LABEL_CAPACITY
        from build_domino_extended import PARITY_COPY_BLOCKS, parity_copy_blocks
        for wrong in (self.syx, self.source[:-1], Firmware("mkii", Firmware.parse(self.source, "mki").image).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build_parity(wrong)
        changed = bytearray(self.custom)
        changed[PARITY_COPY_BLOCKS[0][1] - BASE] ^= 1
        with self.assertRaises(ValueError):
            parity_copy_blocks(bytes(changed))
        intervals = [(r["address"], r["address"] + r["data"]) for r in self.report["sections"]]
        intervals += [(int(r["range"][0], 16), int(r["range"][0], 16) + r["replacement_bytes"])
                      for r in self.report["copy_block_compaction"]]
        intervals.append((LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY))
        intervals.sort()
        for (_, end), (start, _) in zip(intervals, intervals[1:]):
            self.assertLessEqual(end, start)
        free = [tuple(int(n, 16) for n in row) for row in self.report["free_ranges"]]
        self.assertEqual(sum(b - a for a, b in free), self.report["free_bytes"])
        for a, b in free:
            self.assertTrue(all(b <= c or a >= d for c, d in intervals))
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.syx), len(self.source))
        self.coverage["final_build"] = {k: self.report[k] for k in ("image_sha256", "output_syx_sha256",
            "total_new_code_and_data_bytes", "free_bytes", "additional_heap_allocation")}


if __name__ == "__main__":
    unittest.main(verbosity=2)
