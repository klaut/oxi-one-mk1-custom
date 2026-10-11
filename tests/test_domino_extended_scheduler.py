"""Repeat playback through the actual MkI top-level clock and release code.

The hardware clock values are injected in RAM. Serial flush, CV envelopes and
GPIO writes use explicit substitutes; musical timing, the new queues, the
original release phase and four-voice routing execute real Thumb instructions.
This still does not establish wall-clock jitter, voltage, boot or device I/O.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_extended import build_candidate
from build_domino_patch import build
from firmware_machine import FirmwareMachine
from test_domino_extended_playback import ExtendedPlayback, SEQ, STEPS, EXTRA
from test_domino_voice_mode import record
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP


class ClockPlayback(ExtendedPlayback):
    def __init__(self, image, linked, *, sequence=0, voices=(0, 1, 2, 3)):
        super().__init__(image, sequence=sequence, voices=voices)
        self.modulations = {}
        self.clock_time = 0
        self.timed_events = []
        self.uc.mem_map(0x40000000, 0x100000)  # Unrelated LED output registers.
        for lane in range(4):
            s = SEQ + lane * 0x638
            self.byte(s + 0x273, 1)
            self.byte(s + 0x2D5, lane != sequence)
        self.byte(0x20000018, 1)  # External clock source: no ADC-edge generation.
        self.byte(0x20006E19, 2)  # Running transport.
        self.half(self.seq + 0x44, 1000)
        self.byte(self.seq + 0xF6, 3)
        self.byte(self.seq + 0x260, 1)
        if linked: self.call(linked.symbols["domino_extension_init"], self.seq)

    def half(self, address, value):
        self.write(address, struct.pack("<H", value & 65535))

    def byte_at(self, address):
        return self.uc.mem_read(address, 1)[0]

    def _hook(self, uc, address, size, user):
        if address == 0x08036708:
            return  # Real original gate-deadline calculation.
        if address == 0x080433EC:
            self._ret(self.modulations.get(uc.reg_read(UC_ARM_REG_R1), 0))
            return
        if address in (0x08025E8C, 0x08060834, 0x08026290):
            self._ret()  # Serial transport flush and unrelated device services.
            return
        super()._hook(uc, address, size, user)

    def program(self, index, notes, *, gate=50, velocity=75, glide=0, active=True):
        self.write(STEPS + index * 17, record(notes, active=active))
        self.byte(STEPS + index * 17 + 6, velocity)
        self.byte(STEPS + index * 17 + 7, gate)
        self.byte(STEPS + index * 17 + 12, glide)

    def arm(self, when, *, note=0, trigger=0, previous=63, repeats=1):
        self.byte(self.seq + 0x107, note)
        self.byte(self.seq + 0x106, trigger)
        self.byte(self.seq + 0xE6, previous)
        self.byte(self.seq + 0x258, repeats)
        self.byte(self.seq + 0x260, repeats)
        self.word(self.seq + 0x74, when)

    def tick(self, when):
        self.events.clear()
        self.clock_time = when
        self.word(0x200092C8, when)
        self.word(0x2000A108, when)
        self.call(0x0802C7A8, max_instructions=200000)
        self.timed_events.extend((when, event) for event in self.events)
        return list(self.events)

    def extension(self, index, field, value):
        self.byte(STEPS + 0x440 + index * 16 + field, value)


class DominoExtendedSchedulerTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        _, cls.baseline, _ = build(source, revision="r7")
        cls.image, cls.linked, cls.report = build_candidate(
            source, include_format=True, include_ui=True, include_playback=True, include_emitter=True)
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()

    def fixture(self, **kwargs):
        return ClockPlayback(self.image, self.linked, **kwargs)

    def reference_plan(self, count, duration, c0, c1, *, start=100, gate=50,
                       velocity=75, interval=1000, swing=0, parity=0, trigger=0):
        m = FirmwareMachine(self.mkii, mki_init=False)
        queue = 0x20018000
        m.call(0x08042148, queue, 0, start, 0,
               stack=(0, 0, velocity, gate, interval, 0, 0, 0, swing, parity, count, duration, c0, c1, trigger))
        return [(m.u8(queue + 12 + i * 12), m.u32(queue + 16 + i * 12), m.u32(queue + 20 + i * 12))
                for i in range(count - 1)]

    def test_note_repeats_follow_mkii_plans_through_real_clock_and_release_all_voices(self):
        cases = emissions = 0
        for count in (2, 4, 15):
            for duration in (1, 3):
                for c0, c1 in ((-7, -7), (0, 0), (7, 7)):
                    e = self.fixture(sequence=cases % 4)
                    notes = (40, 44, 47, 52)[:1 + cases % 4]
                    e.program(0, notes, gate=50)
                    e.extension(0, 0, count | (duration - 1) << 4)
                    e.extension(0, 2, (c0 & 15) | (c1 & 15) << 4)
                    e.arm(100)
                    e.tick(100)
                    self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"], list(notes))
                    initial_off = e.read_word(e.seq + 0x94)
                    plan = self.reference_plan(count, duration, c0, c1)
                    expected = [(e.byte_at(EXTRA + 0x4C + i * 12), e.read_word(EXTRA + 0x50 + i * 12),
                                 e.read_word(EXTRA + 0x54 + i * 12)) for i in range(count - 1)]
                    self.assertEqual(expected, plan)
                    # Sample each boundary exactly and immediately afterwards.
                    ticks = {initial_off, initial_off + 1}
                    for velocity, on, off in plan: ticks.update((on, on + 1, off, off + 1))
                    next_event, sent = 0, False
                    for now in sorted(t for t in ticks if t > 100):
                        on = off = 0xFFFFFFFF
                        velocity = 0
                        if next_event < len(plan): velocity, on, off = plan[next_event]
                        expect_on = not sent and on < now
                        events = e.tick(now)
                        self.assertEqual([x[2] for x in events if x[0] == "midi_on"], list(notes) if expect_on else [],
                                         (count, duration, c0, c1, now, next_event))
                        if expect_on:
                            self.assertEqual([x[3] for x in events if x[0] == "midi_on"], [velocity] * len(notes))
                            sent = True
                            emissions += 1
                        if off < now:
                            next_event += 1
                            sent = False
                    # A long late gate can defer the next event by one service pass.
                    final = max(ticks) + 1
                    for now in range(final, final + count + 1): e.tick(now)
                    self.assertEqual(e.gates, [0] * 8)
                    self.assertEqual(bytes(e.uc.mem_read(e.seq + 12, 4)), b"\xff" * 4)
                    self.assertEqual(e.byte_at(EXTRA + 0x41), count - 1)
                    cases += 1
        self.coverage["timed_note_repeats"] = {"cases": cases, "observed_repeat_chords": emissions,
            "reference": "Actual MkII event planner", "clock_and_release": "Actual MkI 0x0802c7a8"}

    def test_trigger_repeats_advance_note_lane_and_rebase_gate_deadlines(self):
        for sequence in range(4):
            e = self.fixture(sequence=sequence)
            chords = [(40 + i, 44 + i, 47 + i, 52 + i) for i in range(4)]
            for index, chord in enumerate(chords): e.program(index, chord, gate=10)
            e.extension(0, 1, 4)
            e.arm(100)
            e.tick(100)
            initial_deadline = e.read_word(e.seq + 0x74)
            for event_index, now in enumerate((351, 601, 851), 1):
                e.tick(now)
                self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"], list(chords[event_index]))
                self.assertEqual(e.byte_at(e.seq + 0x107), (event_index + 1) % 4)
                self.assertEqual(e.read_word(e.seq + 0x94), now + 100)
                self.assertEqual(e.read_word(e.seq + 0x74), initial_deadline)
                e.tick(now + 101)
                self.assertEqual(e.gates, [0] * 8)
            self.assertEqual(int.from_bytes(e.uc.mem_read(e.seq + 0x5AA, 2), "little"), 1)
        self.coverage["trigger_repeats"] = {"sequencers": 4, "note_lane_wrap": True,
                                            "repeated_gate_deadlines_rebased": True}

    def test_new_primary_trigger_cancels_old_long_trigger_queue(self):
        e = self.fixture()
        for i in range(4): e.program(i, (40 + i,))
        e.extension(0, 1, 0x23)  # Three triggers over three intervals.
        e.arm(100)
        e.tick(100)
        self.assertEqual(e.byte_at(EXTRA + 0xF4), 2)
        e.arm(500, note=1, trigger=1, previous=0)
        e.tick(500)
        self.assertEqual(e.byte_at(EXTRA + 0xF4), 0)
        e.tick(1101)
        self.assertFalse(any(x[0] == "midi_on" for x in e.events))

    def test_stop_and_reset_clear_both_queues_and_accumulator_state(self):
        cases = 0
        for sequence in range(4):
            for entry in (0x08047BC8, 0x08038EE4):
                e = self.fixture(sequence=sequence)
                for i in range(4):
                    e.program(i, (40, 44, 47, 52), gate=100)
                    e.extension(i, 0, 4)
                    e.extension(i, 1, 4)
                e.settings((2, 0, 0, 7, 0, 0, 0, -128, 0))
                e.arm(100)
                e.tick(100)
                e.tick(351)
                e.call(entry, e.seq, 0)
                self.assertEqual(e.gates, [0] * 8)
                self.assertEqual(bytes(e.uc.mem_read(EXTRA + 0x20, 0x188)), bytes(0x188))
                self.assertEqual(e.signed(STEPS + 0x44D), -128)
                for now in (600, 601, 851, 2000):
                    e.tick(now)
                    self.assertFalse(any(x[0] == "midi_on" for x in e.events))
                cases += 1
        self.coverage["transport"] = {"stop_reset_sequences": cases,
                                       "queues_and_accumulator_cleared": True, "no_later_phantom_notes": True}

    def test_note_repeat_accumulator_moves_all_voices_and_modulated_gate_glide_are_not_added_twice(self):
        e = self.fixture()
        e.modulations = {1: 3, 2: 1, 3: 10, 8: 7}
        e.program(0, (40, 44, 47, 52), gate=25, glide=13)
        e.settings((2, 2, 0, 7, 0, 0, 0, -128, 0))
        e.extension(0, 0, 4)
        e.arm(100)
        e.tick(100)
        for repeat, now in enumerate((351, 601, 851)):
            e.tick(now)
            shift = (repeat + 1) * 2
            self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"], [x + shift for x in (55, 56, 59, 64)])
            self.assertEqual([(x[4], x[5]) for x in e.events if x[0] == "cv_on"], [(35, 20)] * 4)
            e.tick(e.read_word(e.seq + 0x94) + 1)
        self.coverage["repeat_pitch_and_modulation"] = {"voices": 4, "uniform_accumulator": True,
                                                       "root_pitch_and_octave_modulation_retained": True,
                                                       "gate_glide_applied_once": True}

    def test_compact_trigger_preparation_matches_legacy_rng_probability_and_deadlines(self):
        cases = 0
        for random_amount in (-100, -50, -1, 0, 1, 50, 100):
            for probability in (-100, 0, 50, 75, 78):
                for active in (0, 1):
                    for sample in (0, 49, 50, 99):
                        machines = [FirmwareMachine(image) for image in (self.baseline, self.image)]
                        for m in machines:
                            m.byte(SEQ + 1, 6)
                            m.word(SEQ + 4, STEPS)
                            m.byte(SEQ + 0x106, 5)
                            m.byte(SEQ + 0x295, random_amount)
                            m.byte(SEQ + 0x273, 1)
                            m.byte(SEQ + 0xC4, cases % 2)
                            m.half(SEQ + 0x44, 1000)
                            m.word(SEQ + 0x54, 12345)
                            m.word(SEQ + 0x74, 54321)
                            m.write(STEPS + 85, record((40,), active=bool(active)))
                            m.byte(STEPS + 85, active)
                            m.byte(STEPS + 93, probability)
                            m.byte(STEPS + 96, (-45, 0, 45)[cases % 3])
                            m.stub(0x08055A6C, sample, name="random_percent")
                            m.stub(0x0803F7B8, cases % 6, name="random_repeats")
                            def probability_probe(m, args):
                                sp = m.uc.reg_read(UC_ARM_REG_SP)
                                m.events.append(("probability_stack", m.u32(sp), m.u32(sp + 4)))
                                return cases % 3 != 0
                            m.stub(0x08036B98, probability_probe, name="probability")
                            m.stub(0x080433EC, (-7, 0, 7)[cases % 3], name="repeat_modulation")
                        arities = {"random_percent": 0, "random_repeats": 1, "probability": 4,
                                   "probability_stack": 2, "repeat_modulation": 2}
                        results = [(m.call(0x08039E4C, SEQ), m.read(SEQ, 0x638),
                                    [event[:1 + arities[event[0]]] for event in m.events]) for m in machines]
                        self.assertEqual(results[0], results[1], (random_amount, probability, active, sample))
                        cases += 1
        self.coverage["legacy_trigger_preparation"] = {"full_state_comparisons": cases,
            "identical_random_probability_modulation_calls": True, "actual_deadline_helper": True}

    def test_trigger_tie_holds_chord_and_note_position_through_inactive_triggers(self):
        for sequence in range(4):
            e = self.fixture(sequence=sequence)
            e.program(0, (40, 44, 47, 52), gate=50)
            e.program(1, (41, 45, 48, 53), gate=50)
            e.program(2, (42, 46, 49, 54), gate=50)
            e.byte(STEPS, 7)  # Active trigger, active note, trigger Tie.
            e.byte(STEPS + 17, 6)  # Inactive trigger continues the trigger Tie.
            e.byte(STEPS + 34, 2)  # Inactive, untied trigger terminates it.
            e.extension(0, 1, 15)
            e.extension(1, 1, 15)
            e.byte(e.seq + 0xE5, 63)
            e.arm(100)
            e.tick(100)
            self.assertEqual([x[2] for x in e.events if x[0] == "midi_on"], [40, 44, 47, 52])
            self.assertEqual(e.read_word(e.seq + 0x94), 0xFFFFFFFF)
            self.assertEqual(e.byte_at(EXTRA + 0xF4), 0)
            self.assertEqual(e.byte_at(e.seq + 0x107), 1)
            for previous, current, now in ((0, 1, 1100), (1, 2, 2100)):
                e.byte(e.seq + 0xE5, previous)
                e.byte(e.seq + 0x106, current)
                e.call(0x08039E4C, e.seq)
                self.assertEqual(e.byte_at(e.seq + 0x258), 1)
                e.word(e.seq + 0x74, now)
                e.tick(now)
                self.assertFalse(any(x[0] in ("midi_on", "midi_off") for x in e.events))
                self.assertEqual(e.byte_at(e.seq + 0x107), 1)
                self.assertEqual(e.byte_at(EXTRA + 0xF4), 0)
                self.assertEqual(e.read_word(e.seq + 0x94), 0xFFFFFFFF if current == 1 else now + 500)
            e.tick(2600)
            self.assertEqual(e.gates, [0] * 8)
        self.coverage["trigger_tie_clock"] = {"sequencers": 4,
            "holds_all_voices": True, "holds_note_position": True, "inactive_trigger_chain": True}

    def test_trigger_tie_and_gate_offset_match_mkii_reference_paths(self):
        # Compare the inspected MkII trigger routine's actual Tie decision and
        # note-position change with our adapter; note output itself is supplied.
        comparisons = 0
        for previous_tie in (False, True):
            for current_tie in (False, True):
                for same_index in (False, True):
                    for sounding in (False, True):
                        for gate in (2, 50, 99, 100, 101):
                            reference = FirmwareMachine(self.mkii, mki_init=False)
                            s, p = 0x20008000, 0x2000A000
                            reference.word(s + 8, p)
                            reference.byte(s + 1, 6)
                            reference.byte(s + 0x14B, 1)
                            reference.byte(s + 0x119, 1 if same_index else 0)
                            reference.byte(s + 0x14C, 2)
                            reference.byte(s + 0x12A, 3)
                            reference.byte(s + 0x18, 40 if sounding else 255)
                            reference.byte(s + 0x29, gate)
                            reference.half(s + 0x58, 1000)
                            reference.word(s + 0x98, 100)
                            reference.word(s + 0xCC, 7654321)
                            reference.byte(p, 1 | (4 if previous_tie else 0))
                            reference.byte(p + 27, 1 | (4 if current_tie else 0))
                            reference.byte(p + 27 + 14, 1)
                            for address in (0x08030E84, 0x0805C498, 0x08067A30, 0x08042148): reference.stub(address)
                            reference.stub(0x08067DEC, 1)
                            reference.stub(0x08047A94, name="note")
                            reference.call(0x08047F60, s, 100, 0)
                            e = self.fixture()
                            e.byte(e.seq + 0xE5, 1 if same_index else 0)
                            e.byte(e.seq + 0x106, 1)
                            e.byte(e.seq + 0x107, 2)
                            e.byte(e.seq + 12, 40 if sounding else 255)
                            e.byte(e.seq + 0x1C, gate)
                            e.word(e.seq + 0x74, 100)
                            e.word(e.seq + 0x94, 7654321)
                            e.byte(STEPS, 1 | (4 if previous_tie else 0))
                            e.byte(STEPS + 17, 1 | (4 if current_tie else 0))
                            # Stop at the note emitter with a callable code hook,
                            # leaving the Tie wrapper and real gate helper live.
                            calls = []
                            from unicorn import UC_HOOK_CODE
                            def note(uc, pc, size, user):
                                calls.append(1)
                                e._ret()
                            target = self.linked.symbols["domino_play_note"] & ~1
                            e.uc.hook_add(UC_HOOK_CODE, note, begin=target, end=target)
                            e.call(self.linked.symbols["domino_play_step"], e.seq, 100)
                            advance = e.uc.reg_read(UC_ARM_REG_R0)
                            self.assertEqual(bool(calls), any(x[0] == "note" for x in reference.events))
                            self.assertEqual(advance, reference.u8(s + 0x14C) - 2)
                            if sounding:
                                self.assertEqual(e.read_word(e.seq + 0x94), reference.u32(s + 0xCC))
                            comparisons += 1
        # Offset has the firmware-defined effect on TIE/LEG fallback deadlines;
        # ordinary sub-100 gates ignore it in both inspected gate calculators.
        offsets = 0
        for gate in (2, 50, 99, 100, 101):
            for offset in (-45, -1, 0, 1, 45):
                r = FirmwareMachine(self.mkii, mki_init=False)
                r.stub(0x0805C498, 0)
                r.half(0x20008000 + 0x58, 1000)
                r.word(0x20008000 + 0x98, 100)
                expected = r.call(0x08067BA8, 0x20008000, gate, 1, 1, stack=(offset, 0))
                e = self.fixture()
                e.byte(e.seq + 0x1C, gate)
                e.byte(e.seq + 0x260, 1)
                e.word(e.seq + 0x74, 100)
                e.extension(0, 15, offset)
                e.call(self.linked.symbols["domino_gate_deadline"], e.seq, STEPS)
                self.assertEqual(e.read_word(e.seq + 0x94), expected)
                offsets += 1
        self.coverage["mkii_trigger_tie"] = {"comparisons": comparisons, "reference": "0x08047f60"}
        self.coverage["mkii_gate_offset"] = {"comparisons": offsets, "reference": "0x08067ba8"}


if __name__ == "__main__":
    unittest.main()
