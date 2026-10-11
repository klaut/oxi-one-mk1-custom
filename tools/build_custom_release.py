"""Add release identity to the exact tested MkI r11 image, offline.

Custom 11 changes only the on-device label. Custom 12 also updates the displayed
build date and the software-version reply, including its transmitted length.
Historical r11 and Custom 11 firmware remain reproducible and are preserved.
Build artifacts always go to firmware/experimental. --stage-release also
refreshes the firmware and checksum in the existing distribution repository.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from oxi_syx import Firmware, CHUNK_SIZE

ROOT = Path(__file__).resolve().parents[1]
RELEASE_DIRECTORY = ROOT / "distribution/oxi-one-mk1-custom"
CURRENT_RELEASE = 12
BASE = 0x08004000
INPUT_SYX_SHA256 = "3e291241ab5d1aa4914a8240e0021054e998a10eaedd64d54cebb15750b3d2c2"
INPUT_IMAGE_SHA256 = "d05aba23d33b855135a9552603a26101b19ddc00fb1b49fc7be8fbb728cf9882"
ORIGINAL_DATE = b"Sep 29 2026\0"
RELEASES = {
    11: {"label": b"6.0.8 Custom 11\0", "date": ORIGINAL_DATE, "app_label": False},
    12: {"label": b"6.0.8-custom.12\0", "date": b"Oct 04 2026\0", "app_label": True},
}
LABEL_ADDRESS = 0x0800F800
LABEL_CAPACITY = 16
DISPLAY_POINTER = 0x0801688C
ORIGINAL_VERSION = 0x08068BF0
PROTOCOL_POINTER = 0x08054C98
PROTOCOL_LENGTH = 0x08054A4A  # movs r3, #6; length including NUL passed on stack.
DATE_ADDRESS = 0x08068BF8


def build_output(release):
    return ROOT / f"firmware/experimental/oxi_one_6_0_8_custom_{release}.syx"


def release_filename(release):
    return f"OXI_ONE_MkI_6.0.8-custom.{release}.syx"


def allowed_regions(release):
    result = ((LABEL_ADDRESS, LABEL_ADDRESS + LABEL_CAPACITY),
              (DISPLAY_POINTER, DISPLAY_POINTER + 4))
    if RELEASES[release]["app_label"]:
        result += ((PROTOCOL_POINTER, PROTOCOL_POINTER + 4),
                   (PROTOCOL_LENGTH, PROTOCOL_LENGTH + 2),
                   (DATE_ADDRESS, DATE_ADDRESS + len(ORIGINAL_DATE)))
    return result


def build_release(original, *, release=CURRENT_RELEASE):
    if release not in RELEASES:
        raise ValueError("Unknown custom release")
    spec = RELEASES[release]
    label, date = spec["label"], spec["date"]
    if hashlib.sha256(original).hexdigest() != INPUT_SYX_SHA256:
        raise ValueError("Release labeling requires the exact tested MkI r11 SysEx")
    source = Firmware.parse(original, "mki").image
    if hashlib.sha256(source).hexdigest() != INPUT_IMAGE_SHA256:
        raise ValueError("Decoded r11 image does not match its recorded hash")
    if source[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] != b"\x00\xbf" * 8:
        raise ValueError("The reviewed 16-byte label slot is no longer unused")
    if len(label) > LABEL_CAPACITY or len(b"SW: " + label) > 20:
        raise ValueError("The label exceeds the existing version-menu buffer")
    if len(date) != len(ORIGINAL_DATE):
        raise ValueError("The build date must retain its original fixed storage size")
    if source[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(ORIGINAL_DATE)] != ORIGINAL_DATE:
        raise ValueError("The original build-date slot changed")
    if source[PROTOCOL_LENGTH - BASE:PROTOCOL_LENGTH - BASE + 2] != b"\x06\x23":
        raise ValueError("The original version-reply length instruction changed")
    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        if struct.unpack_from("<I", source, address - BASE)[0] != ORIGINAL_VERSION:
            raise ValueError("The pinned version-string reference has changed")
    image = bytearray(source)
    image[LABEL_ADDRESS - BASE:LABEL_ADDRESS - BASE + LABEL_CAPACITY] = label.ljust(LABEL_CAPACITY, b"\0")
    struct.pack_into("<I", image, DISPLAY_POINTER - BASE, LABEL_ADDRESS)
    if spec["app_label"]:
        struct.pack_into("<I", image, PROTOCOL_POINTER - BASE, LABEL_ADDRESS)
        image[PROTOCOL_LENGTH - BASE] = len(label)
        image[DATE_ADDRESS - BASE:DATE_ADDRESS - BASE + len(date)] = date
    image = bytes(image)
    allowed = allowed_regions(release)
    for offset, (before, after) in enumerate(zip(source, image)):
        if before != after and not any(a <= BASE + offset < b for a, b in allowed):
            raise ValueError(f"Unexpected change outside version identity: {BASE + offset:#x}")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("MkI container size or round trip changed")
    return syx, image, {
        "release": f"6.0.8-custom.{release}",
        "device_version_label": label.rstrip(b"\0").decode(),
        "device_menu": "Configuration > System > FW & HW Version",
        "device_build_date": date.rstrip(b"\0").decode(),
        "app_protocol_version": label.rstrip(b"\0").decode() if spec["app_label"] else "6.0.8",
        "source_revision": "r11",
        "input_syx_sha256": INPUT_SYX_SHA256,
        "input_image_sha256": INPUT_IMAGE_SHA256,
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "model": "mki", "image_bytes": len(image), "syx_bytes": len(syx),
        "packets": len(image) // CHUNK_SIZE,
        "changed_image_bytes": sum(a != b for a, b in zip(source, image)),
        "changed_regions": [[hex(a), hex(b)] for a, b in allowed],
        "scope": "Version/date text, pointers and reply length only; musical code, model and project formats preserved",
        "validation_limits": "Build integrity alone does not verify installation or device/app display",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--release", type=int, choices=tuple(RELEASES), default=CURRENT_RELEASE)
    parser.add_argument("--stage-release", action="store_true",
                        help="Refresh the GitHub firmware copy and checksum; preserve its README")
    args = parser.parse_args()
    output = build_output(args.release)
    if output.resolve() == args.input.resolve():
        parser.error("The input must be the tested r11 file, not the release output")
    if args.stage_release and args.release != CURRENT_RELEASE:
        parser.error("Only the current release can be staged; historical builds stay in experimental")
    if args.stage_release and not (RELEASE_DIRECTORY / "README.md").is_file():
        parser.error("The existing distribution README is required before staging a release")
    old_exports = []
    if args.stage_release:
        for previous in RELEASES:
            old = RELEASE_DIRECTORY / release_filename(previous)
            if previous == args.release or not old.exists():
                continue
            # Remove a superseded generated copy only after proving the same
            # bytes remain in its canonical historical build location.
            preserved = build_output(previous)
            if not preserved.is_file() or old.read_bytes() != preserved.read_bytes():
                parser.error(f"Historical export is not preserved in experimental: {old.name}")
            old_exports.append(old)
    syx, image, report = build_release(args.input.read_bytes(), release=args.release)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(syx)
    output.with_suffix(".bin").write_bytes(image)
    output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    if args.stage_release:
        name = release_filename(args.release)
        release_file = RELEASE_DIRECTORY / name
        release_file.write_bytes(output.read_bytes())
        digest = hashlib.sha256(release_file.read_bytes()).hexdigest()
        if digest != report["output_syx_sha256"]:
            raise ValueError("The distribution copy does not match the canonical build")
        (RELEASE_DIRECTORY / "SHA256SUMS").write_text(f"{digest}  {name}\n")
        for old in old_exports:
            old.unlink()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
