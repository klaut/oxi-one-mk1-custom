"""Summarize outgoing MIDI clock timing from a completed receive-only capture.

Use the clock-inclusive listener. This reports host USB receipt times and does
not establish the device timer configuration or electrical CV/Gate timing.
"""
import argparse
import hashlib
import json
from pathlib import Path

from analyze_domino_trigger_capture import stats


def summarize(path, *, tempo, previous_tempo, date):
    path = Path(path)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    started = [row for row in rows if row["event"] == "capture_started"]
    complete = [row for row in rows if row["event"] == "capture_complete"]
    incoming = [row for row in rows if row["event"] == "incoming"]
    if len(started) != 1 or len(complete) != 1:
        raise ValueError("One capture start and completion required")
    if (started[0]["midi_messages_sent"] != 0 or complete[0]["status"] != 0
            or complete[0]["interrupted"]):
        raise ValueError("Require a completed, uninterrupted receive-only capture")
    if len(incoming) != complete[0]["received_packets"]:
        raise ValueError("Clock-inclusive capture must retain every received packet")
    if tempo <= 0 or previous_tempo <= 0:
        raise ValueError("Both tempos must be positive")
    runs, current, outside = [], None, []
    for row_index, row in enumerate(rows):
        if row["event"] != "incoming" or row["source_port"] != 1:
            continue
        # MIDI realtime status bytes may occur between any other message bytes.
        # The separate fixture analyzer rejects unexpected non-realtime data.
        for byte_index, byte in enumerate(bytes.fromhex(row["hex"])):
            event = {"time_s": row["elapsed_s"], "row": row_index,
                     "byte_index": byte_index}
            if byte == 0xFA:
                if current is not None:
                    raise ValueError("Start before previous Stop")
                current = {"start": event, "clocks": [], "stop": None}
                runs.append(current)
            elif byte == 0xFC:
                if current is None:
                    raise ValueError("Stop without Start")
                current["stop"] = event
                current = None
            elif byte == 0xF8:
                (current["clocks"] if current is not None else outside).append(event)
    if current is not None or not runs:
        raise ValueError("Every run must contain captured Start and Stop")
    expected = 60 / tempo / 24
    previous = 60 / previous_tempo / 24
    for run in runs:
        clocks = run["clocks"]
        intervals = [b["time_s"]-a["time_s"] for a, b in zip(clocks, clocks[1:])]
        if len(intervals) < 25:
            raise ValueError("Require at least 26 clock pulses per run")
        run.update(
            clock_pulses=len(clocks),
            start_to_first_clock_s=round(clocks[0]["time_s"]-run["start"]["time_s"], 6),
            first_clock_interval_s=round(intervals[0], 6),
            first_interval_minus_expected_s=round(intervals[0]-expected, 6),
            first_interval_minus_previous_s=round(intervals[0]-previous, 6),
            first_25_intervals_s=[round(value, 6) for value in intervals[:25]],
            later_clock_intervals=stats(intervals[1:]),
            first_to_25th_clock_s=round(clocks[24]["time_s"]-clocks[0]["time_s"], 6),
            unusual_intervals=[{"interval_number": i+1, "duration_s": round(value, 6)}
                               for i, value in enumerate(intervals)
                               if abs(value-expected) > .005],
            checks={
                "first_clock_within_5ms_of_start": abs(clocks[0]["time_s"]-run["start"]["time_s"]) <= .005,
                "first_interval_matches_new_tempo_within_5ms": abs(intervals[0]-expected) <= .005,
                "first_interval_matches_previous_tempo_within_5ms": abs(intervals[0]-previous) <= .005,
                "all_later_intervals_match_new_tempo_within_5ms": all(abs(value-expected) <= .005 for value in intervals[1:]),
            })
    return {"date": date, "raw_capture": str(path),
            "raw_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "analysis_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "tempo_bpm": tempo, "previous_tempo_bpm": previous_tempo,
            "tempo_source": "Owner-reported guided setup; not read from device state",
            "expected_clock_interval_s": expected,
            "previous_clock_interval_s": previous,
            "received_packets": complete[0]["received_packets"],
            "incoming_records": len(incoming), "midi_messages_sent": 0,
            "clocks_outside_transport": outside, "runs": runs,
            "limits": "Port-1 host USB receipt timing, with 5 ms comparison tolerance. Pulses in one packet share a receipt timestamp. The outgoing clock observation does not identify an underlying hardware register or establish electrical CV/Gate behavior. Interpret alongside the separate strict note/gate/transport fixture analysis."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tempo", type=int, required=True)
    parser.add_argument("--previous-tempo", type=int, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    report = summarize(args.capture, tempo=args.tempo, previous_tempo=args.previous_tempo,
                       date=args.date)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    compact = {key: value for key, value in report.items() if key != "runs"}
    compact["runs"] = [{key: value for key, value in run.items() if key != "clocks"}
                       for run in report["runs"]]
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    main()
