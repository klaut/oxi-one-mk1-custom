"""Reproduce trigger-repeat release deadlines in pinned MkI firmware.

This executes the original clock, native deadline helper and MIDI/CV release
instructions. A supplied constant period, primary-clock flag and hardware I/O
substitutes keep the experiment bounded. It is not a full hardware simulation.
No device access or firmware writes are performed.
"""
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from domino_repeat_reference import FullMkIClockPlayback
from review_domino_reference import linked, ACC_OFF
from test_domino_extended_playback import STEPS, EXTRA

PINNED = {
    "custom12": ("oxi_one_6_0_8_custom_12",
        "2fbc141e40b2a7131015c321142efc4f6d1a48ac933066b5005173355c4505f6",
        "oxi_one_6_0_8_domino_cv_r11"),
    "custom13": ("oxi_one_6_0_8_custom_13",
        "7f375e167a194552e2ca92ec5b7eee4255597417d7cbf8875fa1f44d7bb3b1dd",
        "oxi_one_6_0_8_custom_13"),
}


def load_pinned(label):
    name, expected, symbols = PINNED[label]
    directory = ROOT / "firmware/experimental"
    image = (directory / (name + ".bin")).read_bytes()
    if hashlib.sha256(image).hexdigest() != expected:
        raise ValueError("Changed pinned trigger-gate input: " + label)
    manifest = json.loads((directory / (symbols + ".json")).read_text())
    return image, manifest


def fixture(image, manifest, *, primary_clock=0, c0=0, gate=50,
            note_repeats=1, duration=4, sequence=0):
    m = FullMkIClockPlayback(image, linked(manifest), sequence=sequence)
    m.byte(m.seq + 0xC4, primary_clock)
    m.program(0, (48, 52, 55), gate=gate)
    m.settings(ACC_OFF)
    m.byte(m.seq + 0xF6, 0)  # One note step.
    m.byte(m.seq + 0xF5, 3)  # Four trigger steps; only the first is active.
    for index in (1, 2, 3):
        m.byte(STEPS + index * 17, 0)
    m.extension(0, 0, note_repeats)
    m.extension(0, 1, 4 | (duration - 1) << 4)
    m.extension(0, 3, c0 & 15)
    m.arm(100)
    return m


def observe(image, manifest, *, primary_clock=0, c0=0, gate=50,
            note_repeats=1, duration=4, sequence=0, stop_at=4004):
    m = fixture(image, manifest, primary_clock=primary_clock, c0=c0,
                gate=gate, note_repeats=note_repeats, duration=duration,
                sequence=sequence)
    active = defaultdict(deque)
    attacks, releases, pairs, unmatched, cv_attacks = [], [], [], [], []

    def record(when):
        for event in m.events:
            if event[0] == "midi_on":
                row = {"time": when, "pitch": event[2], "velocity": event[3]}
                attacks.append(row)
                active[event[2]].append(row)
            elif event[0] == "midi_off":
                releases.append({"time": when, "pitch": event[2]})
                if not active[event[2]]:
                    unmatched.append({"time": when, "event": event})
                    continue
                on = active[event[2]].popleft()
                pairs.append({"pitch": event[2], "velocity": on["velocity"],
                    "on": on["time"], "off": when, "duration": when - on["time"]})
            elif event[0] == "cv_on":
                cv_attacks.append({"time": when, "event": event})

    # Dense sampling catches releases scheduled in the past, including a
    # Note On followed by Note Off inside one call. No reference deadlines
    # decide which timestamps the candidate is allowed to execute.
    for when in range(100, stop_at + 1):
        m.tick(when)
        record(when)
    held_before_stop = sum(map(len, active.values()))
    m.events.clear()
    m.byte(0x20006E19, 0)
    m.call(0x08047BC8, m.seq, 0)
    record(stop_at)
    post_stop = []
    for when in (stop_at + 100, stop_at + 1000, stop_at + 5000):
        m.tick(when)
        post_stop.extend((when, event) for event in m.events if event[0] == "midi_on")
    return {"primary_clock_fixture": primary_clock, "c0_stored": c0,
        "c0_display": c0 * 10, "gate": gate, "note_repeats": note_repeats,
        "trigger_duration": duration, "sequence": sequence, "period_ticks": 1000,
        "attacks": attacks, "releases": releases, "pairs": pairs,
        "cv_attacks": cv_attacks, "unmatched_releases": unmatched,
        "notes_held_before_stop": held_before_stop,
        "active_after_stop": sum(map(len, active.values())),
        "gates_after_stop": list(m.gates), "post_stop_attacks": post_stop}


def review(candidate=None):
    results = {}
    for label in PINNED:
        image, manifest = load_pinned(label)
        results[label] = [observe(image, manifest, primary_clock=clock, c0=c0)
                          for clock in (0, 1) for c0 in (0, 3)]
    for row in results["custom12"]:
        assert len(row["pairs"]) == 12
        assert all(p["duration"] == 500 for p in row["pairs"])
    for row in results["custom13"]:
        assert len(row["pairs"]) == 12
        if not row["primary_clock_fixture"]:
            assert [p["duration"] for p in row["pairs"] if p["pitch"] == 48] == [500, 0, 0, 0]
        assert not row["unmatched_releases"] and not row["active_after_stop"]
        assert not row["post_stop_attacks"] and not any(row["gates_after_stop"])
    if candidate:
        image, manifest = candidate
        results["candidate"] = [observe(image, manifest, primary_clock=clock, c0=c0)
                                for clock in (0, 1) for c0 in (0, 3)]
        for row in results["candidate"]:
            assert len(row["pairs"]) == 12
            assert all(p["duration"] == 500 for p in row["pairs"])
            assert not row["unmatched_releases"] and not row["active_after_stop"]
            assert not row["post_stop_attacks"] and not any(row["gates_after_stop"])
    image_hashes = {label: PINNED[label][1] for label in PINNED}
    if candidate:
        image_hashes["candidate"] = hashlib.sha256(candidate[0]).hexdigest()
    return {"date": "2026-10-06", "reproduced": True,
        "finding": "Custom13 anchors fresh trigger-repeat gates to the primary trigger deadline; Custom12 rebases them to the actual repeat attack.",
        "images": image_hashes, "cases": results,
        "limits": "Supplied clocks and hardware I/O substitutes. The quiescent-primary case reproduces immediate releases, not every detail of the live transport. No physical MkII claim."}


if __name__ == "__main__":
    report = review()
    path = ROOT / "analysis/custom13-trigger-gate-reproduction.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"report": str(path), "reproduced": report["reproduced"],
        "root_durations": {name: [[p["duration"] for p in row["pairs"] if p["pitch"] == 48]
                                  for row in cases] for name, cases in report["cases"].items()}}, indent=2))
