"""Build and verify the MkI descending Chord strum fix on Custom23."""

import json
import build_custom23 as previous
from build_custom_release import BASE, ROOT, LABEL_ADDRESS
from build_rhythm_space import region, require, sha, END
from thumb_link import compile_thumb, link, encode_branch_delta
from oxi_syx import Firmware

PARENT_SHA = "baae2e02db224e6360cb189b61f1993dd03695b9451ef401988e8f2494b31fe2"
FREE = 0x08074880
SOURCE = ROOT / "patch/chord_strum.S"
HOOKS = (
    (0x0803A2A4, "93f91310", "strum_start", True),
    (0x0803B358, "90f80621", "strum_begin", False),
    (0x0803B52C, "94f80611", "strum_descending", True),
    (0x0803803A, "fff747f8", "strum_lane_zero", True),
)
LABEL = b"6.0.8-custom.24\0"
DIR = ROOT / "distribution/Custom24/candidate"
PACKAGE = DIR / "OXI_ONE_MkI_6.0.8-custom.24.syx"
IMAGE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_24.bin"
RECORD = DIR / "Custom24-manifest.json"


def parent():
    return previous.verified()


def build(data):
    require(
        sha(data) == PARENT_SHA and not any(region(data, FREE, END)),
        "Expected Custom23",
    )
    require(
        region(data, LABEL_ADDRESS, LABEL_ADDRESS + 16) == previous.LABEL,
        "Wrong version",
    )
    linked = link(
        [(SOURCE.name, compile_thumb(SOURCE))],
        [(FREE, END)],
        externals={"schedule_continue": 0x0803B35D, "generate_chord": 0x080370CD},
    )
    out = bytearray(data)
    edits = []

    def write(address, payload, name):
        off = address - BASE
        out[off : off + len(payload)] = payload
        edits.append((address, address + len(payload), name))

    write(LABEL_ADDRESS + 14, b"4", "version")
    for chunk in linked.chunks:
        a, block = chunk["address"], chunk["data"]
        require(FREE <= a < a + len(block) <= END, "Reserve overflow")
        write(a, block, chunk["section"])
    for a, expected, symbol, call in HOOKS:
        require(
            region(data, a, a + 4) == bytes.fromhex(expected),
            f"Wrong original at {a:#x}",
        )
        dest = linked.symbols[symbol] & ~1
        require(FREE <= dest < END, "Branch outside reserve")
        write(a, encode_branch_delta(dest - a - 4, link=call), symbol)
    image = bytes(out)
    cursor = BASE
    for a, b, _ in sorted(edits):
        require(
            cursor <= a and region(image, cursor, a) == region(data, cursor, a),
            "Unexpected change",
        )
        cursor = b
    require(
        image[cursor - BASE :] == data[cursor - BASE :]
        and len(image) == len(data)
        and image.count(LABEL) == 1,
        "Image boundary",
    )
    package = Firmware("mki", image).encode()
    require(
        len(package) == 956940 and Firmware.parse(package, "mki").image == image,
        "Packaging",
    )
    return image, dict(
        release=LABEL[:-1].decode(),
        parent_sha256=PARENT_SHA,
        image_bytes=len(image),
        image_sha256=sha(image),
        syx_bytes=len(package),
        syx_sha256=sha(package),
        source_sha256={SOURCE.name: sha(SOURCE.read_bytes())},
        edits=[dict(start=hex(a), bytes=b - a, name=n) for a, b, n in sorted(edits)],
        symbols={k: hex(v) for k, v in linked.symbols.items()},
        free_in_reserve=[[hex(a), hex(b)] for a, b in linked.free_ranges],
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
