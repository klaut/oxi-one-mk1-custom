"""Independent complete-chord LEG contracts, editor reachability and ownership.

These intentionally replace the shared MkI/MkII same-root LEG limitation.
Actual Thumb editor, playback, CV routing, Stop, serialization and queue code
execute; clocks, scan samples, independent sources and output I/O are fixtures.
"""
from collections import Counter
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R3, UC_ARM_REG_LR

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_domino_parity8 import build_legato, LABEL
from build_domino_parity7 import build_updated
from build_domino_parity4 import build_gated
from build_domino_parity5 import build_started
from build_domino_patch import BASE, build
from domino_legato_space import compare_copy
from domino_repeat_reference import ObservedMkIPlayback, REF_STEPS
from probe_domino_ui_retention import RetentionFixture
from probe_domino_first_play import SERIALIZED
from probe_playback_transitions import TransitionFixture
from test_domino_extended_playback import ExtendedPlayback, STEPS, EXTRA
from test_domino_harmonizer import HarmonPlayback
from test_domino_start_update import DominoStartUpdateTests
from test_domino_ui import ENCODERS
from test_domino_voice_mode import record
from test_domino_extended_edit import fixture as edit_fixture
from test_domino_parity import DominoParityTests
from test_domino_parity_regressions import DominoParityRegressionTests
from test_domino_ties import DominoTieTests, DominoEmulator, MkIIDominoFixture
from investigate_domino_batch_b import play_corrected, analyze_model


class DominoLegatoReferenceTests(DominoParityTests):
    def test_tie_leg_changes_and_accumulated_tie_follow_reference(self):
        # Ordinary and TIE transitions retain every prior comparison. LEG's
        # old same-root limitation is replaced by complete-chord contracts.
        cases = 0
        for previous_gate in (50, 100):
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
        self.coverage["tied_step_transitions"] = {"retained_reference_cases": cases,
            "LEG_replacement": "DominoLegatoTests/legato_chord_transitions"}


def retained_tie_reference(test):
    old = (60, 64, 67, 72)
    cases = 0
    for new in ((60, 65, 69, 74), (60,), (60, 64, 67), old):
        a = DominoEmulator(test.r2)
        b = MkIIDominoFixture(test.mkii)
        a.step(old, gate=100, velocity=96)
        b.step(old, gate=100)
        a.events.clear()
        b.m.events.clear()
        a.step(new, previous_gate=100, previous_active=True, velocity=96)
        b.step(new, previous=old, previous_gate=100)
        test.assertEqual(bytes(a.uc.mem_read(a.seq+12, 4)), b.m.read(b.SEQ+24, 4))
        for kind in ("midi_on", "midi_off", "cv_on", "cv_off"):
            test.assertEqual([x[2] for x in a.events if x[0] == kind],
                             [x[2] for x in b.m.events if x[0] == kind], (new, kind))
        cases += 1
    test.coverage["mkii_comparison"] = {"retained_TIE_cases": cases,
        "LEG_replacement": "DominoLegatoTests/legato_chord_transitions"}


class DominoLegatoRegressionTests(DominoParityRegressionTests):
    def test_original_modes_entry_live_keyboard_scales_ties_and_storage(self):
        with patch.object(DominoTieTests,
                "test_mkii_confirms_tie_replacement_and_shared_leg_limitation", retained_tie_reference):
            super().test_original_modes_entry_live_keyboard_scales_ties_and_storage()


def midi(events, kind):
    return [e[2] for e in events if e[0] == kind]


def sounding(machine):
    return [v for v in bytes(machine.uc.mem_read(machine.seq + 12, 4)) if v != 255]


def apply_events(active, events):
    for e in events:
        if e[0] == "midi_on":
            active[e[2]] += 1
        elif e[0] == "midi_off":
            assert active[e[2]] > 0, ("unowned release", e, active)
            active[e[2]] -= 1
    return +active


class DominoLegatoBehaviorTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_legato(cls.source)
        cls.linked = SimpleNamespace(symbols={k: int(v, 16) for k, v in cls.report["symbols"].items()})
        cls.coverage = {}

    def fixture(self, sequence=0, voices=(0, 1, 2, 3)):
        m = ExtendedPlayback(self.image, sequence=sequence, voices=voices)
        m.call(self.linked.symbols["domino_extension_init"], m.seq)
        return m

    def assert_leg_transition(self, m, old, new, *, glide=0):
        m.step(old, gate=101, glide=glide)
        before = Counter(midi(m.events, "midi_on"))
        self.assertEqual(before, Counter(old))
        m.events.clear()
        m.step(new, gate=50, previous_gate=101, previous_active=True, glide=glide)
        events = m.events
        self.assertEqual(Counter(midi(events, "midi_on")), Counter(new)-before)
        self.assertEqual(Counter(midi(events, "midi_off")), before-Counter(new))
        midi_kinds = [e[0] for e in events if e[0] in ("midi_on", "midi_off")]
        self.assertEqual(midi_kinds, sorted(midi_kinds, key=lambda k: k == "midi_off"))
        self.assertEqual(apply_events(before, events), Counter(new))
        self.assertEqual(sounding(m), list(new))
        self.assertEqual(m.pitches()[:len(new)], list(new))
        self.assertEqual(m.gates, [1]*len(new)+[0]*(8-len(new)))
        self.assertFalse([e for e in events if e[0] == "gate" and e[1] == 0 and e[2] < len(new)])
        m.events.clear()
        m.call(0x08047BC8, m.seq, 0)
        self.assertEqual(Counter(midi(m.events, "midi_off")), Counter(new))
        self.assertEqual(m.gates, [0]*8)
        self.assertEqual(sounding(m), [])

    def test_legato_chords_shared_pitches_duplicates_dropped_voices_and_gate_continuity(self):
        pairs = (
            ((60,), (62,)), ((60, 64, 67), (60, 65, 69)),
            ((60, 64, 67), (62, 66, 69)), ((60, 64, 67), (64, 60)),
            ((60, 64, 67, 72), (60,)), ((60,), (60, 64, 67, 72)),
            ((60, 64, 67), (60, 64, 67)), ((60, 60, 64), (60, 64, 64)),
            ((60, 60, 60, 60), (60,)), ((60,), (60, 60, 60, 60)),
            ((0, 12, 115, 127), (12, 0, 127, 115)), ((60, 64), (64, 67, 72)),
        )
        cases = 0
        for sequence in range(4):
            for voice_mode in (0, 1):
                for glide in (0, 100):
                    for old, new in pairs:
                        m = self.fixture(sequence)
                        m.byte(EXTRA+1, voice_mode)
                        self.assert_leg_transition(m, old, new, glide=glide)
                        cases += 1
        self.coverage["legato_chord_transitions"] = {"cases": cases, "sequencers": 4,
            "voice_modes": [0, 1], "glide": [0, 100], "new_notes_before_old_releases": True,
            "shared_pitch_multiplicity_transferred": True, "no_low_gate_on_continuing_voice": True,
            "all_dropped_voices_and_Stop_released": True}

    def test_legato_harmonizer_replaces_upper_voices_when_root_is_unchanged(self):
        rows = []
        for leader_mode in (1, 2):
            m = HarmonPlayback(self.image, leader_mode=leader_mode)
            m.call(self.linked.symbols["domino_extension_init"], m.seq)
            m.step((0, 1, 2, 3), gate=101)
            old = sounding(m)
            self.assertEqual(old, [60, 64, 67, 72])
            m.chord((60, 65, 69))
            m.events.clear()
            m.step((0, 1, 2, 3), previous_gate=101, previous_active=True)
            self.assertEqual(sounding(m), [60, 65, 69, 72])
            self.assertEqual(midi(m.events, "midi_on"), [65, 69])
            self.assertEqual(midi(m.events, "midi_off"), [64, 67])
            self.assertFalse([e for e in m.events if e[0] == "gate" and e[1] == 0])
            m.call(0x08047BC8, m.seq, 0)
            self.assertEqual(m.gates, [0]*8)
            rows.append({"leader_mode": leader_mode, "from": old, "to": [60, 65, 69, 72]})
        self.coverage["legato_real_harmonizer"] = rows

    def test_legato_is_selected_with_real_held_pad_edit_and_retained_on_copy_and_load(self):
        rows = []
        for sequence in range(4):
            m = RetentionFixture(self.image, sequence)
            pad = (0, 7)
            m.reopen(pad)
            edits = []
            for delta, value, label in ((49, 99, "99"), (8, 100, "TIE"), (8, 101, "LEG"),
                                        (127, 101, "LEG"), (1, 101, "LEG"),
                                        (-8, 100, "TIE"), (-8, 99, "99"),
                                        (8, 100, "TIE"), (8, 101, "LEG")):
                m.byte(ENCODERS+2, delta)
                m.frame((pad,))
                self.assertEqual(m.u8(m.steps+7), value)
                self.assertEqual(m.values()[2], label)
                edits.append({"delta": delta, "stored": value, "display": label})
            m.reopen(pad)
            self.assertEqual(m.values()[2], "LEG")
            self.assertTrue(m.call(0x080340A8, m.seq, 0, SERIALIZED, 0))
            # The third encoder's physical press resets Gate to its usual 50.
            m.frames(12, (pad,), (24,))
            m.frames(12, (pad,))
            self.assertEqual(m.u8(m.steps+7), 50)
            self.assertTrue(m.call(0x080340A8, m.seq, SERIALIZED, 0, 4))
            m.call(0x08049760, m.seq, 0, 1, 0, stack=(255, 1))
            self.assertEqual(m.u8(m.steps+17+7), 101)
            m.call(0x08047BC8, m.seq, 0)
            m.reopen(pad)
            self.assertEqual(m.values()[2], "LEG")
            rows.append({"sequencer": sequence+1, "edits": edits,
                         "encoder_press_resets_50": True, "copy_and_RAM_load_retain_LEG": True})
        self.coverage["legato_editor_reachability"] = {"cases": rows,
            "gate_101_was_selected_not_injected": True, "physical_flash_persistence_verified": False}

    def test_legato_and_tie_survive_native_undo_redo(self):
        for sequence in range(4):
            m, seq, steps, extra = edit_fixture(self.image, sequence)
            m.call(0x08044148, seq, 0)
            for gate in (50, 100, 101):
                m.write(steps, record((0, 4, 7)))
                m.byte(steps+7, gate)
                if gate != 101:
                    m.call(0x080389D8, seq)
            for entry, expected in ((0x080364C8, 100), (0x080364C8, 50),
                                    (0x08036434, 100), (0x08036434, 101)):
                self.assertEqual(m.call(entry, sequence), 1)
                self.assertEqual(m.u8(steps+7), expected)
        self.coverage["legato_undo_redo"] = {"sequencers": 4, "restorations": 16,
                                            "gate_values": [50, 100, 101]}

    def test_scanned_gate_edits_create_real_undo_history_in_both_directions(self):
        edits = ((49, 99), (8, 100), (8, 101), (-8, 100), (-8, 99))
        rows = []
        for sequence in range(4):
            m = RetentionFixture(self.image, sequence)
            pad = (0, 7)
            m.reopen(pad)
            for i, (delta, expected) in enumerate(edits, 1):
                # Native undo coalesces edits less than 200 clock ticks apart.
                m.word(0x200092C8, 1000*i)
                m.byte(ENCODERS+2, delta)
                m.frame((pad,))
                self.assertEqual(m.u8(m.steps+7), expected)
            m.frames(12)
            for entry, expected_values in ((0x080364C8, (100, 101, 100, 99, 50)),
                                           (0x08036434, (99, 100, 101, 100, 99))):
                for expected in expected_values:
                    self.assertEqual(m.call(entry, sequence), 1)
                    self.assertEqual(m.u8(m.steps+7), expected)
            rows.append({"sequencer": sequence+1, "edits": edits, "restorations": 10})
        self.coverage["legato_scanned_edit_undo"] = {"cases": rows, "restorations": 40,
            "history_created_only_by_real_editor": True}

    def test_compacted_probability_strings_match_every_previous_display(self):
        old_image = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_17.bin").read_bytes()
        comparisons = 0
        for note, page, field, packed in ((True, 2, 3, 4), (True, 4, 1, 11), (False, 2, 3, 5)):
            for value in range(16):
                observed = []
                for image in (old_image, self.image):
                    m = RetentionFixture(image, 0)
                    m.byte(m.steps+0x440+packed, value)
                    pad = (0, 7 if note else 5)
                    m.reopen(pad)
                    for _ in range(page): m.page_forward(pad)
                    observed.append((m.labels(), m.values(), m.read(m.steps, 0x840)))
                self.assertEqual(observed[0], observed[1], (note, page, value))
                comparisons += 1
        self.coverage["unchanged_probability_rendering"] = {"comparisons": comparisons,
            "all_16_values": True, "note_repeat_and_accumulator_and_trigger_pages": True}

    def test_legato_transfers_both_initial_and_repeat_ownership_and_cancels_old_queue(self):
        rows = []
        for sequence in range(4):
            for notes in ((60, 65, 69), (62, 66), (60,), (64, 60, 67)):
                m = ObservedMkIPlayback(self.image, self.linked, sequence=sequence)
                m.program(0, (60, 64, 67), gate=101)
                m.extension(0, 0, 4 | 3 << 4)
                m.program(1, notes, gate=100)
                m.arm(100)
                active = Counter()
                active = apply_events(active, m.tick(100))
                m.word(m.seq+0x74, 0xFFFFFFFF)
                first_repeat = m.read_word(EXTRA+0x50)
                active = apply_events(active, m.tick(first_repeat+1))
                self.assertEqual(sum(active.values()), 6)
                self.assertEqual(m.byte_at(EXTRA+0x2F), 7)
                previous = active.copy()
                when = first_repeat+2
                m.arm(when, note=1, previous=0)
                events = m.tick(when)
                self.assertEqual(Counter(midi(events, "midi_on")), Counter(notes)-previous)
                self.assertEqual(Counter(midi(events, "midi_off")), previous-Counter(notes))
                self.assertEqual(apply_events(active, events), Counter(notes))
                self.assertEqual(m.byte_at(EXTRA+0x2F), 0)
                self.assertEqual(m.byte_at(EXTRA+0x40), 0)
                m.word(m.seq+0x74, 0xFFFFFFFF)
                for tick in (when+1, when+100, when+1000, when+5000):
                    self.assertFalse([e for e in m.tick(tick) if e[0] in ("midi_on", "midi_off")])
                m.events.clear()
                m.call(0x08047BC8, m.seq, 0)
                self.assertEqual(Counter(midi(m.events, "midi_off")), Counter(notes))
                self.assertEqual(m.gates, [0]*8)
                rows.append({"sequencer": sequence+1, "next_chord": notes,
                             "old_owned_notes": 6, "old_repeat_queue_cancelled": True})
        self.coverage["legato_initial_repeat_ownership"] = rows

    def test_legato_silent_and_rejected_next_notes_use_finite_fallback_and_Stop(self):
        rows = []
        for cause in ("silent", "probability", "all_pitches_rejected"):
            m = ObservedMkIPlayback(self.image, self.linked)
            m.program(0, (60, 64, 67), gate=101)
            m.program(1, (62, 66, 69), gate=50, active=cause != "silent")
            m.arm(100)
            m.tick(100)
            deadline = m.read_word(m.seq+0x94)
            self.assertNotEqual(deadline, 0xFFFFFFFF)
            if cause == "probability": m.note_probability = 0
            if cause == "all_pitches_rejected": m.rejected_degrees = {62, 66, 69}
            m.arm(200, note=1, previous=0)
            self.assertFalse(midi(m.tick(200), "midi_on"))
            m.word(m.seq+0x74, 0xFFFFFFFF)
            events = m.tick(deadline+1)
            self.assertEqual(Counter(midi(events, "midi_off")), Counter((60, 64, 67)))
            self.assertEqual(m.gates, [0]*8)
            m.events.clear()
            m.call(0x08047BC8, m.seq, 0)
            self.assertFalse(midi(m.events, "midi_off"))
            rows.append({"cause": cause, "fallback_deadline": deadline, "balanced_Stop": True})
        self.coverage["legato_finite_fallback"] = rows

    def test_legato_runs_native_gate_shadow_CV_envelopes_and_output_worker(self):
        rows = []
        for sequence in range(4):
            for new in ((0, 5, 9), (2, 6, 9), (0,)):
                m = TransitionFixture(self.image, sequence)
                m.assign([(sequence, i) for i in range(4)])
                m.program((0, 4, 7))
                m.byte(m.steps+7, 101)
                m.write(m.steps+17, record(new))
                m.start()
                m.output_ticks()
                m.trace.clear()
                m.byte(m.seq+0x107, 1)
                m.byte(m.seq+0xE6, 0)
                m.word(m.seq+0x74, 1200)
                m.tick(1200)
                self.assertEqual(m.pitches()[:len(new)], [60+n for n in new])
                self.assertEqual(m.gates, [1]*len(new)+[0]*(8-len(new)))
                self.assertFalse([e for e in m.trace if e[0] == "gate" and e[1] == 0 and e[2] < len(new)])
                m.output_ticks()
                self.assertEqual(m.u8(m.gate_shadow) & ((1 << len(new))-1), (1 << len(new))-1)
                m.button(21)
                m.output_ticks()
                self.assertEqual(m.gates, [0]*8)
                self.assertEqual(m.u8(m.gate_shadow), 0)
                self.assertEqual(m.snapshot()["cv_active"], [0]*8)
                rows.append({"sequencer": sequence+1, "new_degrees": new,
                             "native_gate_shadow_and_CV_worker": True, "Stop_clears_every_output": True})
        self.coverage["legato_native_output_worker"] = rows

    def test_two_compacted_storage_copy_blocks_keep_all_bytes_and_registers(self):
        _, original, _ = build(self.source, revision="r7")
        self.coverage["legato_copy_equivalence"] = compare_copy(original, self.image)

    def test_legato_retains_native_sparse_reordered_and_single_output_routing(self):
        old = (60, 64, 67, 72)
        rows = []
        for sequence in range(4):
            for mode in (0, 1):
                for voices in ((), (0,), (3,), (3, 1, 0, 2), (0, 0, 1, 3)):
                    for new in ((60,), (64, 60), (60, 65, 69, 74)):
                        a, b = self.fixture(sequence, voices), self.fixture(sequence, voices)
                        for m in (a, b): m.byte(EXTRA+1, mode)
                        a.step(old, gate=101)
                        a.events.clear()
                        a.step(new, previous_gate=101, previous_active=True)
                        b.step(new)
                        self.assertEqual(a.gates, b.gates)
                        for port, active in enumerate(b.gates):
                            if active:
                                self.assertEqual(a.pitches()[port], b.pitches()[port])
                                self.assertFalse([e for e in a.events
                                    if e[0] == "gate" and e[1] == 0 and e[2] == port])
                        self.assertEqual(apply_events(Counter(old), a.events), Counter(new))
                        a.events.clear()
                        a.call(0x08047BC8, a.seq, 0)
                        self.assertEqual(Counter(midi(a.events, "midi_off")), Counter(new))
                        self.assertEqual(a.gates, [0]*8)
                        rows.append({"sequencer": sequence+1, "mode": mode,
                                     "assigned_voices": voices, "new_chord": new})
        self.coverage["legato_routing"] = {"cases": len(rows), "rows": rows,
            "matches_fresh_native_routing": True, "continuing_outputs_never_lowered": True}

    def test_corrected_batch_B_native_cases_retain_selection_and_offset_behavior(self):
        old = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_17.bin").read_bytes()
        rows = []
        configurations = [("B1", mode) for mode in ("mixed", "accept", "reject")]
        configurations += [(case, "mixed") for case in ("B2", "B3", "B4", "B5")]
        for case, mode in configurations:
            observed = play_corrected(self.image, case, mode)
            contract = analyze_model(observed)
            expected = "inconclusive" if case == "B1" and mode != "mixed" else "pass"
            self.assertEqual(contract["status"], expected, (case, mode, contract))
            prior = play_corrected(old, case, mode)
            self.assertEqual(observed, prior, (case, mode))
            rows.append({"case": case, "draw_mode": mode, "status": contract["status"],
                         "unchanged_from_Custom17": True})
        self.coverage["corrected_batch_B_native_cases"] = rows


class DominoLegatoTests(DominoStartUpdateTests, DominoLegatoBehaviorTests):
    builder = staticmethod(build_legato)
    label = LABEL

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
        boundaries = different_deadlines = leg_transitions = 0
        for index, config in enumerate(configurations):
            m, k = self.candidate_pair(sequence=index % 4, **config)
            if index == 48:
                m.byte(REF_STEPS+27, 7)
                k.byte(STEPS+17, 7)
            active, windows = Counter(), []
            pending_return = None

            def mark_transition(uc, pc, size, user):
                nonlocal pending_return
                if pc == self.linked.symbols["domino_articulate"] & ~1 and uc.reg_read(UC_ARM_REG_R3):
                    self.assertIsNone(pending_return)
                    step = uc.reg_read(UC_ARM_REG_R1)
                    count = uc.mem_read(step+5, 1)[0]
                    windows.append({"start": len(k.events),
                        "old": apply_events(active.copy(), k.events),
                        "new": Counter(uc.mem_read(step+1, count))})
                    pending_return = uc.reg_read(UC_ARM_REG_LR) & ~1
                elif pending_return is not None and pc == pending_return:
                    windows[-1]["end"] = len(k.events)
                    pending_return = None

            k.uc.hook_add(UC_HOOK_CODE, mark_transition)

            def check(a, b, when):
                nonlocal different_deadlines, active, leg_transitions
                ref = [e for e in a.output if e[0] == "cv_on"]
                actual = [e for e in b.events if e[0] == "cv_on"]
                self.assertEqual([(e[2], e[4], e[5]) for e in actual],
                                 [(e[2], e[4], e[5]) for e in ref], (config, when))
                if windows:
                    expected_ons = Counter()
                    fresh = [Counter(e[2] for e in actual[i:i+3])
                             for i in range(0, len(actual), 3) if actual[i][6] == 255]
                    self.assertEqual([w["new"] for w in windows], fresh)
                    for w in windows:
                        events = b.events[w["start"]:w["end"]]
                        wanted = w["new"]-w["old"]
                        self.assertEqual(Counter(midi(events, "midi_on")), wanted)
                        self.assertEqual(Counter(midi(events, "midi_off")), w["old"]-w["new"])
                        kinds = [e[0] for e in events if e[0] in ("midi_on", "midi_off")]
                        self.assertEqual(kinds, sorted(kinds, key=lambda k: k == "midi_off"))
                        self.assertEqual(apply_events(w["old"].copy(), events), w["new"])
                        expected_ons.update(wanted)
                    for i in range(0, len(actual), 3):
                        if actual[i][6] != 255:
                            expected_ons.update(e[2] for e in actual[i:i+3])
                    self.assertEqual(Counter(midi(b.events, "midi_on")), expected_ons)
                    leg_transitions += len(windows)
                else:
                    self.assertEqual(midi(b.events, "midi_on"), midi(a.output, "midi_on"), (config, when))
                if not config.get("c0"):
                    self.assertEqual([e[3] for e in actual], [e[3] for e in ref])
                self.assertEqual(b.read_word(b.seq+0x74), a.u32(a.seq+0x98))
                self.assertEqual(b.byte_at(b.seq+0x107), a.u8(a.seq+0x14C))
                different_deadlines += b.read_word(b.seq+0x94) != a.u32(a.seq+0xCC)
                active = apply_events(active, b.events)
                windows.clear()

            boundaries += self.walk(k, m=m, limit=3300, check=check)["boundaries"]
        self.assertEqual(len(configurations), 49)
        self.assertGreater(different_deadlines, 0)
        self.assertGreater(leg_transitions, 0)
        self.coverage["retained_complete_clock_attack_comparisons"] = {
            "cases": 49, "union_boundaries": boundaries,
            "different_release_deadline_observations": different_deadlines,
            "LEG_transitions_with_explicit_shared_ownership": leg_transitions,
            "retained": "Every reference CV pitch/gate/glide attack, trigger deadline and note-lane advancement; ordinary/TIE MIDI attacks",
            "replaced": "LEG fresh MIDI attacks use new-minus-owned pitch occurrences, release owned-minus-new, and preserve new-on-before-old-off order. Reference release deadlines remain replaced by fresh-gate/ownership/Stop checks."}

    def test_custom14_build_stays_identical_and_start_hook_is_domino_only(self):
        syx, image, manifest = build_gated(self.source)
        self.assertEqual(hashlib.sha256(syx).hexdigest(), "43f127ec96577307a789e2829cbe1035c20def9bc9eca00608393b61851978eb")
        self.assertEqual(hashlib.sha256(image).hexdigest(), "687733edd691c32e0a7ebc4896327a68d4e2f156bdc8d0e60c20e561693e073d")
        start, end = 0x0803A0B0, 0x0803ABE8
        changed = [BASE+i for i in range(start-BASE, end-BASE) if image[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x0803A44E <= a < 0x0803A452 for a in changed))
        bridges = [s for s in self.report["sections"] if s["section"].startswith(".text.domino_start_tempo_")]
        self.assertEqual(sorted(s["data"] for s in bridges), [6, 10, 10, 12])
        self.coverage["start_hook_scope_and_history"] = {"parity4_reproduces": True,
            "changed_native_sequence_start_bytes": list(map(hex, changed)), "sequence_start_bridge_bytes": 38,
            "additional_global_clock_bridge_bytes": 30, "additional_global_clock_stack_bytes": 0,
            "additional_heap_bytes": 0, "flash_accounting": "Measured for the complete LEG candidate separately."}

    def test_historical_parity5_and_new_build_are_reproducible(self):
        syx, image, manifest = build_started(self.source)
        self.assertEqual(hashlib.sha256(syx).hexdigest(), "17622837483bf826dbd58c2994791946bba8fbe46fddffa9441b7187be8eacb5")
        self.assertEqual(hashlib.sha256(image).hexdigest(), "b0a05d53a9c702b09cb6b994a70eb0e80131b8533eaa41e302eef0d5eaf3b51e")
        again, repeated, _ = self.builder(self.source)
        self.assertEqual((again, repeated), (self.syx, self.image))
        start, end = 0x0802B64C, 0x0802B780
        changed = [BASE+i for i in range(start-BASE, end-BASE) if image[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x0802B6FA <= a < 0x0802B6FE for a in changed))
        bridges = [s for s in self.report["sections"] if s["section"].startswith(".text.domino_start_clock_")]
        self.assertEqual(sorted(s["data"] for s in bridges), [14, 16])
        self.assertEqual(self.report["free_bytes"], sum(int(b, 16)-int(a, 16) for a, b in self.report["free_ranges"]))
        self.assertGreaterEqual(self.report["free_bytes"], 0)
        self.assertFalse(self.report["ram_layout_change"])
        self.coverage["clock_hook_scope_and_reproducibility"] = {"parity5_reproduces": True,
            "candidate_reproduces": True, "changed_native_global_start_bytes": list(map(hex, changed)),
            "clock_bridge_bytes": 30, "free_bytes": self.report["free_bytes"], "ram_layout_change": False}

    def test_custom17_source_build_remains_byte_identical(self):
        syx, image, _ = build_updated(self.source)
        self.assertEqual(hashlib.sha256(image).hexdigest(), "64b7ce2bd639610195bd8a2eb9092bc14f5ef58c4b192ff941898463175e56d4")
        self.assertEqual(hashlib.sha256(syx).hexdigest(), "015b3648ee7ef48adf4327ce0bed29ab0e58b7020ecd4b4dced620ff85e58ec5")
        self.coverage["custom17_source_unchanged"] = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
