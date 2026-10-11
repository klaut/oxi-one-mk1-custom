"""Full Custom21 acceptance, resource checks and evidence-gated local packaging.

Historical sources and firmware remain unchanged. No device I/O or publishing.
"""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"),str(ROOT/"tests")]
import audit_custom20 as previous
from audit_repository_qa import source_hashes
from build_custom21 import build_custom21, build_from_official, SOURCE, OUTPUT, LABEL, DATE, BASE, sha
from build_domino_patch import build as build_old
from build_unison_candidate import PARENT as UNISON_REFERENCE, PARENT_IMAGE_SHA256 as UNISON_REFERENCE_SHA
from benchmark_custom21 import benchmark
from oxi_syx import Firmware
from test_custom21_transitions import Custom21TransitionTests
from test_custom20_modes import Custom20ModeTests
from test_custom20_mode_patterns import Custom20ModePatternTests

VALIDATION = ROOT/"analysis/custom21-validation.json"
BENCHMARK = ROOT/"analysis/custom21-benchmark.json"
REPOSITORY = ROOT/"analysis/custom21-repository-qa.json"


def package_verified(syx,image,manifest):
    validation = json.loads(VALIDATION.read_text())
    resources = json.loads(BENCHMARK.read_text())
    repository = json.loads(REPOSITORY.read_text())
    current = source_hashes()
    if not (validation["successful"] and validation["resource_checks_passed"]
            and validation["sources_unchanged_during_audit"] and resources["successful"]
            and repository["successful"] and repository["sources_unchanged_during_run"]
            and validation["sources"] == repository["sources"] == current
            and validation["image_sha256"] == resources["image_sha256"] == sha(image)
            and validation["output_syx_sha256"] == sha(syx)):
        raise ValueError("Current integrated, resource and complete repository evidence is required before packaging")
    OUTPUT.write_bytes(syx)
    OUTPUT.with_suffix(".bin").write_bytes(image)
    OUTPUT.with_suffix(".json").write_text(json.dumps(manifest,indent=2)+"\n")
    checksum = OUTPUT.with_suffix(".sha256")
    checksum.write_text(f"{sha(syx)}  {OUTPUT.name}\n")
    validation.update(candidate_packaged=True, repository_tests=repository["tests_run"],
        package_path=str(OUTPUT.relative_to(ROOT)),checksum_path=str(checksum.relative_to(ROOT)))
    VALIDATION.write_text(json.dumps(validation,indent=2)+"\n")
    return validation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-verified",action="store_true",
        help="Package already-passed unchanged evidence, without unnecessarily rerunning it")
    args = parser.parse_args()
    sources = source_hashes()
    parent_syx = SOURCE.read_bytes()
    syx,image,manifest = build_custom21(parent_syx)
    parent = Firmware.parse(parent_syx,"mki").image
    if args.package_verified:
        report = package_verified(syx,image,manifest)
        print(json.dumps({k:report[k] for k in ("successful","release","tests_run","repository_tests",
            "candidate_packaged","image_sha256","output_syx_sha256")},indent=2))
        return
    official = (ROOT/"firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    _,r7,r7_manifest = build_old(official,revision="r7")
    linked = SimpleNamespace(symbols={k:int(v,16) for k,v in manifest["symbols"].items()},
        chunks=[dict(s,data=image[s["address"]-BASE:s["address"]-BASE+s["data"]]) for s in manifest["sections"]])

    def prepare(cls):
        cls.source,cls.syx,cls.image,cls.report = official,syx,image,manifest
        cls.parent_syx,cls.parent,cls.repaired = parent_syx,parent,parent
        cls.linked,cls.r7,cls.manifest = linked,r7,r7_manifest
        cls.custom = (ROOT/"firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT/"firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.coverage = {}

    class Custom21UnisonTests(previous.UnisonCandidateTests):
        test_exact_build_container_and_unchanged_parent_custom12 = None

        def test_original_failure_through_real_worker_and_stop(self):
            # This one inherited check deliberately reproduces the old bug.
            # Custom20 already fixes it; use the actual pinned Opt1 control
            # only here, retaining Custom20 for the other comparisons.
            reference = Firmware.parse(UNISON_REFERENCE.read_bytes(), "mki").image
            self.assertEqual(sha(reference), UNISON_REFERENCE_SHA)
            with patch.object(self, "parent", reference):
                super().test_original_failure_through_real_worker_and_stop()
            self.coverage["original_reproduction_reference"] = {
                "release": "6.0.8-opt.1", "image_sha256": sha(reference),
                "reason": "Custom20 is already repaired; this negative control requires the original faulty image"}

    class Custom21IdentityTests(previous.CustomReleaseTests):
        @classmethod
        def setUpClass(cls):
            cls.source = (ROOT/"firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
            cls.image,cls.coverage = image,{}
            cls.spec = {"label":LABEL,"date":DATE,"app_label":True}

    classes = (previous.DominoLegatoReferenceTests,previous.DominoParityUITests,
        previous.Custom19RegressionTests,previous.Custom19RetainedTests,previous.GateSelectionTests,
        Custom21UnisonTests,previous.SortedVoiceTests)
    mode_classes = (Custom20ModeTests,Custom20ModePatternTests)

    def prepare_modes(cls):
        # The reusable fixture's field names are historical aliases. The
        # actual two binaries/hashes are explicitly recorded in this report.
        cls.images = {"custom19":parent,"custom20":image}
        cls.coverage = {}

    suite = unittest.TestSuite()
    with ExitStack() as stack:
        for cls in classes:
            stack.enter_context(patch.object(cls,"setUpClass",classmethod(prepare)))
            names = unittest.defaultTestLoader.getTestCaseNames(cls)
            if cls is previous.DominoLegatoReferenceTests:
                names = [n for n in names if n not in previous.repairs.REPLACED_COMPARISONS]
            if cls is previous.GateSelectionTests:
                names.remove("test_exact_function_label_isolation_reproducibility_and_model_guards")
            suite.addTests(cls(n) for n in names)
        for cls in mode_classes:
            stack.enter_context(patch.object(cls,"setUpClass",classmethod(prepare_modes)))
            suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Custom21TransitionTests))
        suite.addTests(Custom21IdentityTests(n) for n in previous.IDENTITY_NAMES)
        stack.enter_context(patch.object(previous.Custom19RetainedTests,"builder",staticmethod(build_from_official)))
        stack.enter_context(patch.object(previous.Custom19RetainedTests,"label",LABEL))
        stack.enter_context(patch.object(previous.regressions,"LABEL",LABEL))
        stack.enter_context(patch.object(previous.regressions,"DATE",DATE))
        stack.enter_context(patch.object(previous.voices.VoiceAllocationTests,
            "test_setting_has_three_choices_and_no_pitch_rank_mode",previous.current_voice_menu))
        stack.enter_context(patch.object(previous.voices.VoiceAllocationTests,
            "test_unison_release_anomaly_is_reproduced_separately",previous.repaired_unison_contract))
        stack.enter_context(patch.object(previous.live.DominoLiveKeyboardTests,
            "test_live_voice_stealing_mapping_and_allocation_match_stock",previous.check_repaired_live_policy))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"successful":result.wasSuccessful(),"date":"2026-10-10","release":manifest["release"],
        "tests_run":result.testsRun,"image_sha256":sha(image),"output_syx_sha256":sha(syx),
        "candidate_packaged":False,"installed":False,"hardware_verified":False,"device_io":False,
        "sources":sources,"coverage":{cls.__name__:cls.coverage for cls in
            (*classes,*mode_classes,Custom21TransitionTests,Custom21IdentityTests)},
        "reused_mode_fixture_aliases":{"custom19":{"actual":"Custom20","image_sha256":sha(parent)},
                                     "custom20":{"actual":"Custom21","image_sha256":sha(image)}},
        "historical_assertions":"Same declared Unison/menu contexts as Custom20 acceptance; new exact-input guards and both bug acceptance controls are separate.",
        "failures":[{"test":str(t),"traceback":e} for t,e in result.failures+result.errors],
        "limits":"Bounded native execution with documented peripheral, scan, clock, CRC and storage substitutions. No physical CV/Gate, full interrupt timing, power-cycle, installation or device evidence."}
    VALIDATION.write_text(json.dumps(report,indent=2)+"\n")
    if not result.wasSuccessful(): raise SystemExit(1)
    resources = benchmark(image,manifest,parent)
    BENCHMARK.write_text(json.dumps(resources,indent=2)+"\n")
    report["resource_checks_passed"] = resources["successful"]
    report["sources_unchanged_during_audit"] = source_hashes() == sources
    VALIDATION.write_text(json.dumps(report,indent=2)+"\n")
    if not resources["successful"] or not report["sources_unchanged_during_audit"]: raise SystemExit(1)
    print(json.dumps({k:report[k] for k in ("successful","tests_run","release","image_sha256",
        "output_syx_sha256","candidate_packaged","resource_checks_passed")},indent=2))


if __name__ == "__main__": main()
