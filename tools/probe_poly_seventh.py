"""Compare ordinary Poly scans with a Domino write watch on the same firmware.

The matrix samples, clock inputs, CRC and external hardware boundaries are
supplied by the existing offline fixtures. Never writes a note-order byte.
"""
from collections import Counter
import json

import unicorn
from build_rhythm_space import IMAGE, ROOT, baseline, build, require, region, sha
from firmware_machine import FirmwareMachine
from native_mode_qa import NativeModeFixture
from oxi_mode_patterns import crc_words, validate_pattern
from probe_playback_transitions import SERIALIZED

REPORT = ROOT / "analysis/custom22-poly-seventh.json"
RESET = 0x0803DEB4
NOTE = 0x08040504
SERIALIZE = 0x080340A8
PITCHES = (6, 0, 4, 3, 5, 1, 2)


class Watched(NativeModeFixture):
    # Reproduce the previous fixture exactly without changing the firmware.
    watch_domino_flag = True


def isolated(image, watch):
    """No UI, transfer, helper substitutions or input order initialization."""
    m = FirmwareMachine(image)
    seq, steps, extra = 0x10001860, 0x1000DFCC, 0x1000700C
    m.word(seq+4, steps)
    m.word(seq+8, extra)
    m.byte(extra+0x33, 7)
    if watch:
        m.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, lambda *_: None,
                      begin=steps, end=steps)
    m.call(RESET, seq, 0)
    return list(m.read(steps, 7))


def fixture(image, seq, cls):
    m = cls(image, 1, seq, 3)
    m.stub(0x08006CE0, lambda machine, a: crc_words(machine.read(a[0], a[1]*4)))
    m.call(0x0804BC54, m.seq, 1)
    m.byte(m.seq+0x273, 1)  # Chromatic
    m.byte(m.seq+0x272, 60)
    # Idle selection as initialized at 0x0804c170..17a. The abbreviated boot
    # in this fixture omits that setup. This field is outside step storage.
    m.half(m.seq+0x5E4, 0xFFFF)
    require(m.u8(m.extra+0x33) == 7, "Poly capacity")
    return m


def tap(m, row, index):
    m.word(0x200092C8, 1000 + 500*index)
    m.frames(12, ((0,row),))
    m.frames(12)
    return m.u8(m.steps+61)


def save(m):
    m.write(SERIALIZED, bytes(8192))
    words = m.call(SERIALIZE, m.seq, m.steps, SERIALIZED, 0)
    return validate_pattern(m.read(SERIALIZED, 4*words))


def load(m, blob):
    m.write(SERIALIZED, blob)
    require(m.call(SERIALIZE, m.seq, SERIALIZED, m.steps, 4) == 7864, "Poly load")


def exercise(image, sequence, cls):
    m = fixture(image, sequence, cls)
    first = list(m.read(m.steps, 7))
    counts = [tap(m, row, i) for i, row in enumerate(PITCHES[:6])]
    six = save(m)
    counts.append(tap(m, PITCHES[-1], 6))
    seven = save(m)
    notes = list(m.read(m.steps+7, 7))
    tap(m, 7, 7)
    overflow = list(m.read(m.steps+7, 7))
    if cls is NativeModeFixture:
        require(first == list(range(6,-1,-1)) and counts == list(range(1,8)), "Early steal")
        require(notes == list(PITCHES) and overflow == [7,*PITCHES[1:]], "Eighth input")
        resume = fixture(image, sequence, cls)
        load(resume, six)
        require(tap(resume, PITCHES[-1], 6) == 7 and
                list(resume.read(resume.steps+7, 7)) == notes, "Seventh after loading six")
        require(tap(resume, 3, 7) == 6 and tap(resume, 7, 8) == 7, "Delete/refill")
        require(sorted(resume.read(resume.steps+7, 7)) == [0,1,2,4,5,6,7],
                "Refilling changed an unrelated pitch")
    t = fixture(image, sequence, cls)
    load(t, seven)
    require(list(t.read(t.steps+7, 7)) == notes, "Reload lost notes")
    order = list(t.read(t.steps, 7))
    t.start()
    t.output_ticks(12)
    ons = [e[2] for e in t.trace if e[0] == "midi_on"]
    cv = t.snapshot()["cv_notes"]
    gate = t.snapshot()["gate_shadow"]
    expected = sorted(x+60 for x in notes if x != 255)
    require(sorted(ons) == expected and cv[:len(ons)] == expected and
            gate == (1 << len(ons))-1, "Playback disagrees with saved pitches")
    t.button(21)
    t.output_ticks()
    offs = [e[2] for e in t.trace if e[0] == "midi_off"]
    require(Counter(ons) == Counter(offs) and t.quiet(), "Stop left active notes")
    return dict(sequence=sequence+1, initial_order=first, note_counts=counts,
                pitch_bytes_after_seven=notes, pitch_bytes_after_eight=overflow,
                saved_seven_input_sha256=sha(seven), reloaded_order=order,
                midi_on=ons, sorted_cv_ram=cv, gate_mask=gate, midi_off=offs,
                quiet_after_stop=True)


def capacity_checks(image):
    m = fixture(image, 0, NativeModeFixture)
    results = []
    for n in range(2,8):
        m.byte(m.extra+0x33, n)
        for step in range(128):
            m.call(RESET, m.seq, step)
            p = m.steps + 62*step
            require(list(m.read(p, n)) == list(reversed(range(n))), "Bad initial order")
            for slot in range(n):
                pitch = (slot + step) % 12
                require(m.call(NOTE, m.seq, step, pitch, 0, stack=(1,)) == slot, "Bad slot")
            require(m.u8(p+61) == n, "Early replacement")
        full = save(m)
        t = fixture(image, 0, NativeModeFixture)
        load(t, full)
        for step in range(128):
            a, b = m.steps + 62*step, t.steps + 62*step
            require(m.read(a+7, 55) == t.read(b+7, 55), "Stored step changed")
            require(list(t.read(b, n)) == list(reversed(range(n))), "Bad reloaded order")
        require(save(t) == full, "Re-save changed dense pattern")
        results.append({"capacity": n, "full_steps":128, "pattern_sha256":sha(full)})
    return results


def main():
    old = baseline()
    new = IMAGE.read_bytes()
    require(build(old)[0] == new, "Unverified candidate")
    stock = (ROOT/"firmware/decoded/oxi_one_6_0_8.bin").read_bytes()
    require(sha(stock) == "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d",
            "Stock control changed")
    paths = [(RESET,0x0803DF4E), (NOTE,0x0804076C), (0x0803571E,0x08035766)]
    for a,b in paths:
        require(region(stock,a,b) == region(old,a,b) == region(new,a,b), "Poly code changed")
    controls = {}
    for label, image in (("stock",stock), ("Custom22",old), ("compact",new)):
        controls[label] = {"plain":isolated(image, False), "no_op_watch":isolated(image, True)}
        require(controls[label]["plain"] == [6,5,4,3,2,1,0], "Unexpected reset")
    data = []
    for fw in (old, new):
        data.append({"normal":[exercise(fw,i,NativeModeFixture) for i in range(4)],
                     "watch_control":[exercise(fw,i,Watched) for i in range(4)],
                     "dense":capacity_checks(fw)})
    require(data[0] == data[1], "Compact candidate changed Poly")
    report = dict(unicorn=unicorn.__version__, before_sha256=sha(old), after_sha256=sha(new),
                  same_stock_ranges_end_exclusive=[[hex(a),hex(b)] for a,b in paths],
                  isolated_reset=controls, both_images_match=True, results_per_image=data[0],
                  pad_input_order=list(PITCHES)+[7],
                  normal_checks="All four sequencers. Also verified adding note 7 after reloading six, deleting a middle pitch and refilling without losing the others.",
                  limits="Real scanner/dispatcher and serializer in emulator. Synthetic electrical samples, software CRC, supplied idle selection and first clock. No device, analog, power-cycle or flash test. 255 is empty.")
    REPORT.write_text(json.dumps(report, indent=2)+"\n")
    print(REPORT, "all four sequencers and all six capacities matched")


if __name__ == "__main__":
    main()
