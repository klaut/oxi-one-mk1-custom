"""Attack-relative trigger gates, independent of the faulty reference deadline.

The untouched reference remains an oracle for trigger/note advancement, attack
times, pitch and gate/glide parameters. Its releases are deliberately excluded
from the changed contract. Candidate releases have explicit duration, ownership,
Stop and fresh-attack equivalence checks, including dense clock sampling.
"""
from collections import defaultdict, deque
import hashlib
import heapq
from unittest.mock import patch

import test_domino_reference_repairs as repairs
import test_domino_trigger_contour as contour
from test_domino_trigger_contour import DominoTriggerContourTests, contour_delta
from test_domino_parity import DominoParityTests
from test_domino_extended_playback import STEPS, EXTRA
from domino_repeat_reference import REF_STEPS
from build_domino_parity3 import build_contoured, OUTPUT as PREVIOUS
from build_domino_parity4 import build_gated, LABEL
from review_domino_trigger_gate import fixture, observe
from review_domino_reference import linked, ACC_OFF


def deadlines(k):
    values = [k.read_word(k.seq + 0x74), k.read_word(k.seq + 0x94)]
    for which in (0, 1):
        lane = EXTRA + 0x40 + which * 180
        for i in range(k.byte_at(lane + 1), min(14, k.byte_at(lane))):
            values.extend((k.read_word(lane + 16 + i * 12),
                           k.read_word(lane + 20 + i * 12)))
    return values


class DominoTriggerGateTests(DominoTriggerContourTests):
    @classmethod
    def setUpClass(cls):
        cls.source = (repairs.ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_gated(cls.source)
        cls.linked, cls.coverage = linked(cls.report), {}

    def walk(self, k, *, m=None, limit=2050, change=None, check=None):
        """Visit both images' boundaries; never let reference releases hide ours."""
        pending = [100, limit]
        seen, active, pairs, events = set(), defaultdict(deque), [], []

        def record(when):
            for e in k.events:
                events.append((when, e))
                if e[0] == "midi_on":
                    active[e[2]].append((when, e[3]))
                elif e[0] == "midi_off":
                    self.assertTrue(active[e[2]], ("unowned release", when, e))
                    start, velocity = active[e[2]].popleft()
                    pairs.append((e[2], start, when, velocity))

        while pending:
            when = heapq.heappop(pending)
            if when in seen or when > limit:
                continue
            seen.add(when)
            if change:
                change(m, k, when)
            if m:
                m.tick(when)
            k.tick(when)
            record(when)
            if check:
                check(m, k, when)
            values = deadlines(k)
            if m:
                values += [m.u32(m.seq + 0x98), m.u32(m.seq + 0xCC)]
                for voice in (0, 1):
                    for _, on, off in m.plan(voice):
                        values += [on, off]
            for value in values:
                for boundary in (value, value + 1):
                    if when < boundary <= limit and boundary not in seen:
                        heapq.heappush(pending, boundary)
        held = sum(map(len, active.values()))
        k.events.clear()
        k.byte(0x20006E19, 0)
        k.call(0x08047BC8, k.seq, 0)
        record(limit)
        self.assertFalse(any(active.values()), active)
        self.assertEqual(k.gates, [0] * 8)
        self.assertEqual(bytes(k.uc.mem_read(EXTRA + 0x36, 2)), b"\0\0")
        for when in (limit + 1, limit + 1000, limit + 5000):
            k.tick(when)
            self.assertFalse(any(e[0] == "midi_on" for e in k.events))
        return {"boundaries": len(seen), "events": events, "pairs": pairs,
                "notes_released_by_stop": held}

    def candidate_pair(self, **kwargs):
        old = DominoParityTests()
        old.image, old.linked = self.image, self.linked
        return old.trigger_pair(**kwargs)

    def exercise_contour(self, *, c0=3, bases=(75, 75, 75, 75), source=0,
                         hold=0, note_c0=0, note_repeats=1, repeats=4,
                         sequence=0, keep_primary=False):
        _, k = self.candidate_pair(c0=c0, repeats=repeats,
                                   note_repeats=note_repeats, sequence=sequence)
        for i, base in enumerate(bases):
            k.byte(STEPS + 17 * i + 6, base)
            k.extension(i, 2, note_c0 & 15)
        k.hold_override = hold
        fresh, repeated = [], []
        state = {"fresh_count": 0, "note_repeat": 0, "source": 0, "trigger": 0}

        def change(a, b, when):
            if when > 100 and not keep_primary:
                b.word(b.seq + 0x74, 0xFFFFFFFF)
            amount = (-100 if when < 600 else 100) if source == "changing" else source
            b.modulations = {0: amount}
            state["source"] = amount

        def check(a, b, when):
            cv = [e for e in b.events if e[0] == "cv_on"]
            midi = [e for e in b.events if e[0] == "midi_on"]
            self.assertEqual(len(cv), len(midi))
            self.assertEqual(len(cv) % 3, 0)
            for start in range(0, len(cv), 3):
                is_fresh = cv[start][6] == 255
                if is_fresh:
                    state["trigger"] = state["fresh_count"] % repeats
                    state["fresh_count"] += 1
                    state["note_repeat"] = 0
                else:
                    state["note_repeat"] += 1
                j, n = state["trigger"], state["note_repeat"]
                index = (state["fresh_count"] - 1) % 4
                wanted = repairs.clipped(bases[index] + contour_delta(c0, j) +
                    contour_delta(note_c0, n) + (0 if hold else state["source"]))
                for voice, pitch in enumerate((60 + index, 64 + index, 67 + index)):
                    self.assertEqual(cv[start + voice][2:6], (pitch, wanted, 25, 0))
                    self.assertEqual(midi[start + voice][2:4], (pitch, wanted))
                (fresh if is_fresh else repeated).append((when, j, n, wanted))

        result = self.walk(k, change=change, check=check)
        spacing = 1000 // repeats
        self.assertEqual([row[0] for row in fresh[:repeats]],
                         [100, *(101 + i * spacing for i in range(1, repeats))])
        if not keep_primary:
            self.assertEqual(len(fresh), repeats)
        return dict(result, fresh=fresh, repeated=repeated)

    def test_unaffected_complete_clock_cases_match_unmodified_reference(self):
        configurations = []
        for count, duration, c0, c1 in ((1, 1, 0, 0), (2, 3, -7, -7),
                (4, 1, 7, 7), (15, 1, -7, 7), (15, 15, 7, -7)):
            for nr in (1, 4):
                for gate in (25, 100, 101):
                    configurations.append(dict(repeats=count, duration=duration,
                        c0=c0, c1=c1, note_repeats=nr, gate=gate))
        configurations += [dict(rpt=code, percent=99) for code in range(16)]
        configurations += [dict(tie=True, note_repeats=nr) for nr in (1, 4)]
        configurations.append(dict(repeats=3, duration=3))
        boundaries = different_deadlines = 0
        for index, config in enumerate(configurations):
            m, k = self.candidate_pair(sequence=index % 4, **config)
            if index == 48:
                m.byte(REF_STEPS + 27, 7)
                k.byte(STEPS + 17, 7)

            def check(a, b, when):
                nonlocal different_deadlines
                ref = [e for e in a.output if e[0] == "cv_on"]
                actual = [e for e in b.events if e[0] == "cv_on"]
                # Velocity's independent signed-contour matrix is inherited.
                self.assertEqual([(e[2], e[4], e[5]) for e in actual],
                                 [(e[2], e[4], e[5]) for e in ref], (config, when))
                self.assertEqual([e[2] for e in b.events if e[0] == "midi_on"],
                                 [e[2] for e in a.output if e[0] == "midi_on"], (config, when))
                if not config.get("c0"):
                    self.assertEqual([e[3] for e in actual], [e[3] for e in ref])
                self.assertEqual(b.read_word(b.seq + 0x74), a.u32(a.seq + 0x98))
                self.assertEqual(b.byte_at(b.seq + 0x107), a.u8(a.seq + 0x14C))
                different_deadlines += b.read_word(b.seq + 0x94) != a.u32(a.seq + 0xCC)

            boundaries += self.walk(k, m=m, limit=3300, check=check)["boundaries"]
        self.assertEqual(len(configurations), 49)
        self.assertGreater(different_deadlines, 0)
        self.coverage["retained_complete_clock_attack_comparisons"] = {
            "cases": 49, "union_boundaries": boundaries,
            "different_release_deadline_observations": different_deadlines,
            "retained": "Attack times, pitch, gate/glide parameters, primary deadlines and lane advancement",
            "replaced": "Reference release times; explicit fresh-gate contracts and all-note ownership/Stop checks instead"}

    def test_complete_clock_uses_corrected_values_and_balanced_note_ownership(self):
        cases = boundaries = 0
        for hold in (0, 1):
            for moving in (False, True):
                m, k = self.candidate_pair(note_repeats=4)
                for index in range(4):
                    m.program((60, 64, 67), index=index, gate=25, repeats=4, accumulator=ACC_OFF)
                    k.program(index, (60, 64, 67), gate=25)
                m.byte(m.seq + 0x14C, 0)
                m.byte(REF_STEPS, 3)
                m.byte(REF_STEPS + 14, 4)
                k.byte(STEPS, 3)
                m.hold = k.hold_override = hold
                current = {}

                def change(a, b, when):
                    current.clear()
                    current.update({0: 15, 1: -3, 2: -1, 3: 20, 8: 17} if moving and when >= 500
                                   else {0: 5, 1: 2, 2: 1, 3: 10, 8: 7})
                    a.modulations = b.modulations = current.copy()
                    transpose = -7 if moving and when >= 500 else 7
                    a.byte(a.seq + 0x800, transpose)
                    b.byte(b.seq + 0x2E2, transpose)

                def check(a, b, when):
                    source_pitch = 0 if hold else current[1] + current[2] * 12
                    root = repairs.folded(60 + b.signed(b.seq + 0x2E2) + source_pitch)
                    velocity = repairs.clipped(75 + (0 if hold else current[0]))
                    ref = [e for e in a.output if e[0] == "cv_on"]
                    wanted = [(root if i % 3 == 0 else e[2], velocity, e[4], e[5])
                              for i, e in enumerate(ref)]
                    self.assertEqual([e[2:6] for e in b.events if e[0] == "cv_on"], wanted)
                    self.assertEqual([e[2:4] for e in b.events if e[0] == "midi_on"],
                                     [e[:2] for e in wanted])

                boundaries += self.walk(k, m=m, limit=3300, change=change, check=check)["boundaries"]
                cases += 1
        self.coverage["reviewed_complete_clock"] = {"cases": cases, "union_boundaries": boundaries,
            "independent_pitch_velocity_contract": True, "all_releases_owned": True,
            "stop_balances_all_notes": True}

    def test_trigger_c0_does_not_unmute_or_retrigger_ties_or_failed_repeats(self):
        observations = []
        for case in ("silent note", "note tie", "trigger tie", "repeat probability fails"):
            _, k = self.candidate_pair(c0=3, tie=case == "trigger tie",
                rpt=4 if case == "repeat probability fails" else 0, percent=99)
            if case == "silent note":
                k.byte(STEPS + 17, 0)
            if case == "note tie":
                for i in range(4):
                    k.write(STEPS + 17 * i + 1, bytes((60, 64, 67, 255)))
                    k.byte(STEPS + 17 * i + 7, 100)
            result = self.walk(k, limit=1000)
            actual = [(t, e[3]) for t, e in result["events"] if e[0] == "cv_on" and e[6] == 255]
            expected = [(100, 75), (601, 89), (851, 99)] if case == "silent note" else [(100, 75)]
            self.assertEqual(actual, expected, case)
            observations.append({"case": case, "attacks": actual})
        self.coverage["trigger_c0_preserves_silence_and_ties"] = observations

    def test_fresh_trigger_gate_equals_an_ordinary_attack_at_its_own_time(self):
        cases = 0
        for gate in (2, 25, 50, 75, 99, 100, 101):
            for nr in (1, 4, 15):
                for offset in (-45, 0, 45):
                    for stale in (100, 9000, 0xFFFFFFF0):
                        results = []
                        for repeated in (False, True):
                            k = fixture(self.image, self.report, gate=gate, note_repeats=nr,
                                        sequence=cases % 4)
                            k.program(0, (48, 52, 55, 60), gate=gate)
                            k.extension(0, 15, offset)
                            k.word(k.seq + 0x74, stale if repeated else 5000)
                            k.byte(EXTRA + 0x23, int(repeated))
                            k.call(self.linked.symbols["domino_play_note"], k.seq, 5000)
                            results.append((k.read_word(k.seq + 0x94),
                                [e for e in k.events if e[0] in ("midi_on", "cv_on")]))
                        self.assertEqual(results[0], results[1], (gate, nr, offset, stale))
                        if gate < 100:
                            length = max(20, 1000 * gate // nr // 100) if nr > 1 else 1000 * gate // 100
                            self.assertEqual(results[1][0], 5000 + length)
                        elif gate == 100:
                            self.assertEqual(results[1][0], 0xFFFFFFFF)
                        cases += 1
        # A silent/rejected step must not rebase an unrelated existing deadline.
        for reason in ("silent", "rejected", "probability"):
            k = fixture(self.image, self.report)
            if reason == "silent":
                k.byte(STEPS, 0)
            elif reason == "rejected":
                k.rejected_degrees = {48, 52, 55}
            else:
                k.note_probability = 0
            k.word(k.seq + 0x94, 123456)
            k.byte(EXTRA + 0x23, 1)
            k.call(self.linked.symbols["domino_play_note"], k.seq, 5000)
            self.assertFalse(any(e[0] == "midi_on" for e in k.events), reason)
            self.assertEqual(k.read_word(k.seq + 0x94), 123456, reason)
        self.coverage["fresh_gate_equivalence"] = {"cases": cases,
            "voices": 4, "sequencers": 4, "gates": [2, 25, 50, 75, 99, 100, 101],
            "note_repeat_counts": [1, 4, 15], "note_offsets": [-45, 0, 45],
            "primary_anchor": "past, future and wrapping uint32", "rejected_steps_unchanged": True}

    def test_dense_clock_regression_releases_every_repeated_chord_after_its_gate(self):
        results = []
        for clock in (0, 1):
            for c0 in (0, 3):
                row = observe(self.image, self.report, primary_clock=clock, c0=c0)
                self.assertEqual(len(row["pairs"]), 12)
                self.assertEqual([p["duration"] for p in row["pairs"]], [500] * 12)
                self.assertFalse(row["unmatched_releases"] or row["active_after_stop"] or row["post_stop_attacks"])
                self.assertFalse(any(row["gates_after_stop"]))
                results.append({"primary_clock": clock, "c0": c0, "root_durations":
                    [p["duration"] for p in row["pairs"] if p["pitch"] == 48]})
        self.coverage["dense_trigger_gate_regression"] = results

    def test_nested_note_gates_and_stop_during_a_fresh_trigger_repeat(self):
        nested, stops = [], 0
        for clock in (0, 1):
            for gate in (25, 50, 75):
                k = fixture(self.image, self.report, primary_clock=clock,
                            gate=gate, note_repeats=4, c0=3)
                # Let the final 75% gate finish before Stop. The independent
                # held-note cases below deliberately interrupt an active gate.
                result = self.walk(k, limit=4050)
                self.assertEqual(len(result["pairs"]), 48)
                self.assertEqual([p[2] - p[1] for p in result["pairs"]],
                                 [1000 * gate // 4 // 100] * 48)
                velocities = [e[3] for _, e in result["events"] if e[0] == "midi_on" and e[2] == 48]
                self.assertEqual(velocities, [v for v in (75, 81, 89, 99) for _ in range(4)])
                nested.append({"clock": clock, "gate": gate, "matched_notes": 48})
            for sequence in range(4):
                for nr in (1, 4):
                    k = fixture(self.image, self.report, primary_clock=clock,
                                note_repeats=nr, sequence=sequence)
                    k.program(0, (48, 52, 55, 60), gate=50)
                    result = self.walk(k, limit=1102)
                    self.assertEqual(result["notes_released_by_stop"], 4)
                    stops += 1
        self.coverage["nested_gates_and_trigger_stop"] = {
            "nested_cases": nested, "four_voice_held_stop_cases": stops,
            "no_post_stop_attacks": True}

    def test_parity1_remains_reproducible_and_wrong_revision_is_rejected(self):
        with patch.object(contour, "LABEL", LABEL):
            super().test_parity1_remains_reproducible_and_wrong_revision_is_rejected()
        syx, image, _ = build_contoured(self.source)
        self.assertEqual(syx, PREVIOUS.read_bytes())
        self.assertEqual(image, PREVIOUS.with_suffix(".bin").read_bytes())
        self.coverage["unchanged_parity3_sha256"] = hashlib.sha256(syx).hexdigest()
