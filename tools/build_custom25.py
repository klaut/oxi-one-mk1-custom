"""Build the local MkI Custom25 voice pages from the released Custom24 image."""

import json

import build_custom24 as previous
from build_custom_release import BASE, LABEL_ADDRESS, ROOT
from build_rhythm_space import END, region, require, sha
from oxi_syx import Firmware
from thumb_link import compile_thumb, encode_branch_delta, link

PARENT_SHA = "056616ddc8a13ff4790fe2a6b7758e697188a489226ebcc9cec27f6b77c48f88"
PARENT_SYX = "c7894abfa5dd61d17fa841f098210e11eebf8f822765e79413957bd5301e7a9f"
FREE = 0x08074914
SOURCE = ROOT / "patch/voice_pages.c"
LABEL = b"6.0.8-custom.25\0"
DIR = ROOT / "distribution/Custom25/candidate"
PACKAGE = DIR / "OXI_ONE_MkI_6.0.8-custom.25.syx"
IMAGE = ROOT / "firmware/experimental/oxi_one_6_0_8_custom_25.bin"
RECORD = DIR / "Custom25-manifest.json"

# Preserve the original note count for drawing, editing and tied-note checks.
# Independent defaults in ve_activity and draw select page count and title.
PAGES = 0x080726AC
DISPLAY = 0x0807211E
TITLE = 0x080723AA
EXTERNALS = {
    "format": 0x08063145,
    "vp_title": 0x080744F1,
    "commit": 0x08022565,
    "active_work": 0x0807482D,
}


def parent():
    syx = previous.PACKAGE.read_bytes()
    require(sha(syx) == PARENT_SYX, "Expected the published Custom24 SysEx")
    data = Firmware.parse(syx, "mki").image
    require(
        sha(data) == PARENT_SHA and data == previous.IMAGE.read_bytes(),
        "Custom24 application mismatch",
    )
    return data


def build(data):
    require(
        sha(data) == PARENT_SHA and not any(region(data, FREE, END)),
        "Expected the unchanged Custom24 application",
    )
    require(
        region(data, LABEL_ADDRESS, LABEL_ADDRESS + 16) == previous.LABEL, "Version"
    )
    require(
        region(data, PAGES - 2, PAGES + 12)
        == bytes.fromhex("0828 4ff00100 87f88724 88bf 0220"),
        "Unexpected page count code",
    )
    require(
        region(data, DISPLAY, DISPLAY + 10)
        == bytes.fromhex("0124 0428 3046 88bf 0224"),
        "Unexpected page title code",
    )
    require(
        region(data, TITLE, TITLE + 4)
        == encode_branch_delta(0x080744F0 - TITLE - 4, link=True),
        "Unexpected title call",
    )
    linked = link(
        [(SOURCE.name, compile_thumb(SOURCE))], [(FREE, END)], externals=EXTERNALS
    )
    output = bytearray(data)
    changes = []

    def write(address, block, name):
        start = address - BASE
        require(0 <= start < start + len(block) <= len(data), "Image boundary")
        output[start : start + len(block)] = block
        changes.append((address, address + len(block), name))

    write(LABEL_ADDRESS + 14, b"5", "version")
    # MOV.W r0,#1 -> #2. The conditional override already selects two pages.
    # Keep the real note count in the gesture byte for both pages.
    write(PAGES + 2, b"\x02", "always two pages")
    # MOVS r4,#1 -> #2. Domino still overrides this with six at 0x08072138.
    write(DISPLAY, b"\x02", "show two pages")
    for chunk in linked.chunks:
        addr, block = chunk["address"], chunk["data"]
        require(FREE <= addr < addr + len(block) <= END, "Outside reserve")
        write(addr, block, chunk["section"])
    dest = linked.symbols["voice_pages_title"] & ~1
    require(FREE <= dest < END, "Invalid renderer")
    write(TITLE, encode_branch_delta(dest - TITLE - 4, link=True), "voice page header")
    image = bytes(output)
    cursor = BASE
    for start, end, _ in sorted(changes):
        require(
            cursor <= start
            and region(image, cursor, start) == region(data, cursor, start),
            "Unexpected edit",
        )
        cursor = end
    require(
        image[cursor - BASE :] == data[cursor - BASE :]
        and len(image) == len(data)
        and image.count(LABEL) == 1
        and previous.LABEL not in image,
        "Image identity",
    )
    syx = Firmware("mki", image).encode()
    require(
        len(syx) == 956940 and Firmware.parse(syx, "mki").image == image,
        "Container round trip",
    )
    return image, {
        "release": LABEL[:-1].decode(),
        "parent_sha256": PARENT_SHA,
        "image_bytes": len(image),
        "image_sha256": sha(image),
        "syx_bytes": len(syx),
        "syx_sha256": sha(syx),
        "source_sha256": {SOURCE.name: sha(SOURCE.read_bytes())},
        "edits": [
            {"start": hex(a), "bytes": b - a, "name": n} for a, b, n in sorted(changes)
        ],
        "symbols": {k: hex(v) for k, v in linked.symbols.items()},
        "free_in_reserve": [[hex(a), hex(b)] for a, b in linked.free_ranges],
    }


def verified():
    image, record = build(parent())
    require(
        image == IMAGE.read_bytes() and record == json.loads(RECORD.read_bytes()),
        "Rebuild mismatch",
    )
    syx = PACKAGE.read_bytes()
    require(
        sha(syx) == record["syx_sha256"] and Firmware.parse(syx, "mki").image == image,
        "Candidate mismatch",
    )
    require(
        (DIR / "SHA256SUMS").read_text() == f"{sha(syx)}  {PACKAGE.name}\n", "Checksum"
    )
    return image


def main():
    image, record = build(parent())
    files = {
        IMAGE: image,
        PACKAGE: Firmware("mki", image).encode(),
        RECORD: (json.dumps(record, indent=2) + "\n").encode(),
        DIR / "SHA256SUMS": f"{record['syx_sha256']}  {PACKAGE.name}\n".encode(),
    }
    for path, contents in files.items():
        require(
            not path.exists() or path.read_bytes() == contents,
            f"Refusing to replace {path}",
        )
    DIR.mkdir(parents=True, exist_ok=True)
    for path, contents in files.items():
        if not path.exists():
            with path.open("xb") as f:
                f.write(contents)
    verified()
    print(PACKAGE.name, record["syx_sha256"])


if __name__ == "__main__":
    main()
