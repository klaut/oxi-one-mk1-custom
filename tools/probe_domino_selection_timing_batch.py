"""Prepare Batch B against the pinned native MkI image, without device access.

Extends the existing scanned Play/native timer fixture. Original probability
and velocity randomization functions execute; controlled percent/raw draws,
peripheral model and output boundaries are explicit software substitutes.
"""
from collections import defaultdict, deque
import hashlib
import heapq
import json
from pathlib import Path
import tempfile

from domino_start_clock_playback import ClockedPlayFixture, NOW
from domino_start_clock_reference import TIMER_IRQ, TIMER_STOP
from test_domino_voice_mode import record

ROOT = Path(__file__).resolve().parents[1]
IMAGE_SHA = "6c1a3de25c7a52ff5bc0fe50383b4e763e132bdb9fa56f1282a1c82b7de9faea"


class SelectionTimingFixture(ClockedPlayFixture):
    def stub(self, address, *args, **kwargs):
        if address in (0x08036B98, 0x0803F700):
            return  # Native original probability and velocity randomization.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence, case, draw_mode="mixed"):
        super().__init__(image, sequence)
        self.case = case
        self.byte(self.seq + 0x28D, 100)
        self.byte(self.seq + 0xF6, 1)
        self.write(self.steps, record((0, 4, 7)))
        self.write(self.steps + 17, record((2, 6, 9)))
        self.byte(self.steps + 17, 2)  # Active note, inactive rhythm step 2.
        for step in (0, 1):
            self.write(self.steps + 0x440 + step * 16,
                       bytes((0x34, 0x31, 0, 0, 0, 0)))
        if case == "B1":
            self.byte(self.steps + 9, -50)  # Original note probability 50%.
            self.byte(self.steps + 17 + 9, 75)  # FIXED: hold flag, always plays.
            self.byte(self.seq + 0x275, 20)
        elif case == "B2":
            self.byte(self.steps + 8, 1)  # Original trigger condition 1 | 2.
        elif case == "B3":
            self.byte(self.steps + 7, 101)  # LEG exposes the offset deadline.
            self.byte(self.steps + 0x440, 0x31)  # First note Rept1/Durat4.
            self.byte(self.steps + 0x440 + 15, 40)
        elif case == "B4":
            self.byte(self.steps + 11, 40)
        elif case == "B5":
            for step in (0, 1):
                self.byte(self.steps + 0x440 + step * 16, 2)  # Rept2/Durat1.
            self.byte(self.steps + 0x441, 0x32)  # Trigger Rept2/Durat4.
            self.byte(self.seq + 0xDC, 24)
        else:
            raise ValueError(case)

        def percent(machine, args):
            cycle = max(0, (machine.u32(0x200092C8) - NOW) // 20000)
            return 25 if draw_mode == "accept" or (
                draw_mode == "mixed" and cycle % 2 == 0) else 75

        def raw(machine, args):
            slot = max(0, (machine.u32(0x200092C8) - NOW) // 2500)
            return (63, 127, 191, 255)[slot % 4]

        self.stub(0x08055A6C, percent)
        self.stub(0x08055AA0, raw)


def play_case(image, case, *, draw_mode="mixed", duration_ticks=80005):
    m = SelectionTimingFixture(image, 0, case, draw_mode)
    pattern = m.prime_and_start(60, 60)
    limit = NOW + duration_ticks
    pending, visited = [NOW, limit], set()
    next_counts = m.timer.active_arr + 1
    next_clock = NOW + (next_counts + 99) // 100
    heapq.heappush(pending, next_clock)
    active, pairs, output, clocks = defaultdict(deque), [], [], []

    def collect(when, stopped=False):
        for event in m.events:
            if event[0] == "outgoing_clock":
                clocks.append(when - NOW)
            elif event[0] == "midi_on":
                _, channel, note, velocity, *_ = event
                assert not active[(channel, note)], ("overlap", when, event)
                active[(channel, note)].append((when, velocity))
                output.append((when, note, velocity))
            elif event[0] == "midi_off":
                _, channel, note, *_ = event
                assert active[(channel, note)], ("unmatched release", when, event)
                started, velocity = active[(channel, note)].popleft()
                pairs.append({"note": note, "on": started - NOW,
                              "off": when - NOW, "velocity": velocity,
                              "released_by_stop": stopped})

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
    attacks = []
    for when, note, velocity in output:
        if not attacks or attacks[-1]["when"] != when - NOW:
            attacks.append({"when": when - NOW, "notes": [], "velocities": []})
        attacks[-1]["notes"].append(note)
        attacks[-1]["velocities"].append(velocity)
    return {"case": case, "draw_mode": draw_mode, "duration_ticks": duration_ticks,
            "attacks": attacks, "pairs": pairs, "clocks": clocks,
            "stop_released_notes": held, "post_stop_silence": True,
            "original_pattern_retained": True}


def main():
    image = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_17.bin").read_bytes()
    assert hashlib.sha256(image).hexdigest() == IMAGE_SHA
    import sys
    validating = "--validate" in sys.argv
    duration = 160005 if validating else 80005
    cases = [play_case(image, "B1", draw_mode=mode, duration_ticks=duration)
             for mode in ("accept", "reject", "mixed")]
    cases += [play_case(image, case, duration_ticks=duration) for case in ("B2", "B3", "B4", "B5")]
    report = {"date": "2026-10-10", "release": "6.0.8-custom.17",
              "image_sha256": IMAGE_SHA, "cases": cases,
              "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "limits": __doc__.strip(), "acceptance_expectations_validated": False}
    path = ROOT / "analysis/custom17-selection-timing-batch-initial-probe-2026-10-10.json"
    if validating:
        from analyze_domino_selection_timing_capture import analyze_selection_timing
        for case in cases:
            with tempfile.TemporaryDirectory() as folder:
                model_path = Path(folder) / "model-derived-not-hardware.jsonl"
                model_path.write_text("".join(json.dumps(r) + "\n" for r in model_capture(case)))
                result = analyze_selection_timing(model_path, case=case["case"], tempo=60,
                                                  release="model-only-custom17", date="2026-10-10")
            expected_status = "inconclusive" if case["case"] == "B1" and case["draw_mode"] != "mixed" else "pass"
            case["contract_validation"] = {"status": result["status"], "expected_status": expected_status,
                "checks": result["checks"], "sample_checks": result["sample_checks"],
                "all_checks_pass": result["functional_pass"] and result["status"] == expected_status}
        report["editor_values"] = editor_values(image)
        report["swing_display"] = swing_display(image)
        report["acceptance_expectations_validated"] = all(
            c["contract_validation"]["all_checks_pass"] for c in cases)
        report["analyzer_sha256"] = hashlib.sha256(
            (ROOT / "tools/analyze_domino_selection_timing_capture.py").read_bytes()).hexdigest()
        path = ROOT / "analysis/custom17-selection-timing-batch-preflight-2026-10-10.json"
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(report, indent=2) + "\n")
    if validating:
        print(json.dumps({"all_checks_pass": report["acceptance_expectations_validated"],
            "cases": [{"case": c["case"], "draw_mode": c["draw_mode"],
                       **c["contract_validation"]} for c in cases],
            "editor_values": report["editor_values"], "swing_display": report["swing_display"]}))
        assert report["acceptance_expectations_validated"]
        return
    for case in cases:
        print(json.dumps({"case": case["case"], "draw_mode": case["draw_mode"],
            "first_attacks": case["attacks"][:18],
            "first_pairs": case["pairs"][::3][:18]}))


def model_capture(case):
    """Explicit synthetic adapter, never represented as hardware MIDI evidence."""
    start, stop = 5, 5 + case["duration_ticks"] / 10000
    events = [(start, 0, "fa"), (stop, 1, "fc")]
    for a in case["attacks"]:
        payload = "".join(f"92{n:02x}{v:02x}" for n, v in zip(a["notes"], a["velocities"]))
        events.append((start + a["when"] / 10000, 4, payload))
    # One release packet per voice preserves the three independently checked gates.
    for p in case["pairs"]:
        events.append((start + p["off"] / 10000, 2, f"82{p['note']:02x}00"))
    events += [(start + t / 10000, 3, "f8") for t in case["clocks"]]
    rows = [{"event": "source_available", "port": p} for p in (1, 2, 3)]
    rows += [{"event": "capture_started", "duration_s": 600, "midi_messages_sent": 0},
             {"event": "capture_armed", "elapsed_s": 3}]
    rows += [{"event": "incoming", "elapsed_s": round(t, 6), "source_port": 1, "hex": h}
             for t, priority, h in sorted(events)]
    rows.append({"event": "capture_complete", "elapsed_s": stop + 2.2,
                 "received_packets": len(events), "interrupted": False,
                 "status": 0, "mode": "listen_only"})
    return rows


def editor_values(image):
    checks = [("B1", (0, 7), 0), ("B1", (1, 7), 0),
              ("B2", (0, 5), 0), ("B3", (0, 7), 0),
              ("B3", (0, 7), 1), ("B3", (0, 7), 2),
              ("B4", (0, 5), 2), ("B5", (0, 7), 1),
              ("B5", (1, 7), 1), ("B5", (0, 5), 1)]
    values = []
    for case, pad, page in checks:
        m = SelectionTimingFixture(image, 0, case)
        m.reopen(pad)
        for _ in range(page):
            m.page_forward(pad)
        values.append({"case": case, "pad": pad, "title": m.title(), "values": m.values()})
    return values


def swing_display(image):
    # Execute the actual native display block: stored signed swing + 50.
    # The main encoder/Shift gesture is not simulated by this bounded block.
    m = SelectionTimingFixture(image, 0, "B5")
    m.stub(0x080229B8, name="swing_display")
    m.word(0x20022000, m.seq)
    m.call(0x080534D4, stack=(*([0] * 10), 0x20022000),
           stop_at=0x08053344, check_abi=False)
    events = [e for e in m.events if e[0] == "swing_display"]
    assert len(events) == 1 and events[0][2] == 74, events
    return {"stored_signed_value": 24, "displayed_value": 74,
            "native_block": "0x080534d4..0x080534e6", "straight_display": 50,
            "gesture_source": "Local MkI manual text, Swing: Shift + encoder 2"}


if __name__ == "__main__":
    main()
