"""Drain the first nested burst after native Stop, tempo edit and Start.

The native period calculator, Start and queued MIDI attack/release paths run.
This fixture supplies clock instants and no further external primary clock
edges, so it checks one prepared burst, not the hardware's malformed-cycle
interleaving or continuous playback. No device access.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from domino_start_tempo_reference import fixture, stopped_tempo_change, PERIOD, TEMPO, START
from test_domino_trigger_gate import DominoTriggerGateTests
from probe_domino_first_play import FirstPlayFixture
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2

CANDIDATE_SHA = "b0a05d53a9c702b09cb6b994a70eb0e80131b8533eaa41e302eef0d5eaf3b51e"
EXPECTED = [75,81,89,99,69,75,83,93,61,67,75,85,51,57,65,75]


class NativeRateFixture(FirstPlayFixture):
    def stub(self, address, *args, **kwargs):
        if address == 0x080433EC:
            return  # Execute the original rate-source router inside Start.
        return super().stub(address, *args, **kwargs)


def native_rate_cases(image):
    rows = []
    for sequence in range(4):
        for amount, required in ((-10, 55000), (0, 50000), (25, 37500)):
            m = NativeRateFixture(image, sequence)
            m.byte(m.seq+0x24, 5)
            m.byte(m.seq+0xC4, 0)
            m.byte(m.seq+0x323, 5)
            m.byte(m.seq+0x324, 0)
            m.byte(m.seq+0x325, 0)
            m.byte(m.seq+0x334, amount)
            m.half(TEMPO, 60)
            m.call(PERIOD, m.seq, 0, amount)
            m.half(TEMPO, 30)
            calls = []
            def observe(uc, pc, size, user):
                value = uc.reg_read(UC_ARM_REG_R2)
                calls.append((uc.reg_read(UC_ARM_REG_R1),
                              value if value < 0x80000000 else value-0x100000000))
            m.hooks.append(m.uc.hook_add(UC_HOOK_CODE, observe, begin=PERIOD, end=PERIOD))
            m.call(START, 100000, m.seq, 1)
            assert calls == [(0, amount)]
            assert m.u16(m.seq+0x44) == required
            rows.append({"sequencer": sequence+1, "supplied_rate_source": amount,
                         "native_period_calls": calls, "new_interval": required})
    return rows


def main():
    examples = []
    rate_cases = []
    for label, basename, digest in (
            ("custom14", "oxi_one_6_0_8_custom_14",
             "7c62c16051f2ec7a15cbf01be3a3637fd3bb2d13a3df85f2ac97ae4be663a951"),
            ("parity5", "oxi_one_6_0_8_domino_parity_5", CANDIDATE_SHA)):
        base = ROOT / "firmware/experimental" / basename
        image = base.with_suffix(".bin").read_bytes()
        manifest = json.loads(base.with_suffix(".json").read_text())
        assert hashlib.sha256(image).hexdigest() == digest == manifest["image_sha256"]
        if label == "parity5":
            rate_cases = native_rate_cases(image)
        for sequence in (range(4) if label == "parity5" else (0,)):
            for old_bpm, new_bpm in ((60,30), (30,60)):
                m = fixture(image, manifest, sequence=sequence)
                start = stopped_tempo_change(m, old_bpm, new_bpm, when=100)
                m.byte(0x20006E19, 2)
                result = DominoTriggerGateTests().walk(m, limit=400101)
                on = [(t,e[2],e[3]) for t,e in result["events"] if e[0] == "midi_on"]
                interval = 1500000 // (new_bpm if label == "parity5" else old_bpm)
                assert len(on) == len(result["pairs"]) == 48
                for i in range(16):
                    assert [e[1:] for e in on[i*3:i*3+3]] == [(n, EXPECTED[i]) for n in (48,52,55)]
                    assert abs(on[i*3][0] - start["first_deadline"] - interval*i//4) <= 2
                assert {off-on for note,on,off,velocity in result["pairs"]} == {interval//8}
                assert result["notes_released_by_stop"] == 0
                examples.append({"image": label, "image_sha256": digest, "sequencer": sequence+1,
                    "start": start, "chord_attacks": 16, "matched_note_pairs": 48,
                    "expected_velocities_match": True, "all_gate_ticks": interval//8,
                    "uses_current_tempo": label == "parity5", "attacks": on[::3],
                    "post_stop_silence": True})
    output = ROOT / "analysis/domino-start-tempo-burst-validation.json"
    report = {"successful": True, "date": "2026-10-06", "image_sha256": CANDIDATE_SHA,
        "candidate_cases": 8, "stale_tempo_controls": 2, "cases": examples,
        "native_rate_router_cases": rate_cases,
        "native_rate_router_scope": "Real Start, modulation router and period calculator on four sequencers. Three LFO sample values are supplied in their native RAM locations; source generation remains outside this check.",
        "scope": __doc__.strip(),
        "sources": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (Path(__file__), ROOT / "tools/domino_start_tempo_reference.py",
                              ROOT / "tests/test_domino_trigger_gate.py",
                              ROOT / "tools/domino_repeat_reference.py",
                              ROOT / "tools/probe_domino_first_play.py")}}
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"successful": True, "candidate_cases": 8,
                      "stale_tempo_controls": 2, "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
