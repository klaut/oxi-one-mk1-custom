"""Extra offline comparisons. Supply the output directory of build.py --candidate."""
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from native_mode_qa import NativeModeFixture, MODE_NAMES
from oxi_syx import Firmware
from unison_acceptance import RepairMachine

FOLLOWERS = (0, 1, 3, 4, 5)
CHORDS = ((60, 64, 67), (62, 65, 69), (65, 69, 72))


def images(output):
    lock = json.loads((ROOT / "build-lock.json").read_text())
    folder = output / "work/firmware"
    syx = (folder / "vendor/oxi_one_6_0_8.syx").read_bytes()
    assert hashlib.sha256(syx).hexdigest() == lock["official_syx_sha256"]
    result = {"official": Firmware.parse(syx, "mki").image}
    for version in ("custom_21", "custom_22"):
        image = (folder / f"experimental/oxi_one_6_0_8_{version}.bin").read_bytes()
        assert hashlib.sha256(image).hexdigest() == lock["stages"][version]["image_sha256"]
        result[version] = image
    return result


def harmon(image):
    # Supply a stationary leader buffer. Only the follower plays.
    traces = []
    for mode, leader, chord in product(FOLLOWERS, (1, 2), CHORDS):
        m = NativeModeFixture(image, mode)
        m.select(1)
        m.byte(m.seq+1, leader)
        m.byte(m.seq+0x272, 60)
        m.byte(m.seq+0x273, 1)
        m.byte(m.seq+0x2e4, 1)
        m.write(m.extra+(0x24 if leader == 1 else 0x1ff), bytes(chord) + bytes(5))
        m.select(0)
        m.byte(m.seq+0x273, 0)
        m.byte(m.seq+0x268, 1)
        m.byte(0x20000042, 2)
        for octave in range(3):
            m.byte(0x20000042, octave)
            actual = [m.call(0x0803ec44, m.seq, i, 0, 0) for i in range(12)]
            expected = [chord[i % 3] + 12*min(i//3, octave) for i in range(12)]
            assert actual == expected, (mode, leader, chord, octave, actual)
        if mode == 0:
            m.byte(m.steps+8, 1)
        m.start()
        notes = [row[2] for row in m.trace if row[0] == "midi_on" and row[1] == 0]
        assert notes and (mode != 0 or notes == [chord[1]])
        traces.append({"mode": MODE_NAMES[mode], "leader": MODE_NAMES[leader],
                       "chord": chord, "attacks": notes})
    return traces


def continuity(image):
    rows = []
    for mode in (1, 2):
        m = RepairMachine(image, mode, 3)
        for key in (60, 64, 67):
            m.on(key)
        m.output_ticks(8)
        for action, key in (("off", 64), ("on", 69), ("off", 60), ("on", 55)):
            m.events.clear()
            before = m.instructions
            getattr(m, action)(key)
            rows.append({"mode": MODE_NAMES[mode], "action": action, "note": key,
                         "instructions": m.instructions - before, "voices": m.pitches()[:3],
                         "gate_writes": [e[2] for e in m.events if e[0] == "gate"]})
    return rows


def main():
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run without -O. Supply one Custom22 build directory.")
    versions = images(Path(sys.argv[1]))
    traces = {k: harmon(v) for k, v in versions.items()}
    assert traces["official"] == traces["custom_21"] == traces["custom_22"]
    rows = {k: continuity(versions[k]) for k in ("custom_21", "custom_22")}
    assert [r["voices"] for r in rows["custom_22"]] == [
        [60, -1, 67], [60, 69, 67], [-1, 69, 67], [55, 69, 67]] * 2
    assert [r["gate_writes"] for r in rows["custom_22"]] == [[1], [1], [0], [0]] * 2
    print(json.dumps({
        "images": {k: hashlib.sha256(v).hexdigest() for k, v in versions.items()},
        "shared_harmonizer_checks_per_image": len(traces["official"]) * 3 * 12,
        "first_clock_attacks_equal": traces["official"],
        "sort_events": rows,
        "limits": "Static leader, supplied clock and scan inputs, offline Thumb execution only."
    }, indent=2))


if __name__ == "__main__":
    main()
