"""Audit and package reviewed Domino behavior without copying reference bugs.

The final identified candidate is executed by every selected suite. Original
Parity1 expectations remain available separately; changed contracts have named
independent replacements. No device access, installation or publication.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_parity2 import build_reviewed, OUTPUT, LABEL
from build_domino_patch import build
from benchmark_domino_parity import benchmark
import test_domino_parity as playback
import test_domino_parity_ui as editors
import test_domino_parity_regressions as regressions
import test_domino_reference_repairs as repairs


def main(*, builder=build_reviewed, candidate_output=OUTPUT, label=LABEL,
         revision=2, repair_class=repairs.DominoReferenceRepairTests, extra_sources=(),
         comparison_overrides=None, report_date="2026-10-06",
         playback_class=playback.DominoParityTests,
         regression_class=regressions.DominoParityRegressionTests):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    syx, image, manifest = builder(source)
    _, r7, r7_manifest = build(source, revision="r7")
    linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in manifest["symbols"].items()},
        chunks=[dict(row, data=image[row["address"] - 0x08004000:row["address"] - 0x08004000 + row["data"]])
                for row in manifest["sections"]])
    def prepare(cls):
        cls.source, cls.syx, cls.image, cls.report = source, syx, image, manifest
        cls.linked, cls.r7, cls.manifest = linked, r7, r7_manifest
        cls.custom = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.coverage = {}
    classes = (playback_class, editors.DominoParityUITests,
               regression_class, repair_class)
    suite = unittest.TestSuite()
    for cls in classes:
        cls.setUpClass = classmethod(prepare)
        names = unittest.defaultTestLoader.getTestCaseNames(cls)
        if cls is playback_class:
            names = [name for name in names if name not in repairs.REPLACED_COMPARISONS]
        suite.addTests(cls(name) for name in names)
    with patch.object(regressions, "LABEL", label), patch.object(
            regressions, "DATE", manifest["device_build_date"].encode()+b"\0"):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"successful": result.wasSuccessful(), "date": report_date, "tests_run": result.testsRun,
        "device_version_label": manifest["device_version_label"], "image_sha256": manifest["image_sha256"],
        "output_syx_sha256": manifest["output_syx_sha256"],
        "mkii_reference_image_sha256": manifest["mkii_reference_image_sha256"],
        "reference_comparisons_replaced_by_independent_contracts": repairs.REPLACED_COMPARISONS,
        "candidate_packaged": False, "installed": False, "hardware_verified": False,
        "coverage": {cls.__name__: cls.coverage for cls in classes},
        "failures": [{"test": str(test), "traceback": trace} for test, trace in result.failures + result.errors],
        "open_review": (["Trigger C0 has no audible velocity effect in the inspected path; intended behavior unresolved"] if revision == 2 else []) +
            ["Upper encoder reset 0 versus initialized 7 is an ambiguous UI choice, not a proven defect"],
        "limits": "Bounded firmware instruction execution with supplied source values, clocks, hardware/CRC boundaries; no complete boot, physical storage, hardware timing or physical MkII defect confirmation"}
    output = ROOT / f"analysis/domino-parity{revision}-validation.json"
    if revision >= 3:
        report["intentional_owner_approved_difference"] = manifest["trigger_c0_decision"]
        report["reference_comparisons_replaced_by_independent_contracts"] = dict(repairs.REPLACED_COMPARISONS,
            test_full_clock_trigger_repeat_contours_probability_tie_and_note_interaction=
                "All 49 pitch/timing/articulation cases retained; nonzero trigger C0 velocity checked by explicit signed-contour contracts, plus independent modulated complete-clock cases")
    if comparison_overrides:
        report["reference_comparisons_replaced_by_independent_contracts"].update(comparison_overrides)
    output.write_text(json.dumps(report, indent=2) + "\n")
    if not result.wasSuccessful():
        raise SystemExit(1)
    resources = benchmark(image, manifest, candidate_label=f"parity{revision}")
    (ROOT / f"analysis/domino-parity{revision}-benchmark.json").write_text(json.dumps(resources, indent=2) + "\n")
    report["resource_checks_passed"] = resources["successful"]
    files = sorted(set([Path(__file__), ROOT / "tools/benchmark_domino_parity.py",
        ROOT / "tools/domino_repeat_reference.py", ROOT / "tools/review_domino_reference.py",
        ROOT / "tools/build_domino_parity.py", ROOT / "tools/build_domino_parity2.py",
        ROOT / "tools/build_domino_extended.py", ROOT / "tools/thumb_link.py",
        *ROOT.glob("patch/domino_extended*"), ROOT / "patch/domino_parity_copy.S",
        *ROOT.glob("tests/test_domino_parity*.py"), ROOT / "tests/test_domino_reference_repairs.py",
        *extra_sources]))
    report["sources"] = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    bug_review = repair_class.coverage["reference_bug_review"]
    review_name = "domino-reference-bug-review.json" if revision <= 3 else f"domino-parity{revision}-reference-bug-review.json"
    (ROOT / "analysis" / review_name).write_text(json.dumps(bug_review, indent=2) + "\n")
    if args.package:
        candidate_output.write_bytes(syx)
        candidate_output.with_suffix(".bin").write_bytes(image)
        candidate_output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
        report["candidate_packaged"] = True
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("successful", "tests_run", "device_version_label",
        "image_sha256", "output_syx_sha256", "candidate_packaged", "hardware_verified")}, indent=2))


if __name__ == "__main__":
    main()
