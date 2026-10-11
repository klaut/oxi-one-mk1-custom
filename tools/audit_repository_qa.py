"""Run every distinct repository test on its own declared firmware revision.

Discovery imports the same TestCase classes from many modules. Identical IDs
are run once; inherited tests in distinct classes remain distinct. Explicit
release contexts bind inherited checks to their intended input. The historical
Opt1 artifact check links only its recorded firmware aliases. Every assertion
and historical source stays unchanged.
Independent classes run in separate processes; no device I/O is initiated.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
import hashlib
import io
import json
import multiprocessing
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
IDENTITY_TEST = "test_domino_gate_selection.Custom19RegressionTests.test_identity_menu_and_version_reply_fit_existing_buffers"
GATE_MENU_TEST = "test_domino_gate_selection.GateSelectionMenuTests.test_held_pad_and_encoder_edit_correct_note_or_rhythm_field"
GATE_EXTENDED_TEST = "test_domino_gate_selection.GateSelectionExtendedUITests.test_compact_base_editors_preserve_boundary_values_and_encoder_resets"
OPT1_ARTIFACT_TEST = "test_firmware_optimization.FirmwareOptimizationTests.test_build_artifacts_and_audited_contiguous_space"
LATER_ALIASES = {"firmware_0x0802A0C1": 0x0802A0C1, "firmware_0x08047979": 0x08047979}


def fixture_context():
    return {
        IDENTITY_TEST: {"label": "6.0.8-custom.19", "date": "Oct 10 2026",
            "reason": "Inherited parity expectation is bound to the declared Custom19 input, exactly as in audit_custom19.py",
            "original_wrong_label_failure_retained": "tmp/custom20-discovery-identity-control.log"},
        GATE_MENU_TEST: {"input": "Custom19", "instance_field": "images",
            "reason": "Custom19 Gate override; inherited standalone setup supplies official/r2. Other methods keep their historical inputs."},
        GATE_EXTENDED_TEST: {"input": "Custom19", "instance_field": "image",
            "reason": "Custom19 Gate override; inherited standalone setup supplies the old extended candidate. Other methods keep their historical inputs."},
        OPT1_ARTIFACT_TEST: {"input": "Opt1 with its archived external-symbol profile",
            "excluded_later_aliases": {k: hex(v) for k, v in LATER_ALIASES.items()},
            "reason": "Later header additions are unused by Opt1. Rebuild with its historical aliases; require identical binary, all other metadata and the complete archived manifest."}}


def historical_opt1_fixture(test):
    import build_domino_extended as linker
    from build_optimized_candidate import build_optimized, OUTPUT
    archived = json.loads(OUTPUT.with_suffix(".json").read_text())
    original = linker.firmware_symbols
    current = original()
    historical = {k: int(v, 16) for k, v in archived["symbols"].items() if k.startswith("firmware_")}
    if {k: v for k, v in current.items() if k not in historical} != LATER_ALIASES:
        raise ValueError("Unexpected change to Opt1's historical firmware aliases")
    if any(current.get(k) != v for k, v in historical.items()):
        raise ValueError("An Opt1 firmware alias changed or disappeared")
    with patch.object(linker, "firmware_symbols", return_value=historical):
        syx, image, report = build_optimized(test.source)
    if syx != test.syx or image != test.image:
        raise ValueError("Historical alias profile changed executable bytes")
    expanded = dict(report, symbols=dict(report["symbols"], **{k: hex(v) for k, v in LATER_ALIASES.items()}))
    if expanded != test.report or report != archived:
        raise ValueError("Opt1 differs beyond the two unused later linker aliases")
    return syx, image, report


def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed_ids = []
        self.completed_ids = []

    def startTest(self, test):
        self.context = ExitStack()
        if test.id() == IDENTITY_TEST:
            import test_domino_parity_regressions as inherited
            from build_custom19 import LABEL, DATE
            self.context.enter_context(patch.object(inherited, "LABEL", LABEL))
            self.context.enter_context(patch.object(inherited, "DATE", DATE))
        elif test.id() in (GATE_MENU_TEST, GATE_EXTENDED_TEST):
            candidate = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_19.bin").read_bytes()
            if hashlib.sha256(candidate).hexdigest() != "ec0d2a63fba4dfa8d3b17450b9357f348b20dfbc338169cb54bc5a07ba409cb5":
                raise ValueError("Custom19 Gate fixture changed")
            field, value = ("images", {"custom19": candidate}) if test.id() == GATE_MENU_TEST else ("image", candidate)
            self.context.enter_context(patch.object(test, field, value, create=True))
        elif test.id() == OPT1_ARTIFACT_TEST:
            for field, value in zip(("syx", "image", "report"), historical_opt1_fixture(test)):
                self.context.enter_context(patch.object(test, field, value, create=True))
        super().startTest(test)

    def stopTest(self, test):
        self.completed_ids.append(test.id())
        self.context.close()
        super().stopTest(test)

    def addSuccess(self, test):
        self.passed_ids.append(test.id())
        super().addSuccess(test)


def run_class(ids):
    start = time.monotonic()
    output = io.StringIO()
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in ids)
    result = unittest.TextTestRunner(stream=output, verbosity=2, resultclass=RecordedResult).run(suite)
    return {"class": ids[0].rsplit(".", 1)[0], "successful": result.wasSuccessful(),
        "planned_ids": ids, "completed_ids": result.completed_ids, "passed_ids": result.passed_ids,
        "tests_run": result.testsRun, "duration_seconds": round(time.monotonic() - start, 3),
        "failures": [{"test": str(t), "traceback": e} for t, e in result.failures + result.errors],
        "skipped": [(str(t), reason) for t, reason in result.skipped],
        "expected_failures": [(str(t), error) for t, error in result.expectedFailures],
        "unexpected_successes": [str(t) for t in result.unexpectedSuccesses], "log": output.getvalue()}


def source_hashes():
    files = []
    for folder in ("tools", "tests", "patch"):
        files += [p for p in (ROOT / folder).rglob("*") if p.is_file() and p.suffix in (".py", ".c", ".S", ".h")]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--output", type=Path, default=ROOT / "analysis/custom20-repository-qa.json")
    args = parser.parse_args()
    discovered = list(flatten(unittest.defaultTestLoader.discover(str(ROOT / "tests"))))
    unique = {test.id(): test for test in discovered}
    groups = {}
    for name in sorted(unique):
        groups.setdefault(name.rsplit(".", 1)[0], []).append(name)
    sources = source_hashes()
    started = time.monotonic()
    progress = args.output.with_suffix(".progress.jsonl")
    log = args.output.with_suffix(".log")
    results = []
    print(f"Discovered {len(discovered)} entries: {len(unique)} distinct tests in {len(groups)} classes; {args.jobs} workers", flush=True)
    with progress.open("w") as journal, log.open("w") as details:
        with ProcessPoolExecutor(max_workers=args.jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = {pool.submit(run_class, ids): name for name, ids in groups.items()}
            for future in as_completed(futures):
                item = future.result()
                details.write(item.pop("log"))
                details.flush()
                journal.write(json.dumps(item) + "\n")
                journal.flush()
                results.append(item)
                completed = sum(r["tests_run"] for r in results)
                print(f"{'PASS' if item['successful'] else 'FAIL'} {item['class']}: {item['tests_run']} tests; {completed}/{len(unique)} complete", flush=True)
    unchanged = sources == source_hashes()
    report = {"successful": unchanged and all(r["successful"] for r in results) and
              sum(r["tests_run"] for r in results) == len(unique),
        "device_io": False, "discovered_entries": len(discovered), "tests_run": sum(r["tests_run"] for r in results),
        "duplicate_imports_removed": len(discovered) - len(unique), "distinct_test_ids": sorted(unique),
        "duration_seconds": round(time.monotonic() - started, 3), "workers": args.jobs,
        "sources_unchanged_during_run": unchanged, "sources": sources,
        "fixture_context": fixture_context(),
        "scope": "Every distinct repository test on its own pinned firmware. Custom20-specific acceptance is reported separately; historical passes do not become Custom20 hardware evidence.",
        "classes": sorted(results, key=lambda r: r["class"])}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("successful", "tests_run", "duplicate_imports_removed", "duration_seconds", "sources_unchanged_during_run")}), flush=True)
    raise SystemExit(not report["successful"])


if __name__ == "__main__":
    main()
