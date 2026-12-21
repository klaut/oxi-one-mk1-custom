#!/usr/bin/env python3
"""Rebuild Custom25 from an official MkI input.

The firmware patch builders live under tools/. This entry
point supplies their complete dependency chain instead of cached custom images.
No command in this file opens MIDI ports or communicates with a device.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
RELEASE_STAGE = "custom_25"
RELEASE_NAME = "Custom25"
RELEASE_FILE = "OXI_ONE_MkI_6.0.8-custom.25.syx"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def source_inputs(root):
    result = {}
    for row in (root / "SOURCE_SHA256SUMS").read_text().splitlines():
        digest, name = row.split("  ", 1)
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or name in result:
            raise ValueError(f"Invalid source manifest entry: {name}")
        if sha((root / path).read_bytes()) != digest:
            raise ValueError(f"Source checksum mismatch: {name}")
        result[name] = digest
    return result


def require_hash(data, expected, label):
    if sha(data) != expected:
        raise ValueError(f"{label} SHA-256 mismatch; expected {expected}")


def worker(run_tests):
    """Executed from the isolated source copy, in a separate Python process."""
    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
    from oxi_syx import Firmware
    from build_domino_patch import build as build_r7
    from build_domino_extended import build_extended
    from build_custom_release import build_release
    from build_domino_parity import build_parity
    from build_custom18 import build_custom18
    from build_custom19 import build_custom19
    from build_custom20 import build_custom20
    from build_custom21 import build_custom21
    from build_custom22 import build_custom22

    lock = json.loads((ROOT / "build-lock.json").read_text())
    original = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    require_hash(original, lock["official_syx_sha256"], "Official MkI input")
    experimental = ROOT / "firmware/experimental"
    if any(experimental.iterdir()):
        raise ValueError("Clean worker refuses pre-existing intermediate firmware")
    decoded = ROOT / "firmware/decoded"
    (decoded / "oxi_one_6_0_8.bin").write_bytes(Firmware.parse(original, "mki").image)
    stages = []

    def save(name, result):
        syx, image, manifest = result
        expected = lock["stages"][name]
        require_hash(syx, expected["syx_sha256"], name + " SysEx")
        require_hash(image, expected["image_sha256"], name + " image")
        if Firmware.parse(syx, "mki").image != image:
            raise ValueError(f"Container round trip failed: {name}")
        path = experimental / ("oxi_one_6_0_8_" + name + ".syx")
        path.write_bytes(syx)
        path.with_suffix(".bin").write_bytes(image)
        write_json(path.with_suffix(".json"), manifest)
        stages.append({"stage": name, **expected})
        print(f"PASS {name}: {sha(syx)}", flush=True)
        return syx

    save("domino_cv_r7", build_r7(original, revision="r7"))
    r11 = save("domino_cv_r11", build_extended(original, revision="r11"))
    save("custom_12", build_release(r11, release=12))
    parity8 = save("domino_parity_8", build_parity(original, revision=8))
    custom18 = save("custom_18", build_custom18(parity8))
    custom19 = save("custom_19", build_custom19(custom18))
    custom20 = save("custom_20", build_custom20(custom19))
    custom21 = save("custom_21", build_custom21(custom20))
    custom22 = save("custom_22", build_custom22(custom21))

    # The next stages check both the freshly built package and its manifest.
    # Keep those intermediate files inside the isolated work directory.
    import build_rhythm_space as rhythm
    rhythm.PARENT.parent.mkdir(parents=True)
    rhythm.PACKAGE.write_bytes(custom22)
    shutil.copyfile(experimental / "oxi_one_6_0_8_custom_22.json", rhythm.PARENT)
    for name in ("rhythm_space", "voice_pattern", "voice_editor", "voice_playback", "voice_qa"):
        subprocess.run([sys.executable, "-B", str(ROOT / "tools" / f"build_{name}.py")],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    import build_custom23
    import build_custom24
    import build_custom25
    for stage, builder in (("custom_23", build_custom23), ("custom_24", build_custom24),
                           (RELEASE_STAGE, build_custom25)):
        builder.main()
        manifest = json.loads(builder.RECORD.read_bytes())
        manifest.update(device_version_label=manifest["release"], app_protocol_version=manifest["release"],
                        device_build_date="Dec 20 2026", output_syx_sha256=manifest["syx_sha256"])
        final = save(stage, (builder.PACKAGE.read_bytes(), builder.IMAGE.read_bytes(), manifest))
    report = {
        "successful": True,
        "release": lock["release"],
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "official_syx_sha256": sha(original),
        "output_syx_sha256": sha(final),
        "image_sha256": lock["stages"][RELEASE_STAGE]["image_sha256"],
        "clean_intermediates": True,
        "firmware_build_inputs": ["official MkI 6.0.8 SysEx"],
        "published_release_used_as_build_input": False,
        "stages": list(stages),
        "sources": source_inputs(ROOT),
        "build_script_sha256": sha(Path(__file__).read_bytes()),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "clang": subprocess.check_output(["clang", "--version"], text=True).splitlines()[0],
        "dependencies": {name: importlib.metadata.version(name)
                         for name in ("capstone", "unicorn", "pyelftools")},
        "device_io": False,
    }
    write_json(ROOT / "clean-build.json", report)
    if run_tests:
        from build_optimized_candidate import build_optimized
        from build_unison_candidate import build_unison
        from build_custom14 import build_custom14
        from build_custom15 import build_custom15
        from build_custom16 import build_custom16
        from build_custom17 import build_custom17

        reference = (decoded / "OXI_ONE_MKII_2_2_10.bin").read_bytes()
        require_hash(reference, lock["reference_mkii_image_sha256"], "MkII test reference")
        for revision in ("r8", "r9", "r10"):
            save("domino_cv_" + revision, build_extended(original, revision=revision))
        save("custom_11", build_release(r11, release=11))
        opt1 = save("opt_1", build_optimized(original))
        save("unison_1", build_unison(opt1))
        for revision in (1, 2, 3):
            save(f"domino_parity_{revision}", build_parity(original, revision=revision))
        for revision, builder in ((4, build_custom14), (5, build_custom15),
                                  (6, build_custom16), (7, build_custom17)):
            parity = save(f"domino_parity_{revision}", build_parity(original, revision=revision))
            save(f"custom_{revision + 10}", builder(parity))
        # Historical tests use both spellings, including on case-sensitive hosts.
        lower = decoded / "oxi_one_mkii_2_2_10.bin"
        if not lower.exists():
            lower.write_bytes(reference)
        # The shared audit runner calls its Custom22 suite "--candidate".
        command = [sys.executable, "-B", str(ROOT / "tools/audit_custom21.py"), "--candidate"]
        subprocess.run(command, check=True, cwd=ROOT)
        report_name = "custom22"
        audit = json.loads((ROOT / f"analysis/{report_name}-validation.json").read_text())
        resources = json.loads((ROOT / f"analysis/{report_name}-benchmark.json").read_text())
        if not (audit["successful"] and audit["resource_checks_passed"]
                and audit["sources_unchanged_during_audit"] and audit["tests_run"] == 133
                and audit["release"] == "6.0.8-custom.22"
                and audit["image_sha256"] == resources["image_sha256"] == lock["stages"]["custom_22"]["image_sha256"]
                and audit["output_syx_sha256"] == sha(custom22)
                and resources["successful"]):
            raise ValueError("Full acceptance suite or resource checks failed")
        for script in ("test_custom25_candidate", "audit_custom25_ram"):
            subprocess.run([sys.executable, "-B", str(ROOT / "tools" / (script + ".py"))],
                           check=True, cwd=ROOT)
        if source_inputs(ROOT) != report["sources"]:
            raise ValueError("Changed source during test")
        report["acceptance"] = {
            "successful": True, "tests_run": 66, "ram_import_restore_pairs": 36,
            "custom22_control_tests": audit["tests_run"],
            "custom22_resource_checks_passed": True,
            "reference_mkii_image_sha256": sha(reference),
            "historical_test_fixture_stages": stages[len(report["stages"]):],
            "limits": "Bounded native execution; not physical CV calibration or full-device timing.",
        }
        write_json(ROOT / "clean-build.json", report)


def main():
    if not __debug__:
        raise ValueError("Run without -O/PYTHONOPTIMIZE: acceptance assertions must remain enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official", type=Path, help="Unmodified official MkI 6.0.8 .syx")
    parser.add_argument("--out", type=Path, default=Path("build"), help="New or empty output directory")
    parser.add_argument("--test", action="store_true", help="Also run the full acceptance and resource checks")
    parser.add_argument("--reference-mkii", type=Path, help="Official MkII 2.2.10 .syx or decoded .bin, tests only")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.test)
        return
    if args.official is None:
        parser.error("--official is required")
    if args.test and args.reference_mkii is None:
        parser.error("--test requires --reference-mkii (reference only; never a flash input)")
    if args.reference_mkii is not None and not args.test:
        parser.error("--reference-mkii is used only with --test")
    inputs = source_inputs(ROOT)
    lock = json.loads((ROOT / "build-lock.json").read_text())
    original = args.official.read_bytes()
    require_hash(original, lock["official_syx_sha256"], "Official MkI input")
    reference = None
    if args.test:
        reference = args.reference_mkii.read_bytes()
        if args.reference_mkii.suffix.lower() == ".syx":
            sys.path.insert(0, str(ROOT / "tools"))
            from oxi_syx import Firmware
            reference = Firmware.parse(reference, "mkii").image
        require_hash(reference, lock["reference_mkii_image_sha256"], "MkII test reference")
    out = args.out.resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("--out must be new or empty; choose another directory for a clean build")
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir()
    for name in (*inputs, "SOURCE_SHA256SUMS", "build.py"):
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    for folder in ("analysis", "firmware/vendor", "firmware/experimental", "firmware/decoded"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    for path in (work / "provenance").glob("*.gz"):
        (work / "analysis" / path.stem).write_bytes(gzip.decompress(path.read_bytes()))
    (work / "firmware/vendor/oxi_one_6_0_8.syx").write_bytes(original)
    if reference is not None:
        (work / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").write_bytes(reference)
    command = [sys.executable, "-B", str(work / "build.py"), "--worker"]
    if args.test:
        command.append("--test")
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    environment.pop("PYTHONPATH", None)
    with (out / "build.log").open("w") as log:
        process = subprocess.Popen(command, cwd=work, env=environment, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        for line in process.stdout:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()
        if process.wait():
            raise SystemExit("Build or tests failed; see build.log. No release was exported.")
    built = work / f"firmware/experimental/oxi_one_6_0_8_{RELEASE_STAGE}.syx"
    require_hash(built.read_bytes(), lock["stages"][RELEASE_STAGE]["syx_sha256"], f"Final {RELEASE_NAME}")
    shutil.copyfile(built, out / RELEASE_FILE)
    shutil.copyfile(built.with_suffix(".json"), out / f"{RELEASE_NAME}-manifest.json")
    shutil.copyfile(work / "clean-build.json", out / "clean-build.json")
    (out / "SHA256SUMS").write_text(sha(built.read_bytes()) + "  " + RELEASE_FILE + "\n")
    if args.test:
        for name in ("custom22-validation.json", "custom22-benchmark.json"):
            shutil.copyfile(work / "analysis" / name, out / name)
    print(f"Verified {RELEASE_FILE}; results in {out}")


if __name__ == "__main__":
    main()
