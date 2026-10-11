"""Independent musical contracts for reviewed MkII reference defects.

Compare unaffected behavior with the untouched MkII binary. For reproduced
faults, assert explicit note/velocity outcomes, constant-input invariants and
fresh-attack equivalence rather than modifying the reference to make it pass.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_parity import build_parity
from build_domino_parity2 import build_reviewed, LABEL
from review_domino_reference import fixture, reference, attacks, linked, review, ACC_OFF
from domino_repeat_reference import NativeMkIModulationPlayback, MkIIRepeatMachine, REF_STEPS, signed
from test_domino_extended_playback import STEPS
from test_domino_harmonizer import HarmonPlayback
import test_domino_parity as parity


# These original methods deliberately assert the now-rejected reference
# behavior in at least one case. Replacements below test explicit contracts;
# the original Parity1 suite still reproduces its original image and behavior.
REPLACED_COMPARISONS = {
    "test_nonzero_fixed_and_changing_modulation_matches_reference": "one contribution per attack, with fixed and changing inputs",
    "test_real_named_scales_and_live_transpose_during_repeats": "fresh-attack pitch equivalence on every named scale",
    "test_real_mki_lfo_and_mod_routing_during_repeats": "native router with explicit corrected pitches and velocities",
    "test_silent_steps_probability_failure_swing_and_pitch_limits": "retain silent/swing checks separately from repaired pitch controls",
    "test_full_clock_trigger_repeat_contours_probability_tie_and_note_interaction": "49 unaffected reference cases plus independent modulated complete-clock checks",
}


def clipped(value):
    return max(1, min(127, value))


def folded(value):
    while value < 0:
        value += 12
    while value > 127:
        value -= 12
    return value


class DominoReferenceRepairTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_reviewed(cls.source)
        cls.linked = linked(cls.report)
        cls.coverage = {}

    def original_comparison(self):
        result = parity.DominoParityTests()
        result.image, result.linked, result.coverage = self.image, self.linked, {}
        return result

    def test_reference_faults_have_passing_custom12_controls_and_corrected_candidate(self):
        self.coverage["reference_bug_review"] = review(self.image, self.report)

    def test_verified_harmon_upper_voice_repair_overrides_reference_root_only_tie(self):
        harmony = [60, 64, 67]
        reference_ = MkIIRepeatMachine()
        reference_.byte(reference_.seq + 0x2bb, 0)
        reference_.stub(0x08067350, lambda m, a: harmony[signed(a[1]) % 3])
        reference_.program((0, 1, 2), gate=100, repeats=1, accumulator=ACC_OFF)
        self.assertEqual([e[2] for e in reference_.start() if e[0] == "midi_on"], harmony)
        reference_.program((0, 1, 2), index=1, gate=100, repeats=1, accumulator=ACC_OFF)
        reference_.byte(reference_.seq + 0x11a, 0)
        harmony[:] = [60, 65, 69]
        self.assertFalse(any(e[0] == "midi_on" for e in reference_.start(200)))
        self.assertEqual(list(reference_.read(reference_.seq + 0x18, 3)), [60, 64, 67])
        for mode in (1, 2):
            m = HarmonPlayback(self.image, leader_mode=mode)
            m.call(self.linked.symbols["domino_extension_init"], m.seq)
            m.step((0, 1, 2), gate=100)
            m.chord((60, 65, 69))
            m.events.clear()
            m.step((0, 1, 2), gate=100, previous_gate=100, previous_active=True)
            self.assertEqual([e[2] for e in m.events if e[0] == "midi_on"], harmony)
            self.assertEqual([e[2] for e in m.events if e[0] == "midi_off"], [60, 64, 67])
            m.events.clear()
            m.step((0, 1, 2), gate=100, previous_gate=100, previous_active=True)
            self.assertFalse(any(e[0] == "midi_on" for e in m.events))
        self.coverage["protected_harmon_tie"] = {
            "reference_control": "Actual tie/articulation instructions with supplied harmonized pitches",
            "reference_keeps_old_chord": [60, 64, 67], "desired_changed_chord": harmony,
            "candidate_native_harmon_sources": ["Poly", "Chord"],
            "unchanged_harmony_remains_tied": True}

    def test_constant_sources_do_not_create_pitch_or_velocity_jumps(self):
        cases = 0
        for mods in ({}, {1: 2}, {1: -7}, {2: 1}, {2: -3}, {0: 100},
                     {0: -100}, {0: 20, 1: 7, 2: 2}, {0: -20, 1: -24, 2: -3}):
            for transpose in (-12, 0, 12):
                for hold in (0, 1):
                    config = dict(mods=mods, transpose=transpose, hold=hold, sequence=cases % 4)
                    result = attacks(fixture(self.image, self.report, **config))
                    initial = [[e[2], e[3]] for e in reference(**config).start() if e[0] == "midi_on"]
                    self.assertEqual(len(result), 4, config)
                    for row in result:
                        self.assertEqual(row["notes_and_velocity"], initial, config)
                    cases += 1
        self.coverage["constant_source_invariants"] = cases

    def test_fresh_repeat_pitch_matches_a_fresh_attack_on_all_named_scales(self):
        cases = 0
        for scale in range(1, 32):
            for initial_transpose in (-7, 7):
                config = dict(notes=(-1, 0, 4, 7), scale=scale, transpose=initial_transpose,
                              mods={1: 2, 2: 1}, sequence=cases % 4)
                m = fixture(self.image, self.report, **config)
                def change(machine, when):
                    machine.modulations = ({1: -3, 2: -1} if when < 600 else {1: 7, 2: 2})
                    machine.byte(machine.seq + 0x2e2, 7 if when < 600 else -7)
                result = attacks(m, change=change)
                first = [[e[2], e[3]] for e in reference(**config).start() if e[0] == "midi_on"]
                self.assertEqual(result[0]["notes_and_velocity"], first)
                for row in result[1:]:
                    current = dict(config, mods={1: -3, 2: -1} if row["at"] < 600 else {1: 7, 2: 2},
                                   transpose=7 if row["at"] < 600 else -7)
                    fresh = [[e[2], e[3]] for e in reference(**current).start() if e[0] == "midi_on"]
                    self.assertEqual(row["notes_and_velocity"], [fresh[0], *first[1:]], (scale, row))
                cases += 1
        self.coverage["named_scale_fresh_pitch_invariants"] = cases

    def test_c0_and_fresh_velocity_are_combined_before_final_clipping(self):
        cases = 0
        for base in (1, 75, 127):
            for c0 in (-7, 0, 7):
                for source in (-100, 0, 100, "changing"):
                    for hold in (0, 1):
                        initial = 100 if source == "changing" else source
                        m = fixture(self.image, self.report, velocity=base, c0=c0, mods={0: initial}, hold=hold)
                        def change(machine, when):
                            if source == "changing":
                                machine.modulations = {0: -100 if when < 600 else 20}
                        result = attacks(m, change=change)
                        self.assertEqual(len(result), 4)
                        for index, row in enumerate(result):
                            amount = initial if index == 0 else (-100 if row["at"] < 600 else 20) if source == "changing" else source
                            offset = 2 * c0 * index + ((c0 > 0) - (c0 < 0)) * index * (index - 1)
                            expected = clipped(base + offset + (0 if hold else amount))
                            self.assertEqual([x[1] for x in row["notes_and_velocity"]], [expected] * 3,
                                             (base, c0, source, hold, row))
                        cases += 1
        self.coverage["signed_velocity_contour_and_clipping"] = cases

    def test_native_mki_router_supplies_fresh_values_once(self):
        m = NativeMkIModulationPlayback(self.image, self.linked)
        m.program(0, (60, 64, 67), gate=25, glide=13)
        m.settings(ACC_OFF)
        m.extension(0, 0, 4)
        m.sources()
        m.arm(100)
        m.tick(100)
        m.word(m.seq + 0x74, 0xFFFFFFFF)
        self.assertEqual([x[2:6] for x in m.events if x[0] == "cv_on"],
                         [(74, 80, 35, 20), (78, 80, 35, 20), (81, 80, 35, 20)])
        m.tick(225)
        m.sources(pitch=3, octave=2, velocity=15, gate=20, glide=17)
        m.tick(351)
        self.assertEqual([x[2:6] for x in m.events if x[0] == "cv_on"],
                         [(87, 90, 35, 0), (78, 90, 35, 0), (81, 90, 35, 0)])
        self.coverage["native_router"] = {"lfos": 2, "mod_lanes": 3,
            "initial_pitches": [74, 78, 81], "changed_repeat_pitches": [87, 78, 81],
            "initial_velocity": 80, "changed_repeat_velocity": 90,
            "source_generation": "supplied RAM samples; actual router and source lookup execute"}

    def test_accumulator_and_random_pitch_combine_with_transpose_and_modulation(self):
        cases = 0
        for increment in (-1, 1):
            for percent in (0, 99):
                config = dict(mods={0: 10, 1: 2, 2: 1}, transpose=12)
                m = fixture(self.image, self.report, **config)
                m.settings((increment, 2, 0, 7, -7, 0, 0, -128, 0))
                m.extension(0, 4, 7 << 4)
                m.percent, m.raw_random = percent, 5
                result = attacks(m)
                self.assertEqual(result[0]["notes_and_velocity"], [[86, 85], [90, 85], [93, 85]])
                for index, row in enumerate(result[1:], 1):
                    root = 86 + index * increment + (5 if percent == 0 else 0)
                    self.assertEqual(row["notes_and_velocity"], [[root, 85], [90, 85], [93, 85]])
                cases += 1
        self.coverage["combined_accum_random_transpose_modulation"] = cases

    def test_unaffected_silent_step_and_swing_contracts_still_match_reference(self):
        old = self.original_comparison()
        cases = 0
        for active in (False, True):
            for probability in (0, 1):
                for trigger in range(4):
                    for untrig in (0, 1):
                        m, k = old.pair(accumulator=(3, trigger, 0, 7, -7, 2, untrig, -128, 0))
                        m.note_probability = k.note_probability = probability
                        if not active:
                            m.byte(REF_STEPS, 0)
                            k.byte(STEPS, 0)
                        old.burst(m, k, context=(active, probability, trigger, untrig))
                        cases += 1
        for swing in (-90, -25, 25, 90):
            for phase in (0, 1):
                m, k = old.pair(notes=(0, 12, 115, 127), rng=7, c1=-3)
                m.stub(0x0805C498, swing)
                m.byte(m.seq + 0x112, phase)
                k.byte(k.seq + 0xdc, swing)
                k.byte(k.seq + 0xde, phase)
                old.burst(m, k, context=(swing, phase))
                cases += 1
        self.coverage["unaffected_silent_and_swing_comparisons"] = cases

    def test_unaffected_complete_clock_cases_match_unmodified_reference(self):
        old = self.original_comparison()
        old.test_full_clock_trigger_repeat_contours_probability_tie_and_note_interaction(include_source_cases=False)
        self.coverage["unaffected_complete_clock"] = old.coverage

    def test_complete_clock_uses_corrected_values_and_balanced_note_ownership(self):
        cases = boundaries = 0
        for hold in (0, 1):
            for moving in (False, True):
                old = self.original_comparison()
                m, k = old.trigger_pair(note_repeats=4)
                for index in range(4):
                    m.program((60, 64, 67), index=index, gate=25, repeats=4, accumulator=ACC_OFF)
                    k.program(index, (60, 64, 67), gate=25)
                m.byte(m.seq + 0x14c, 0)
                m.byte(REF_STEPS, 3)
                m.byte(REF_STEPS + 14, 4)
                k.byte(STEPS, 3)
                m.hold = k.hold_override = hold
                balance = Counter()
                current = {}
                def change(a, b, when):
                    current.clear()
                    current.update({0: 15, 1: -3, 2: -1, 3: 20, 8: 17} if moving and when >= 500 else
                                   {0: 5, 1: 2, 2: 1, 3: 10, 8: 7})
                    a.modulations = b.modulations = current.copy()
                    transpose = -7 if moving and when >= 500 else 7
                    a.byte(a.seq + 0x800, transpose)
                    b.byte(b.seq + 0x2e2, transpose)
                def check(a, b, context, *, omitted_reference_offs=()):
                    source_pitch = 0 if hold else current[1] + current[2] * 12
                    transpose = b.signed(b.seq + 0x2e2)
                    root, velocity = folded(60 + transpose + source_pitch), clipped(75 + (0 if hold else current[0]))
                    reference_on = [x for x in a.output if x[0] == "midi_on"]
                    expected_on = [(root if i % 3 == 0 else x[2], velocity) for i, x in enumerate(reference_on)]
                    self.assertEqual([(x[2], x[3]) for x in b.events if x[0] == "midi_on"], expected_on, context)
                    reference_cv = [x for x in a.output if x[0] == "cv_on"]
                    self.assertEqual([x[2:6] for x in b.events if x[0] == "cv_on"],
                        [(root if i % 3 == 0 else x[2], velocity, x[4], x[5]) for i, x in enumerate(reference_cv)], context)
                    actions = [x[0] for x in a.output if x[0] in ("midi_on", "midi_off") and
                               not (x[0] == "midi_off" and x[2] == 0)]
                    self.assertEqual([x[0] for x in b.events if x[0] in ("midi_on", "midi_off")], actions, context)
                    for event in b.events:
                        if event[0] == "midi_on":
                            balance[event[2]] += 1
                        elif event[0] == "midi_off":
                            self.assertGreater(balance[event[2]], 0, (context, event, balance))
                            balance[event[2]] -= 1
                old.assert_attacks = check
                boundaries += old.full_clock_comparison(m, k, change=change, context=(hold, moving))
                k.events.clear()
                k.call(0x08047BC8, k.seq, 0)
                for event in k.events:
                    if event[0] == "midi_off":
                        self.assertGreater(balance[event[2]], 0)
                        balance[event[2]] -= 1
                self.assertFalse(any(balance.values()), balance)
                self.assertEqual(k.gates, [0] * 8)
                cases += 1
        self.coverage["reviewed_complete_clock"] = {"cases": cases, "boundaries": boundaries,
            "reference_timing_and_gate_glide_equal": True, "all_midi_offs_owned": True,
            "stop_balances_all_notes": True,
            "independent_pitch_velocity_contract": "raw first voice plus one current source and transpose; fresh velocity once; captured upper pitches"}

    def test_trigger_c0_is_recorded_as_an_unresolved_inert_control(self):
        observations = []
        for contour in (-7, 0, 7):
            old = self.original_comparison()
            m, k = old.trigger_pair(c0=contour)
            velocities = []
            compare = old.assert_attacks
            def observe(a, b, context, **kwargs):
                compare(a, b, context, **kwargs)
                velocities.extend(x[3] for x in b.events if x[0] == "midi_on")
            old.assert_attacks = observe
            old.full_clock_comparison(m, k, limit=1000, context=("trigger C0 review", contour))
            self.assertEqual(velocities, [75] * 12)
            observations.append({"c0": contour, "note_velocities": velocities})
        self.coverage["trigger_c0_review"] = {"classification": "suspected ineffective control, present before Parity1",
            "observations": observations, "decision": "Explicitly unresolved; no new velocity rule silently invented"}

    def test_parity1_remains_reproducible_and_wrong_revision_is_rejected(self):
        syx, image, _ = build_parity(self.source)
        self.assertEqual(syx, (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_1.syx").read_bytes())
        self.assertEqual(image, (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_1.bin").read_bytes())
        with self.assertRaisesRegex(ValueError, "revision"):
            build_parity(self.source, revision=99)
        self.assertEqual(self.report["device_version_label"], LABEL.rstrip(b"\0").decode())
        self.coverage["unchanged_parity1_sha256"] = hashlib.sha256(syx).hexdigest()


if __name__ == "__main__":
    unittest.main()
