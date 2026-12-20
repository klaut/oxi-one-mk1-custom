"""Custom22 stable SORT and live capacity regression checks. No device I/O."""
from itertools import permutations, product
import json
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import build_custom22 as build
from emulate_domino import EXTRA, MAP, STEPS
from native_mode_qa import NativeModeFixture
from oxi_syx import Firmware
from test_domino_live_keyboard import LiveKeyboardFixture
from unison_acceptance import ALLOCATORS, RepairMachine

# These five rank/compaction contracts still run on Custom21. The new
# contracts below permit gaps and explicitly prohibit reissuing held voices.
SUPERSEDED_SORT = {
    "test_every_arrival_order_and_release_order_all_sequencers",
    "test_single_voice_restores_higher_notes_and_inversions_use_lowest",
    "test_duplicates_stale_offs_note_bounds_and_eight_note_limit",
    "test_independent_sparse_duplicate_and_all_gate_assignments",
    "test_note_attributes_velocity_gates_and_one_sided_assignments",
}


class StableVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = build.SOURCE.read_bytes()
        cls.previous_image = Firmware.parse(source, "mki").image
        cls.syx, cls.image, cls.report = build.build_custom22(source)
        cls.coverage = {}

    def test_exact_build_bounds_parent_and_retained_domino(self):
        source = build.SOURCE.read_bytes()
        self.assertEqual(build.sha(self.previous_image), build.SOURCE_IMAGE_SHA)
        self.assertEqual(build.build_custom22(source), (self.syx, self.image, self.report))
        for wrong in (self.syx, source[:-1], Firmware("mkii", self.previous_image).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified Custom21"):
                build.build_custom22(wrong)
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.syx), len(source))
        self.assertEqual(len(self.image), len(self.previous_image))
        spans = [(s["address"], s["address"] + s["data"]) for s in self.report["sections"]]
        free = [tuple(int(x, 16) for x in r) for r in self.report["free_ranges"]]
        self.assertTrue(all(b <= c for (_, b), (c, _) in zip(spans, spans[1:])))
        self.assertTrue(all(b <= c or d <= a for a, b in spans for c, d in free))
        self.assertEqual(sum(b-a for a, b in free), self.report["free_bytes"])
        parent = json.loads(build.SOURCE.with_suffix(".json").read_bytes())
        regions = [tuple(int(v, 16) for v in r) for r in parent["permitted_custom21_regions"]]
        regions += [(a, a+4) for a, _, _ in build.BOUNDARIES]
        regions += [(build.DATE_ADDRESS, build.DATE_ADDRESS+12)]
        for offset, (x, y) in enumerate(zip(self.previous_image, self.image)):
            if x != y:
                self.assertTrue(any(a <= build.BASE+offset < b for a, b in regions))
        for s in parent["sections"]:
            if s not in parent["allocation_sections"]:
                a = s["address"] - build.BASE
                self.assertEqual(self.image[a:a+s["data"]], self.previous_image[a:a+s["data"]])
        self.coverage["build"] = {"reproduced": True, "retained_Domino_bytes": True,
                                  "free_bytes": self.report["free_bytes"]}

    def outputs(self, m, expected):
        state = m.snapshot()
        for side in ("cv", "gate"):
            notes = [n if active else None for n, active in
                     zip(state[side+"_notes"], state[side+"_active"])]
            self.assertEqual(notes, expected)
        self.assertEqual(state["gate_shadow"], sum(1 << i for i, n in enumerate(expected) if n is not None))

    def test_custom21_reproduction_and_unchanged_sounding_outputs(self):
        for mode, seq in product((1, 2), range(4)):
            old = RepairMachine(self.previous_image, mode, 3, sequence=seq)
            for n in (60, 64, 67):
                old.on(n)
            old.off(64)
            self.outputs(old, [60, 67, None, None])
            old.on(69)
            self.outputs(old, [60, 67, 69, None])
            for replacement in (53, 65, 69):
                m = RepairMachine(self.image, mode, 3, sequence=seq)
                for n in (60, 64, 67):
                    m.on(n)
                m.output_ticks(8)
                held = m.output_bytes((0, 2))
                m.events.clear()
                m.off(64)
                self.outputs(m, [60, None, 67, None])
                m.on(replacement)
                self.outputs(m, [60, replacement, 67, None])
                m.on(72)
                self.outputs(m, [60, replacement, 67, 72])
                self.assertEqual(m.output_bytes((0, 2)), held)
                self.assertEqual([e[2] for e in m.events if e[0] == "gate"], [1, 1, 3])
                self.assertEqual([e[-1] for e in m.events if e[0] == "cv_on" and e[-1] != 255], [129, 131])
                m.off(60)
                m.on(76)
                self.outputs(m, [76, replacement, 67, 72])
                m.stop_sequence()
                m.on(64)
                self.outputs(m, [64, None, None, None])
        self.coverage["continuity"] = {"cases": 24, "held_CV_gate_bytes_unchanged": True}

    def test_live_keyboard_handlers_and_generated_chord(self):
        # Enter below pad decoding. These are the firmware live note and
        # release handlers, with MIDI and envelope boundaries instrumented.
        for seq, mode in product(range(4), (1, 2)):
            m = LiveKeyboardFixture(self.image, seq, allocation=3)
            m.byte(m.seq+1, mode)
            m.byte(EXTRA+0x33, 7)
            notes = (60, 64, 67, -64, 69, -69, -60, -67) if mode == 1 else (60, -60)
            for note in notes:
                m.events.clear()
                if note > 0:
                    m.call(0x0802ab18, m.seq, note, 96, 255, stack=(255, 0, 0, 0))
                else:
                    m.call(0x0802a534, m.seq, -note, 255, 255, stack=(0, 0))
                messages = m.midi("midi_on" if note > 0 else "midi_off")
                self.assertEqual(messages, [abs(note)] if mode == 1 else [48, 60, 63, 67])
                if note == -64:
                    self.assertEqual(m.gates[:4], [1, 0, 1, 0])
                if note == 69:
                    self.assertEqual(m.pitches()[:3], [60, 69, 67])
                if mode == 2 and note > 0:
                    self.assertEqual(m.pitches()[:4], messages)
            self.assertEqual(m.gates, [0]*8)
        self.coverage["live"] = {"Poly_key_releases": True, "Chord_generated": True, "slots": 4}

    def test_native_overlapping_sequenced_voice_replacement(self):
        for mode, seq in product((1, 2), range(4)):
            m = RepairMachine(self.image, mode, 3, sequence=seq)
            (m.first_poly_step if mode == 1 else m.first_chord_step)((60, 64, 67))
            m.output_ticks(8)
            held = m.output_bytes((0, 2))
            m.events.clear()
            # Advance only the middle lane. Pitch data is supplied, the
            # previous release and attack are both issued by native playback.
            if mode == 1:
                m.byte(STEPS+8, 9)
                m.call(0x08037540, m.seq, 1)
            else:
                m.byte(STEPS+1, 69)
                m.call(0x08037c58, m.seq, 1)
            self.outputs(m, [60, 69, 67, None])
            self.assertEqual(m.output_bytes((0, 2)), held)
            for kind, note in (("midi_off", 64), ("midi_on", 69)):
                self.assertEqual([e[2] for e in m.events if e[0] == kind], [note])
            self.assertEqual([e[2] for e in m.events if e[0] == "gate"], [1, 1])
            m.stop_sequence()
            self.outputs(m, [None]*4)
        self.coverage["overlapping_playback"] = {"cases": 8, "unchanged_outer_voices": True}

    def test_group_permutations_then_individual_releases(self):
        for mode, seq, order in product((1, 2), range(4), permutations((57, 60, 64, 69))):
            m = RepairMachine(self.image, mode, 3, sequence=seq)
            for note in order:
                m.on(note)
            expected = sorted(order)
            self.outputs(m, expected)
            m.output_ticks(1)
            for note in reversed(order):
                expected[expected.index(note)] = None
                m.off(note)
                self.outputs(m, expected)
            m.on(72)
            m.output_ticks(1)
            m.on(48)
            self.outputs(m, [72, 48, None, None])
        self.coverage["initial_group"] = {"cases": 192, "cutoff": "first worker or release"}

    def test_capacity_waiting_attributes_and_no_stealing(self):
        for mode, seq, count in product((1, 2), range(4), range(1, 9)):
            m = RepairMachine(self.image, mode, 3, sequence=seq, voices=tuple(range(count)))
            keys = [67, 60, 72, 55, 69, 65, 76, 58]
            for note in keys:
                m.call(0x08019528, m.seq, note, note+5, note-20, stack=(note-40, 255))
                m.output_ticks(1)
            expected = keys[:count]
            waiting = keys[count:]
            self.outputs(m, expected)
            for note in keys:
                if note in expected:
                    slot = expected.index(note)
                    expected[slot] = min(waiting) if waiting else None
                    if waiting:
                        waiting.remove(expected[slot])
                else:
                    waiting.remove(note)
                m.off(note)
                self.outputs(m, expected)
                for i, n in enumerate(expected):
                    if n is not None:
                        cv = 0x10000000 + 108*i
                        self.assertEqual(m.read(cv+20, 2), bytes((n-40, n+5)))
                        self.assertEqual(m.read(cv+48, 1), bytes((n-20,)))
        self.coverage["capacity"] = {"cases": 64, "waiting": "lowest held, preserve attributes"}

    def test_duplicates_stale_invalid_pitches_and_ninth_key(self):
        m = RepairMachine(self.image, 1, 3, voices=tuple(range(8)))
        notes = [0, 12, 24, 36, 48, 60, 72, 127]
        for n in notes:
            m.on(n)
            m.on(n)
        before = m.output_bytes(range(8))
        for n in (-1, 128, 255, 64):
            m.on(n)
            m.off(n)
        self.assertEqual(before, m.output_bytes(range(8)))
        self.outputs(m, notes)
        for n in list(reversed(notes)):
            m.off(n)
            m.off(n)
            notes[notes.index(n)] = None
            self.outputs(m, notes)
        self.coverage["bounds"] = {"unique_keys": 8, "ninth_ignored": True, "first_release": True}

    def test_sparse_duplicate_one_sided_inverted_and_all_routes(self):
        for mode, seq, inv in product((1, 2), range(4), (0, 1)):
            for cv, gates in (((3, 1, 0, 2), (85, 2, 0)), ((0, 0, 2, 2), (2, 0, 0)),
                              ((), (85,)), ((), (0, 1, 2)), ((7,), ()), ((1, 2, 3), ())):
                m = RepairMachine(self.image, mode, 3, sequence=seq)
                m.assign([(seq, v) for v in cv], [(seq, v) for v in gates])
                for i in range(len(gates)):
                    m.byte(MAP+72+i, inv)
                slots = [None]*8
                for note in (60, 64, 67, -60, 69, -64, -69, -67):
                    if note > 0:
                        m.on(note)
                        slots[slots.index(None)] = note
                    else:
                        m.off(-note)
                        slots[slots.index(-note)] = None
                    state = m.snapshot()
                    for side, mapping in (("cv", cv), ("gate", gates)):
                        for port, voice in enumerate(mapping):
                            n = min((x for x in slots if x is not None), default=None) if voice == 85 else slots[voice]
                            self.assertEqual(state[side+"_active"][port], int(n is not None))
                            if n is not None:
                                self.assertEqual(state[side+"_notes"][port], n)
                            if side == "gate":
                                self.assertEqual((state["gate_shadow"] >> port) & 1, inv ^ (n is not None))
                m.output_ticks(12)
                self.assertFalse(any(m.snapshot()["gate_active"]))
        self.coverage["routes"] = {"cases": 96, "ALL_with_voice_one_released": True}

    def test_velocity_all_gate_and_repeated_note_updates(self):
        m = RepairMachine(self.image, 1, 3)
        m.byte(MAP+64+3, 85)
        for port in range(4):
            m.byte(MAP+56+port, 2)
            m.byte(MAP+72+port, 64)
        m.call(0x08019e2c)
        for note, velocity, bits in ((67, 20, 0), (60, 110, 9), (64, 70, 11)):
            m.call(0x08019528, m.seq, note, velocity, 50, stack=(0, 255))
            self.assertEqual(m.snapshot()["gate_shadow"], bits)
        m.off(60)
        self.assertEqual(m.snapshot()["gate_shadow"], 10)
        m.call(0x08019528, m.seq, 67, 95, 63, stack=(28, 255))
        self.assertEqual(m.read(0x10000000+216+20, 2), bytes((28, 95)))
        self.assertEqual(m.snapshot()["gate_shadow"], 14)
        m.stop_sequence()
        self.assertEqual(m.snapshot()["gate_shadow"], 0)
        self.coverage["velocity_ALL"] = True

    def test_live_capacity_edits_and_scanned_stop_all_modes(self):
        failures = 0
        for mode, policy, column in product(range(7), range(4), (3, 11)):
            for firmware in (self.previous_image, self.image):
                m = NativeModeFixture(firmware, mode, 0, policy, voices=4)
                m.start()
                m.output_ticks(8)
                m.assignment_scan(column, 6)
                m.button(21)
                m.output_ticks(16)
                if firmware is self.previous_image:
                    failures += int(not m.quiet())
                else:
                    self.assertTrue(m.quiet(), (mode, policy, column, m.snapshot()))
        self.assertGreater(failures, 0)
        self.coverage["capacity_edits"] = {"cases_per_version": 56, "Custom21_failures": failures,
                                           "Custom22_failures": 0}

    def test_reassignment_keeps_release_and_attribute_records_until_key_up(self):
        for mode, seq, side in product((1, 2), range(4), (0, 48)):
            m = RepairMachine(self.image, mode, 3, sequence=seq)
            for n in (60, 64, 67):
                m.on(n)
            m.output_ticks(1)
            before = [m.read(a+18*seq, 16) for a in ALLOCATORS]
            m.byte(MAP+side+3, (seq+1)%4)
            m.call(0x08019e2c)
            self.assertEqual(before, [m.read(a+18*seq, 16) for a in ALLOCATORS])
            m.off(64)
            self.outputs(m, [60, None, 67, None])
            m.off(67)
            m.off(60)
            self.outputs(m, [None]*4)
        self.coverage["partial_release_after_assignment"] = 16

    def test_seeded_event_stream_with_worker_and_stop(self):
        rng = random.Random(0xC022)
        for mode, count in product((1, 2), range(1, 9)):
            m = RepairMachine(self.image, mode, 3, voices=tuple(range(count)))
            slots = [None]*8
            pending = False
            for _ in range(120):
                op, pitch = rng.randrange(12), rng.choice((0, 1, 57, 60, 62, 64, 67, 69, 76, 127))
                if op == 0:
                    m.stop_sequence()
                    slots = [None]*8
                    pending = False
                elif op <= 2:
                    m.output_ticks(1)
                    pending = False
                elif op <= 7:
                    m.on(pitch)
                    if pitch not in slots and None in slots:
                        pending |= slots == [None]*8
                        slots[slots.index(None)] = pitch
                        if pending:
                            slots.sort(key=lambda n: 128 if n is None else n)
                else:
                    m.off(pitch)
                    if pitch in slots:
                        pending = False
                        i = slots.index(pitch)
                        slots[i] = None
                        waiting = [n for n in slots[count:] if n is not None]
                        if i < count and waiting:
                            spare = min(waiting)
                            slots[slots.index(spare)] = None
                            slots[i] = spare
                self.outputs(m, slots[:count])
                self.assertEqual(m.snapshot()["allocators"][0]["active_count"], 8-slots.count(None))
        self.coverage["seeded_events"] = 1920
