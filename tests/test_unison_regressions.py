"""Existing musical, UI, storage and clock regressions on Unison1 bytes.

The old Unison negative assertion is replaced only for this candidate by the
separate acceptance suite. Historical images and their reproductions are kept.
"""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_firmware_optimization import (FirmwareOptimizationTests, ROOT,
    regressions, identity, BASE, DATE)
from build_unison_candidate import build_unison, PARENT, LABEL
import test_voice_allocation as voices
import test_domino_live_keyboard as live


def check_repaired_live_policy(test):
    """Retain the old fixture's 45 cases, accepting only repaired stale-note paths."""
    cases, repaired = 0, 0
    for allocation in range(3):
        for mapping in ((0,), (0, 1), (0, 1, 2, 3), (3, 1, 0, 2), (0, 0, 2, 2)):
            for order in ((60, 64, 67, 71), (71, 67, 64, 60), (64, 60, 71, 67)):
                before = live.LiveKeyboardFixture(test.stock, voices=mapping, allocation=allocation)
                after = live.LiveKeyboardFixture(test.image, voices=mapping, allocation=allocation)
                for note in order:
                    before.press((note,))
                    after.press((note,))
                    test.assertEqual((before.pitches(), before.gates, before.midi("midi_on")),
                                     (after.pitches(), after.gates, after.midi("midi_on")))
                held, stock_failed = set(order), False
                for note in order:
                    held.remove(note)
                    before.release((note,))
                    after.release((note,))
                    test.assertEqual(before.midi("midi_off"), after.midi("midi_off"))
                    if allocation == 2:
                        stock_failed |= any(gate and n not in held for n, gate in zip(before.pitches(), before.gates))
                        for n, gate in zip(after.pitches(), after.gates):
                            if gate:
                                test.assertIn(n, held)
                    if not stock_failed:
                        test.assertEqual((before.pitches(), before.gates), (after.pitches(), after.gates))
                test.assertEqual(after.gates, [0] * 8)
                for base in (0x2000983C, 0x20009884):
                    test.assertEqual(after.u8(base + 17), 0)
                repaired += stock_failed
                cases += 1
    test.coverage["existing_allocator_policy"] = {"cases": cases,
        "stock_stale_unison_cases_now_cleared": repaired,
        "settings": ["LRU", "LOW", "Unison"],
        "assertions": "All attacks and MIDI preserved; LRU/LOW complete sequences preserved; Unison matches until stock selects a released note, then remains held-note-only and clears",
        "boundary": "Real post-scan pad dispatch, held-note list, live on/off and allocators; hardware scan, OLED, MIDI/GPIO and envelope release substituted"}


class UnisonIntegrationTests(FirmwareOptimizationTests):
    # Build/integrity expectations specific to Opt1's empty reserve belong to
    # Opt1. UnisonCandidateTests checks the consumed reserve and new guards.
    test_build_artifacts_and_audited_contiguous_space = None
    test_builder_rejects_wrong_inputs_and_unbounded_profiles = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.syx, cls.image, cls.report = build_unison(PARENT.read_bytes())
        cls.linked = SimpleNamespace(
            symbols={key: int(value, 16) for key, value in cls.report["symbols"].items()},
            chunks=[dict(row, data=cls.image[row["address"] - BASE:row["address"] - BASE + row["data"]])
                    for row in cls.report["sections"]])
        cls.coverage = {"image_sha256": cls.report["image_sha256"],
                        "output_syx_sha256": cls.report["output_syx_sha256"]}

    def test_integrated_original_modes_controls_formats_and_voice_regressions(self):
        previous = self.previous(regressions.DominoExtendedRegressionTests)
        # That historical equality test includes stale Unison pitches. Replace
        # its assertion locally with equally broad live-keyboard acceptance;
        # every other nested test and all original files remain unchanged.
        with patch.object(live.DominoLiveKeyboardTests,
                          "test_live_voice_stealing_mapping_and_allocation_match_stock",
                          check_repaired_live_policy):
            self.coverage["integrated_regressions"] = self.checks(previous, exclude=(
                "test_guarded_complete_build_preserves_mki_container_and_initializers",
                "test_existing_chord_poly_voice_allocation_on_full_image"))
        allocation = voices.VoiceAllocationTests()
        allocation.images, allocation.coverage = {"unison1": self.image}, {}
        names = [name for name in unittest.defaultTestLoader.getTestCaseNames(type(allocation))
                 if name != "test_unison_release_anomaly_is_reproduced_separately"]
        self.coverage["unchanged_voice_priority"] = previous.run_previous(allocation, names)
        self.coverage["replaced_historical_negative_assertion"] = {
            "method": "test_unison_release_anomaly_is_reproduced_separately",
            "reason": "This test deliberately requires the old defect. Unison1 repair acceptance is in test_unison_candidate.py; historical test unchanged.",
            "adapted_live_equality_test": "The nested 45-case live keyboard comparison also includes stale Unison pitches. Onsets, MIDI and LRU/LOW remain exact; candidate Unison must remain held-note-only and clear after the old image diverges."}

    def test_candidate_identity_menu_and_version_response_fit_existing_buffers(self):
        previous = self.previous(identity.CustomReleaseTests,
            source=(ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes(),
            spec={"label": LABEL, "date": DATE, "app_label": True})
        self.coverage["candidate_identity"] = self.checks(previous, names=[
            "test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
            "test_actual_version_reply_branch_selects_matching_payload_and_length",
            "test_real_response_encoder_sends_full_label_with_correct_framing"])


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(UnisonIntegrationTests))
    report = {"date": "2026-10-05", "successful": result.wasSuccessful(),
              "tests_run": result.testsRun, "coverage": UnisonIntegrationTests.coverage,
              "failures": [{"test": str(t), "traceback": e} for t, e in result.failures],
              "errors": [{"test": str(t), "traceback": e} for t, e in result.errors],
              "limits": "Offline execution with inherited documented fixture substitutions; no device timing, voltage, complete UI/transport scheduling or physical persistence validation"}
    (ROOT / "analysis/unison-candidate-regressions.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(not result.wasSuccessful())
