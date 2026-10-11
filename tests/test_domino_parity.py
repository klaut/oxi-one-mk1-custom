"""Compare complete bounded Domino bursts with pinned MkII instructions.

The MkI clock, queues, accumulator, planner and output routing execute actual
instructions. The MkII note preparation, articulation, queues, accumulator and
releases also execute actual instructions. Sources, identity scale conversion,
external clocks and physical I/O are fixtures, described in the shared harness.
These comparisons do not establish hardware timing, voltages or boot behavior.
"""
from pathlib import Path
import heapq
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_extended import build_candidate
from domino_repeat_reference import (MkIIRepeatMachine, ObservedMkIPlayback,
    NativeMkIModulationPlayback, FullMkIClockPlayback, REF_STEPS, REF_EXTRA)
from test_domino_extended_playback import STEPS, EXTRA


class DominoParityTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.image, cls.linked, cls.report = build_candidate(cls.source,
            include_format=True, include_ui=True, include_playback=True,
            include_emitter=True, optimization="domino_parity")

    def pair(self, notes=(60, 64, 67), *, sequence=0, gate=50, glide=0,
             velocity=75, repeats=4, duration=1, c0=0, c1=0, rng=0, rpt=0,
             offset=0, accumulator=(1, 2, 0, 7, 0, 0, 0, -128, 0),
             global_=(0, 7, 0, -128, 0), mods=None, hold=0, real_pitch=False):
        m = MkIIRepeatMachine(sequence=sequence, real_pitch=real_pitch)
        k = ObservedMkIPlayback(self.image, self.linked, sequence=sequence)
        k.real_pitch = real_pitch
        m.program(notes, gate=gate, glide=glide, velocity=velocity, repeats=repeats,
                  duration=duration, c0=c0, c1=c1, repeat_random=rng,
                  repeat_probability=rpt, offset=offset, accumulator=accumulator)
        m.write(REF_EXTRA + 0x402, bytes(x & 255 for x in global_))
        k.program(0, notes, gate=gate, velocity=velocity, glide=glide)
        k.extension(0, 0, repeats | (duration - 1) << 4)
        k.extension(0, 2, (c0 & 15) | (c1 & 15) << 4)
        k.extension(0, 4, (rng & 15) << 4 | rpt)
        k.extension(0, 15, offset)
        k.settings(accumulator, global_)
        m.modulations = dict(mods or {})
        k.modulations = dict(mods or {})
        m.hold = hold
        k.hold_override = hold
        return m, k

    def start(self, m, k):
        k.arm(100)
        m.start()
        k.tick(100)
        # Isolate this burst from subsequent primary trigger-lane deadlines.
        k.word(k.seq + 0x74, 0xFFFFFFFF)
        self.assert_attacks(m, k, "initial")
        self.assert_state(m, k)

    def assert_attacks(self, m, k, context, *, omitted_reference_offs=()):
        self.assertEqual([(x[2], x[3]) for x in k.events if x[0] == "midi_on"],
                         [(x[2], x[3]) for x in m.output if x[0] == "midi_on"], context)
        self.assertEqual([x[2:6] for x in k.events if x[0] == "cv_on"],
                         [x[2:6] for x in m.output if x[0] == "cv_on"], context)
        reference_offs = [x[2] for x in m.output if x[0] == "midi_off"]
        for pitch in omitted_reference_offs:
            self.assertIn(pitch, reference_offs, context)
            reference_offs.remove(pitch)
        self.assertEqual([x[2] for x in k.events if x[0] == "midi_off"], reference_offs, context)
        reference_order = [(x[0], x[2], x[3] if x[0] == "midi_on" else None)
                           for x in m.output if x[0] in ("midi_on", "midi_off")]
        for pitch in omitted_reference_offs:
            reference_order.remove(("midi_off", pitch, None))
        self.assertEqual([(x[0], x[2], x[3] if x[0] == "midi_on" else None)
                          for x in k.events if x[0] in ("midi_on", "midi_off")],
                         reference_order, context)

    def assert_state(self, m, k):
        self.assertEqual(bytes(k.uc.mem_read(STEPS + 0x446, 9)), m.accumulator_state()[0])
        self.assertEqual(bytes(k.uc.mem_read(EXTRA + 0x10, 5)), m.accumulator_state()[1])
        self.assertEqual(k.random_reads, m.random_reads)

    def burst(self, m, k, *, change=None, context=None, omitted_reference_offs=None):
        self.start(m, k)
        plan = m.plan()
        actual = [(k.byte_at(EXTRA + 0x4c + i * 12),
                   k.read_word(EXTRA + 0x50 + i * 12),
                   k.read_word(EXTRA + 0x54 + i * 12)) for i in range(k.byte_at(EXTRA + 0x40))]
        self.assertEqual(actual, plan, context)
        initial_off = m.u32(m.seq + 0xCC)
        ticks = {initial_off, initial_off + 1} if initial_off != 0xFFFFFFFF else set()
        for velocity, on, off in plan:
            ticks.update((on, on + 1, off, off + 1))
        ticks.update(range(max(ticks or {100}) + 1, max(ticks or {100}) + 18))
        for t in sorted(x for x in ticks if 100 < x < 0xFFFFFFFF):
            if change:
                change(m, k, t)
            m.tick(t)
            k.tick(t)
            self.assert_attacks(m, k, (context, t), omitted_reference_offs=(omitted_reference_offs or {}).get(t, ()))
            self.assert_state(m, k)

    def test_chord_inversions_duplicates_and_repeat_random_match_reference(self):
        cases = 0
        for notes in ((60,), (60, 64), (67, 60, 64), (60, 60, 64, 67)):
            for rng in (-7, 0, 7):
                for percent in (0, 49, 50, 99):
                    m, k = self.pair(notes, sequence=cases % 4, rng=rng)
                    m.percent = k.percent = percent
                    m.raw_random = k.raw_random = 5
                    self.burst(m, k, context=(notes, rng, percent))
                    cases += 1
        self.coverage["chord_and_random_bursts"] = cases

    def test_nonzero_fixed_and_changing_modulation_matches_reference(self):
        cases = 0
        for initial, changed in (({0: 5, 1: 2, 2: 1, 3: 10, 8: 7},
                                 {0: 15, 1: 3, 2: 2, 3: 20, 8: 17}),
                                ({0: -100, 1: -7, 2: -3, 3: -90, 8: -20},
                                 {0: 120, 1: 25, 2: 3, 3: 80, 8: 100})):
            for hold in (0, 1):
                for moving in (False, True):
                    m, k = self.pair(gate=25, glide=13, mods=initial, hold=hold,
                                    accumulator=(1, 2, 0, 7, 0, 2, 0, -128, 0))
                    def change(a, b, t):
                        if moving and t >= 350:
                            a.modulations = b.modulations = changed
                            a.percent = b.percent = 99
                    self.burst(m, k, change=change, context=(initial, hold, moving))
                    cases += 1
        self.coverage["fixed_changing_modulation_and_hold_bursts"] = cases

    def test_all_accumulator_modes_trigger_types_probability_and_global_state(self):
        cases = 0
        for mode in range(7):
            for trigger in range(4):
                for untrig in (0, 1):
                    for global_on in (0, 1):
                        for first_percent in (0, 99):
                            acc = (-3 if cases % 2 else 3, trigger, mode, 7, -7, 2, untrig, -128, 0)
                            m, k = self.pair(sequence=cases % 4, accumulator=acc,
                                            global_=(global_on, 7, -7, -128, 0))
                            m.percent = k.percent = first_percent
                            def change(a, b, t):
                                a.percent = b.percent = (0, 61, 81, 99)[(t // 250) % 4]
                            self.burst(m, k, change=change, context=acc)
                            cases += 1
        self.coverage["accumulator_bursts"] = cases

    def test_repeat_probability_conditions_and_flow(self):
        cases = 0
        for code in range(16):
            for cycle in range(4):
                for percent in (0, 76):
                    m, k = self.pair(rpt=code, accumulator=(0, 0, 0, 7, 0, 0, 0, -128, 0))
                    m.half(m.seq + 0xB0A, cycle)
                    k.half(k.seq + 0x5AA, cycle)
                    m.percent = k.percent = percent
                    m.flow = k.flow = cycle % 2
                    self.burst(m, k, context=(code, cycle, percent))
                    cases += 1
        self.coverage["repeat_probability_bursts"] = cases

    def test_count_duration_contours_and_gate_glide_limits(self):
        cases = 0
        for count, duration, c0, c1 in ((1, 1, 0, 0), (2, 15, -7, -7),
                                      (4, 3, 7, 7), (15, 1, -7, 7), (15, 15, 7, -7)):
            for gate in (2, 50, 99, 100, 101):
                m, k = self.pair(repeats=count, duration=duration, c0=c0, c1=c1,
                                gate=gate, glide=100)
                self.burst(m, k, context=(count, duration, c0, c1, gate))
                cases += 1
        self.coverage["timing_contour_gate_bursts"] = cases

    def test_silent_steps_probability_failure_swing_and_pitch_limits(self):
        cases = 0
        for active in (False, True):
            for probability in (0, 1):
                for trigger in range(4):
                    for untrig in (0, 1):
                        m, k = self.pair(accumulator=(3, trigger, 0, 7, -7, 2, untrig, -128, 0))
                        m.note_probability = k.note_probability = probability
                        if not active:
                            m.byte(REF_STEPS, 0)
                            k.byte(STEPS, 0)
                        self.burst(m, k, context=("silent", active, probability, trigger, untrig))
                        cases += 1
        for swing in (-90, -25, 25, 90):
            for parity in (0, 1):
                for transpose in (-48, 48):
                    m, k = self.pair(notes=(0, 12, 115, 127), rng=7, c1=-3,
                        mods={1: -24 if transpose < 0 else 24, 2: -3 if transpose < 0 else 3})
                    m.byte(m.seq + 0x800, transpose)
                    k.byte(k.seq + 0x2e2, transpose)
                    m.stub(0x0805C498, swing)  # Supplied groove value at the planner boundary.
                    m.byte(m.seq + 0x112, parity)
                    k.byte(k.seq + 0xdc, swing)
                    k.byte(k.seq + 0xde, parity)
                    self.burst(m, k, context=("swing and pitch limits", swing, parity, transpose))
                    cases += 1
        self.coverage["silent_probability_swing_pitch_limit_bursts"] = cases

    def test_real_named_scales_and_live_transpose_during_repeats(self):
        cases = 0
        for scale in range(1, 32):
            for shift in (-7, 7):
                m, k = self.pair(notes=(-1, 0, 4, 7), rng=3, real_pitch=True,
                    mods={1: shift, 2: 1}, accumulator=(1, 2, 0, 7, -7, 0, 0, -128, 0))
                m.byte(m.seq + 0x2BB, scale)
                m.byte(m.seq + 0x2BA, 60)
                k.byte(k.seq + 0x273, scale)
                k.byte(k.seq + 0x272, 60)
                m.byte(m.seq + 0x800, shift)
                k.byte(k.seq + 0x2e2, shift)
                def change(a, b, t):
                    transpose = 7 if t >= 500 else -7
                    a.byte(a.seq + 0x800, transpose)
                    b.byte(b.seq + 0x2e2, transpose)
                self.burst(m, k, change=change, context=("native scales and transpose", scale, shift))
                cases += 1
        self.coverage["real_scale_normalization_quantization_and_transpose_bursts"] = cases

    def test_tie_leg_changes_and_accumulated_tie_follow_reference(self):
        cases = 0
        for previous_gate in (50, 100, 101):
            for shift in (0, 2):
                for notes in ((60, 64, 67), (60, 65, 69), (62, 66)):
                    m, k = self.pair(gate=previous_gate, repeats=1,
                        accumulator=(0, 0, 0, 7, 0, 0, 0, shift, 0))
                    self.start(m, k)
                    m.program(notes, index=1, gate=100, repeats=1)
                    m.byte(m.seq + 0x11A, 0)
                    k.program(1, notes, gate=100)
                    k.arm(200, note=1, previous=0)
                    m.start(200)
                    k.tick(200)
                    k.word(k.seq + 0x74, 0xFFFFFFFF)
                    self.assert_attacks(m, k, (previous_gate, shift, notes))
                    self.assertEqual(k.read_word(k.seq + 0x94), m.u32(m.seq + 0xCC))
                    for t in (201, 1570, 2000):
                        m.tick(t)
                        k.tick(t)
                        self.assert_attacks(m, k, (previous_gate, shift, notes, t))
                    cases += 1
        self.coverage["tied_step_transitions"] = cases

    def test_first_emitted_voice_and_repeat_rejection_order(self):
        cases = 0
        for rejected in ({60}, {64}, {60, 64}, {60, 64, 67}):
            m, k = self.pair()
            m.byte(m.seq + 0x2BB, 0)
            k.byte(k.seq + 0x273, 0)
            m.rejected_degrees = k.rejected_degrees = rejected
            self.burst(m, k, context=rejected)
            cases += 1
        m, k = self.pair()
        m.byte(m.seq + 0x2BB, 0)
        k.byte(k.seq + 0x273, 0)
        def reject_repeat(a, b, t):
            a.rejected_degrees = b.rejected_degrees = {61}
        # MkII's queue initializes its last-pitch byte from the raw root basis.
        # A rejected first repeat therefore sends another off for C60 at 476,
        # although C60 was already released at 225. Keep MkI's owned-note guard:
        # release only repeats that sounded. All remaining calls must match.
        self.burst(m, k, change=reject_repeat, context="First repeat root rejected",
                   omitted_reference_offs={476: (60,)})
        self.coverage["controlled_pitch_rejection_bursts"] = cases + 1

    def test_note_offset_controls_only_note_deadline(self):
        cases = 0
        for gate in (25, 99, 100, 101):
            for offset in (-45, 0, 45):
                for trigger_offset in (-45, 45):
                    m, k = self.pair(gate=gate, offset=offset, repeats=1)
                    k.byte(STEPS + 11, trigger_offset)
                    self.start(m, k)
                    self.assertEqual(k.read_word(k.seq + 0x94), m.u32(m.seq + 0xCC),
                                     (gate, offset, trigger_offset))
                    cases += 1
        self.coverage["note_offset_deadlines"] = cases

    def test_real_mki_lfo_and_mod_routing_during_repeats(self):
        m, _ = self.pair(gate=25, glide=13, mods={0: 5, 1: 2, 2: 1, 3: 10, 8: 7})
        k = NativeMkIModulationPlayback(self.image, self.linked)
        k.program(0, (60, 64, 67), gate=25, glide=13)
        k.settings((1, 2, 0, 7, 0, 0, 0, -128, 0))
        k.extension(0, 0, 4)
        k.sources()
        def change(a, b, t):
            if t >= 350:
                a.modulations = {0: 15, 1: 3, 2: 2, 3: 20, 8: 17}
                b.sources(pitch=3, octave=2, velocity=15, gate=20, glide=17)
        self.burst(m, k, change=change, context="Actual MkI LFO/MOD routing")
        self.coverage["native_router"] = {"lfos": 2, "mod_lanes": 3,
            "real_router": "0x080433ec", "real_source_lookup": "0x0802e7d8",
            "source_generation": "LFO samples and MOD step values supplied in RAM"}

    def test_supported_repeat_modulation_applies_to_note_bursts_after_probability(self):
        cases = 0
        for amount in (-10, -1, 1, 10):
            for hold in (0, 1):
                for percent in (0, 99):
                    m, k = self.pair(mods={6: amount}, rpt=2, hold=hold)
                    m.percent = k.percent = percent
                    self.burst(m, k, context=("Rept modulation", amount, hold, percent))
                    cases += 1
        self.coverage["repeat_modulation_bursts"] = cases

    def trigger_pair(self, *, repeats=4, duration=1, c0=0, c1=0, note_repeats=1,
                     rpt=0, percent=0, tie=False, sequence=0, gate=25):
        m = MkIIRepeatMachine(sequence=sequence, full_clock=True)
        k = FullMkIClockPlayback(self.image, self.linked, sequence=sequence)
        for i in range(4):
            notes = (60 + i, 64 + i, 67 + i)
            m.program(notes, index=i, gate=gate, repeats=note_repeats,
                      accumulator=(0, 0, 0, 7, 0, 0, 0, -128, 0))
            k.program(i, notes, gate=gate)
            k.extension(i, 0, note_repeats)
        m.byte(m.seq + 0x14C, 0)
        m.byte(m.seq + 0x38, 1)
        m.word(m.seq + 0x98, 100)
        m.byte(REF_STEPS, 7 if tie else 3)
        k.byte(STEPS, 7 if tie else 3)
        m.byte(REF_STEPS + 14, repeats | (duration - 1) << 4)
        m.byte(REF_STEPS + 16, (c0 & 15) | (c1 & 15) << 4)
        m.byte(REF_STEPS + 12, rpt)
        k.extension(0, 1, repeats | (duration - 1) << 4)
        k.extension(0, 3, (c0 & 15) | (c1 & 15) << 4)
        k.extension(0, 5, rpt)
        if tie:
            m.byte(m.seq + 0x129, 1)
            k.byte(k.seq + 0xF5, 1)
            m.byte(REF_STEPS + 27, 3)
            k.byte(STEPS + 17, 3)
        m.percent = k.percent = percent
        k.arm(100)
        return m, k

    def full_clock_comparison(self, m, k, *, limit=3300, context=None, change=None):
        pending, seen, compared = [100], set(), 0
        while pending:
            t = heapq.heappop(pending)
            if t in seen or t > limit:
                continue
            seen.add(t)
            if change:
                change(m, k, t)
            m.tick(t)
            k.tick(t)
            # The MkII trigger-control queue releases dummy pitch 0 despite
            # never sounding it. MkI retains its owned-note release rule.
            phantom = tuple(0 for x in m.output if x[0] == "midi_off" and x[2] == 0)
            self.assertFalse(any(x[0] == "midi_on" and x[2] == 0 for x in m.output))
            self.assert_attacks(m, k, (context, t), omitted_reference_offs=phantom)
            self.assertEqual(k.read_word(k.seq + 0x74), m.u32(m.seq + 0x98), (context, t))
            self.assertEqual(k.read_word(k.seq + 0x94), m.u32(m.seq + 0xCC), (context, t))
            self.assertEqual(k.byte_at(k.seq + 0x107), m.u8(m.seq + 0x14C), (context, t))
            times = [m.u32(m.seq + 0x98), m.u32(m.seq + 0xCC)]
            for voice in (0, 1):
                for _, on, off in m.plan(voice):
                    times.extend((on, off))
            for value in times:
                for boundary in (value, value + 1):
                    if t < boundary <= limit and boundary not in seen:
                        heapq.heappush(pending, boundary)
            compared += 1
        return compared

    def test_full_clock_trigger_repeat_contours_probability_tie_and_note_interaction(self, include_source_cases=True):
        cases = boundaries = 0
        for count, duration, c0, c1 in ((1, 1, 0, 0), (2, 3, -7, -7),
                                      (4, 1, 7, 7), (15, 1, -7, 7), (15, 15, 7, -7)):
            for note_repeats in (1, 4):
                for gate in (25, 100, 101):
                    config = dict(repeats=count, duration=duration, c0=c0, c1=c1,
                                  note_repeats=note_repeats, gate=gate, sequence=cases % 4)
                    m, k = self.trigger_pair(**config)
                    boundaries += self.full_clock_comparison(m, k, context=config)
                    cases += 1
        for code in range(16):
            m, k = self.trigger_pair(rpt=code, percent=99)
            boundaries += self.full_clock_comparison(m, k, context=("trigger probability", code))
            cases += 1
        for note_repeats in (1, 4):
            m, k = self.trigger_pair(tie=True, note_repeats=note_repeats)
            boundaries += self.full_clock_comparison(m, k, context=("trigger tie", note_repeats))
            cases += 1
        m, k = self.trigger_pair(repeats=3, duration=3)
        m.byte(REF_STEPS + 27, 7)
        k.byte(STEPS + 17, 7)
        boundaries += self.full_clock_comparison(m, k, context="A new primary Tie interrupts a long trigger queue")
        cases += 1
        for hold in ((0, 1) if include_source_cases else ()):
            m, k = self.trigger_pair(note_repeats=4)
            m.hold = k.hold_override = hold
            def change(a, b, t):
                a.modulations = b.modulations = ({0: 5, 1: 2, 2: 1, 3: 10, 8: 7} if t < 350 else
                                                 {0: 15, 1: 3, 2: 2, 3: 20, 8: 17})
            boundaries += self.full_clock_comparison(m, k, change=change,
                context=("Changing sources with note and trigger repeats", hold))
            cases += 1
        self.coverage["full_clock_trigger_cases"] = {"cases": cases, "boundaries": boundaries,
            "mki_clock": "0x0802c7a8", "mkii_clock": "0x08026ab4",
            "substitutes": "Constant period generation, modulation/source inputs, unrelated hardware/UI services",
            "intentional_difference": "No dummy trigger-queue MIDI Note Off for unsounded pitch 0"}

    def test_stop_and_reset_release_initial_and_repeat_voices_on_every_sequencer(self):
        cases = 0
        for sequence in range(4):
            for entry in (0x08047BC8, 0x08038EE4):
                _, k = self.pair(sequence=sequence, gate=100)
                k.arm(100)
                k.tick(100)
                k.tick(351)
                self.assertNotEqual(k.byte_at(EXTRA + 0x2F), 0)
                k.call(entry, k.seq, 0)
                self.assertEqual(k.gates, [0] * 8)
                self.assertEqual(bytes(k.uc.mem_read(k.seq + 12, 4)), b"\xff" * 4)
                self.assertEqual(bytes(k.uc.mem_read(EXTRA + 0x20, 0x188)), bytes(0x188))
                for t in (601, 851, 1101, 2000):
                    k.tick(t)
                    self.assertFalse(any(x[0] == "midi_on" for x in k.events))
                cases += 1
        self.coverage["stop_reset_with_overlapping_initial_and_repeat_chords"] = cases


if __name__ == "__main__":
    unittest.main()
