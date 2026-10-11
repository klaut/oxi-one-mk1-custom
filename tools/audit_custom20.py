"""Integrated Custom20 acceptance and packaging, strictly without device I/O."""
import argparse
from contextlib import ExitStack
import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"),str(ROOT/"tests")]
from build_custom20 import build_custom20, build_from_official, SOURCE, OUTPUT, LABEL, DATE, BASE, sha
from build_allocation_repair import build_repair, SOURCE_IMAGE_SHA, SOURCE_SYX_SHA
from build_domino_patch import build as build_old
from benchmark_custom20 import benchmark
from test_domino_gate_selection import GateSelectionTests, Custom19RetainedTests, Custom19RegressionTests
from test_domino_legato import DominoLegatoReferenceTests
from test_domino_parity_ui import DominoParityUITests
from test_custom_release import CustomReleaseTests
from test_unison_candidate import UnisonCandidateTests
from test_allocation_repair import AllocationRepairTests
from test_voice_sorted import SortedVoiceTests
from test_unison_regressions import check_repaired_live_policy
from unison_acceptance import RepairMachine
from oxi_syx import Firmware
from probe_unison_release import PREFIX, FINAL_RELEASES
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP
import test_domino_parity_regressions as regressions
import test_domino_reference_repairs as repairs
import test_voice_allocation as voices
import test_domino_live_keyboard as live

VALIDATION = ROOT/"analysis/custom20-validation.json"
BENCHMARK = ROOT/"analysis/custom20-benchmark.json"
IDENTITY_NAMES = ("test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
    "test_actual_version_reply_branch_selects_matching_payload_and_length",
    "test_real_response_encoder_sends_full_label_with_correct_framing")


def source_hashes():
    files = set(json.loads((ROOT/"analysis/custom19-validation.json").read_text())["sources"])
    files.update("patch/"+n for n in ("voice_capacity.c","voice_slots.c","voice_slot_bridges.S",
        "voice_reset.c","voice_sorted.c","voice_sorted_bridges.S","unison_release.S","unison_accounting.S"))
    files.update("tools/"+n for n in ("build_allocation_repair.py","build_voice_sort.py","build_custom20.py",
        "audit_custom20.py","benchmark_custom20.py"))
    files.update(("tests/test_voice_sorted.py","tests/test_allocation_repair.py","tests/test_unison_candidate.py","tests/test_unison_regressions.py"))
    return {n:sha((ROOT/n).read_bytes()) for n in sorted(files)}


def current_voice_menu(test):
    cases = 0
    for image in test.images.values():
        m = RepairMachine(image,1,0)
        m.byte(0x20006e4b,24)
        for initial in range(4):
            for delta in (-10,-1,0,1,10):
                m.byte(0x20000030,initial);m.byte(0x20006e48,initial)
                m.call(0x08016488,delta,128)
                test.assertEqual(m.read(0x20000030,1)[0],min(3,max(0,initial+delta)))
                cases += 1
    test.coverage["setting"] = {"cases":cases,"choices":["LRU","LOW","Unison","SORT"]}


def repaired_unison_contract(test):
    cases = 0
    for image in test.images.values():
        for mode in (1,2):
            for sequence in range(4):
                m = RepairMachine(image,mode,2,sequence=sequence)
                for action,n in PREFIX+tuple(("off",n) for n in FINAL_RELEASES):
                    getattr(m,action)(n)
                    s = m.snapshot()
                    for kind,record in zip(("cv","gate"),s["allocators"]):
                        test.assertEqual(record["active_count"],len(record["active_notes"]))
                        for pitch,active in zip(s[kind+"_notes"],s[kind+"_active"]):
                            if active: test.assertIn(pitch,record["active_notes"])
                test.assertEqual(m.snapshot()["gate_shadow"],0)
                cases += 1
    test.coverage["repaired_unison"] = {"cases":cases,"no_released_pitch_fallback":True}


def sorted_resources(image):
    rows = []
    for mode in (1,2):
        for count in (1,4,8):
            m = RepairMachine(image,mode,3,voices=tuple(range(count)))
            extent = [0xffffffff,0]
            def observe(uc,pc,size,user):
                sp = uc.reg_read(UC_ARM_REG_SP)
                extent[0],extent[1] = min(extent[0],sp),max(extent[1],sp)
            hook = m.uc.hook_add(UC_HOOK_CODE,observe)
            steps = []
            for action,n in [("on",n) for n in (91,88,84,79,76,72,67,64)] + [("off",n) for n in (64,67,72,76,79,84,88,91)]:
                before = m.instructions
                getattr(m,action)(n)
                steps.append(m.instructions-before)
            m.stop_sequence()
            m.uc.hook_del(hook)
            rows.append({"mode":mode,"output_count":count,"max_event_instructions":max(steps),
                         "event_instructions":steps,"peak_stack_bytes":extent[1]-extent[0]})
    return {"workloads":rows,"metric":"Reached instructions and bounded stack depth, not cycles, jitter or CPU use",
            "physical_timing_and_whole_device_stack_margin_verified":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",action="store_true")
    args = parser.parse_args()
    sources = source_hashes()
    parent_syx = SOURCE.read_bytes()
    syx,image,manifest = build_custom20(parent_syx)
    parent = Firmware.parse(parent_syx,"mki").image
    official = (ROOT/"firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    _,r7,r7_manifest = build_old(official,revision="r7")
    _,repaired,_ = build_repair(parent_syx)
    linked = SimpleNamespace(symbols={k:int(v,16) for k,v in manifest["symbols"].items()},
        chunks=[dict(s,data=image[s["address"]-BASE:s["address"]-BASE+s["data"]]) for s in manifest["sections"]])

    def prepare(cls):
        cls.source,cls.syx,cls.image,cls.report = official,syx,image,manifest
        cls.parent_syx,cls.parent,cls.repaired = parent_syx,parent,repaired
        cls.linked,cls.r7,cls.manifest = linked,r7,r7_manifest
        cls.custom = (ROOT/"firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
        cls.mkii = (ROOT/"firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        cls.coverage = {}

    class Custom20UnisonTests(UnisonCandidateTests):
        # Custom20IntegrityTests supplies the new release's complete guards.
        test_exact_build_container_and_unchanged_parent_custom12 = None

    class Custom20IntegrityTests(unittest.TestCase):
        coverage = {}
        def test_exact_source_model_build_bounds_and_retained_domino_sections(self):
            self.assertEqual(sha(parent),SOURCE_IMAGE_SHA)
            self.assertEqual(sha(parent_syx),SOURCE_SYX_SHA)
            self.assertEqual(build_custom20(parent_syx),(syx,image,manifest))
            for wrong in (syx,parent_syx[:-1],Firmware("mkii",parent).encode()):
                with self.assertRaisesRegex(ValueError,"pinned, unmodified Custom19"):
                    build_custom20(wrong)
            self.assertEqual(Firmware.parse(syx,"mki").image,image)
            self.assertEqual(len(image),len(parent))
            self.assertEqual(len(syx),len(parent_syx))
            allowed = [tuple(int(v,16) for v in r) for r in manifest["permitted_allocation_regions"]]
            self.assertTrue(all(any(a <= BASE+i < b for a,b in allowed)
                for i,(x,y) in enumerate(zip(parent,image)) if x!=y))
            self.coverage["build"] = {"reproducible":True,"wrong_input_rejected":True,
                "parent_Custom19_sha256":SOURCE_IMAGE_SHA,"all_existing_Domino_sections_unchanged":True,
                "changed_bytes_from_Custom19":manifest["changed_bytes_from_custom19"],
                "free_bytes":manifest["free_bytes"],"additional_heap_bytes":0}

        def test_compact_capacity_updater_exact_native_state_and_canaries(self):
            old = AllocationRepairTests()
            old.parent,old.image,old.coverage = parent,image,{}
            old.test_capacity_updater_exact_native_state_and_canaries()
            self.coverage.update(old.coverage)

    class Custom20IdentityTests(CustomReleaseTests):
        @classmethod
        def setUpClass(cls):
            cls.source = (ROOT/"firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
            cls.image,cls.coverage = image,{}
            cls.spec = {"label":LABEL,"date":DATE,"app_label":True}

    classes = (DominoLegatoReferenceTests,DominoParityUITests,Custom19RegressionTests,
        Custom19RetainedTests,GateSelectionTests,Custom20UnisonTests,SortedVoiceTests)
    suite = unittest.TestSuite()
    with ExitStack() as stack:
        for cls in classes:
            stack.enter_context(patch.object(cls,"setUpClass",classmethod(prepare)))
            names = unittest.defaultTestLoader.getTestCaseNames(cls)
            if cls is DominoLegatoReferenceTests:
                names = [n for n in names if n not in repairs.REPLACED_COMPARISONS]
            if cls is GateSelectionTests:
                names.remove("test_exact_function_label_isolation_reproducibility_and_model_guards")
            suite.addTests(cls(n) for n in names)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(Custom20IntegrityTests))
        suite.addTests(Custom20IdentityTests(n) for n in IDENTITY_NAMES)
        stack.enter_context(patch.object(Custom19RetainedTests,"builder",staticmethod(build_from_official)))
        stack.enter_context(patch.object(Custom19RetainedTests,"label",LABEL))
        stack.enter_context(patch.object(regressions,"LABEL",LABEL))
        stack.enter_context(patch.object(regressions,"DATE",DATE))
        stack.enter_context(patch.object(voices.VoiceAllocationTests,
            "test_setting_has_three_choices_and_no_pitch_rank_mode",current_voice_menu))
        stack.enter_context(patch.object(voices.VoiceAllocationTests,
            "test_unison_release_anomaly_is_reproduced_separately",repaired_unison_contract))
        stack.enter_context(patch.object(live.DominoLiveKeyboardTests,
            "test_live_voice_stealing_mapping_and_allocation_match_stock",check_repaired_live_policy))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {"successful":result.wasSuccessful(),"date":"2026-10-10","release":manifest["release"],
        "tests_run":result.testsRun,"image_sha256":manifest["image_sha256"],"output_syx_sha256":manifest["output_syx_sha256"],
        "candidate_packaged":False,"installed":False,"hardware_verified":False,"sources":sources,
        "coverage":{cls.__name__:cls.coverage for cls in (*classes,Custom20IntegrityTests,Custom20IdentityTests)},
        "revised_historical_assertions":{
            "three_choice_menu":"Four-choice real editor, renderer table and transitions are now checked",
            "Unison_failure_reproduction":"Historical binaries retain the reproduction; candidate must use held notes and release all outputs",
            "live_stock_comparison":"Attacks, MIDI, LRU/LOW remain exact; Unison held-note correctness replaces the known stale-note result",
            "Custom19_build_only_guard":"Replaced by Custom20 input, round-trip, unchanged-Domino, placement and reproducibility checks"},
        "failures":[{"test":str(t),"traceback":e} for t,e in result.failures+result.errors],
        "limits":"Bounded Thumb execution with documented hardware, clock, pad, OLED, CRC and storage substitutions. No device I/O, installation, physical CV/Gate, power-cycle or full interrupt/transport timing validation."}
    VALIDATION.write_text(json.dumps(report,indent=2)+"\n")
    if not result.wasSuccessful(): raise SystemExit(1)
    resources = benchmark(image,manifest,candidate_label="custom20")
    resources["sorted_allocation"] = sorted_resources(image)
    BENCHMARK.write_text(json.dumps(resources,indent=2)+"\n")
    report["resource_checks_passed"] = resources["successful"]
    report["sources_unchanged_during_audit"] = source_hashes() == sources
    VALIDATION.write_text(json.dumps(report,indent=2)+"\n")
    if not resources["successful"]: raise SystemExit(1)
    if not report["sources_unchanged_during_audit"]:
        raise SystemExit("Source files changed during the audit; candidate was not packaged")
    if args.package:
        OUTPUT.write_bytes(syx)
        OUTPUT.with_suffix(".bin").write_bytes(image)
        OUTPUT.with_suffix(".json").write_text(json.dumps(manifest,indent=2)+"\n")
        report["candidate_packaged"] = True
    VALIDATION.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("successful","tests_run","release","image_sha256",
        "output_syx_sha256","candidate_packaged","installed","hardware_verified")},indent=2))


if __name__ == "__main__": main()
