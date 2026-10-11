"""Reproducible offline work/space baseline; never writes firmware or uses a device.

Counts Thumb instructions reached in bounded fixtures, including substituted
function entries. These are not CPU cycles, microseconds, jitter or whole-device
utilization. Each workload is recreated twice and must produce identical results.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from unicorn import UC_HOOK_CODE
from build_domino_extended import build_candidate
from build_custom_release import build_release, LABEL_ADDRESS, LABEL_CAPACITY
from probe_domino_extension_memory import probe
from probe_unison_release import pinned_images, IMAGES, UnisonMachine, FINAL_RELEASES
from test_domino_extended_scheduler import ClockPlayback
from test_domino_ui import DominoMenuFixture, STEPS as UI_STEPS, EXTRA as UI_EXTRA, STEP


class CounterHook:
    def __init__(self, machine, sections=()):
        self.pcs = Counter()
        self.sections = sections
        machine.uc.hook_add(UC_HOOK_CODE, self.observe)

    def observe(self, uc, pc, size, user):
        self.pcs[pc] += 1

    def result(self):
        buckets = Counter()
        for pc, n in self.pcs.items():
            label = "original_firmware_or_boundary"
            for section in self.sections:
                if section["address"] <= pc < section["address"] + section["data"]:
                    label = section["section"]
                    break
            buckets[label] += n
        return {"instructions": sum(self.pcs.values()),
                "by_linked_section": dict(sorted(buckets.items()))}


def measured(machine, action, sections=()):
    counter = CounterHook(machine, sections)
    action()
    return counter.result()


def workload_pass(images, linked, sections):
    rows = {}
    for name, image in images.items():
        parts = sections if name == "custom_12" else ()
        for allocation in range(3):
            e = UnisonMachine(image, 1, allocation)
            count = measured(e, e.release_prefix, parts)
            count["result"] = e.snapshot()
            rows[f"{name}/poly_alloc{allocation}/transition_8_events"] = count
            count = measured(e, lambda: [e.off(n) for n in FINAL_RELEASES], parts)
            count["result"] = e.snapshot()
            rows[f"{name}/poly_alloc{allocation}/final_4_releases"] = count
        for sounding in (False, True):
            e = UnisonMachine(image, 1, 0, voices=tuple(range(8)))
            if sounding:
                for note in range(60, 68):
                    e.on(note)
            per_call = []
            for _ in range(32):
                before = e.instructions
                e.output_ticks(1)
                per_call.append(e.instructions - before)
            rows[f"{name}/output_worker/{'8_active' if sounding else 'idle'}"] = {
                "instructions": sum(per_call), "calls": 32,
                "per_call_min": min(per_call), "per_call_max": max(per_call),
                "gate_transfer_byte": e.transfer_bytes[-1],
                "boundaries": dict(e.boundaries)}

    # r7 and Custom12 have equivalent four-voice default playback. Stock's
    # one-voice Domino output would be an inappropriate speed comparison.
    r7 = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r7.bin").read_bytes()
    assert hashlib.sha256(r7).hexdigest() == "54f04a3b2999e24694775251e9c588f4515fc4e7a5711e9a568420311eb829bc"
    for name, image in (("r7", r7), ("custom_12", images["custom_12"])):
        for workload in ("idle_clock", "primary_4_notes", "release_4_notes"):
            e = ClockPlayback(image, linked if name == "custom_12" else None)
            e.program(0, (60, 64, 67, 72))
            e.arm(100 if workload != "idle_clock" else 1000)
            when = 100
            if workload == "release_4_notes":
                e.tick(100)
                when = e.read_word(e.seq + 0x94) + 1
            row = measured(e, lambda: e.tick(when), sections if name == "custom_12" else ())
            row["midi_events"] = [event for event in e.events if event[0].startswith("midi_")]
            row["gates"] = e.gates
            rows[f"{name}/domino/{workload}"] = row
    for work in ("idle_clock", "primary_4_notes", "release_4_notes"):
        a, b = (rows[f"{n}/domino/{work}"] for n in ("r7", "custom_12"))
        assert a["midi_events"] == b["midi_events"] and a["gates"] == b["gates"]

    for count in (1, 4, 15):
        e = ClockPlayback(images["custom_12"], linked)
        e.program(0, (60, 64, 67, 72), gate=1)
        e.extension(0, 0, count)
        e.arm(100)
        row = measured(e, lambda: e.tick(100), sections)
        row["queued_repeats"] = e.byte_at(0x20012040)
        assert row["queued_repeats"] == count - 1
        rows[f"custom_12/domino/plan_{count}_attacks"] = row
        if count > 1:
            # End the initial chord before measuring the next queued attack.
            e.tick(e.read_word(e.seq + 0x94) + 1)
            next_on = e.read_word(0x20012050)
            assert next_on + 1 > e.clock_time
            row = measured(e, lambda: e.tick(next_on + 1), sections)
            row["midi_events"] = [v for v in e.events if v[0] == "midi_on"]
            assert len(row["midi_events"]) == 4
            rows[f"custom_12/domino/repeat_attack_{count}_plan"] = row

    for name, image in (("r7", r7), ("custom_12", images["custom_12"])):
        for page in (range(5) if name == "custom_12" else (0,)):
            m = DominoMenuFixture(image)
            m.call(0x08044148, m.seq, 0)
            m.write(UI_STEPS, STEP * 64)
            if name == "custom_12":
                m.byte(UI_EXTRA + 0x20, page)
            row = measured(m, lambda: m.input(row=7, col=0), sections if name == "custom_12" else ())
            row["title"] = m.title()
            row["labels"] = m.labels()
            assert ("Step 1" if page == 0 else "Note 1") in row["title"]
            rows[f"{name}/ui/note_page_{page + 1}"] = row
    return rows


def main():
    images = pinned_images()
    manifest = json.loads((ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.json").read_text())
    # Rebuild in memory to recover the linker's audited free ranges.
    r11, built, report = build_candidate((ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes(),
        include_format=True, include_ui=True, include_playback=True, include_emitter=True)
    assert hashlib.sha256(r11).hexdigest() == manifest["image_sha256"]
    _, custom, _ = build_release((ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.syx").read_bytes())
    assert custom == images["custom_12"]
    free = []
    label_end = LABEL_ADDRESS + LABEL_CAPACITY
    for start, end in built.free_ranges:
        if start < label_end and end > LABEL_ADDRESS:
            if start < LABEL_ADDRESS: free.append((start, LABEL_ADDRESS))
            if label_end < end: free.append((label_end, end))
        else:
            free.append((start, end))
    assert sum(b-a for a,b in free) == report["free_bytes"] - LABEL_CAPACITY
    sections = manifest["sections"]
    linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in manifest["symbols"].items()})
    first = workload_pass(images, linked, sections)
    second = workload_pass(images, linked, sections)
    assert first == second, "Fresh fixture runs must be identical"
    ram = probe(ROOT / IMAGES["custom_12"][0], IMAGES["custom_12"][1])
    by_object = Counter()
    for section in sections:
        by_object[section["object"]] += section["data"]
    result = {
        "date": "2026-10-05", "successful": True,
        "metric": "Reached Thumb instructions, not cycles or device elapsed time",
        "fresh_passes": 2, "identical_passes": True,
        "input_images": {n: hashlib.sha256(i).hexdigest() for n, i in images.items()},
        "flash": {"image_bytes": len(custom),
            "audited_free_bytes": sum(b-a for a,b in free),
            "largest_audited_free_range": max(b-a for a,b in free),
            "audited_free_ranges": [[hex(a), hex(b)] for a,b in free],
            "r11_linked_section_bytes": sum(by_object.values()),
            "r11_section_bytes_by_object": dict(by_object),
            "custom12_identity_slot_bytes": LABEL_CAPACITY,
            "limits": "Only existing audited replacement regions; not total MCU flash availability. Changed bytes are not a code-size metric."},
        "ram": {"verified_custom12_bootstrap": ram,
            "domino_per_sequencer": {"step_allocation": 7936, "original_step_records": 1088,
                "extension_records": 1024, "unassigned_step_tail": 5824,
                "extra_allocation": 1200, "global_extension": 5,
                "transient_reset_region": 392, "two_repeat_queues_within_transient_region": 360},
            "additional_heap_allocation": 0,
            "limits": "Extension uses existing mode-specific buffers. Unassigned tails are not certified available to unrelated modes; no stack high-water or interrupt concurrency measurement."},
        "storage": {"legacy_domino_record_bytes": 1735, "custom12_domino_record_bytes": 2767,
            "increase_per_pattern_bytes": 1032, "domino_format": 10,
            "limits": "Serialized record lengths, excluding project/container overhead; r7 and older reject format 10."},
        "workloads": first,
        "limits": {"allocation_and_worker": "Real allocation, envelope release, gate shadow and output worker; calibration selection, physical DAC and gate transfers substituted. No full boot or event scheduling.",
            "domino_clock": "Real 0x0802c7a8 with one active sequencer and injected clock; MIDI transport, CV envelopes, gate writes, random/modulation and pitch helpers use existing fixture substitutes. Not a four-sequencer stress test.",
            "ui": "Real dispatcher, editor and text formatting; post-scan events supplied, OLED, undo capture and unpressed Shift paths substituted.",
            "comparison": "r7 and Custom12 default Domino cases assert matching MIDI events and gate states. Repeat/page additions have no equivalent r7 workload.",
            "measurement": "Instrumentation counts stub entries when reached; no simulated peripheral latency. No performance optimization or firmware change is made."}}
    path = ROOT / "analysis/firmware-efficiency-baseline.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(f"PASS: {len(first)} workloads, two identical fresh passes; {result['flash']['audited_free_bytes']} audited free bytes")
    for key, row in first.items():
        print(f"{key}: {row['instructions']} instructions")


if __name__ == "__main__":
    main()
