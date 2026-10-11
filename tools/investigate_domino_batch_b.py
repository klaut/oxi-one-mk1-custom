"""Reproduce Batch B checker mistakes and reassess immutable recorded MIDI.

The candidate is never installed or contacted. Native MkI playback, editing,
probability and velocity math execute under the existing bounded peripheral
model. Draws, clock instants, electrical scan samples and output I/O are supplied.
Both historical probe/checker files and all original evidence stay unchanged.
"""
from collections import defaultdict, deque
from copy import deepcopy
import hashlib
import heapq
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC
from probe_domino_selection_timing_batch import (
    SelectionTimingFixture, IMAGE_SHA, model_capture, play_case as historical_play)
from domino_start_clock_ui import EditedClockPlayFixture
from domino_start_clock_playback import NOW
from domino_start_clock_reference import TIMER_IRQ, TIMER_STOP, CEN, CR1
from test_domino_ui import ENCODERS
from analyze_domino_selection_timing_capture_v2 import analyze_selection_timing

RAW = ROOT / "analysis/live-midi-custom17-batch-B-selection-timing-60bpm-2026-10-10.jsonl"
RAW_SHA = "41b66a79dae960c43615e46246240c344c0bc8703d3e0d5a857fe871707c97fb"
PARTIAL = ROOT / "analysis/live-midi-custom17-batch-B-partial-three-run-validation-2026-10-10.json"
OUTPUT = ROOT / "analysis/custom17-batch-B1-B4-investigation-2026-10-10.json"


class CorrectedFixture(SelectionTimingFixture, EditedClockPlayFixture):
    def __init__(self, image, sequence, case, draw_mode="mixed"):
        super().__init__(image, sequence, case, draw_mode)
        self.raw_draws = []

        def draw(machine, args):
            value = (0, 63, 127, 191, 255)[len(self.raw_draws) % 5]
            self.raw_draws.append({"when": machine.u32(0x200092C8), "value": value})
            return value

        # An advancing stream exposes the per-voice draws hidden by V1's
        # one-value-per-timestamp substitute. Native velocity math is unchanged.
        self.stub(0x08055AA0, draw)

    def prime_and_start(self, old_bpm, new_bpm):
        # Complete the native priming clock, so no synthetic queued rate bank
        # survives to replace the first +40 deadline. Execute a real held-pad
        # edit from Offst 0 to 40 while stopped before the measured B4 Start.
        if self.case == "B4":
            self.byte(self.steps + 11, 0)
        super().prime_and_start(old_bpm, new_bpm)
        self.tick(NOW)
        self.frames(12, panels=(21,))
        self.frames(12)
        assert self.u8(0x20006E19) == 0
        assert not self.timer.registers[CR1] & CEN and self.gates == [0] * 8
        if self.case == "B4":
            pad = (0, 5)
            self.reopen(pad)
            self.page_forward(pad)
            self.page_forward(pad)
            assert self.title().endswith("Motion 3/3")
            assert self.u8(self.steps + 11) == 0
            self.byte(ENCODERS, 40)
            self.frame((pad,))
            assert self.u8(self.steps + 11) == 40 and self.values()[0] == "40"
            self.frames(100)
        self.word(0x200092C8, NOW)
        self.word(0x2000A108, NOW)
        self.frames(12, panels=(25,))
        self.frames(12)
        assert self.u8(0x20006E19) == 2
        assert self.read(self.seq + 0x2C, 8) == b"\x7f" * 8
        self.raw_draws.clear()
        return self.read(self.steps, 0x440)


def play_corrected(image, case, draw_mode="mixed", duration_ticks=160005):
    m = CorrectedFixture(image, 0, case, draw_mode)
    pattern = m.prime_and_start(60, 60)
    limit = NOW + duration_ticks
    pending, visited = [NOW, limit], set()
    next_counts = m.timer.active_arr + 1
    next_clock = NOW + (next_counts + 99) // 100
    heapq.heappush(pending, next_clock)
    active, pairs, attacks, clocks = defaultdict(deque), [], [], []

    def collect(when, stopped=False):
        for event in m.events:
            if event[0] == "outgoing_clock":
                clocks.append(when - NOW)
            elif event[0] == "midi_on":
                _, channel, note, velocity, *_ = event
                assert not active[(channel, note)], ("overlap", when, event)
                active[(channel, note)].append((when, velocity))
                if not attacks or attacks[-1]["when"] != when - NOW:
                    attacks.append({"when": when - NOW, "notes": [], "velocities": []})
                attacks[-1]["notes"].append(note)
                attacks[-1]["velocities"].append(velocity)
            elif event[0] == "midi_off":
                _, channel, note, *_ = event
                assert active[(channel, note)], ("unmatched release", when, event)
                started, velocity = active[(channel, note)].popleft()
                pairs.append({"note": note, "on": started - NOW, "off": when - NOW,
                              "velocity": velocity, "released_by_stop": stopped})

    while pending:
        when = heapq.heappop(pending)
        if when in visited or when > limit:
            continue
        visited.add(when)
        if when == next_clock:
            m.timer.overflow()
            m.call(TIMER_IRQ)
            next_counts += m.timer.active_arr + 1
            next_clock = NOW + (next_counts + 99) // 100
            heapq.heappush(pending, next_clock)
        m.tick(when)
        collect(when)
        for deadline in m.deadlines():
            for value in (deadline, deadline + 1):
                if when < value <= limit and value not in visited:
                    heapq.heappush(pending, value)
    held = sum(map(len, active.values()))
    m.events.clear()
    m.call(TIMER_STOP)
    m.byte(0x20006E19, 0)
    m.call(0x08047BC8, m.seq, 0)
    collect(limit, True)
    assert not any(active.values()) and m.gates == [0] * 8
    assert m.read(m.steps, 0x440) == pattern
    for when in (limit + 1, limit + 1000, limit + 10000):
        m.tick(when)
        assert not any(e[0] == "midi_on" for e in m.events)
    return {"case": case, "draw_mode": draw_mode, "duration_ticks": duration_ticks,
            "attacks": attacks, "pairs": pairs, "clocks": clocks,
            "raw_draws": m.raw_draws, "stop_released_notes": held,
            "post_stop_silence": True, "pattern_retained": True,
            "queued_rate_bank_at_start": list(m.read(m.seq + 0x2C, 8)),
            "B4_stopped_offset_edit_executed": case == "B4"}


def analyze_model(case):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "MODEL_ONLY.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in model_capture(case)))
        result = analyze_selection_timing(path, case=case["case"], tempo=60,
                                         release="model-only-custom17", date="2026-10-10")
    return {key: result[key] for key in (
        "status", "functional_pass", "sample_sufficient", "checks", "sample_checks")}


def start_deadline_trace(image, corrected):
    cls = CorrectedFixture if corrected else SelectionTimingFixture
    m = cls(image, 0, "B4")
    m.prime_and_start(60, 60)
    before = {"deadline": m.u32(m.seq + 0x74),
              "queued_rate_bank": list(m.read(m.seq + 0x2C, 8))}
    writes = []
    m.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda uc, access, address, size, value, user: writes.append({
            "pc": hex(uc.reg_read(UC_ARM_REG_PC)), "value": value}),
        begin=m.seq + 0x74, end=m.seq + 0x77)
    m.tick(NOW)
    return {"corrected": corrected, "before": before,
            "first_clock_deadline_writes": writes, "after": m.u32(m.seq + 0x74),
            "first_clock_note_ons": [e[2] for e in m.events if e[0] == "midi_on"]}


def negative_controls(cases):
    b1, b4 = cases[0], cases[-1]
    controls = []
    for name in ("C_voice_outside_range", "C_initial_voices_differ", "FIXED_voice_varies",
                 "missing_repeat", "wrong_pitch", "long_gate", "B4_first_offset_missing"):
        c = deepcopy(b4 if name.startswith("B4") else b1)
        if name == "C_voice_outside_range":
            c["attacks"][1]["velocities"][1] = 96
        elif name == "C_initial_voices_differ":
            c["attacks"][0]["velocities"][1] = 95 if c["attacks"][0]["velocities"][0] != 95 else 75
        elif name == "FIXED_voice_varies":
            next(a for a in c["attacks"] if a["notes"] == [50, 54, 57])["velocities"][1] = 76
        elif name == "missing_repeat":
            attack = c["attacks"].pop(1)
            c["pairs"] = [p for p in c["pairs"] if p["on"] != attack["when"]]
        elif name == "wrong_pitch":
            c["attacks"][1]["notes"][1] += 1
        elif name == "long_gate":
            c["pairs"][0]["off"] += 100
        elif name == "B4_first_offset_missing":
            first = {a["when"] for a in c["attacks"][:4]}
            for a in c["attacks"][:4]:
                a["when"] -= 1000
            for p in c["pairs"]:
                if p["on"] in first:
                    p["on"] -= 1000
                    p["off"] -= 1000
        result = analyze_model(c)
        assert result["status"] == "fail", (name, result)
        controls.append({"name": name, "status": result["status"],
                         "failed_checks": [k for k, v in result["checks"].items() if not v]})
    return controls


def main():
    image = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_17.bin").read_bytes()
    assert hashlib.sha256(image).hexdigest() == IMAGE_SHA
    assert hashlib.sha256(RAW.read_bytes()).hexdigest() == RAW_SHA
    partial = json.loads(PARTIAL.read_text())
    protected = [RAW, PARTIAL, ROOT / "tools/analyze_domino_selection_timing_capture.py",
                 ROOT / "tools/probe_domino_selection_timing_batch.py"]
    hashes_before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    cases = [play_corrected(image, "B1", mode) for mode in ("mixed", "accept", "reject")]
    cases += [play_corrected(image, case) for case in ("B2", "B4")]
    for c in cases:
        c["contract_validation"] = analyze_model(c)
        expected = "inconclusive" if c["case"] == "B1" and c["draw_mode"] != "mixed" else "pass"
        assert c["contract_validation"]["status"] == expected, c["contract_validation"]
    assert any(len(set(a["velocities"])) > 1 for a in cases[0]["attacks"])
    assert all(a["velocities"] == [75] * 3 for a in cases[0]["attacks"] if a["notes"] == [50, 54, 57])
    trace = [start_deadline_trace(image, corrected) for corrected in (False, True)]
    assert trace[0]["first_clock_deadline_writes"] == [{"pc": "0x803b0e6", "value": NOW}]
    assert not trace[1]["first_clock_deadline_writes"]
    results = []
    for run in partial["runs"]:
        path = ROOT / run["derived_view"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == run["derived_view_sha256"]
        analysis = analyze_selection_timing(path, case=run["id"], tempo=60,
                                           release="6.0.8-custom.17", date="2026-10-10")
        assert analysis["midi_pass"], (run["id"], analysis["checks"])
        results.append({"id": run["id"], "previous_status": run["analysis"]["status"],
                        "analysis": analysis, "owner_listening": "pending"})
    assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in hashes_before.items())
    report = {"date": "2026-10-10", "release": "6.0.8-custom.17", "image_sha256": IMAGE_SHA,
        "raw_capture": str(RAW.relative_to(ROOT)), "raw_sha256": RAW_SHA,
        "historical_sources_and_evidence_unchanged": hashes_before,
        "B1_cause": "V1 incorrectly required shared velocities in repeated C chords. Native repeat playback draws once per voice. V1's raw RNG substitute returned one fixed value per timestamp and hid that distinction. The initial chord still shares one velocity; FIXED D remains 75 on every voice.",
        "B4_cause": "V1 supplied both active and pending rate banks, then primed only the timer interrupt without consuming a top-level clock. The first measured clock executed the pending-rate commit at 0x0803b0e6 and replaced the calculated offset deadline with NOW. A complete native priming run consumes that bank. Native stopped Offst 0-to-40 editing then produces the expected first +100 ms deadline, matching the owner recording.",
        "changes": "Analyzer V2 permits independent B1 repeat-voice draws and applies B4 +100 ms to the first burst. No B1/B4 firmware change; no captured phases fitted; no events removed.",
        "native_cases": cases, "B4_native_deadline_trace": trace,
        "negative_controls": negative_controls(cases), "recorded_runs_reassessed": results,
        "all_checks_pass": True, "whole_batch_complete": False,
        "B3": "Original setup invalid: LEG unreachable; proper firmware repair in progress.",
        "B5": "Not recorded; pending.", "owner_listening": "pending for B1, B2, B4",
        "scope": __doc__.strip(), "sources": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (Path(__file__), ROOT / "tools/analyze_domino_selection_timing_capture_v2.py",
                      ROOT / "tools/domino_start_clock_ui.py", ROOT / "tools/domino_start_clock_playback.py")}}
    if OUTPUT.exists():
        raise FileExistsError(OUTPUT)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"all_checks_pass": True, "native_cases": len(cases),
        "negative_controls": len(report["negative_controls"]),
        "recorded_runs": [{"id": r["id"], "previous": r["previous_status"],
                           "corrected": r["analysis"]["status"]} for r in results],
        "report": str(OUTPUT.relative_to(ROOT))}, indent=2))


if __name__ == "__main__":
    main()
