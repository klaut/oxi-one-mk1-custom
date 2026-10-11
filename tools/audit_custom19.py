"""Execute the final Custom19 image before packaging; no device access."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_custom19 import build_custom19, SOURCE, OUTPUT, LABEL, DATE, sha
from build_domino_patch import build
from benchmark_domino_parity import benchmark
from test_domino_gate_selection import (GateSelectionTests, Custom19RetainedTests,
                                      Custom19RegressionTests)
from test_domino_legato import DominoLegatoReferenceTests
from test_domino_parity_ui import DominoParityUITests
from test_custom_release import CustomReleaseTests
import test_domino_parity_regressions as regressions
import test_domino_reference_repairs as repairs

VALIDATION = ROOT / "analysis/custom19-validation.json"
BENCHMARK = ROOT / "analysis/custom19-benchmark.json"
IDENTITY_NAMES = (
    "test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
    "test_actual_version_reply_branch_selects_matching_payload_and_length",
    "test_real_response_encoder_sends_full_label_with_correct_framing",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    syx, image, manifest = build_custom19(SOURCE.read_bytes())
    source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    _, r7, r7_manifest = build(source, revision="r7")
    linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in manifest["symbols"].items()},
        chunks=[dict(row, data=image[row["address"]-0x08004000:row["address"]-0x08004000+row["data"]])
                for row in manifest["sections"]])

    def prepare(cls):
        cls.source, cls.syx, cls.image, cls.report = source, syx, image, manifest
        cls.linked, cls.r7, cls.manifest = linked, r7, r7_manifest
        cls.custom = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.coverage = {}

    class Custom19IdentityTests(CustomReleaseTests):
        @classmethod
        def setUpClass(cls):
            cls.source = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
            cls.image, cls.coverage = image, {}
            cls.spec = {"label": LABEL, "date": DATE, "app_label": True}

    classes = (DominoLegatoReferenceTests, DominoParityUITests,
               Custom19RegressionTests, Custom19RetainedTests, GateSelectionTests)
    suite = unittest.TestSuite()
    with ExitStack() as stack:
        for cls in classes:
            stack.enter_context(patch.object(cls, "setUpClass", classmethod(prepare)))
            names = unittest.defaultTestLoader.getTestCaseNames(cls)
            if cls is DominoLegatoReferenceTests:
                names = [name for name in names if name not in repairs.REPLACED_COMPARISONS]
            suite.addTests(cls(name) for name in names)
        suite.addTests(Custom19IdentityTests(name) for name in IDENTITY_NAMES)
        stack.enter_context(patch.object(regressions, "LABEL", LABEL))
        stack.enter_context(patch.object(regressions, "DATE", DATE))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    previous = json.loads((ROOT / "analysis/domino-parity8-validation.json").read_text())
    report = {
        "successful": result.wasSuccessful(), "date": "2026-10-10",
        "release": manifest["release"], "device_version_label": manifest["device_version_label"],
        "tests_run": result.testsRun, "identity_checks": len(IDENTITY_NAMES),
        "image_sha256": manifest["image_sha256"], "output_syx_sha256": manifest["output_syx_sha256"],
        "mkii_reference_image_sha256": manifest["mkii_reference_image_sha256"],
        "candidate_packaged": False, "installed": False, "hardware_verified": False,
        "coverage": {cls.__name__: cls.coverage for cls in (*classes, Custom19IdentityTests)},
        "failures": [{"test": str(test), "traceback": trace} for test, trace in result.failures+result.errors],
        "gate_selection_repair": manifest["gate_selection_repair"],
        "retained_reference_contracts": previous["reference_comparisons_replaced_by_independent_contracts"],
        "revised_editor_contract": {
            "test": "DominoMenuTests.test_held_pad_and_encoder_edit_correct_note_or_rhythm_field",
            "replacement": "GateSelectionMenuTests.test_held_pad_and_encoder_edit_correct_note_or_rhythm_field",
            "reason": "Owner-observed Custom18 ignored slow turns and required fast special-gate movements",
            "retained": "All numeric note/trigger encoder cases and native decoder execution",
            "new_contract": "99/TIE/LEG respond to the direction of every nonzero decoded movement",
        },
        "revised_boundary_reset_contract": {
            "test": "DominoExtendedUITests.test_compact_base_editors_preserve_boundary_values_and_encoder_resets",
            "replacement": "GateSelectionExtendedUITests.test_compact_base_editors_preserve_boundary_values_and_encoder_resets",
            "reason": "Slow special-gate changes now request native undo before an optional simultaneous reset",
            "retained": "All 336 cases, every buffer byte and other field, display-call order, explicit native undo counts and reset-to-50 behavior",
        },
        "owner_observations": [
            "there is no TIE anymore. only LEG adn then 99 98 97 etc",
            "It stays on LEG (one very slow downward Gate notch)",
        ],
        "custom18_U1_status": "failed physical selection check; negative control reproduces slow-turn failure",
        "custom19_U1_status": "pending installation and physical encoder/display retest",
        "limits": "Bounded native execution with supplied clocks, quadrature history, electrical pad samples and hardware/CRC boundaries. No new hardware I/O, installation, physical OLED, encoder, power-cycle or CV/Gate verification.",
    }
    VALIDATION.write_text(json.dumps(report, indent=2)+"\n")
    if not result.wasSuccessful():
        raise SystemExit(1)
    resources = benchmark(image, manifest, candidate_label="custom19")
    BENCHMARK.write_text(json.dumps(resources, indent=2)+"\n")
    report["resource_checks_passed"] = resources["successful"]
    if not resources["successful"]:
        report["successful"] = False
        VALIDATION.write_text(json.dumps(report, indent=2)+"\n")
        raise SystemExit(1)
    files = set(manifest["gate_selection_repair"]["historical_source_hashes_verified"])
    files.update(("patch/domino_gate_selection.S", "tools/build_custom19.py",
                  "tools/audit_custom19.py", "tests/test_domino_gate_selection.py"))
    report["sources"] = {name: sha((ROOT/name).read_bytes()) for name in sorted(files)}
    if args.package:
        OUTPUT.write_bytes(syx)
        OUTPUT.with_suffix(".bin").write_bytes(image)
        OUTPUT.with_suffix(".json").write_text(json.dumps(manifest, indent=2)+"\n")
        report["candidate_packaged"] = True
    VALIDATION.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({k: report[k] for k in ("successful", "tests_run", "identity_checks",
        "release", "image_sha256", "output_syx_sha256", "resource_checks_passed",
        "candidate_packaged", "installed", "hardware_verified")}, indent=2))


if __name__ == "__main__":
    main()
