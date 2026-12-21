"""Offline Voices test copy. Keep Domino Global and Upper through Play."""

import json

from build_rhythm_space import BASE, ROOT, region, require, sha
import build_voice_playback as playback

PARENT_SHA = "572788ee7509a5c9d6ea419aa02d64ad435bab06bea2df74f534ed746bae5775"
IMAGE = ROOT / "firmware/experimental/custom22-voice-qa.bin"
RECORD = ROOT / "analysis/voices-mk1-qa/build.json"
START = 0x0803A448
ORIGINAL = bytes.fromhex("5d74 a368 1d74 f4f7cffb")


def parent():
    image, manifest = playback.build(playback.parent())
    require(
        image == playback.IMAGE.read_bytes()
        and manifest == json.loads(playback.RECORD.read_bytes()),
        "Playback rebuild differs",
    )
    return image


def build(image):
    require(sha(image) == PARENT_SHA, "Unknown playback image")
    require(
        region(image, START, START + len(ORIGINAL)) == ORIGINAL,
        "Unexpected Domino Start",
    )
    # r5 is zero. These two STRBs clear extra[17] and extra[16], now the
    # stored upper bound and Global switch. Keep the pointer reload, rate
    # bridge and Stop's separate reset of current, direction and triggered.
    data = bytearray(image)
    for address in (START, START + 4):
        offset = address - BASE
        data[offset : offset + 2] = bytes.fromhex("00bf")  # Thumb NOP
    result = bytes(data)
    changes = [BASE + i for i, (a, b) in enumerate(zip(image, result)) if a != b]
    require(
        len(result) == len(image) and changes == [START + i for i in (0, 1, 4, 5)],
        "Unexpected image difference",
    )
    return result, dict(
        scope=__doc__,
        parent_sha256=PARENT_SHA,
        image_sha256=sha(result),
        changed_bytes=[hex(a) for a in changes],
        image_bytes=len(result),
        original=ORIGINAL.hex(),
        revised=region(result, START, START + len(ORIGINAL)).hex(),
    )


if __name__ == "__main__":
    data, manifest = build(parent())
    RECORD.parent.mkdir(exist_ok=True)
    IMAGE.write_bytes(data)
    RECORD.write_text(json.dumps(manifest, indent=2) + "\n")
    print(IMAGE, manifest["image_sha256"])
