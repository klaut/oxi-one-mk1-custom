"""Owner-approved trigger C0, checked against explicit musical outcomes.

The untouched MkII clock remains a timing, pitch and articulation reference.
Its ineffective trigger velocity is deliberately not the velocity oracle.
"""
from collections import Counter
from unittest.mock import patch
import hashlib
import unittest

import test_domino_reference_repairs as repairs
from test_domino_reference_repairs import clipped
from build_domino_parity3 import build_contoured, LABEL
from build_domino_parity2 import build_reviewed
from review_domino_reference import linked
from domino_repeat_reference import REF_STEPS
from test_domino_extended_playback import STEPS, EXTRA


def contour_delta(c0, index):
    return 2 * c0 * index + ((c0 > 0) - (c0 < 0)) * index * (index - 1)


class DominoTriggerContourTests(repairs.DominoReferenceRepairTests):
    # The historical Parity2 test remains available on its own class.
    test_trigger_c0_is_recorded_as_an_unresolved_inert_control = None

    @classmethod
    def setUpClass(cls):
        cls.source = (repairs.ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_contoured(cls.source)
        cls.linked, cls.coverage = linked(cls.report), {}

    def original_comparison(self):
        old = super().original_comparison()
        compare = old.assert_attacks
        def compare_shape(a, b, context, **kwargs):
            config = context[0] if isinstance(context, tuple) else None
            if not isinstance(config, dict) or not config.get("c0"):
                return compare(a, b, context, **kwargs)
            # These historical cases all use base 75 and no velocity source.
            # Only velocity differs intentionally; retain the complete ordered
            # pitch/release, gate, glide and deadline comparison. Explicit
            # signed-velocity tests below cover the approved replacement.
            actual = b.events
            try:
                b.events = [(*e[:3], 75, *e[4:]) if e[0] in ("midi_on", "cv_on") else e
                            for e in actual]
                compare(a, b, context, **kwargs)
            finally:
                b.events = actual
        old.assert_attacks = compare_shape
        return old

    def exercise_contour(self, *, c0=3, bases=(75, 75, 75, 75), source=0,
                         hold=0, note_c0=0, note_repeats=1, repeats=4,
                         sequence=0, keep_primary=False):
        old = super().original_comparison()
        m, k = old.trigger_pair(c0=c0, repeats=repeats, note_repeats=note_repeats,
                                sequence=sequence)
        for i, base in enumerate(bases):
            m.byte(REF_STEPS + 27 * i + 6, base)
            k.byte(STEPS + 17 * i + 6, base)
            # Keep reference note C0 zero: its velocity clipping is not the
            # independent oracle for the combined signed contributions.
            k.extension(i, 2, note_c0 & 15)
        m.hold = k.hold_override = hold
        fresh, repeated, balance = [], [], Counter()
        state = {"fresh_count": 0, "note_repeat": 0, "source": 0, "trigger": 0}
        def change(a, b, when):
            if when > 100 and not keep_primary:
                a.word(a.seq + 0x98, 0xFFFFFFFF)
                b.word(b.seq + 0x74, 0xFFFFFFFF)
            amount = (-100 if when < 600 else 100) if source == "changing" else source
            a.modulations = b.modulations = {0: amount}
            state["source"] = amount
        def check(a, b, context, **kwargs):
            when = context[1]
            ref_cv = [e for e in a.output if e[0] == "cv_on"]
            actual_cv = [e for e in b.events if e[0] == "cv_on"]
            actual_midi = [e for e in b.events if e[0] == "midi_on"]
            self.assertEqual(len(ref_cv), len(actual_cv), context)
            self.assertEqual(len(ref_cv), len(actual_midi), context)
            self.assertEqual(len(ref_cv) % 3, 0, context)
            for start in range(0, len(ref_cv), 3):
                is_fresh = ref_cv[start][6] == 0
                if is_fresh:
                    state["trigger"] = state["fresh_count"] % repeats
                    state["fresh_count"] += 1
                    state["note_repeat"] = 0
                else:
                    state["note_repeat"] += 1
                j, n = state["trigger"], state["note_repeat"]
                # The first burst visits note slots 0..3 cyclically. A new
                # primary trigger restarts the C0 contour at zero.
                note_index = (state["fresh_count"] - 1) % 4
                wanted = clipped(bases[note_index] + contour_delta(c0, j) +
                                 contour_delta(note_c0, n) + (0 if hold else state["source"]))
                for i in range(start, start + 3):
                    self.assertEqual(actual_cv[i][2:6],
                                     (ref_cv[i][2], wanted, ref_cv[i][4], ref_cv[i][5]), context)
                    self.assertEqual(actual_midi[i][2:4], (ref_cv[i][2], wanted), context)
                (fresh if is_fresh else repeated).append((when, j, n, wanted))
            # Velocity must have no effect on note ownership or event order.
            reference_actions = [(e[0], e[2]) for e in a.output if e[0] in ("midi_on", "midi_off")
                                 and not (e[0] == "midi_off" and e[2] == 0)]
            self.assertEqual([(e[0], e[2]) for e in b.events if e[0] in ("midi_on", "midi_off")],
                             reference_actions, context)
            for e in b.events:
                if e[0] == "midi_on":
                    balance[e[2]] += 1
                elif e[0] == "midi_off":
                    self.assertGreater(balance[e[2]], 0, (context, e))
                    balance[e[2]] -= 1
        old.assert_attacks = check
        boundaries = old.full_clock_comparison(m, k, limit=2050, change=change,
                    context=dict(c0=c0, bases=bases, source=source, hold=hold,
                                 note_c0=note_c0, note_repeats=note_repeats, repeats=repeats))
        spacing = 1000 // repeats
        self.assertEqual([row[0] for row in fresh[:repeats]],
                         [100, *(101 + i * spacing for i in range(1, repeats))])
        if not keep_primary:
            self.assertEqual(len(fresh), repeats)
        k.events.clear()
        # Supply stopped transport state and execute the actual sequencer Stop
        # worker. The combined regression suite also executes scanned Stop.
        k.byte(0x20006E19, 0)
        k.call(0x08047BC8, k.seq, 0)
        for e in k.events:
            if e[0] == "midi_off":
                self.assertGreater(balance[e[2]], 0)
                balance[e[2]] -= 1
        self.assertFalse(any(balance.values()), balance)
        self.assertEqual(k.gates, [0] * 8)
        self.assertEqual(bytes(k.uc.mem_read(EXTRA + 0x36, 2)), b"\0\0")
        for when in (2500, 3000):
            k.tick(when)
            self.assertFalse(any(e[0] == "midi_on" for e in k.events))
        return {"fresh": fresh, "repeated": repeated, "boundaries": boundaries}

    def test_trigger_c0_has_explicit_crescendo_and_decrescendo_examples(self):
        examples = []
        for c0, expected in ((-3, [75, 69, 61, 51]), (0, [75] * 4), (3, [75, 81, 89, 99])):
            result = self.exercise_contour(c0=c0)
            self.assertEqual([e[3] for e in result["fresh"]], expected)
            examples.append({"c0": c0, "velocities": expected})
        result = self.exercise_contour(c0=3, bases=(45, 70, 60, 90))
        self.assertEqual([e[3] for e in result["fresh"]], [45, 76, 74, 114])
        self.coverage["trigger_c0_approved_examples"] = {"examples": examples,
            "per_step_velocity_example": [45, 76, 74, 114], "all_three_voices_checked": True}

    def test_trigger_and_note_contours_combine_before_velocity_clipping(self):
        cases = 0
        for c0 in (-7, 0, 7):
            for base in (1, 75, 127):
                for source in (-100, 100, "changing"):
                    for hold in (0, 1):
                        for note_c0 in (-7, 7):
                            result = self.exercise_contour(c0=c0, bases=(base,) * 4,
                                source=source, hold=hold, note_c0=note_c0, note_repeats=4,
                                sequence=cases % 4)
                            self.assertTrue(any(e[1] == 3 for e in result["repeated"]))
                            cases += 1
        self.coverage["trigger_note_signed_velocity_combinations"] = {
            "cases": cases, "stop_balances_all_notes": True, "modulation_applied_once": True,
            "hold_keeps_contours": True, "no_final_clip_before_combining": True}

    def test_every_trigger_c0_value_and_count_limits(self):
        cases = 0
        for c0 in range(-7, 8):
            for count in (1, 2, 15):
                self.exercise_contour(c0=c0, repeats=count, sequence=cases % 4)
                cases += 1
        self.coverage["trigger_c0_values_and_counts"] = {"cases": cases, "c0": [-7, 7], "counts": [1, 2, 15]}

    def test_trigger_contour_restarts_on_next_primary_trigger(self):
        for c0 in (-3, 3):
            result = self.exercise_contour(c0=c0, keep_primary=True)
            self.assertGreaterEqual(len(result["fresh"]), 8)
            self.assertEqual([x[3] for x in result["fresh"][:4]],
                             [x[3] for x in result["fresh"][4:8]])
        self.coverage["trigger_c0_lifecycle"] = {"new_primary_restarts_contour": True,
            "stop_clears_transient_offset": True, "no_post_stop_notes": True}

    def test_trigger_c0_does_not_unmute_or_retrigger_ties_or_failed_repeats(self):
        observations = []
        for case in ("silent note", "note tie", "trigger tie", "repeat probability fails"):
            old = self.original_comparison()
            m, k = old.trigger_pair(c0=3, tie=case == "trigger tie",
                rpt=4 if case == "repeat probability fails" else 0, percent=99)
            if case == "silent note":
                m.byte(REF_STEPS + 27, 0)
                k.byte(STEPS + 17, 0)
            if case == "note tie":
                for i in range(4):
                    m.write(REF_STEPS + 27 * i + 1, bytes((60, 64, 67, 255)))
                    k.write(STEPS + 17 * i + 1, bytes((60, 64, 67, 255)))
                    m.byte(REF_STEPS + 27 * i + 7, 100)
                    k.byte(STEPS + 17 * i + 7, 100)
            attacks = []
            compare = old.assert_attacks
            def check(a, b, context, **kwargs):
                compare(a, b, context, **kwargs)
                attacks.extend((context[1], e[3]) for e in b.events
                               if e[0] == "cv_on" and e[6] == 255)
            old.assert_attacks = check
            old.full_clock_comparison(m, k, limit=1000, context={"c0": 3, "case": case})
            expected = [(100, 75), (601, 89), (851, 99)] if case == "silent note" else [(100, 75)]
            self.assertEqual(attacks, expected, case)
            observations.append({"case": case, "attacks": attacks})
        self.coverage["trigger_c0_preserves_silence_and_ties"] = observations

    def test_parity1_remains_reproducible_and_wrong_revision_is_rejected(self):
        with patch.object(repairs, "LABEL", LABEL):
            super().test_parity1_remains_reproducible_and_wrong_revision_is_rejected()
        syx, image, _ = build_reviewed(self.source)
        path = repairs.ROOT / "firmware/experimental/oxi_one_6_0_8_domino_parity_2.syx"
        self.assertEqual(syx, path.read_bytes())
        self.assertEqual(image, path.with_suffix(".bin").read_bytes())
        self.coverage["unchanged_parity2_sha256"] = hashlib.sha256(syx).hexdigest()


if __name__ == "__main__":
    unittest.main()
