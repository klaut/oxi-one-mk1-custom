"""Analyze the guided CEG / trigger Rept4 Durat4 / Gate50 USB fixture.

The note step uses Durat1 and either Rept1 or Rept4. Both C0 values are
explicit inputs; note and trigger C1 remain zero.

Reads saved receive-only captures; never accesses MIDI devices. This narrow
decoder fails closed on packet fragments, running status or unexpected messages
instead of silently accepting data it cannot interpret. Host receipt timestamps
are observations, not electrical gate measurements.
"""
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import statistics


def stats(values):
    return {"count": len(values), "min_s": min(values),
            "median_s": statistics.median(values), "max_s": max(values)} if values else {"count": 0}


def analyze(path, *, release, c0_display=0, tempo=60, note_repeats=1,
            note_c0_display=0, owner_report=None):
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    started = [r for r in rows if r["event"] == "capture_started"]
    completed = [r for r in rows if r["event"] == "capture_complete"]
    if len(started) != 1 or len(completed) != 1:
        raise ValueError("Capture must have one start and one completion")
    if not -70 <= c0_display <= 70 or c0_display % 10:
        raise ValueError("C0 must be a displayed multiple of ten from -70 to +70")
    if not -70 <= note_c0_display <= 70 or note_c0_display % 10:
        raise ValueError("Note C0 must be a displayed multiple of ten from -70 to +70")
    if note_repeats not in (1, 4):
        raise ValueError("This fixture supports note Rept1 or Rept4 with note Durat1")
    if tempo <= 0:
        raise ValueError("Tempo must be positive")
    c0 = c0_display // 10
    note_c0 = note_c0_display // 10
    trigger_deltas = [2*c0*j + ((c0 > 0)-(c0 < 0))*j*(j-1) for j in range(4)]
    note_deltas = [2*note_c0*j + ((note_c0 > 0)-(note_c0 < 0))*j*(j-1) for j in range(note_repeats)]
    trigger_velocities = [max(1, min(127, 75 + delta)) for delta in trigger_deltas]
    # Combine both signed contributions before clipping, as required by the
    # musical contract; do not add note C0 to an already-clipped trigger value.
    velocities = [max(1, min(127, 75 + trigger_delta + note_delta))
                  for trigger_delta in trigger_deltas for note_delta in note_deltas]
    group_size = len(velocities)
    active = defaultdict(deque)
    on_events, pairs, overlaps, unmatched, transport, chords, outside = [], [], [], [], [], [], []
    run = None
    runs = []
    ordinal = 0
    for row_index, row in enumerate(rows):
        if row["event"] != "incoming":
            continue
        # Realtime clock/active-sense may be interspersed between data bytes.
        data = [b for b in bytes.fromhex(row["hex"]) if b not in (0xF8, 0xFE)]
        i = 0
        while i < len(data):
            status = data[i]
            event = {"time": row["elapsed_s"], "row": row_index,
                     "order": ordinal, "port": row["source_port"]}
            ordinal += 1
            if status in (0xFA, 0xFC):
                event["type"] = "start" if status == 0xFA else "stop"
                event["active_notes"] = sum(map(len, active.values()))
                transport.append(event)
                if status == 0xFA:
                    if run is not None:
                        raise ValueError("Unexpected Start before previous Stop")
                    run = {"start": event, "chords": [], "stop": None}
                    runs.append(run)
                else:
                    if run is None:
                        raise ValueError("Unexpected Stop without a captured Start")
                    run["stop"] = event
                    run = None
                i += 1
                continue
            if status & 0xF0 not in (0x80, 0x90) or i + 2 >= len(data):
                raise ValueError(f"Unexpected/fractured MIDI at row {row_index}, byte {i}: {data[i:]}")
            note, velocity = data[i+1:i+3]
            if note >= 128 or velocity >= 128:
                raise ValueError(f"Invalid MIDI data at row {row_index}")
            event.update(channel=(status & 15)+1, note=note, velocity=velocity)
            key = event["port"], event["channel"], note
            if status & 0xF0 == 0x90 and velocity:
                if active[key]:
                    overlaps.append(event)
                if run is None:
                    outside.append(event)
                    raise ValueError("Note On outside captured Start/Stop interval")
                if (not run["chords"] or event["time"]-run["chords"][-1]["time"] > .001
                        or (event["port"], event["channel"]) !=
                           (run["chords"][-1]["port"], run["chords"][-1]["channel"])):
                    position = len(run["chords"]) % group_size
                    chord = {"time": event["time"], "last_note_time": event["time"],
                             "port": event["port"], "channel": event["channel"],
                             "notes": [], "velocities": [], "position": position + 1,
                             "trigger_position": position // note_repeats + 1,
                             "note_repeat_position": position % note_repeats + 1}
                    run["chords"].append(chord)
                    chords.append(chord)
                chord = run["chords"][-1]
                chord["last_note_time"] = event["time"]
                chord["notes"].append(note)
                chord["velocities"].append(velocity)
                event["position"] = chord["position"]
                on_events.append(event)
                active[key].append(event)
            else:
                if not active[key]:
                    unmatched.append(event)
                else:
                    on = active[key].popleft()
                    stop = next((t for t in reversed(transport) if t["type"] == "stop"
                                 and on["order"] < t["order"] < event["order"]), None)
                    pairs.append({"port": event["port"], "channel": event["channel"],
                        "note": note, "velocity": on["velocity"], "position_in_group": on["position"],
                        "on_s": on["time"], "off_s": event["time"],
                        "duration_s": round(event["time"]-on["time"], 6),
                        "same_packet": on["row"] == event["row"],
                        "on_row": on["row"], "off_row": event["row"],
                        "released_after_stop": stop is not None,
                        "stop_release_delay_s": round(event["time"]-stop["time"], 6) if stop else None})
            i += 3
    intervals = [b["time"]-a["time"] for r in runs for a, b in zip(r["chords"], r["chords"][1:])]
    ordinary = [p for p in pairs if not p["released_after_stop"]]
    stopped = [p for p in pairs if p["released_after_stop"]]
    period = 60 / tempo / 4 / note_repeats
    expected_gate = period / 2
    gate_tolerance = min(.025, expected_gate * .2)
    stops = [t for t in transport if t["type"] == "stop"]
    quiet = completed[0]["elapsed_s"]-stops[-1]["time"] if stops else 0
    checks = {
        "capture_complete": completed[0]["status"] == 0 and not completed[0]["interrupted"],
        "receive_only": started[0]["midi_messages_sent"] == 0,
        "start_and_stop_captured": bool(runs) and all(r["stop"] is not None for r in runs),
        "at_least_two_complete_groups": sum(len(r["chords"])//group_size for r in runs) >= 2,
        "all_chords_C48_E52_G55": bool(chords) and all(c["notes"] == [48,52,55] for c in chords),
        "all_notes_port1_channel3": all(e["port"] == 1 and e["channel"] == 3 for e in on_events),
        "all_velocities_match_contour": all(c["velocities"] == [velocities[c["position"]-1]]*3 for c in chords),
        "balanced_notes": len(pairs) == len(on_events) and not any(active.values()),
        "no_unmatched_offs": not unmatched, "no_overlaps": not overlaps,
        "no_same_packet_note_on_off": not any(p["same_packet"] for p in ordinary),
        "ordinary_gates_within_tolerance": bool(ordinary) and all(abs(p["duration_s"]-expected_gate) <= gate_tolerance for p in ordinary),
        "median_attack_interval_within_5ms_of_expected": bool(intervals) and abs(statistics.median(intervals)-period) <= .005,
        "held_stop_releases_within_5ms": all(0 <= p["stop_release_delay_s"] <= .005 for p in stopped),
        "no_attacks_outside_transport": not outside,
        "at_least_one_second_after_final_stop": quiet >= 1,
    }
    return {"date": "2026-10-06", "release": release,
        "test": f"Note Rept{note_repeats}/Durat1 displayed C0 {note_c0_display}; trigger Rept4/Durat4 Gate50, displayed C0 {c0_display}",
        "midi_pass": all(checks.values()), "owner_report": owner_report, "checks": checks,
        "displayed_c0": c0_display, "expected_velocities": velocities, "tempo_bpm": tempo,
        "displayed_note_c0": note_c0_display,
        "note_repeats": note_repeats, "group_size": group_size,
        "expected_trigger_velocities": trigger_velocities,
        "expected_attack_interval_s": period,
        "expected_gate_s": expected_gate, "gate_tolerance_s": gate_tolerance, "chord_attacks": len(chords),
        "complete_groups": sum(len(r["chords"])//group_size for r in runs),
        "partial_groups_by_run": [len(r["chords"]) % group_size for r in runs],
        "note_ons": len(on_events), "matched_pairs": len(pairs),
        "same_packet_pairs": sum(p["same_packet"] for p in pairs),
        "duration_by_attack_position": [dict(attack_number=j, trigger_position=(j-1)//note_repeats+1,
            note_repeat_position=(j-1)%note_repeats+1,
            **stats([p["duration_s"] for p in ordinary if p["position_in_group"] == j])) for j in range(1,group_size+1)],
        "attack_intervals": stats(intervals), "transport": transport,
        "stop_released_pairs": stopped, "post_stop_observation_s": round(quiet,6),
        "chords": chords, "pairs": pairs, "unmatched_offs": unmatched, "overlaps": overlaps,
        "raw_capture": str(path), "raw_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "analysis_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "midi_messages_sent": 0,
        "limits": "Specified USB MIDI fixture only, note Rept1 or Rept4 with note Durat1 and both C1 values zero. Note and trigger C0 are explicit inputs, combined before clipping. Chord attacks group within 1 ms to allow split packets. Gate tolerance is the smaller of 25 ms or 20 percent of the expected gate; measured ranges are reported. Stop-interrupted notes are checked separately. Host receipt timing is not electrical timing or CV/Gate verification. The narrow decoder rejects unsupported messages rather than skipping them."}
