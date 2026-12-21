"""Prepare a local MkI Custom23 candidate from the verified Voices QA build.

No device or network access. Keep the released Custom22 package intact.
"""

import json
from build_custom_release import (
    BASE,
    ROOT,
    LABEL_ADDRESS,
    LABEL_CAPACITY,
    DISPLAY_POINTER,
    DATE_ADDRESS,
    PROTOCOL_POINTER,
    PROTOCOL_LENGTH,
)
from build_rhythm_space import require, sha
import build_voice_qa as qa
from oxi_syx import Firmware

LABEL = b"6.0.8-custom.23\0"
QA_SHA = "f40702c877de94ab3d8053e773d633aaf2e562c9e01a8261dbedf0422deb5487"
DIR = ROOT / "distribution/Custom23/candidate"
PACKAGE = DIR / "OXI_ONE_MkI_6.0.8-custom.23.syx"
IMAGE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_23.bin"
RECORD = DIR / "Custom23-manifest.json"


def parent():
    data, record = qa.build(qa.parent())
    require(
        data == qa.IMAGE.read_bytes() and record == json.loads(qa.RECORD.read_bytes()),
        "Stale QA copy",
    )
    return data


def build(data):
    require(
        sha(data) == QA_SHA and len(data) == 477184, "Expected the tested Voices image"
    )

    def field(address, n):
        return data[address - BASE : address - BASE + n]

    for address in (DISPLAY_POINTER, PROTOCOL_POINTER):
        require(
            field(address, 4) == LABEL_ADDRESS.to_bytes(4, "little"), "Identity pointer"
        )
    require(
        field(PROTOCOL_LENGTH, 2) == b"\x10\x23" and LABEL_CAPACITY == len(LABEL) == 16,
        "Version length",
    )
    require(field(DATE_ADDRESS, 12) == b"Dec 20 2026\0", "Date changed")
    require(
        field(LABEL_ADDRESS, 16) == b"6.0.8-custom.22\0"
        and data.count(b"6.0.8-custom.22") == 1,
        "Previous version",
    )
    start = LABEL_ADDRESS - BASE
    image = data[:start] + LABEL + data[start + len(LABEL) :]
    changed = [hex(BASE + i) for i, (a, b) in enumerate(zip(data, image)) if a != b]
    require(
        changed == [hex(LABEL_ADDRESS + 14)] and image.count(LABEL) == 1,
        "Unexpected label edit",
    )
    package = Firmware("mki", image).encode()
    require(
        len(package) == 956940 and Firmware.parse(package, "mki").image == image,
        "Packaging",
    )
    return image, dict(
        release=LABEL[:-1].decode(),
        date="Dec 20 2026",
        parent_sha256=QA_SHA,
        changed_from_qa=changed,
        image_bytes=len(image),
        image_sha256=sha(image),
        syx_bytes=len(package),
        syx_sha256=sha(package),
        voice_playback_sha256=sha(qa.playback.IMAGE.read_bytes()),
    )


def verified():
    image, record = build(parent())
    require(
        image == IMAGE.read_bytes() and record == json.loads(RECORD.read_bytes()),
        "Rebuild mismatch",
    )
    package = PACKAGE.read_bytes()
    require(
        sha(package) == record["syx_sha256"]
        and Firmware.parse(package, "mki").image == image,
        "Package mismatch",
    )
    return image


def main():
    image, record = build(parent())
    DIR.mkdir(parents=True, exist_ok=True)
    for path, blob in (
        (IMAGE, image),
        (PACKAGE, Firmware("mki", image).encode()),
        (RECORD, (json.dumps(record, indent=2) + "\n").encode()),
        (DIR / "SHA256SUMS", f"{record['syx_sha256']}  {PACKAGE.name}\n".encode()),
    ):
        if path.exists():
            require(path.read_bytes() == blob, f"Refusing to replace {path}")
        else:
            with path.open("xb") as f:
                f.write(blob)
    verified()
    print(PACKAGE.name, record["syx_sha256"])


if __name__ == "__main__":
    main()
