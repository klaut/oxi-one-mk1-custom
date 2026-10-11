"""Reproduce reference inconsistencies without treating equivalence as correctness.

Real note preparation, repeat service, scale normalization/quantization and
MIDI/CV routing instructions execute. Modulation samples, clocks, RNG and
peripheral boundaries are supplied. No device I/O or physical MkII claim.
"""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from domino_repeat_reference import MkIIRepeatMachine, ObservedMkIPlayback, REFERENCE_SHA
from test_domino_extended_playback import STEPS

ACC_OFF = (0, 0, 0, 7, 0, 0, 0, -128, 0)
PINNED = {
    "custom12": ("firmware/experimental/oxi_one_6_0_8_custom_12.bin",
        "2fbc141e40b2a7131015c321142efc4f6d1a48ac933066b5005173355c4505f6",
        "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.json"),
    "parity1": ("firmware/experimental/oxi_one_6_0_8_domino_parity_1.bin",
        "d7cedd8f5000070274f70c9dc36d4f361ae192b27f5f168ae8c373858e0d293b",
        "firmware/experimental/oxi_one_6_0_8_domino_parity_1.json"),
}


def linked(manifest):
    return SimpleNamespace(symbols={k: int(v, 16) for k, v in manifest["symbols"].items()})


def fixture(image, manifest, *, mods=None, transpose=0, velocity=75, c0=0,
            notes=(0, 4, 7), sequence=0, scale=1, hold=0):
    m = ObservedMkIPlayback(image, linked(manifest), sequence=sequence)
    m.real_pitch = True
    m.program(0, notes, velocity=velocity)
    m.settings(ACC_OFF)
    m.extension(0, 0, 4)
    m.extension(0, 2, c0 & 15)
    m.byte(m.seq + 0x272, 60)
    m.byte(m.seq + 0x273, scale)
    m.byte(m.seq + 0x2e2, transpose)
    m.modulations = dict(mods or {})
    m.hold_override = hold
    return m


def reference(**config):
    m = MkIIRepeatMachine(real_pitch=True, sequence=config.get("sequence", 0))
    m.program(config.get("notes", (0, 4, 7)), velocity=config.get("velocity", 75),
              c0=config.get("c0", 0), accumulator=ACC_OFF)
    m.byte(m.seq + 0x2BA, 60)
    m.byte(m.seq + 0x2BB, config.get("scale", 1))
    m.byte(m.seq + 0x800, config.get("transpose", 0))
    m.modulations = dict(config.get("mods") or {})
    m.hold = config.get("hold", 0)
    return m


def attacks(machine, *, change=None):
    if isinstance(machine, MkIIRepeatMachine):
        events = machine.start()
    else:
        machine.arm(100)
        events = machine.tick(100)
        machine.word(machine.seq + 0x74, 0xFFFFFFFF)
    rows = []
    def capture(when, events):
        notes = [[x[2], x[3]] for x in events if x[0] == "midi_on"]
        if notes:
            rows.append({"at": when, "notes_and_velocity": notes})
    capture(100, events)
    for when in (225, 226, 350, 351, 475, 476, 600, 601, 725, 726, 850, 851, 975, 976):
        if change:
            change(machine, when)
        capture(when, machine.tick(when))
    return rows


def review(candidate_image=None, candidate_manifest=None):
    images = {}
    for name, (path, digest, manifest_path) in PINNED.items():
        data = (ROOT / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Changed {name} review input")
        images[name] = (data, json.loads((ROOT / manifest_path).read_text()))
    if candidate_image is not None:
        candidate_label = candidate_manifest["revision"].removeprefix("domino-")
        images[candidate_label] = (candidate_image, candidate_manifest)
    cases = []
    configs = (("zero_control", {}, 0), ("pitch_applied_twice", {1: 2}, 0),
        ("octave_applied_twice", {2: 1}, 0), ("velocity_applied_twice", {0: 10}, 0),
        ("repeat_loses_transpose", {}, 12))
    for name, mods, transpose in configs:
        config = {"mods": mods, "transpose": transpose}
        observed = {label: attacks(fixture(image, manifest, **config))
                    for label, (image, manifest) in images.items()}
        observed["mkii"] = attacks(reference(**config))
        stable = {}
        for label, rows in observed.items():
            assert len(rows) == 4, (name, label, rows)
            initial = rows[0]["notes_and_velocity"][0]
            stable[label] = all(row["notes_and_velocity"][0] == initial for row in rows[1:])
        assert stable["custom12"]
        assert stable["mkii"] == stable["parity1"] == (name == "zero_control")
        if candidate_image is not None:
            assert stable[candidate_label], (name, observed[candidate_label])
        cases.append({"case": name, "inputs": config, "observed_attacks": observed,
            "first_voice_pitch_and_velocity_stable": stable,
            "classification": "control" if name == "zero_control" else "reproduced inconsistency in the bounded reference path",
            "decision": "Keep each current contribution once and retain MkI repeat transpose"})
    return {"successful": True, "date": "2026-10-06", "cases": cases,
        "invariant": "With Accum, Rng, C0 and changing sources off, repetitions retain the first attack's pitch and velocity",
        "image_sha256": {**{name: hashlib.sha256(data).hexdigest() for name, (data, _) in images.items()},
            "mkii": REFERENCE_SHA},
        "scope": __doc__.strip(), "physical_mkii_bug_confirmation": False}


if __name__ == "__main__":
    result = review()
    (ROOT / "analysis/domino-reference-bug-review.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"successful": result["successful"], "cases": len(result["cases"]),
        "reference_inconsistencies_reproduced": len(result["cases"]) - 1}, indent=2))
