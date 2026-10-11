"""Corrected Batch B contracts, independently established after the first capture.

V1 and its failed reports remain immutable. B1 repeated chord voices draw their
velocity independently; initial chords still share a draw. B4 applies the +40
trigger offset to the first burst as well as later bursts after a completed
priming playback with no queued rate change. This is a retrospective correction,
not a claim that these corrected assertions were prospectively checked.
"""
import hashlib
import json
from pathlib import Path

from analyze_domino_clock_capture import summarize as summarize_clocks
from analyze_domino_trigger_capture import analyze as decode, stats

CASES = {"B1", "B2", "B3", "B4", "B5"}
C = [48, 52, 55]
D = [50, 54, 57]
TOLERANCE = .005


def expected_groups(case, duration):
    """Absolute seconds from Start at the declared 60 BPM, including first run."""
    if case not in CASES:
        raise ValueError("Unknown Batch B case")
    groups = []
    for index in range(int(duration) + 3):
        base, chord = float(index), C if index % 2 == 0 else D
        offsets, gate, optional, velocity = [0, .25, .5, .75], .125, False, [75, 75]
        if case == "B1":
            optional = index % 2 == 0
            if optional:
                velocity = [75, 95]
        elif case == "B2":
            base = float(index * 2)
        elif case == "B3" and index % 2 == 0:
            offsets, gate = [0], .2675
        elif case == "B4":
            base += .1
        elif case == "B5":
            offsets, gate = [0, .14, .74, .88], .0625
        if base > duration + TOLERANCE:
            break
        events = [{"time_s": base + offset,
                   "notes": (C if slot < 2 else D) if case == "B5" else chord,
                   "velocity_range": velocity, "gate_s": gate, "slot": slot,
                   "independent_voice_velocities": case == "B1" and optional and slot > 0}
                  for slot, offset in enumerate(offsets)]
        groups.append({"index": index, "optional": optional, "events": events})
    return groups


def analyze_selection_timing(path, *, case, tempo, release, date, owner_report=None):
    if case not in CASES or tempo != 60:
        raise ValueError("Batch B requires its declared case and 60 BPM")
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    allowed = {"source_available", "capture_started", "capture_armed", "incoming", "capture_complete"}
    if any(r.get("event") not in allowed for r in rows):
        raise ValueError("Unrecognized capture event")
    markers = {kind: [(i, r) for i, r in enumerate(rows) if r["event"] == kind]
               for kind in ("capture_started", "capture_armed", "capture_complete")}
    if any(len(value) != 1 for value in markers.values()):
        raise ValueError("Require exactly one start, arm and completion")
    base = decode(path, release=release, tempo=tempo)
    clocks = summarize_clocks(path, tempo=tempo, previous_tempo=tempo, date=date)
    # Preserve every structural check. Only the old CEG-only, velocity-contour
    # and trigger-Rept4 group/timing assumptions are replaced for this fixture.
    replaced = {"at_least_two_complete_groups", "all_chords_C48_E52_G55",
                "all_velocities_match_contour", "ordinary_gates_within_tolerance",
                "median_attack_interval_within_5ms_of_expected"}
    checks = {k: v for k, v in base["checks"].items() if k not in replaced}
    si, started = markers["capture_started"][0]
    ai, armed = markers["capture_armed"][0]
    ei, complete = markers["capture_complete"][0]
    incoming = [(i, r) for i, r in enumerate(rows) if r["event"] == "incoming"]
    times = [r["elapsed_s"] for r in rows if "elapsed_s" in r]
    transport = base["transport"]
    checks.update({
        "exactly_one_start_and_stop": [t["type"] for t in transport] == ["start", "stop"],
        "transport_on_port1": all(t["port"] == 1 for t in transport),
        "all_incoming_on_port1": all(r["source_port"] == 1 for _, r in incoming),
        "all_received_packets_retained": len(incoming) == complete["received_packets"],
        "arm_after_start_before_final_completion": si < ai < ei == len(rows) - 1,
        "arm_after_three_second_prelude": armed["elapsed_s"] >= 3,
        "all_incoming_after_arm_before_completion": all(ai < i < ei and
            armed["elapsed_s"] <= r["elapsed_s"] <= complete["elapsed_s"] for i, r in incoming),
        "timestamps_monotonic": all(a <= b for a, b in zip(times, times[1:])),
        "no_clocks_outside_transport": not clocks["clocks_outside_transport"],
        "every_clock_including_first_matches_tempo": len(clocks["runs"]) == 1 and all(
            r["checks"]["first_clock_within_5ms_of_start"] and
            r["checks"]["first_interval_matches_new_tempo_within_5ms"] and
            r["checks"]["all_later_intervals_match_new_tempo_within_5ms"] for r in clocks["runs"]),
    })
    sample_checks, measured, assignments, group_results = {}, None, [], []
    if checks["exactly_one_start_and_stop"]:
        start, stop = transport
        duration = stop["time"] - start["time"]
        groups = expected_groups(case, duration)
        possible = [(g["index"], e) for g in groups for e in g["events"]
                    if e["time_s"] <= duration + TOLERANCE]
        used, mapping = set(), {}
        onset_errors, gate_errors = [], []
        pitch_ok = velocity_ok = True
        shape_ok = bool(base["chords"])
        for ci, chord in enumerate(base["chords"]):
            actual = chord["time"] - start["time"]
            nearest = min(possible, key=lambda item: abs(item[1]["time_s"] - actual)) if possible else None
            if nearest is None or abs(nearest[1]["time_s"] - actual) > TOLERANCE:
                shape_ok = False
                assignments.append({"chord_index": ci, "unmatched_time_s": actual})
                continue
            group_index, event = nearest
            key = group_index, event["slot"]
            if key in used:
                shape_ok = False
            used.add(key)
            mapping[ci] = event
            onset_errors.append(actual - event["time_s"])
            pitch_ok &= chord["notes"] == event["notes"]
            lo, hi = event["velocity_range"]
            velocity_ok &= len(chord["velocities"]) == 3 and (
                event["independent_voice_velocities"] or len(set(chord["velocities"])) == 1) and all(
                lo <= v <= hi for v in chord["velocities"])
            assignments.append({"chord_index": ci, "group": group_index,
                                "slot": event["slot"], "expected": event,
                                "onset_error_s": actual - event["time_s"]})
        due_ok = True
        accepted = skipped = 0
        for group in groups:
            gi = group["index"]
            observed_slots = {slot for index, slot in used if index == gi}
            required = {e["slot"] for e in group["events"] if e["time_s"] < duration - TOLERANCE}
            allowed_slots = {e["slot"] for e in group["events"] if e["time_s"] <= duration + TOLERANCE}
            selected = not group["optional"] or bool(observed_slots)
            valid = observed_slots <= allowed_slots and (not selected or required <= observed_slots)
            due_ok &= valid
            full = group["events"][-1]["time_s"] < duration - TOLERANCE
            if group["optional"] and full:
                accepted += bool(observed_slots)
                skipped += not observed_slots
            group_results.append({"group": gi, "optional": group["optional"], "selected": selected,
                                  "complete": full, "observed_slots": sorted(observed_slots),
                                  "required_slots": sorted(required) if selected else [], "valid": valid})
        pairs_by_chord = {ci: [] for ci in range(len(base["chords"]))}
        pair_mapping_ok = True
        for pair in base["pairs"]:
            matches = [ci for ci, chord in enumerate(base["chords"])
                       if 0 <= pair["on_s"] - chord["time"] <= .001001 and
                       pair["note"] in chord["notes"] and pair["port"] == chord["port"] and
                       pair["channel"] == chord["channel"]]
            if len(matches) != 1 or matches[0] not in mapping:
                pair_mapping_ok = False
                continue
            ci = matches[0]
            pairs_by_chord[ci].append(pair)
            expected_off = min(pair["on_s"] + mapping[ci]["gate_s"], stop["time"])
            gate_errors.append(pair["off_s"] - expected_off)
        pair_mapping_ok &= all(len(v) == 3 for v in pairs_by_chord.values())
        stopped = [p for p in base["pairs"] if p["released_after_stop"]]
        checks.update({
            "every_attack_matches_a_unique_predeclared_slot": shape_ok,
            "every_due_attack_and_selected_probability_burst_is_complete": due_ok,
            "every_chord_matches_its_predeclared_note_lane_position": pitch_ok and bool(mapping),
            "every_velocity_matches_random_range_or_FIXED_protection": velocity_ok and bool(mapping),
            "every_chord_has_exactly_three_matched_note_pairs": pair_mapping_ok,
            "every_gate_or_stop_shortened_gate_matches_within_5ms": bool(gate_errors) and all(
                abs(value) <= TOLERANCE for value in gate_errors),
            "held_notes_released_within_5ms": len(stopped) == stop["active_notes"] and all(
                0 <= p["stop_release_delay_s"] <= TOLERANCE for p in stopped),
        })
        if case == "B1":
            varied = {v for chord in base["chords"] if chord["notes"] == C for v in chord["velocities"]}
            sample_checks = {"at_least_six_complete_two_note_cycles": duration >= 12,
                             "at_least_two_accepted_C_bursts": accepted >= 2,
                             "at_least_two_skipped_C_bursts": skipped >= 2,
                             "at_least_two_C_velocities_and_one_above_75": len(varied) >= 2 and max(varied, default=0) > 75}
        else:
            cycle = {"B2": 4, "B3": 2, "B4": 2, "B5": 1}[case]
            sample_checks = {"at_least_two_complete_scheduled_cycles": duration >= cycle * 2}
        measured = {"start_s": start["time"], "stop_s": stop["time"],
                    "duration_s": round(duration, 6), "chord_attacks": len(base["chords"]),
                    "matched_pairs": len(base["pairs"]), "accepted_C_bursts": accepted,
                    "skipped_C_bursts": skipped, "onset_errors": stats(onset_errors),
                    "gate_errors": stats(gate_errors), "stop_active_notes": stop["active_notes"],
                    "post_stop_observation_s": base["post_stop_observation_s"]}
    else:
        checks["selection_timing_contract_applied"] = False
    functional = all(checks.values())
    sufficient = bool(sample_checks) and all(sample_checks.values())
    return {"contract_revision": 2, "retrospectively_corrected": True,
            "correction_evidence": "analysis/custom17-batch-B1-B4-investigation-2026-10-10.json",
            "date": date, "release": release, "test": f"Batch B selection/timing {case}",
            "case": case, "midi_pass": functional and sufficient, "functional_pass": functional,
            "sample_sufficient": sufficient,
            "status": "fail" if not functional else "pass" if sufficient else "inconclusive",
            "checks": checks, "sample_checks": sample_checks, "owner_report": owner_report,
            "measured": measured, "assignments": assignments, "groups": group_results,
            "clock_analysis": clocks, "chords": base["chords"], "pairs": base["pairs"],
            "transport": transport, "capture_armed": armed, "capture_complete": complete,
            "raw_capture": str(path), "raw_sha256": base["raw_sha256"],
            "analysis_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "fixture_decoder_sha256": base["analysis_source_sha256"],
            "clock_analyzer_sha256": clocks["analysis_source_sha256"],
            "limits": "All captured events retained and strictly decoded. Exact declared case at 60 BPM; "
                "every scheduled attack, chord position, velocity, gate, clock and Stop checked. Only the "
                "C-major original-note 50% decisions in B1 may omit complete bursts; FIXED D-major is "
                "mandatory and velocity 75. Finite random coverage is not probability calibration. "
                "Settings are owner-declared. Host USB times are not electrical CV/Gate measurements."}
