"""Prepare seven volatile MIDI clips and native expectations; no device I/O.

The native serializer, RAM importer, scanned Play, timer IRQ, main clock and
Stop execute. Timer register effects, RNG, modulation sources, USB and analog
boundaries are supplied. Internal timer preflight is not USB-clock validation.
"""
from collections import Counter
import hashlib
import heapq
import json
from pathlib import Path

from domino_start_clock_playback import ClockedPlayFixture, NOW
from domino_start_clock_reference import TIMER_IRQ, TIMER_STOP, TEMPO, CR1, CEN
from native_mode_qa import NativeModeFixture, pinned_images, MODE_NAMES
from probe_playback_transitions import TransitionFixture
from probe_domino_first_play import SERIALIZED
from oxi_mode_patterns import validate_pattern, ram_frame, validate_frame, crc_words
from test_oxi_remote_pattern import feed

ROOT = Path(__file__).resolve().parents[1]
DURATION = 8.25
PITCH_CYCLES = (
    ((60,), (64,), (67,), (72,)),
    ((67, 60, 64),) * 4,
    ((60, 63, 67), (61, 64, 68), (62, 65, 69), (63, 66, 70)),
    ((60, 61, 62, 63),) * 4,
    None,
    ((60, 63, 66, 69),) * 4,
    ((60, 64, 67),) * 4,
)


class ClockedModeFixture(ClockedPlayFixture):
    program = TransitionFixture.program

    def __init__(self, image, mode, sequence=2):
        super().__init__(image, sequence)
        self.sequence = sequence
        NativeModeFixture.initialize_mode(self, mode)
        self.write(self.seq + 0x24, bytes((2,)) * 8)  # 1/4 rate, all lanes.
        self.write(self.seq + 0xF5, bytes((3,)) * 8)  # Four steps, all lanes.
        self.stub(0x08006CE0, lambda m, a: crc_words(m.read(a[0], a[1] * 4)))
        self.note_trace = []
        for address, kind in ((0x0802907C, "on"), (0x08028FF8, "off")):
            def observe(m, a, kind=kind):
                m.note_trace.append({"time": round((m.u32(0x200092C8) - NOW) / 10000, 4),
                    "kind": kind, "channel": a[0] + 1, "note": a[1],
                    "velocity": a[2] if kind == "on" else 0})
            self.stub(address, observe)

    def start_clock(self):
        self.half(TEMPO, 600)
        self.word(0x200001E0, 600)
        self.word(0x200092C8, NOW)
        self.word(0x2000A108, NOW)
        self.note_trace.clear()
        self.frames(12, panels=(25,))
        self.frames(12)
        assert self.u8(0x20006E19) == 2 and self.timer.registers[CR1] & CEN

    def deadlines(self):
        values = [self.u32(self.seq + 0x74 + i * 4) for i in range(16)]
        if self.mode == 6:
            values += super().deadlines()
        return values


def make_clip(image, mode, sequence=2):
    m = ClockedModeFixture(image, mode, sequence)
    words = m.call(0x080340A8, m.seq, 0, SERIALIZED, 0)
    blob = validate_pattern(m.read(SERIALIZED, words * 4))
    return ram_frame(blob, sequence)


def preflight(image, mode, wire):
    sequence, _ = validate_frame(wire)
    m = ClockedModeFixture(image, (mode + 1) % 7, sequence)
    for address in (0x08020D0C, 0x08020A1C, 0x08054418):
        m.stub(address)
    m.stub(0x08059F24, lambda m, a: m.byte(0x200000F8, a[0]))

    def forbidden(m, args):
        raise AssertionError("Persistent write reached during MIDI clip preflight")

    for address in (0x0802426C, 0x080243A4, 0x08024488, 0x0803313C,
                    0x080232D8, 0x08054F44, 0x08054F24):
        m.stub(address, forbidden)
    feed(m, wire, 64)
    assert m.u8(m.seq + 1) == mode and m.u8(m.seq + 0x2E4) == sequence
    assert m.read(m.seq + 0x24, 8) == bytes((2,)) * 8
    assert m.read(m.seq + 0xF5, 8) == bytes((3,)) * 8
    m.mode = mode
    m.start_clock()
    stop = NOW + round(DURATION * 10000)
    pending, seen = [NOW, stop], set()
    counts = m.timer.active_arr + 1
    next_clock = NOW + (counts + 99) // 100
    heapq.heappush(pending, next_clock)
    while pending:
        when = heapq.heappop(pending)
        if when in seen or when > stop:
            continue
        seen.add(when)
        if when == next_clock:
            m.timer.overflow()
            m.call(TIMER_IRQ)
            counts += m.timer.active_arr + 1
            next_clock = NOW + (counts + 99) // 100
            heapq.heappush(pending, next_clock)
        m.tick(when)
        for deadline in m.deadlines():
            for value in (deadline, deadline + 1):
                if when < value <= stop and value not in seen:
                    heapq.heappush(pending, value)
    m.call(TIMER_STOP)
    m.byte(0x20006E19, 0)
    m.call(0x08047BC8, m.seq, 0)
    active = Counter()
    for event in m.note_trace:
        key = event["channel"], event["note"]
        if event["kind"] == "on":
            assert not active[key], ("overlapping note", mode, event)
            active[key] += 1
        else:
            assert active[key], ("unowned release", mode, event)
            active[key] -= 1
    assert not +active and not any(m.gates)
    before = list(m.note_trace)
    for when in (stop + 1, stop + 10000, stop + 20000):
        m.tick(when)
    assert m.note_trace == before
    attacks = [e for e in before if e["kind"] == "on"]
    assert attacks and all(e["channel"] == sequence + 1 and e["velocity"] == 75 for e in attacks)
    if PITCH_CYCLES[mode] is not None:
        expected = [(step, pitch) for step in range(9) for pitch in PITCH_CYCLES[mode][step % 4]]
        assert len(attacks) == len(expected)
        for event, (when, pitch) in zip(attacks, expected):
            assert event["note"] == pitch and abs(event["time"] - when) < .001
    else:
        assert len(attacks) == 9 and all(60 <= e["note"] <= 71 for e in attacks)
        assert all(abs(e["time"] - beat) < .001 for beat, e in enumerate(attacks))
    return {"events": before, "note_on_count": len(attacks), "clean_Stop": True,
            "post_Stop_silence": True, "actual_native_RAM_load": True}


def prepare(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    images = pinned_images()
    cases = []
    for mode, name in enumerate(MODE_NAMES):
        old, new = (make_clip(images[k], mode) for k in ("custom19", "custom20"))
        assert old == new
        reference, candidate = (preflight(images[k], mode, new) for k in ("custom19", "custom20"))
        assert reference == candidate
        path = folder / (name.lower() + ".syx")
        path.write_bytes(new)
        cases.append({"mode": name, "mode_id": mode, "file": path.name,
            "sha256": hashlib.sha256(new).hexdigest(), "wire_bytes": len(new),
            "pitch_cycle": PITCH_CYCLES[mode], "native_preflight": candidate,
            "stochastic_live_contract": "Chromatic C60..B71, exactly one attack at each beat 0..8, balanced releases; random pitches are not compared event by event" if mode == 4 else None})
    result = {"successful": True, "device_io": False, "release": "6.0.8-custom.20",
        "sequencer": 3, "receiver_routing_required": "USB Port 1, MIDI channel 3",
        "tempo_bpm": 60, "ppqn": 24, "duration_s": DURATION,
        "volatile_command": "5/11, explicit zero-based sequencer 2",
        "baseline": "Custom19 native serialization and full expected MIDI trace are identical",
        "capture_timing_tolerance_s": .005,
        "fixture_limits": __doc__.strip(), "cases": cases}
    (folder / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.output)
    print(json.dumps({"successful": result["successful"], "cases": len(result["cases"]),
                      "device_io": False, "manifest": str(args.output / "manifest.json")}))
