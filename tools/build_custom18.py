"""Give the exact tested Domino Parity8 candidate its Custom18 release identity.

Only the existing version string and its USB reply length change. Reuse the
bounded identity checks before packaging. No device or distribution access.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

from build_custom_release import (BASE, LABEL_ADDRESS, LABEL_CAPACITY,
    DISPLAY_POINTER, PROTOCOL_POINTER, PROTOCOL_LENGTH, DATE_ADDRESS)
from oxi_syx import Firmware

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_8.syx"
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_18.syx"
SOURCE_SYX_SHA = "5adb26394e5401896e24cac2150cd8adaefc3ba5e40e29981f21bd55d8692454"
SOURCE_IMAGE_SHA = "39a60d1bfff091cf9a5aad16597df24c5f368034f346badb3e9f776b46a060d2"
SOURCE_LABEL = b"6.0.8-parity.8\0"
LABEL = b"6.0.8-custom.18\0"
DATE = b"Oct 10 2026\0"
VALIDATION = ROOT / "analysis/custom-18-label-validation.json"


def build_custom18(original):
    if hashlib.sha256(original).hexdigest() != SOURCE_SYX_SHA:
        raise ValueError("Custom18 requires the exact tested MkI Parity8 package")
    source = Firmware.parse(original, "mki").image
    if hashlib.sha256(source).hexdigest() != SOURCE_IMAGE_SHA:
        raise ValueError("Decoded Parity8 hash changed")
    manifest = json.loads(SOURCE.with_suffix(".json").read_text())
    validation = json.loads((ROOT / "analysis/domino-parity8-validation.json").read_text())
    for report in (manifest, validation):
        if report["image_sha256"] != SOURCE_IMAGE_SHA or report["output_syx_sha256"] != SOURCE_SYX_SHA:
            raise ValueError("Parity8 evidence belongs to a different image")
    if not all(validation.get(key) for key in ("successful", "resource_checks_passed", "candidate_packaged")):
        raise ValueError("The source candidate lacks completed offline acceptance")
    for name, expected in validation["sources"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Audited source changed after validation: {name}")
    clock = validation["coverage"]["DominoLegatoTests"]["start_clock_and_complete_cycles"]
    if (not clock.get("successful") or clock.get("image_sha256") != SOURCE_IMAGE_SHA
            or clock.get("output_syx_sha256") != SOURCE_SYX_SHA):
        raise ValueError("The exact candidate lacks first-clock and complete-cycle acceptance")
    checks = validation["coverage"]["DominoLegatoTests"]
    if (checks["legato_chord_transitions"]["cases"] != 192
            or not checks["legato_chord_transitions"]["shared_pitch_multiplicity_transferred"]
            or not checks["legato_editor_reachability"]["gate_101_was_selected_not_injected"]
            or len(checks["legato_editor_reachability"]["cases"]) != 4
            or len(checks["legato_initial_repeat_ownership"]) != 16
            or len(checks["legato_native_output_worker"]) != 12
            or checks["legato_routing"]["cases"] != 120
            or len(checks["corrected_batch_B_native_cases"]) != 7
            or checks["legato_scanned_edit_undo"]["restorations"] != 40
            or not checks["legato_copy_equivalence"]["successful"]
            or checks["legato_copy_equivalence"]["cases"] != 448
            or not checks["custom17_source_unchanged"]):
        raise ValueError("The candidate lacks complete-chord LEG and storage acceptance")
    edited = checks["native_ui_tempo_edit_playback"]
    guards = checks["explicit_transfer_controls"]
    if (edited.get("candidate_cases") != 12 or not edited.get("model_disagreement_retained")
            or edited.get("custom16_hardware_pass") is not False
            or not guards.get("ARPE_never_disabled")
            or not guards.get("removed_URS_guard_queues_unwanted_IRQ")
            or not guards.get("candidate_transfers_with_UDIS_initially_set")):
        raise ValueError("The candidate lacks the explicit-transfer and native tempo-edit checks")
    if len(LABEL) > LABEL_CAPACITY or len(b"SW: " + LABEL) > 20:
        raise ValueError("Custom18 identity exceeds a fixed firmware buffer")
    if source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] != SOURCE_LABEL.ljust(LABEL_CAPACITY, b"\0"):
        raise ValueError("Unexpected source label slot")
    if source[PROTOCOL_LENGTH - BASE:PROTOCOL_LENGTH - BASE + 2] != bytes((len(SOURCE_LABEL), 0x23)):
        raise ValueError("Unexpected source reply-length instruction")
    if source[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(DATE)] != DATE:
        raise ValueError("Unexpected source date")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        if struct.unpack_from("<I", source, address - BASE)[0] != LABEL_ADDRESS:
            raise ValueError("Unexpected source identity pointer")
    image = bytearray(source)
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    image[PROTOCOL_LENGTH - BASE] = len(LABEL)
    image = bytes(image)
    allowed = ((LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY),
               (PROTOCOL_LENGTH, PROTOCOL_LENGTH + 1))
    changed = [BASE + i for i, (a, b) in enumerate(zip(source, image)) if a != b]
    if not changed or not all(any(a <= address < b for a, b in allowed) for address in changed):
        raise ValueError("Unexpected change outside release label and reply length")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("MkI container size or round trip changed")
    official = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    if hashlib.sha256(official).hexdigest() != manifest["input_syx_sha256"]:
        raise ValueError("Official base hash changed")
    baseline = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
    if hashlib.sha256(baseline).hexdigest() != manifest["comparison_image_sha256"]:
        raise ValueError("Custom12 baseline hash changed")
    manifest.update({
        "status": "offline Custom18 candidate; not installed or hardware validated",
        "release": "6.0.8-custom.18", "revision": "custom18",
        "source_revision": "Domino Parity8; continues the Custom12 feature set",
        "device_version_label": LABEL.rstrip(b"\0").decode(),
        "app_protocol_version": LABEL.rstrip(b"\0").decode(),
        "official_source_syx_sha256": manifest["input_syx_sha256"],
        "input_syx_sha256": SOURCE_SYX_SHA, "input_image_sha256": SOURCE_IMAGE_SHA,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "changed_image_bytes": sum(a != b for a, b in zip(Firmware.parse(official, "mki").image, image)),
        "changed_bytes_from_custom12": sum(a != b for a, b in zip(baseline, image)),
        "identity_promotion": {
            "previous_internal_name": "6.0.8-parity.8", "changed_bytes": len(changed),
            "changed_addresses": [hex(address) for address in changed],
            "allowed_regions": [[hex(a), hex(b)] for a, b in allowed],
            "all_other_image_bytes_identical": True,
            "musical_validation": "analysis/domino-parity8-validation.json",
            "musical_validation_tests": validation["tests_run"],
            "start_clock_validation": "analysis/domino-parity8-validation.json",
            "start_clock_coverage_key": "DominoLegatoTests/start_clock_and_complete_cycles",
            "identity_validation": "analysis/custom-18-label-validation.json",
            "native_tempo_edit_coverage_key": "DominoLegatoTests/native_ui_tempo_edit_playback",
            "previous_custom16_hardware_failure_retained": True,
            "legato_coverage_key": "DominoLegatoTests",
            "audited_source_hashes_verified": True,
        },
    })
    return syx, image, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    syx, image, manifest = build_custom18(SOURCE.read_bytes())
    sys.path.insert(0, str(ROOT / "tests"))
    from test_custom_release import CustomReleaseTests
    check = CustomReleaseTests()
    check.source = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
    check.image, check.coverage = image, {}
    check.spec = {"label": LABEL, "date": DATE, "app_label": True}
    names = ("test_real_menu_formatting_scroll_bounds_and_adjacent_buffers",
             "test_actual_version_reply_branch_selects_matching_payload_and_length",
             "test_real_response_encoder_sends_full_label_with_correct_framing")
    for name in names:
        getattr(check, name)()
    # Refuse another model, a modified payload, or relabeling a finished release.
    modified = bytearray(SOURCE.read_bytes())
    modified[100] ^= 1
    for wrong in (bytes(modified), Firmware("mkii", image).encode(), syx):
        try:
            build_custom18(wrong)
        except ValueError:
            pass
        else:
            raise AssertionError("An invalid relabeling input was accepted")
    report = {"successful": True, "release": "6.0.8-custom.18", "date": "2026-10-10",
        "image_sha256": manifest["image_sha256"], "output_syx_sha256": manifest["output_syx_sha256"],
        "identity_checks": len(names), "checks": list(names), "coverage": check.coverage,
        "identity_promotion": manifest["identity_promotion"], "wrong_input_guards_passed": True,
        "candidate_packaged": args.package, "installed": False, "hardware_verified": False,
        "limits": "Musical validation inherited by complete byte equality outside version identity; The linked Parity8 audit records the executed musical tests. Custom18 menu/USB reply checks execute bounded instructions. No device installation, physical display, USB transfer or hardware verification."}
    files = (Path(__file__), ROOT / "tools/build_custom_release.py", ROOT / "tools/oxi_syx.py",
             ROOT / "tools/firmware_machine.py", ROOT / "tests/test_custom_release.py")
    report["sources"] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if args.package:
        OUTPUT.write_bytes(syx)
        OUTPUT.with_suffix(".bin").write_bytes(image)
        OUTPUT.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
    VALIDATION.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("successful", "release", "identity_checks",
        "image_sha256", "output_syx_sha256", "candidate_packaged", "hardware_verified")}, indent=2))


if __name__ == "__main__":
    main()
