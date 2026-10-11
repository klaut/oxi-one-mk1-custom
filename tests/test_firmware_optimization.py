"""Custom12-versus-Opt1 equivalence and existing musical regressions, offline.

The fast path is checked at the real clock hook, including cancelled, exhausted
and invalid-index queues. Existing tests execute the repacked UI, storage,
repeat, TIE/HARMON and edit paths. No device I/O or wall-clock claim is made.
"""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_optimized_candidate import build_optimized, OUTPUT, BASELINE, BASELINE_SHA256, LABEL, DATE
from build_domino_extended import build_candidate, build_extended, OPTIMIZED_CODE_RESERVE, reserve_ranges
from build_custom_release import build_release, BASE, LABEL_ADDRESS, LABEL_CAPACITY
from build_domino_patch import build
from firmware_machine import FirmwareMachine, REGS, SAVED
from oxi_syx import Firmware
from unicorn.arm_const import UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR
import test_domino_extended_regressions as regressions
import test_domino_extended_scheduler as scheduler
import test_domino_extended_emitter as emitter
import test_domino_extended_edit as edit
import test_domino_extended_storage as storage
import test_custom_release as identity


class FirmwareOptimizationTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.coverage = {}
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_optimized(cls.source)
        cls.custom = Firmware.parse(BASELINE.read_bytes(), "mki").image
        _, cls.r7, cls.manifest = build(cls.source, revision="r7")
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.linked = SimpleNamespace(
            symbols={key: int(value, 16) for key, value in cls.report["symbols"].items()},
            chunks=[dict(row, data=cls.image[row["address"] - BASE:row["address"] - BASE + row["data"]])
                    for row in cls.report["sections"]])

    def previous(self, type_, **overrides):
        previous = type_()
        previous.source, previous.image, previous.syx = self.source, self.image, self.syx
        previous.linked, previous.report = self.linked, self.report
        previous.r7 = previous.baseline = self.r7
        previous.manifest, previous.mkii, previous.coverage = self.manifest, self.mkii, {}
        for key, value in overrides.items():
            setattr(previous, key, value)
        return previous

    def checks(self, previous, *, exclude=(), names=None):
        names = names or [name for name in unittest.defaultTestLoader.getTestCaseNames(type(previous))
                          if name not in exclude]
        for name in names:
            with self.subTest(suite=type(previous).__name__, check=name):
                getattr(previous, name)()
        return {"checks": names, "results": previous.coverage}

    def test_build_artifacts_and_audited_contiguous_space(self):
        self.assertEqual(OUTPUT.read_bytes(), self.syx)
        self.assertEqual(OUTPUT.with_suffix(".bin").read_bytes(), self.image)
        self.assertEqual(json.loads(OUTPUT.with_suffix(".json").read_text()), self.report)
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.syx), len(BASELINE.read_bytes()))
        self.assertEqual(hashlib.sha256(BASELINE.read_bytes()).hexdigest(), BASELINE_SHA256)
        intervals = sorted((row["address"], row["address"] + row["data"]) for row in self.report["sections"])
        for (_, end), (start, _) in zip(intervals, intervals[1:]): self.assertLessEqual(end, start)
        free = [tuple(int(n, 16) for n in row) for row in self.report["free_ranges"]]
        self.assertIn(OPTIMIZED_CODE_RESERVE, free)
        self.assertEqual(sum(b - a for a, b in free), self.report["free_bytes"])
        for a, b in free:
            self.assertTrue(all(b <= c or a >= d for c, d in intervals))
            self.assertFalse(a < LABEL_ADDRESS + LABEL_CAPACITY and b > LABEL_ADDRESS)
        a, b = OPTIMIZED_CODE_RESERVE
        self.assertGreaterEqual(b - a, 96)
        self.assertEqual(self.image[a - BASE:b - BASE], b"\x00\xbf" * ((b - a) // 2))
        self.assertLess(self.report["linked_section_bytes"], 8332)
        self.coverage["build"] = {key: self.report[key] for key in (
            "image_sha256", "output_syx_sha256", "linked_section_bytes", "free_bytes", "contiguous_code_reserve")}

    def test_historical_r8_through_r11_and_custom_releases_remain_exact(self):
        hashes = {}
        for revision in ("r8", "r9", "r10", "r11"):
            syx, image, _ = build_extended(self.source, revision=revision)
            stem = ROOT / f"firmware/experimental/oxi_one_6_0_8_domino_cv_{revision}"
            self.assertEqual(syx, stem.with_suffix(".syx").read_bytes())
            self.assertEqual(image, stem.with_suffix(".bin").read_bytes())
            hashes[revision] = hashlib.sha256(syx).hexdigest()
        for release in (11, 12):
            output, image, _ = build_release(syx, release=release)
            stem = ROOT / f"firmware/experimental/oxi_one_6_0_8_custom_{release}"
            self.assertEqual(output, stem.with_suffix(".syx").read_bytes())
            self.assertEqual(image, stem.with_suffix(".bin").read_bytes())
            hashes[f"custom_{release}"] = hashlib.sha256(output).hexdigest()
        self.coverage["unchanged_historical_builds"] = hashes

    def test_builder_rejects_wrong_inputs_and_unbounded_profiles(self):
        for wrong in (self.syx, self.source[:-1], Firmware("mkii", Firmware.parse(self.source, "mki").image).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build_optimized(wrong)
        with self.assertRaisesRegex(ValueError, "Unknown optimization"):
            build_candidate(self.source, optimization="unknown")
        with self.assertRaisesRegex(ValueError, "complete r11"):
            build_candidate(self.source, optimization="space_idle")
        with self.assertRaisesRegex(ValueError, "outside an audited"):
            reserve_ranges([(0x1000, 0x1010)], [(0x1008, 0x1020)])

    def test_idle_hook_preserves_complete_state_and_registers_at_boundaries(self):
        seq, extra, steps = 0x20010000, 0x20012000, 0x20014000
        registers = (*REGS, *SAVED, UC_ARM_REG_R12, UC_ARM_REG_SP, UC_ARM_REG_LR)
        queues = ((0, 0, 0, 0), (0, 255, 0, 255), (1, 0, 0, 0), (0, 0, 1, 0),
                  (14, 13, 14, 13), (14, 14, 14, 14), (15, 14, 15, 14), (15, 15, 15, 15))
        cases = 0
        for mode in range(8):
            for muted in (0, 1):
                for delayed in (0, -1):
                    for cancelled in (0, 1):
                        for queue in queues:
                            snapshots = []
                            for image in (self.custom, self.image):
                                m = FirmwareMachine(image)
                                m.write(seq, b"\xa5" * 0x638)
                                m.byte(seq + 1, mode)
                                m.byte(seq + 0x2d5, muted)
                                m.half(seq + 0x2da, delayed)
                                m.byte(seq + 0x2d6, cancelled)
                                # Guarded paths must return even with no extra buffer.
                                m.word(seq + 8, extra if mode == 6 and not muted and not delayed else 0)
                                m.word(seq + 4, steps)
                                m.write(extra, b"\xa5" * 1200)
                                m.write(steps, b"\x5a" * 7936)
                                for offset, value in zip((0x40, 0x41, 0xf4, 0xf5), queue):
                                    m.byte(extra + offset, value)
                                # Future event timestamps retain pending queues without emitting.
                                m.uc.reg_write(UC_ARM_REG_R12, 0xabcde012)
                                m.call(0x0803B5E0, 100, seq, 0x12345678, 0x87654321,
                                       stop_at=0x0803B5E4, check_abi=False)
                                snapshots.append((m.read(seq, 0x638), m.read(extra, 1200), m.read(steps, 7936),
                                                  tuple(m.uc.reg_read(r) for r in registers)))
                            self.assertEqual(snapshots[0], snapshots[1], (mode, muted, delayed, cancelled, queue))
                            cases += 1
        self.coverage["idle_hook_equivalence"] = {"cases": cases,
            "entry": "0x0803b5e0", "stop_before": "0x0803b5e4",
            "state": "Complete sequencer, extra and step buffers; r0-r12, SP and LR",
            "guarded_null_extra_pointer": True,
            "limits": "Future queued timestamps; actual emissions covered by clock regressions. NZCV is overwritten by the next stock CMP."}

    def test_integrated_original_modes_controls_formats_and_voice_regressions(self):
        previous = self.previous(regressions.DominoExtendedRegressionTests)
        self.coverage["integrated_regressions"] = self.checks(previous,
            exclude=("test_guarded_complete_build_preserves_mki_container_and_initializers",))

    def test_all_modes_complete_serialized_bytes_and_load_state_match_custom12(self):
        previous = self.previous(storage.DominoExtendedStorageTests, baseline=self.custom)
        self.coverage["custom12_storage_equivalence"] = self.checks(previous, names=[
            "test_complete_save_bytes_match_for_all_modes_and_save_operations",
            "test_complete_load_state_matches_r7_for_every_mode",
            "test_old_version_branches_preserve_full_load_state"])

    def test_repeat_scheduler_and_stop_paths(self):
        self.coverage["clock_scheduler"] = self.checks(self.previous(scheduler.DominoExtendedSchedulerTests))

    def test_four_voice_playback_accumulator_scale_and_harmon_ties(self):
        self.coverage["articulation"] = self.checks(self.previous(emitter.DominoExtendedEmitterTests))

    def test_copy_clipboard_undo_and_redo(self):
        self.coverage["editing"] = self.checks(self.previous(edit.DominoExtendedEditTests))

    def test_candidate_identity_menu_and_version_response_fit_existing_buffers(self):
        previous = self.previous(identity.CustomReleaseTests,
            source=(ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes(),
            spec={"label": LABEL, "date": DATE, "app_label": True})
        self.coverage["candidate_identity"] = self.checks(previous, names=[
            "test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
            "test_actual_version_reply_branch_selects_matching_payload_and_length",
            "test_real_response_encoder_sends_full_label_with_correct_framing"])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FirmwareOptimizationTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"successful": result.wasSuccessful(), "tests_run": result.testsRun,
              "coverage": FirmwareOptimizationTests.coverage,
              "limits": "Bounded Thumb execution with existing documented fixture substitutions; no hardware timing, voltage or persistence validation"}
    (ROOT / "analysis/firmware-optimization-tests.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(not result.wasSuccessful())
