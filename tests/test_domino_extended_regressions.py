"""Reexecute earlier behavioral checks on the fully integrated extension.

Historical image hashes, old byte layouts and intentionally reproduced old
defects belong to their original revisions. These checks substitute the new
image in the actual behavior tests, including the nested r1-r6 regressions.
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_domino_extended import build_candidate, build_extended
from build_domino_patch import BASE, CAVE, build
from oxi_syx import Firmware
from emulate_domino import DominoEmulator
import test_domino_voice_mode as voice_mode
import test_domino_extended_format as extended_format
import test_domino_extended_ui as extended_ui
import test_domino_extended_storage as extended_storage
import test_port_audit as port_audit
import test_voice_allocation as voice_allocation
import test_domino_ties as old_ties
import test_domino_ui as old_ui
import test_domino_page_indicator as page_indicator


class DominoExtendedRegressionTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.image, cls.linked, cls.report = build_candidate(
            cls.source, include_format=True, include_ui=True,
            include_playback=True, include_emitter=True)
        cls.syx = Firmware("mki", cls.image).encode()
        _, cls.r7, cls.manifest = build(cls.source, revision="r7")

    def run_previous(self, previous, names):
        previous.coverage = {}
        original_init = DominoEmulator.__init__

        def initialized(emulator, image, **kwargs):
            original_init(emulator, image, **kwargs)
            if image == self.image:
                # Historical fixtures omit boot and initialize only the old
                # fields. Execute the actual new default/reset helper too.
                emulator.call(self.linked.symbols["domino_extension_init"], emulator.seq)

        with patch.object(DominoEmulator, "__init__", initialized):
            for name in names:
                with self.subTest(previous=type(previous).__name__, check=name):
                    getattr(previous, name)()
        return {"image_sha256": self.report["image_sha256"],
                "checks": names, "results": previous.coverage,
                "playback_fixture_initialization": "Real extension defaults; historical fixtures omit boot"}

    def test_r7_entry_and_nested_r1_through_r6_playback_regressions(self):
        previous = voice_mode.DominoVoiceModeTests()
        previous.setUpClass()
        previous.image, previous.syx, previous.manifest = self.image, self.syx, self.manifest
        names = [
            "test_setup_option_encoder_bounds_reset_and_other_modes",
            "test_note_entry_matches_mkii_remove_replace_and_four_note_limit",
            "test_actual_pad_gestures_for_all_note_steps_and_chord_capture",
            "test_reset_defaults_and_other_mode_saved_data",
            "test_live_keyboard_stays_polyphonic_in_both_entry_modes",
            "test_r6_midi_playback_and_r5_regressions_on_r7",
        ]
        self.coverage["prior_domino_and_chord_behavior"] = self.run_previous(previous, names)

    def test_full_image_storage_and_legacy_format_boundaries(self):
        previous = extended_format.DominoExtendedFormatTests()
        previous.image, previous.r7 = self.image, self.r7
        names = unittest.defaultTestLoader.getTestCaseNames(type(previous))
        self.coverage["integrated_format"] = self.run_previous(previous, names)
        previous = extended_storage.DominoExtendedStorageTests()
        previous.image, previous.baseline = self.image, self.r7
        previous.modes = range(6)
        names = ["test_complete_save_bytes_match_for_all_modes_and_save_operations",
                 "test_complete_load_state_matches_r7_for_every_mode",
                 "test_old_version_branches_preserve_full_load_state"]
        self.coverage["integrated_other_mode_storage"] = self.run_previous(previous, names)

    def test_full_image_pad_and_encoder_dispatch(self):
        previous = extended_ui.DominoExtendedUITests()
        previous.image, previous.r7 = self.image, self.r7
        previous.linked = self.linked
        names = unittest.defaultTestLoader.getTestCaseNames(type(previous))
        self.coverage["integrated_ui"] = self.run_previous(previous, names)

    def test_other_audited_modes_and_shared_services_on_full_image(self):
        previous = port_audit.PortAuditTests()
        previous.setUpClass()
        previous.mki = self.image
        names = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(previous))
                 if name != "test_palette_shared_tables_against_mkii"]
        self.coverage["other_audited_features"] = self.run_previous(previous, names)
        # r5 deliberately changed the new Chord-scale tables. The historical
        # stock-versus-MkII equality assertion is therefore not an extension invariant.
        # Compare actual palette records with the r7 baseline instead.
        from firmware_machine import FirmwareMachine
        before, after = FirmwareMachine(self.r7), FirmwareMachine(self.image)
        cases = 0
        for scale in range(32):
            for key in range(12):
                for full, chord_types in ((0, (0, 17, 14, 31)),
                                          (1, (0, 17, 5, 38, 33, 15))):
                    for chord in chord_types:
                        self.assertEqual(previous.palette(before, scale, key, full, chord),
                                         previous.palette(after, scale, key, full, chord))
                        cases += 1
        self.coverage["r7_palette_preserved"] = {"complete_record_comparisons": cases}

    def test_full_image_submenu_navigation_preserves_normal_page_indicators(self):
        previous = page_indicator.DominoPageIndicatorTests()
        previous.images = {"r11": self.image}
        previous.coverage = {}
        previous.check_submenu_page_indicators("r11")
        self.coverage["integrated_page_indicators"] = {
            "image_sha256": self.report["image_sha256"], "results": previous.coverage}

    def test_existing_chord_poly_voice_allocation_on_full_image(self):
        previous = voice_allocation.VoiceAllocationTests()
        previous.images = {"extended_domino_candidate": self.image}
        names = unittest.defaultTestLoader.getTestCaseNames(type(previous))
        self.coverage["chord_poly_allocation"] = self.run_previous(previous, names)

    def test_original_tie_count_boundaries_and_step_editor_behaviors(self):
        previous = old_ties.DominoTieTests()
        previous.setUpClass()
        previous.r2 = self.image
        names = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(previous))
                 if name != "test_r2_adds_only_the_guarded_tie_hook_and_payload"]
        self.coverage["original_tie_boundaries"] = self.run_previous(previous, names)
        previous = old_ui.DominoMenuTests()
        previous.images = {"experimental_r11": self.image}
        previous.page_counters = True
        names = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(previous))
                 if name != "test_setup_page_three_omits_domino_voice_control_with_poly_positive_control"]
        self.coverage["original_step_editors"] = self.run_previous(previous, names)

    def test_guarded_complete_build_preserves_mki_container_and_initializers(self):
        for revision in ("r8", "r9", "r10"):
            old_syx, old_image, _ = build_extended(self.source, revision=revision)
            stem = ROOT / f"firmware/experimental/oxi_one_6_0_8_domino_cv_{revision}"
            self.assertEqual(old_syx, stem.with_suffix(".syx").read_bytes())
            self.assertEqual(old_image, stem.with_suffix(".bin").read_bytes())
        syx, image, manifest = build_extended(self.source)
        self.assertEqual(image, self.image)
        self.assertEqual(syx, self.syx)
        self.assertEqual(Firmware.parse(syx, "mki").image, image)
        self.assertEqual(len(syx), len(self.source))
        original = Firmware.parse(self.source, "mki").image
        self.assertEqual(image[:0x200], original[:0x200])
        self.assertEqual(image[0x08077FD0 - BASE:CAVE - BASE], original[0x08077FD0 - BASE:CAVE - BASE])
        self.assertEqual(manifest["packets"], 233)
        for wrong in (syx, self.source[:-1], Firmware("mkii", original).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build_extended(wrong)
        self.coverage["complete_build_integrity"] = {
            key: value for key, value in manifest.items()
            if key not in ("sections", "symbols", "hooks", "permitted_r8_regions")}


if __name__ == "__main__":
    unittest.main(verbosity=2)
