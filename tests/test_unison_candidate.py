"""Unison1 acceptance on real candidate bytes; historical failures stay separate."""
import hashlib
from itertools import permutations
import json
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_unison_candidate import build_unison, PARENT, OUTPUT, LABEL, BASE
from build_optimized_candidate import BASELINE, BASELINE_SHA256
from oxi_syx import Firmware
from probe_unison_release import PREFIX, FINAL_RELEASES, ALLOCATORS
from unison_acceptance import RepairMachine
from firmware_machine import FirmwareMachine, REGS
from emulate_domino import MAP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_R2


class UnisonCandidateTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.parent_syx = PARENT.read_bytes()
        cls.parent = Firmware.parse(cls.parent_syx, "mki").image
        cls.syx, cls.image, cls.report = build_unison(cls.parent_syx)
        cls.coverage = {"candidate_sha256": hashlib.sha256(cls.syx).hexdigest()}

    def check_counts(self, machine):
        state = machine.snapshot()
        for record in state["allocators"]:
            self.assertEqual(record["active_count"], len(record["active_notes"]), state)
            self.assertLessEqual(record["active_count"], record["capacity"], state)
            self.assertEqual(sorted(record["order"]), list(range(8)), state)
        return state

    def check_held(self, machine):
        state = self.check_counts(machine)
        for kind, record in zip(("cv", "gate"), state["allocators"]):
            for note, active in zip(state[kind + "_notes"], state[kind + "_active"]):
                if active:
                    self.assertIn(note, record["active_notes"], state)
        return state

    def check_released(self, machine, *, worker=False):
        if worker:
            machine.output_ticks(128)
        state = self.check_counts(machine)
        self.assertEqual(state["gate_shadow"], 0, state)
        self.assertFalse(any(state["cv_active"]), state)
        self.assertFalse(any(state["gate_active"]), state)
        self.assertEqual([a["active_count"] for a in state["allocators"]], [0, 0], state)
        if worker:
            self.assertEqual(machine.transfer_bytes[-1], 0)

    def test_exact_build_container_and_unchanged_parent_custom12(self):
        self.assertEqual(OUTPUT.read_bytes(), self.syx)
        self.assertEqual(OUTPUT.with_suffix(".bin").read_bytes(), self.image)
        self.assertEqual(json.loads(OUTPUT.with_suffix(".json").read_text()), self.report)
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.image), len(self.parent))
        self.assertEqual(len(self.syx), len(self.parent_syx))
        self.assertEqual(hashlib.sha256(BASELINE.read_bytes()).hexdigest(), BASELINE_SHA256)
        for wrong in (self.syx, self.parent_syx[:-1], BASELINE.read_bytes(),
                      Firmware("mkii", self.parent).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified"):
                build_unison(wrong)
        ranges = [tuple(int(n, 16) for n in row) for row in self.report["permitted_regions"]]
        for offset, (a, b) in enumerate(zip(self.parent, self.image)):
            if a != b:
                self.assertTrue(any(start <= BASE + offset < end for start, end in ranges))
        sections = sorted((row["address"], row["address"] + row["data"])
                          for row in self.report["sections"])
        for (_, end), (start, _) in zip(sections, sections[1:]):
            self.assertLessEqual(end, start)
        free = [tuple(int(n, 16) for n in row) for row in self.report["free_ranges"]]
        self.assertEqual(sum(b - a for a, b in free), 48)
        for a, b in free:
            self.assertTrue(all(b <= c or a >= d for c, d in sections))
        self.coverage["build"] = {key: self.report[key] for key in (
            "image_sha256", "output_syx_sha256", "repair_bytes", "free_bytes",
            "changed_image_bytes_from_opt1", "ram_layout_change")}

    def test_active_selector_bounds_recency_and_custom_abi(self):
        address = int(self.report["symbols"]["unison_active_note"], 16)
        cases = 0
        instruction_counts = []
        for capacity in range(9):
            for active_mask in (0, 1, 0x80, 0x55, 0xAA, 0xFF):
                for order in (tuple(range(8)), tuple(range(7, -1, -1)),
                              (255, 8, 0, 1, 2, 3, 7, 6)):
                    machine = FirmwareMachine(self.image)
                    record = bytes(n | (128 if active_mask >> n & 1 else 0) for n in range(8))
                    count = (active_mask & ((1 << capacity) - 1)).bit_count()
                    record += bytes(order) + bytes((capacity, count))
                    base = 0x20010004
                    machine.write(base - 4, b"\xa5" * 4 + record + b"\x5a" * 4)
                    steps, stack = [], []
                    machine.uc.hook_add(UC_HOOK_CODE, lambda uc, pc, size, user:
                                        (steps.append(pc), stack.append(uc.reg_read(UC_ARM_REG_SP))))
                    machine.call(address, base, 0x12345678, 0, 0x87654321)
                    expected = next((record[n] | 0xFFFFFF00 for n in order[count:]
                                     if n < min(capacity, 8) and record[n] & 128), 0)
                    self.assertEqual(machine.uc.reg_read(UC_ARM_REG_R2), expected)
                    self.assertEqual([machine.uc.reg_read(REGS[n]) for n in (0, 1, 3)],
                                     [base, 0x12345678, 0x87654321])
                    self.assertEqual(machine.read(base - 4, 26), b"\xa5" * 4 + record + b"\x5a" * 4)
                    self.assertEqual(max(stack) - min(stack), 8)
                    instruction_counts.append(len(steps))
                    cases += 1
        self.coverage["selector"] = {"cases": cases, "maximum_instructions": max(instruction_counts),
            "additional_stack_bytes": 8, "writes_to_allocator": False,
            "rule": "Preserve stock active-count recency position when valid; otherwise scan onward for an active in-capacity slot, or return zero"}

    def test_original_failure_through_real_worker_and_stop(self):
        traces = {}
        for label, image in (("opt1_before", self.parent), ("unison1_after", self.image)):
            machine = RepairMachine(image)
            trace = []
            for action, note in PREFIX + tuple(("off", n) for n in FINAL_RELEASES):
                getattr(machine, action)(note)
                trace.append({"action": action, "note": note, **machine.snapshot()})
            machine.output_ticks(128)
            after_worker = machine.snapshot()
            machine.stop_sequence()
            if label == "opt1_before":
                self.assertEqual(after_worker["gate_shadow"], 4)
                self.assertEqual(machine.snapshot()["gate_shadow"], 4)
            else:
                self.check_released(machine)
                self.assertEqual(after_worker["cv_notes"], [-1] * 4)
                self.assertEqual(machine.transfer_bytes[-1], 0)
            self.assertEqual(machine.interventions, 0)
            traces[label] = {"events": trace, "after_worker": after_worker,
                "after_stop": machine.snapshot(), "boundaries": dict(machine.boundaries),
                "last_gate_transfer_byte": machine.transfer_bytes[-1]}
        self.coverage["original_reproduction"] = traces

    def test_all_release_orders_all_sequencers_and_lru_low_equivalence(self):
        cases, comparisons = 0, 0
        for mode in (1, 2):
            for sequence in range(4):
                for allocation in range(3):
                    for order in permutations(FINAL_RELEASES):
                        machine = RepairMachine(self.image, mode, allocation, sequence=sequence)
                        before = RepairMachine(self.parent, mode, allocation, sequence=sequence) if allocation != 2 else None
                        for action, note in PREFIX + tuple(("off", n) for n in order):
                            getattr(machine, action)(note)
                            self.check_counts(machine)
                            if allocation == 2:
                                self.check_held(machine)
                            if before:
                                getattr(before, action)(note)
                                self.assertEqual(machine.snapshot(), before.snapshot())
                                comparisons += 1
                        self.check_released(machine)
                        cases += 1
        self.coverage["release_matrix"] = {"cases": cases, "release_orders": 24,
            "modes": ["Poly", "Chord"], "sequencers": [1, 2, 3, 4],
            "allocations": ["LRU", "LOW", "Unison"],
            "unchanged_lru_low_event_states": comparisons}

    def test_capacities_duplicates_stale_releases_and_extreme_notes(self):
        cases, events = 0, 0
        for mode in (1, 2):
            for sequence in range(4):
                for capacity in range(1, 9):
                    for allocation in range(3):
                        machine = RepairMachine(self.image, mode, allocation,
                                                sequence=sequence, voices=tuple(range(capacity)))
                        # Includes more notes than capacity, repeated attacks,
                        # stale/unallocated releases and both MIDI endpoints.
                        schedule = [("on", n) for n in (0, 60, 64, 67, 72, 76, 80, 127, 57, 69)]
                        schedule += [("on", 69), ("on", 69), ("off", 3), ("off", 0), ("off", 0)]
                        schedule += [("off", n) for n in (60, 64, 67, 72, 76, 80, 127, 57, 69, 69)]
                        for action, note in schedule:
                            getattr(machine, action)(note)
                            self.check_counts(machine)
                            if allocation == 2:
                                self.check_held(machine)
                            events += 1
                        self.check_released(machine)
                        cases += 1
        self.coverage["capacity_and_accounting"] = {"cases": cases, "checked_events": events,
            "capacity": "1 through 8", "notes": "0 through 127 endpoints; voice stealing; repeated on/off and unknown off",
            "policy": "Repeated attacks retrigger; first release clears the slot; stale releases are idempotent"}

    def test_foreign_outputs_are_untouched_for_every_owner_pair(self):
        cases = 0
        for mode in (1, 2):
            for allocation in range(3):
                for owner, other in permutations(range(4), 2):
                    for independent_gates in (False, True):
                        machine = RepairMachine(self.image, mode, allocation)
                        cvs = ((owner, 0), (owner, 1), (other, 0), (other, 1))
                        gates = cvs if not independent_gates else ((other, 0), (other, 1), (owner, 0), (owner, 1))
                        machine.assign(cvs, gates)
                        for seq, notes in ((owner, (60, 64)), (other, (60, 67))):
                            machine.select(seq)
                            for note in notes:
                                machine.on(note)
                        before_cv = [machine.read(0x10000000 + p * 108, 108) for p in (2, 3)]
                        gate_ports = (0, 1) if independent_gates else (2, 3)
                        before_gate = [machine.read(0x10000360 + p * 4, 4) for p in gate_ports]
                        gate_bits = machine.snapshot()["gate_shadow"]
                        machine.select(owner)
                        for note in (60, 60, 64):
                            machine.off(note)
                            self.assertEqual([machine.read(0x10000000 + p * 108, 108) for p in (2, 3)], before_cv)
                            self.assertEqual([machine.read(0x10000360 + p * 4, 4) for p in gate_ports], before_gate)
                            mask = sum(1 << p for p in gate_ports)
                            self.assertEqual(machine.snapshot()["gate_shadow"] & mask, gate_bits & mask)
                        machine.stop_sequence()
                        self.assertEqual([machine.read(0x10000000 + p * 108, 108) for p in (2, 3)], before_cv)
                        self.assertEqual([machine.read(0x10000360 + p * 4, 4) for p in gate_ports], before_gate)
                        self.assertEqual(machine.snapshot()["gate_shadow"] & mask, gate_bits & mask)
                        machine.select(other)
                        for note in (60, 67):
                            machine.off(note)
                        self.check_released(machine)
                        cases += 1
        self.coverage["ownership"] = {"cases": cases, "ordered_sequencer_pairs": 12,
            "same_pitch_in_two_owners": True, "independent_cv_gate_assignments": True,
            "assertions": "Foreign complete CV records, gate records and physical-transfer shadow bits unchanged by releases; foreign CV unchanged by owner Stop"}

    def test_all_gate_and_inversion_release_without_phantom(self):
        cases = 0
        for allocation in range(3):
            for mode in (1, 2):
                for invert in (0, 1):
                    machine = RepairMachine(self.image, mode, allocation)
                    machine.assign(((0, 0), (0, 1)), ((0, 0), (0, 1), (0, 0x55)))
                    for port in range(3):
                        machine.byte(MAP + 72 + port, invert)
                    for action, note in (("on", 60), ("on", 60), ("on", 64),
                                         ("off", 60), ("off", 60), ("off", 64)):
                        getattr(machine, action)(note)
                        # ALL schedules its retrigger through the real periodic
                        # worker; the immediate note-on first writes it inactive.
                        machine.output_ticks(1)
                        self.check_counts(machine)
                        if note != 64 or action != "off":
                            self.assertEqual((machine.snapshot()["gate_shadow"] >> 2) & 1, 1 ^ invert)
                    state = machine.snapshot()
                    self.assertEqual(state["gate_shadow"] & 7, 7 if invert else 0, state)
                    self.assertFalse(any(state["cv_active"]), state)
                    machine.output_ticks(128)
                    self.assertEqual(machine.transfer_bytes[-1] & 7, 7 if invert else 0)
                    cases += 1
        self.coverage["all_gate_and_polarity"] = {"cases": cases,
            "assertion": "Voice gates and ALL gate reach their configured inactive electrical bit"}

    def test_stop_then_mode_capacity_change_and_reuse(self):
        cases = 0
        for sequence in range(4):
            for first_mode, next_mode in ((1, 2), (2, 1)):
                for capacity in range(1, 9):
                    machine = RepairMachine(self.image, first_mode, 2, sequence=sequence)
                    machine.release_prefix()
                    machine.write(machine.seq + 12, bytes(FINAL_RELEASES) + b"\xff" * 4)
                    machine.stop_sequence()
                    self.check_released(machine)
                    self.assertEqual(machine.read(machine.seq + 12, 8), b"\xff" * 8)
                    machine.byte(machine.seq + 1, next_mode)
                    machine.assign(tuple((sequence, i) for i in range(capacity)))
                    for note in (0, 60, 64, 127):
                        machine.on(note)
                        self.check_counts(machine)
                    for note in (127, 64, 60, 0):
                        machine.off(note)
                        self.check_counts(machine)
                    self.check_released(machine)
                    machine.stop_sequence()
                    self.check_released(machine)
                    cases += 1
        self.coverage["stop_mode_capacity_reuse"] = {"cases": cases,
            "boundary": "Actual per-sequencer Stop with supplied sounding-note list, then actual assignment-capacity updater; UI mode/assignment gestures not emulated"}

    def test_seeded_event_stream_invariants(self):
        cases, events = 0, 0
        for allocation in range(3):
            for capacity in (1, 2, 4, 8):
                for seed in range(4):
                    rng = random.Random(608000 + seed)
                    machine = RepairMachine(self.image, 1 + seed % 2, allocation,
                                            sequence=seed, voices=tuple(range(capacity)))
                    notes = (0, 1, 36, 48, 57, 60, 64, 67, 69, 72, 96, 127)
                    for _ in range(100):
                        action = machine.on if rng.random() < 0.55 else machine.off
                        action(rng.choice(notes))
                        self.check_counts(machine)
                        if allocation == 2:
                            self.check_held(machine)
                        events += 1
                    for note in notes:
                        machine.off(note)
                    self.check_released(machine)
                    cases += 1
        self.coverage["seeded_streams"] = {"cases": cases, "checked_random_events": events,
            "seeds": [608000, 608001, 608002, 608003], "final_drain_released": True}

    def test_sparse_duplicated_voice_maps_and_defensive_no_fallback(self):
        cases = 0
        for mode in (1, 2):
            for sequence in range(4):
                for mapping in ((3,), (0, 3), (3, 1, 0, 2), (0, 0, 2, 2), (2, 0, 2, 7)):
                    machine = RepairMachine(self.image, mode, 2, sequence=sequence, voices=mapping)
                    machine.release_prefix()
                    for note in FINAL_RELEASES:
                        machine.off(note)
                        self.check_held(machine)
                    self.check_released(machine)
                    cases += 1
        # Corrupt recency entries are a defensive boundary, not a reachable
        # normal-state claim. Execute both real fallback adapters with no valid
        # candidate; they must close the affected output without choosing zero.
        machine = RepairMachine(self.image, voices=(0, 1))
        machine.on(60)
        machine.on(64)
        for base in ALLOCATORS:
            machine.write(base + 8, b"\xff" * 8)
        machine.off(60)
        state = machine.snapshot()
        self.assertEqual(state["cv_notes"][0], -1)
        self.assertEqual(state["cv_active"][0], 0)
        self.assertEqual(state["gate_active"][0], 0)
        self.assertEqual(state["gate_shadow"] & 1, 0)
        self.assertEqual(state["cv_notes"][1], 64)
        self.assertEqual(state["gate_shadow"] & 2, 2)
        self.coverage["voice_maps_and_defensive_release"] = {"normal_map_cases": cases,
            "invalid_recency_adapter_case": 1, "empty_fallback_closes_affected_pair": True}


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(UnisonCandidateTests))
    report = {"date": "2026-10-05", "tests": result.testsRun, "successful": result.wasSuccessful(),
        "failures": [{"test": str(t), "traceback": e} for t, e in result.failures],
        "errors": [{"test": str(t), "traceback": e} for t, e in result.errors],
        "coverage": UnisonCandidateTests.coverage,
        "limits": "Bounded real Thumb execution; supplied state, calibration off, physical DAC/gate transfers substituted. No boot, complete UI/transport scheduling, voltage, hardware timing or device installation. Historical bug-reproduction tests are preserved separately."}
    (ROOT / "analysis/unison-candidate-tests.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(not result.wasSuccessful())
