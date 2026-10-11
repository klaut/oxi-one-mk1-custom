"""First-clock timing and complete repeat cycles at displayed device tempos."""
import hashlib
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_domino_start_tempo as start_tests
from test_domino_start_tempo import DominoStartTempoTests
from build_domino_parity5 import build_started
from build_domino_parity6 import build_clocked, LABEL
from build_domino_parity4 import build_gated
from build_domino_parity import ROOT
from review_domino_reference import linked
from domino_start_clock_reference import (NativeClockStart, TEMPO, CR1, ARR,
    ARPE, CEN, URS, UDIS, SR, DIER, UIE, CLOCK_PENDING, TIMER_IRQ)
from probe_domino_start_clock import probe, PINNED


class DominoStartClockTests(DominoStartTempoTests):
    builder = staticmethod(build_clocked)
    label = LABEL
    clock_bridge_sizes = [16]
    clock_bridge_bytes = 16
    software_updates_per_start = 0
    additional_start_instructions = 6

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = cls.builder(cls.source)
        cls.linked, cls.coverage = linked(cls.report), {}

    def test_parity1_remains_reproducible_and_wrong_revision_is_rejected(self):
        with patch.object(start_tests, "LABEL", self.label):
            super().test_parity1_remains_reproducible_and_wrong_revision_is_rejected()

    def test_custom14_build_stays_identical_and_start_hook_is_domino_only(self):
        # Preserve the prior per-sequencer Start contract. The separate new
        # global-clock hook is intentionally shared by internally clocked modes.
        syx, image, manifest = build_gated(self.source)
        self.assertEqual(hashlib.sha256(syx).hexdigest(),
                         "43f127ec96577307a789e2829cbe1035c20def9bc9eca00608393b61851978eb")
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         "687733edd691c32e0a7ebc4896327a68d4e2f156bdc8d0e60c20e561693e073d")
        start, end, base = 0x0803A0B0, 0x0803ABE8, 0x08004000
        changed = [base+i for i in range(start-base, end-base) if image[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x0803A44E <= address < 0x0803A452 for address in changed))
        bridges = [s for s in self.report["sections"] if s["section"].startswith(".text.domino_start_tempo_")]
        self.assertEqual(sorted(s["data"] for s in bridges), [6, 10, 10, 12])
        self.assertEqual(self.report["free_bytes"], manifest["free_bytes"]-38-self.clock_bridge_bytes)
        self.coverage["start_hook_scope_and_history"] = {
            "parity4_reproduces": True, "changed_native_sequence_start_bytes": list(map(hex, changed)),
            "sequence_start_bridge_bytes": 38, "additional_global_clock_bridge_bytes": self.clock_bridge_bytes,
            "additional_global_clock_stack_bytes": 0, "additional_heap_bytes": 0}

    def test_complete_clocked_playback_and_pinned_fault_controls(self):
        report = probe(self.image, self.report,
                       software_updates_per_start=self.software_updates_per_start)
        self.coverage["start_clock_and_complete_cycles"] = report

    def test_historical_parity5_and_new_build_are_reproducible(self):
        syx, image, manifest = build_started(self.source)
        self.assertEqual(hashlib.sha256(syx).hexdigest(),
                         "17622837483bf826dbd58c2994791946bba8fbe46fddffa9441b7187be8eacb5")
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         "b0a05d53a9c702b09cb6b994a70eb0e80131b8533eaa41e302eef0d5eaf3b51e")
        again, repeated, _ = self.builder(self.source)
        self.assertEqual(again, self.syx)
        self.assertEqual(repeated, self.image)
        base, start, end = 0x08004000, 0x0802B64C, 0x0802B780
        changed = [base+i for i in range(start-base, end-base) if image[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x0802B6FA <= address < 0x0802B6FE for address in changed))
        self.assertEqual(image[0x0802B6FA-base:0x0802B6FE-base], bytes.fromhex("fef7e1fc"))
        bridge = [s for s in self.report["sections"] if s["section"].startswith(".text.domino_start_clock_")]
        self.assertEqual(sorted(s["data"] for s in bridge), self.clock_bridge_sizes)
        self.assertEqual(self.report["free_bytes"], manifest["free_bytes"]-self.clock_bridge_bytes)
        self.assertEqual(self.report["free_bytes"], 66-self.clock_bridge_bytes)
        self.assertFalse(self.report["ram_layout_change"])
        self.coverage["clock_hook_scope_and_reproducibility"] = {
            "parity5_reproduces": True, "candidate_reproduces": True,
            "changed_native_global_start_bytes": list(map(hex, changed)),
            "new_code_bytes": self.clock_bridge_bytes, "free_bytes": self.report["free_bytes"], "ram_layout_change": False,
            "scope": "Only the internal-clock branch calls the new bridge"}

    def test_cr1_bits_external_clocks_and_running_tempo_edits_are_preserved(self):
        previous = (ROOT / PINNED[1][1]).read_bytes()
        self.assertEqual(hashlib.sha256(previous).hexdigest(), PINNED[1][2])
        preserved, external, live = [], [], []
        # These are register-preservation cases, not claims that all variants
        # are user-selectable timer modes. No synthetic counter direction change.
        for flags in (0, ARPE, ARPE|URS, ARPE|UDIS, ARPE|0x300):
            m = NativeClockStart(self.image)
            m.transition(30, 60)
            m.stop()
            m.timer.registers[CR1] = flags
            m.timer.writes.clear()
            m.timer.updates.clear()
            m.start(30)
            self.assertEqual(m.timer.registers[CR1], flags|CEN)
            self.assertEqual(m.timer.active_arr, 25000000//300)
            self.assertFalse(m.timer.irq_pending)
            self.assertEqual(len(m.timer.updates), self.software_updates_per_start)
            self.assertTrue(all(event["cause"] == "software_UG" and not event["update_flag"]
                                for event in m.timer.updates))
            preserved.append({"before_cr1": flags, "after_cr1": m.timer.registers[CR1],
                              "active_arr": m.timer.active_arr, "writes": m.timer.writes})
        for source in (1, 2, 3):
            rows = [NativeClockStart(binary).transition(60, 30, source=source)
                    for binary in (previous, self.image)]
            self.assertEqual(rows[0], rows[1])
            self.assertEqual(rows[1]["start_writes"], [])
            external.append(rows[1])
        for old, new in ((60, 30), (30, 60)):
            comparisons = []
            for binary in (previous, self.image):
                m = NativeClockStart(binary)
                m.transition(old, old)
                m.stub(0x08047724, name="sequence_interval_refresh_boundary")
                m.word(0x200001E0, new*10)
                m.timer.writes.clear()
                m.timer.updates.clear()
                m.call(0x0802A0DA, 0)  # Native unheld tempo-nudge restore branch.
                self.assertEqual(m.u16(TEMPO), new*10)
                self.assertEqual(m.timer.registers[CR1], ARPE|CEN)
                self.assertEqual(m.timer.active_arr, 25000000//(old*10))
                self.assertEqual(m.timer.registers[ARR], 25000000//(new*10))
                self.assertFalse(m.timer.irq_pending)
                self.assertEqual(m.timer.updates, [])
                writes = list(m.timer.writes)
                counts = [m.clock_overflow(), m.clock_overflow()]
                self.assertEqual(counts, [25000000//(old*10)+1, 25000000//(new*10)+1])
                comparisons.append({"writes": writes, "next_periods": counts})
            self.assertEqual(*comparisons)
            live.append({"previous_bpm": old, "new_bpm": new, **comparisons[1]})
        self.coverage["clock_scope_regressions"] = {
            "cr1_preservation_cases": preserved, "external_sources": external,
            "running_edits": live,
            "limits": "Register effects supplied by the timer model; live edit executes its native timer branch with the sequencer refresh callee supplied"}

    def test_fault_and_extra_interrupt_mutations_are_detected(self):
        base = 0x08004000
        restored = bytearray(self.image)
        restored[0x0802B6FA-base:0x0802B6FE-base] = bytes.fromhex("fef7e1fc")
        row = NativeClockStart(bytes(restored)).transition(60, 30)
        self.assertFalse(row["all_periods_match_new_tempo"])
        self.assertEqual(row["first_three_period_counts"], [41667, 83334, 83334])
        # Artificial negative control: replace the native counter reset with
        # UG. It transfers ARR but also sets UIF while Stop has left UIE set.
        self.assertEqual(restored[0x0802A0C4-base:0x0802A0C8-base], bytes.fromhex("00225a62"))
        restored[0x0802A0C4-base:0x0802A0C8-base] = bytes.fromhex("01225a61")
        m = NativeClockStart(bytes(restored))
        ug_row = m.transition(60, 30)
        self.assertTrue(ug_row["all_periods_match_new_tempo"])
        self.assertTrue(ug_row["pending_update_irq_at_start"])
        m.stop()
        self.assertTrue(m.timer.registers[DIER] & UIE)
        m.start(60)
        self.assertTrue(m.timer.irq_pending)
        m.byte(CLOCK_PENDING, 0)  # Consume the explicitly queued first clock.
        m.call(TIMER_IRQ)
        self.assertEqual(m.u8(CLOCK_PENDING), 1)  # Unwanted second clock queued.
        self.coverage["clock_negative_controls"] = {
            "restored_original_hook": row, "artificial_UG_replacement": ug_row,
            "UG_control_queues_extra_native_clock": True,
            "scope": "Synthetic mutation evidence, not an installed firmware or captured hardware event"}

    def test_native_rate_router_uses_displayed_bpm_units(self):
        from probe_domino_start_tempo_burst import NativeRateFixture
        from domino_start_tempo_reference import PERIOD, START
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2
        rows = []
        for sequence in range(4):
            for amount, required in ((-10, 5500), (0, 5000), (25, 3750)):
                m = NativeRateFixture(self.image, sequence)
                m.byte(m.seq+0x24, 5)
                m.byte(m.seq+0xC4, 0)
                m.byte(m.seq+0x323, 5)
                m.byte(m.seq+0x324, 0)
                m.byte(m.seq+0x325, 0)
                m.byte(m.seq+0x334, amount)
                m.half(TEMPO, 600)
                m.call(PERIOD, m.seq, 0, amount)
                m.half(TEMPO, 300)
                calls = []
                def observe(uc, pc, size, user):
                    value = uc.reg_read(UC_ARM_REG_R2)
                    calls.append((uc.reg_read(UC_ARM_REG_R1),
                                  value if value < 0x80000000 else value-0x100000000))
                m.hooks.append(m.uc.hook_add(UC_HOOK_CODE, observe, begin=PERIOD, end=PERIOD))
                m.call(START, 100000, m.seq, 1)
                self.assertEqual(calls, [(0, amount)])
                self.assertEqual(m.u16(m.seq+0x44), required)
                rows.append({"sequencer": sequence+1, "previous_bpm": 60, "new_bpm": 30,
                             "supplied_rate_source": amount, "native_period_calls": calls,
                             "new_interval": required})
        self.coverage["displayed_tempo_rate_router"] = rows

    def test_global_start_resource_measurements_are_repeatable(self):
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_SP
        previous = (ROOT / PINNED[1][1]).read_bytes()
        rows = []
        for old, new in ((60, 30), (30, 60), (60, 60)):
            measurements = {}
            for label, binary in (("custom15", previous), ("candidate", self.image)):
                passes = []
                for _ in range(2):
                    m = NativeClockStart(binary)
                    m.start(old)
                    m.clock_overflow()
                    m.stop()
                    stack = []
                    hook = m.uc.hook_add(UC_HOOK_CODE,
                        lambda uc, pc, size, user: stack.append(uc.reg_read(UC_ARM_REG_SP)))
                    m.start(new)
                    m.uc.hook_del(hook)
                    passes.append({"instructions": len(stack), "peak_stack_bytes": max(stack)-min(stack)})
                self.assertEqual(passes[0], passes[1])
                measurements[label] = passes[0]
            self.assertEqual(measurements["candidate"]["instructions"], measurements["custom15"]["instructions"]+self.additional_start_instructions)
            self.assertEqual(measurements["candidate"]["peak_stack_bytes"], measurements["custom15"]["peak_stack_bytes"])
            rows.append({"previous_bpm": old, "new_bpm": new, "measurements": measurements})
        self.coverage["global_start_resources"] = {"workloads": rows, "fresh_passes_per_image": 2,
            "additional_instructions": self.additional_start_instructions, "additional_peak_stack_bytes": 0,
            "limits": "Reached instructions and stack span in bounded global Start; independent clock/LFO resets, sequencer Start and UI refresh supplied. Not CPU cycles or whole-device stack margin."}

    def test_bounded_small_section_packing_alignment_bounds_and_fail_closed(self):
        from thumb_link import place_sections
        def sections(sizes, alignments=None):
            return [((0, i), SimpleNamespace(name=f"section{i}", header=SimpleNamespace(
                sh_size=size, sh_flags=6, sh_addralign=(alignments or [2]*len(sizes))[i])))
                for i, size in enumerate(sizes)]
        allocated = sections([10, 8, 4, 4])
        ranges = [(0x1000, 0x100E), (0x2000, 0x200C)]
        with self.assertRaisesRegex(ValueError, "No patch range fits"):
            place_sections(allocated, ranges)
        with self.assertRaisesRegex(ValueError, "search exhausted"):
            place_sections(allocated, ranges, small_section_search=1)
        expected = place_sections(allocated, ranges, small_section_search=200)
        self.assertEqual(expected, place_sections(allocated, ranges, small_section_search=200))
        self.assertEqual(expected[1], [])
        for sample, bins in ((allocated, ranges),
                             (sections([12, 8, 4], [8, 4, 2]), [(0x3001, 0x3028)])):
            addresses, free = place_sections(sample, bins, small_section_search=200)
            spans = []
            for key, section in sample:
                address, size = addresses[key], section.header.sh_size
                self.assertEqual(address % section.header.sh_addralign, 0)
                self.assertTrue(any(a <= address and address+size <= b for a,b in bins))
                spans.append((address, address+size))
            occupied = sorted(spans+free)
            self.assertTrue(all(b <= c for (a,b),(c,d) in zip(occupied, occupied[1:])))
            self.assertEqual(sum(b-a for a,b in occupied), sum(b-a for a,b in bins))
        with self.assertRaisesRegex(ValueError, "No placement fits"):
            place_sections(sections([10, 10]), [(0x1000,0x100E)], small_section_search=200)
        self.coverage["bounded_section_placement"] = {
            "default_greedy_failure_reproduced": True, "bounded_search_succeeds": True,
            "repeatable": True, "alignment_bounds_and_complete_partition": True,
            "budget_exhaustion_and_insufficient_space_rejected": True,
            "scope": "Optional for clock-repair profiles; historical build hashes tested separately"}


if __name__ == "__main__":
    unittest.main()
