"""Replace only Custom18's Gate selector and release label, without device I/O.

Historical builders and firmware remain untouched. Packaging is performed by
audit_custom19.py only after the candidate passes the integrated audit.
"""
import hashlib
import json
from pathlib import Path

from build_custom_release import BASE, LABEL_ADDRESS, LABEL_CAPACITY
from oxi_syx import Firmware
from thumb_link import compile_thumb, link

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_18.syx"
OUTPUT = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_19.syx"
SOURCE_SYX_SHA = "1f07e5b3802df5cf32a7beccd7f66011fd96941e51620c248e917154bc0394b1"
SOURCE_IMAGE_SHA = "e2234053fef30fda00e3f54a8c660b7ddc907320a6f8717d41111c27665fca31"
SOURCE_GATE_SHA = "138091ba095c72e9f402ac17b13994a14e36ce3e3206783fa2435e7d2b550429"
GATE_ADDRESS, GATE_CAPACITY = 0x0807836E, 44
SOURCE_LABEL, LABEL = b"6.0.8-custom.18\0", b"6.0.8-custom.19\0"
DATE = b"Oct 10 2026\0"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build_custom19(original):
    if sha(original) != SOURCE_SYX_SHA:
        raise ValueError("Custom19 requires the exact tested MkI Custom18 package")
    source = Firmware.parse(original, "mki").image
    if sha(source) != SOURCE_IMAGE_SHA:
        raise ValueError("Decoded Custom18 image hash changed")
    manifest = json.loads(SOURCE.with_suffix(".json").read_text())
    if (manifest["image_sha256"] != SOURCE_IMAGE_SHA
            or manifest["output_syx_sha256"] != SOURCE_SYX_SHA
            or int(manifest["symbols"]["domino_gate_edit"], 16) & ~1 != GATE_ADDRESS):
        raise ValueError("Custom18 manifest does not describe the pinned image")
    sections = [s for s in manifest["sections"] if s["section"] == ".text.domino_gate_edit"]
    if len(sections) != 1 or sections[0]["address"] != GATE_ADDRESS or sections[0]["data"] != GATE_CAPACITY:
        raise ValueError("The existing Gate function's allocation changed")
    lo, hi = GATE_ADDRESS-BASE, GATE_ADDRESS-BASE+GATE_CAPACITY
    if sha(source[lo:hi]) != SOURCE_GATE_SHA:
        raise ValueError("The exact Custom18 Gate instructions are required")
    label_lo = LABEL_ADDRESS-BASE
    if source[label_lo:label_lo+LABEL_CAPACITY] != SOURCE_LABEL.ljust(LABEL_CAPACITY, b"\0"):
        raise ValueError("Unexpected source label slot")
    if len(LABEL) != len(SOURCE_LABEL) or len(LABEL) > LABEL_CAPACITY:
        raise ValueError("Reply length and fixed identity buffer must remain unchanged")
    # Keep every source supporting the previous candidate reproducible.
    checked = {}
    for name in ("domino-parity8-validation.json", "custom-18-label-validation.json"):
        evidence = json.loads((ROOT / "analysis" / name).read_text())
        if not evidence["successful"] or not evidence["candidate_packaged"]:
            raise ValueError(f"Missing source acceptance: {name}")
        if name.startswith("custom-") and (evidence["image_sha256"] != SOURCE_IMAGE_SHA
                or evidence["output_syx_sha256"] != SOURCE_SYX_SHA):
            raise ValueError("Custom18 identity evidence belongs to another image")
        for path, digest in evidence["sources"].items():
            if sha((ROOT / path).read_bytes()) != digest:
                raise ValueError(f"Historical audited source changed: {path}")
            checked[path] = digest
    assembly = ROOT / "patch/domino_gate_selection.S"
    linked = link([(assembly.name, compile_thumb(assembly))],
                  [(GATE_ADDRESS, GATE_ADDRESS+GATE_CAPACITY)],
                  externals={"firmware_0x08038B91": 0x08038B91,
                             "firmware_0x08041531": 0x08041531})
    if (len(linked.chunks) != 1 or linked.chunks[0]["address"] != GATE_ADDRESS
            or len(linked.chunks[0]["data"]) != GATE_CAPACITY
            or linked.symbols["domino_gate_edit"] & ~1 != GATE_ADDRESS
            or linked.free_ranges):
        raise ValueError("Replacement must fit the same exact 44-byte allocation")
    image = bytearray(source)
    image[lo:hi] = linked.chunks[0]["data"]
    image[label_lo:label_lo+LABEL_CAPACITY] = LABEL.ljust(LABEL_CAPACITY, b"\0")
    image = bytes(image)
    allowed = ((GATE_ADDRESS, GATE_ADDRESS+GATE_CAPACITY),
               (LABEL_ADDRESS, LABEL_ADDRESS+LABEL_CAPACITY))
    changed = [BASE+i for i, (a, b) in enumerate(zip(source, image)) if a != b]
    if not all(any(a <= address < b for a, b in allowed) for address in changed):
        raise ValueError("Unexpected change outside Gate selection and version label")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("MkI container size or round trip changed")
    official = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
    if sha(official) != manifest["official_source_syx_sha256"]:
        raise ValueError("Official source hash changed")
    baseline = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_12.bin").read_bytes()
    if sha(baseline) != manifest["comparison_image_sha256"]:
        raise ValueError("Custom12 comparison image changed")
    manifest["previous_identity_promotion"] = manifest.pop("identity_promotion")
    sections[0]["object"] = assembly.name
    manifest.update({
        "status": "offline Custom19 candidate; physical selection retest pending",
        "release": "6.0.8-custom.19", "revision": "custom19",
        "source_revision": "Custom18; Gate selection correction only",
        "device_version_label": LABEL.rstrip(b"\0").decode(),
        "app_protocol_version": LABEL.rstrip(b"\0").decode(),
        "input_syx_sha256": SOURCE_SYX_SHA, "input_image_sha256": SOURCE_IMAGE_SHA,
        "image_sha256": sha(image), "output_syx_sha256": sha(syx),
        "changed_image_bytes": sum(a != b for a, b in zip(Firmware.parse(official, "mki").image, image)),
        "changed_bytes_from_custom12": sum(a != b for a, b in zip(baseline, image)),
        "scope": manifest["scope"] + "; slow Gate turns select 99, TIE and LEG in both directions",
        "gate_selection_repair": {
            "source_release": "6.0.8-custom.18", "function_address": hex(GATE_ADDRESS),
            "function_bytes": GATE_CAPACITY, "additional_code_bytes": 0,
            "additional_stack_bytes": 0, "additional_RAM_bytes": 0,
            "numeric_gate_native_acceleration_retained": True,
            "special_values_one_state_per_nonzero_decoded_event": True,
            "native_undo_capture_retained": True,
            "changed_image_bytes": len(changed), "changed_addresses": list(map(hex, changed)),
            "allowed_regions": [[hex(a), hex(b)] for a, b in allowed],
            "all_other_image_bytes_identical": True,
            "historical_source_hashes_verified": checked,
            "assembly_sha256": sha(assembly.read_bytes()),
            "validation": "analysis/custom19-validation.json",
            "hardware_verified": False,
        },
    })
    return syx, image, manifest


def build_from_official(original):
    """Adapter for retained suites, which also rebuild earlier official-derived releases."""
    manifest = json.loads(SOURCE.with_suffix(".json").read_text())
    if sha(original) != manifest["official_source_syx_sha256"]:
        raise ValueError("The integrated audit requires the exact official MkI source")
    return build_custom19(SOURCE.read_bytes())
