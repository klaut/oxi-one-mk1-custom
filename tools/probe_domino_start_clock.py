"""Reproduce the captured startup-clock fault and check a bounded correction.

This component probe is not packaging, complete regression acceptance, device
installation or hardware verification. See the two fixture modules for supplied
timer, scan, source and output boundaries.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"), str(ROOT/"tests")]
from build_domino_parity6 import build_clocked
from domino_start_clock_reference import NativeClockStart
from domino_start_clock_playback import play_case

EXPECTED = [75,81,89,99,69,75,83,93,61,67,75,85,51,57,65,75]
PINNED = (
    ("official608", "firmware/decoded/oxi_one_6_0_8.bin",
     "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
    ("custom15", "firmware/experimental/oxi_one_6_0_8_custom_15.bin",
     "19c9f9aa634ba95752275749fb22a995447a928389d7affecbe927a76854489a"))


def probe(image, manifest, *, software_updates_per_start=0):
    assert hashlib.sha256(image).hexdigest() == manifest["image_sha256"]
    controls, clock_cases, playback = [], [], []
    historical = {}
    for label, name, digest in PINNED:
        binary = (ROOT/name).read_bytes()
        assert hashlib.sha256(binary).hexdigest() == digest
        historical[label] = binary
        for old, new in ((60,30),(30,60),(60,60)):
            m = NativeClockStart(binary)
            row = m.transition(old,new)
            assert row["all_periods_match_new_tempo"] == (old == new)
            assert not row["pending_update_irq_at_start"]
            controls.append(dict(row,image=label,image_sha256=digest,boot_writes=m.boot_writes))
    for old, new in ((60,30),(30,60),(60,60),(20,300),(300,20),(59.9,60.1)):
        row = NativeClockStart(image).transition(old,new)
        assert row["all_periods_match_new_tempo"]
        assert not row["pending_update_irq_at_start"]
        updates = row["software_update_events_during_start"]
        assert len(updates) == software_updates_per_start
        assert all(event["cause"] == "software_UG" and not event["update_flag"]
                   for event in updates)
        clock_cases.append(row)
    for label, binary, sequences, transitions in (
        ("custom15",historical["custom15"],(0,),((60,30),(30,60),(60,60))),
        ("candidate",image,range(4),((60,30),(30,60),(60,60)))):
        for sequence in sequences:
            for old,new in transitions:
                row = play_case(binary,sequence=sequence,old_bpm=old,new_bpm=new)
                attacks = row["attacks"]
                assert len(attacks) >= 33
                for i,attack in enumerate(attacks):
                    assert attack["notes"] == [48,52,55]
                    assert attack["velocities"] == [EXPECTED[i%16]]*3
                period = row["sequencer_interval_ticks"]
                assert {p["off"]-p["on"] for p in row["pairs"] if not p["released_by_stop"]} == {period//8}
                boundary = attacks[16]["when"]-attacks[15]["when"]
                first_cycle = attacks[16]["when"]-attacks[0]["when"]
                expected = period/4
                intervals = [b["when"]-a["when"] for a,b in zip(attacks,attacks[1:])]
                passing = all(abs(value-expected) <= 5 for value in intervals)
                assert passing == (label == "candidate" or old == new)
                row.update(image=label,image_sha256=hashlib.sha256(binary).hexdigest(),
                           first_cycle_boundary_ticks=boundary,first_cycle_ticks=first_cycle,
                           expected_attack_interval_ticks=expected,
                           every_attack_interval_within_five_ticks=passing)
                playback.append(row)
    paths = (Path(__file__),ROOT/"tools/domino_start_clock_reference.py",
             ROOT/"tools/domino_start_clock_playback.py",ROOT/"tools/firmware_machine.py",
             ROOT/"tools/probe_domino_first_play.py",ROOT/"tools/probe_domino_ui_retention.py")
    return {"successful":True,"date":"2026-10-07","scope":__doc__.strip(),
            "image_sha256":manifest["image_sha256"],"output_syx_sha256":manifest["output_syx_sha256"],
            "native_clock_controls":controls,"candidate_clock_cases":clock_cases,
            "clock_interleaved_playback_cases":playback,
            "native_tempo_units":"0.1 BPM; this probe uses 300/600 for displayed 30/60 BPM",
            "limits":"The explicit ARR preload/overflow model supplies peripheral effects and IRQ instants. Actual timer setup, Start, Stop, IRQ, scanned Play, master-clock service, period calculator, modulation router and note/release paths execute. Independent hardware/source boundaries remain. The earlier first-burst fixture used raw tempo values 30/60; those were synthetic inputs, not displayed 30/60 BPM. Historical reports are retained. This probe uses the displayed-tempo scaling and checks more than two complete interleaved cycles.",
            "timer_reference":"https://www.st.com/resource/en/reference_manual/dm00031020-stm32f405-407-415-417-437-455-469-application-note-stmicroelectronics.pdf",
            "sources":{str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}}


def main():
    _,image,manifest = build_clocked((ROOT/"firmware/vendor/oxi_one_6_0_8.syx").read_bytes())
    report = probe(image,manifest)
    path = ROOT/"analysis/domino-start-clock-initial-probe-2026-10-07.json"
    path.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"successful":True,"candidate_clock_cases":len(report["candidate_clock_cases"]),
                      "native_clock_controls":len(report["native_clock_controls"]),
                      "playback_cases":len(report["clock_interleaved_playback_cases"]),
                      "image_sha256":report["image_sha256"],"output":str(path)},indent=2))


if __name__ == "__main__":
    main()
