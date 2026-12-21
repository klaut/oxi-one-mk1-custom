"""Check the supplied Custom24 package and reports without vendor files or MIDI."""
import gzip
import json
from pathlib import Path
import unittest

import build
from tools.oxi_syx import Firmware

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "validation"


def report(name):
    data = (REPORTS / name).read_bytes()
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = json.loads((ROOT / "build-lock.json").read_bytes())
        cls.release = cls.lock["release"]
        cls.expected = cls.lock["stages"][build.RELEASE_STAGE]
        cls.name = f"OXI_ONE_MkI_{cls.release}.syx"
        cls.package = (ROOT / cls.name).read_bytes()
        cls.manifest = report(f"{build.RELEASE_NAME}-manifest.json")

    def test_download_and_checksum_match_default_build(self):
        self.assertEqual(self.release, "6.0.8-custom.24")
        self.assertEqual(build.RELEASE_FILE, self.name)
        self.assertEqual(build.sha(self.package), self.expected["syx_sha256"])
        self.assertEqual((ROOT / "SHA256SUMS").read_text(),
                         f"{build.sha(self.package)}  {self.name}\n")
        self.assertIn(f"]({self.name})", (ROOT / "README.md").read_text())

    def test_mki_container_label_and_date(self):
        image = Firmware.parse(self.package, "mki").image
        self.assertEqual(Firmware("mki", image).encode(), self.package)
        self.assertEqual(build.sha(image), self.expected["image_sha256"])
        self.assertEqual(len(self.package), self.manifest["syx_bytes"])
        self.assertEqual(len(image), self.manifest["image_bytes"])
        self.assertEqual(self.manifest["device_version_label"], self.release)
        self.assertEqual(self.manifest["app_protocol_version"], self.release)
        self.assertIn(self.release.encode() + b"\0", image)
        self.assertIn(self.manifest["device_build_date"].encode() + b"\0", image)

    def test_clean_build_matches_supplied_sources_and_all_stages(self):
        clean = report("clean-build.json")
        self.assertEqual(clean["sources"], build.source_inputs(ROOT))
        self.assertEqual(clean["build_script_sha256"], build.sha((ROOT / "build.py").read_bytes()))
        self.assertTrue(clean["clean_intermediates"])
        self.assertFalse(clean["published_release_used_as_build_input"])
        self.assertEqual(clean["official_syx_sha256"], self.lock["official_syx_sha256"])
        self.assertEqual(clean["stages"][-1]["stage"], build.RELEASE_STAGE)
        controls = clean["acceptance"]["historical_test_fixture_stages"]
        stages = clean["stages"] + controls
        self.assertCountEqual([s["stage"] for s in stages], self.lock["stages"])
        for stage in stages:
            name = stage["stage"]
            self.assertEqual(stage, {"stage": name, **self.lock["stages"][name]})

    def test_reports_belong_to_the_download(self):
        audit = report("custom22-validation.json.gz")
        for record in (self.manifest, report("clean-build.json"),
                       report("verification.json"), report("device-checks.json")):
            self.assertEqual(record["release"], self.release)
            self.assertEqual(record["output_syx_sha256"], self.expected["syx_sha256"])
            self.assertEqual(record["image_sha256"], self.expected["image_sha256"])
        current = report("clean-build.json")["acceptance"]
        self.assertTrue(current["successful"])
        self.assertEqual(current["tests_run"], 60)
        self.assertEqual(current["ram_import_restore_pairs"], 36)
        self.assertEqual(len(report("ram-import.json")["cases"]), 36)
        self.assertEqual(report("ram-import.json")["syx_sha256"], self.expected["syx_sha256"])
        device = report("device-checks.json")
        self.assertEqual(device["four_parts"]["matched_events"], 392)
        self.assertEqual(device["cold_restart"]["matching_blocks"], 5)
        self.assertTrue(device["stop_silent"])
        # Historical resource results apply to the previous release only.
        control = self.lock["stages"]["custom_22"]
        self.assertEqual(audit["output_syx_sha256"], control["syx_sha256"])
        self.assertEqual(audit["image_sha256"], control["image_sha256"])
        self.assertTrue(audit["successful"] and audit["sources_unchanged_during_audit"])
        self.assertTrue(audit["resource_checks_passed"])
        self.assertEqual(audit["tests_run"], 133)
        self.assertEqual(audit["failures"], [])
        resources = report("custom22-benchmark.json.gz")
        self.assertTrue(resources["successful"])
        self.assertEqual(resources["image_sha256"], control["image_sha256"])
        comparison = report("custom22/comparison.json")
        self.assertEqual(comparison["images"]["custom_22"], control["image_sha256"])
        self.assertEqual(comparison["shared_harmonizer_checks_per_image"], 1080)
        self.assertEqual(len(comparison["first_clock_attacks_equal"]), 30)

    def test_verification_record_matches_files(self):
        summary = report("verification.json")
        self.assertTrue(summary["successful"])
        self.assertEqual(summary["source_manifest_sha256"],
                         build.sha((ROOT / "SOURCE_SHA256SUMS").read_bytes()))
        self.assertEqual(report("entrypoint-checks.json")["test_source_sha256"],
                         build.sha((ROOT / "test_build_entrypoint.py").read_bytes()))
        self.assertEqual(summary["build_script_sha256"], build.sha((ROOT / "build.py").read_bytes()))
        self.assertEqual(summary["test_sources"], {
            name: build.sha((ROOT / name).read_bytes())
            for name in ("test_release.py", "test_live_allocation.py", "test_voices_example.py")
        })
        self.assertCountEqual(summary["reports_sha256"], [
            "clean-build.json", "Custom24-manifest.json", "build.log", "Custom22-manifest.json",
            "ram-import.json", "device-checks.json",
            "custom22-validation.json.gz", "custom22-benchmark.json.gz",
            "entrypoint-checks.json", "custom22/compare.py",
            "custom22/comparison.json", "custom22/stop-comparison.json",
        ])
        for name, digest in summary["reports_sha256"].items():
            with self.subTest(report=name):
                self.assertEqual(build.sha((REPORTS / name).read_bytes()), digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
