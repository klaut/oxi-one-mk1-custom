"""First-start tempo transitions, using native period and Start instructions."""
import hashlib
import unittest
from unittest.mock import patch

import test_domino_trigger_gate as gate_tests
from test_domino_trigger_gate import DominoTriggerGateTests
from build_domino_parity5 import build_started, LABEL
from build_domino_parity4 import build_gated
from review_domino_reference import linked
from domino_start_tempo_reference import fixture, stopped_tempo_change, PERIOD, TEMPO


class DominoStartTempoTests(DominoTriggerGateTests):
    @classmethod
    def setUpClass(cls):
        from build_domino_parity import ROOT
        cls.source = (ROOT / "firmware/vendor/oxi_one_6_0_8.syx").read_bytes()
        cls.syx, cls.image, cls.report = build_started(cls.source)
        cls.linked, cls.coverage = linked(cls.report), {}

    def test_parity1_remains_reproducible_and_wrong_revision_is_rejected(self):
        with patch.object(gate_tests, "LABEL", LABEL):
            super().test_parity1_remains_reproducible_and_wrong_revision_is_rejected()

    def test_native_start_and_first_queues_use_new_tempo(self):
        cases = 0
        examples = []
        for sequence in range(4):
            for old_bpm, new_bpm in ((60, 30), (30, 60), (30, 30), (90, 30)):
                for rate in (5, 7):
                    for rate_mod in (0, 25, -10):
                        for correction in (0, 1):
                            m = fixture(self.image, self.report, sequence=sequence,
                                rate=rate, rate_modulation=rate_mod, correction=correction)
                            # A fresh native period calculation is the timing
                            # oracle, separate from the altered Start path.
                            m.half(TEMPO, new_bpm)
                            m.call(PERIOD, m.seq, 0, rate_mod)
                            required = m.u16(m.seq + 0x44)
                            row = stopped_tempo_change(m, old_bpm, new_bpm)
                            self.assertEqual(row["start_interval"], required)
                            self.assertEqual(row["start_anchor"], 100000)
                            self.assertEqual(len(row["start_period_calls"]), 1)
                            self.assertEqual(row["start_period_calls"][0]["lane"], 0)
                            first = row["first_deadline"]
                            self.assertEqual(first, 100002 + (required if correction else 0))
                            m.byte(0x20006E19, 2)
                            m.tick(first)
                            self.assertEqual([e[2:4] for e in m.events if e[0] == "midi_on"],
                                             [(48, 75), (52, 75), (55, 75)])
                            note, trigger = m.plan(0), m.plan(1)
                            self.assertEqual(len(note), 3)
                            self.assertEqual(len(trigger), 3)
                            # The native integer planner can differ by a tick
                            # after division; it must use the current interval.
                            for j, event in enumerate(note, 1):
                                self.assertLessEqual(abs(event["on"]-first-required*j//4), 2)
                            for j, event in enumerate(trigger, 1):
                                self.assertLessEqual(abs(event["on"]-first-required*j), 2)
                            self.assertEqual(m.read_word(m.seq+0x94), first+required*50//4//100)
                            cases += 1
                            if sequence == 0 and rate == 5 and rate_mod == correction == 0:
                                examples.append(dict(row, note_plan=note, trigger_plan=trigger))
        self.coverage["native_start_tempo_and_first_queues"] = {
            "cases": cases, "sequencers": 4, "rates": ["1/16", "1/32"],
            "rate_modulations": [0, 25, -10], "clock_correction_values": [0, 1],
            "native_period_calculator": True, "examples": examples}

    def test_stock_and_custom14_reproduce_stale_start_but_same_tempo_is_clean(self):
        from build_domino_parity import ROOT
        examples = []
        for label, filename, metadata, digest in (
            ("official608", "firmware/decoded/oxi_one_6_0_8.bin", None,
             "3608b0b6b64d9754523da05d08ce5673ae57e77a3e0c3c379056f2e1096e168d"),
            ("custom14", "firmware/experimental/oxi_one_6_0_8_custom_14.bin",
             "firmware/experimental/oxi_one_6_0_8_custom_14.json",
             "7c62c16051f2ec7a15cbf01be3a3637fd3bb2d13a3df85f2ac97ae4be663a951")):
            import json
            image = (ROOT / filename).read_bytes()
            self.assertEqual(hashlib.sha256(image).hexdigest(), digest)
            manifest = json.loads((ROOT / metadata).read_text()) if metadata else None
            for old_bpm, new_bpm in ((60, 30), (30, 60), (30, 30)):
                m = fixture(image, manifest)
                row = stopped_tempo_change(m, old_bpm, new_bpm)
                self.assertEqual(row["start_interval"], row["old_interval"])
                self.assertEqual(row["start_period_calls"], [])
                self.assertEqual(row["start_interval"] == 1500000//new_bpm, old_bpm == new_bpm)
                examples.append(dict(row, image=label, sha256=digest))
        self.coverage["pinned_start_tempo_reproduction"] = examples

    def test_scanned_play_refreshes_only_started_domino_sequencers(self):
        from build_domino_parity import ROOT
        from probe_domino_first_play import FirstPlayFixture
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_R0
        previous = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_14.bin").read_bytes()
        examples = []
        for label, image in (("custom14", previous), ("candidate", self.image)):
            for selected in (range(4) if label == "candidate" else (0,)):
                for old_bpm, new_bpm in ((60, 30), (30, 60)):
                    m = FirstPlayFixture(image, selected)
                    seqs = [0x10001860+i*0x638 for i in range(4)]
                    m.half(TEMPO, old_bpm)
                    for seq in seqs:
                        m.byte(seq+0x24, 5)
                        m.byte(seq+0xC4, 0)
                        m.call(PERIOD, seq, 0, 0)
                    before = m.read(m.steps, 0x840)
                    calls = []
                    m.hooks.append(m.uc.hook_add(UC_HOOK_CODE,
                        lambda uc, pc, size, user: calls.append(uc.reg_read(UC_ARM_REG_R0)),
                        begin=PERIOD, end=PERIOD))
                    m.half(TEMPO, new_bpm)
                    m.word(0x200092C8, 100000)
                    m.frames(12, panels=(25,))
                    m.frames(12)
                    self.assertEqual(m.start_entries, 1)
                    self.assertGreater(m.play_entries, 0)
                    self.assertEqual(m.u8(0x20006E19), 2)
                    expected = [1500000//old_bpm]*4
                    if label == "candidate":
                        expected[selected] = 1500000//new_bpm
                    self.assertEqual([m.u16(seq+0x44) for seq in seqs], expected)
                    self.assertEqual(calls, [seqs[selected]] if label == "candidate" else [])
                    self.assertEqual(m.read(m.steps, 0x840), before)
                    examples.append({"image": label, "selected_sequencer": selected+1,
                        "old_bpm": old_bpm, "new_bpm": new_bpm,
                        "intervals_after_play": expected,
                        "native_period_calls": [hex(seq) for seq in calls],
                        "pattern_unchanged": True})
        self.coverage["scanned_play_tempo_transitions"] = {
            "cases": len(examples), "examples": examples,
            "real_paths": "Panel scan/aging, Play recognizer/dispatcher, global Start, sequencer Start and period calculator",
            "boundaries": "Tempo RAM, electrical input samples, timer/peripheral services, modulation source and output boundaries supplied by the existing FirstPlayFixture"}

    def test_custom14_build_stays_identical_and_start_hook_is_domino_only(self):
        syx, image, manifest = build_gated(self.source)
        self.assertEqual(hashlib.sha256(syx).hexdigest(),
                         "43f127ec96577307a789e2829cbe1035c20def9bc9eca00608393b61851978eb")
        self.assertEqual(hashlib.sha256(image).hexdigest(),
                         "687733edd691c32e0a7ebc4896327a68d4e2f156bdc8d0e60c20e561693e073d")
        start, end, base = 0x0803A0B0, 0x0803ABE8, 0x08004000
        changed = [base+i for i in range(start-base, end-base) if image[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(0x0803A44E <= address < 0x0803A452 for address in changed))
        self.assertEqual(image[0x0803A44E-base:0x0803A452-base], bytes.fromhex("b4f84410"))
        bridge = [s for s in self.report["sections"] if s["section"].startswith(".text.domino_start_tempo_")]
        self.assertEqual(sorted(s["data"] for s in bridge), [6, 10, 10, 12])
        self.assertEqual(self.report["free_bytes"], manifest["free_bytes"]-38)
        self.coverage["start_hook_scope_and_history"] = {
            "previous_image_reproduces": True,
            "changed_native_start_bytes": [hex(address) for address in changed],
            "domino_branch_only": True, "new_bridge_bytes": 38,
            "additional_bridge_stack_bytes": 8, "additional_heap_bytes": 0}

    def test_native_start_resource_measurements_are_bounded_and_repeatable(self):
        import json
        from build_domino_parity import ROOT
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_SP
        previous = (ROOT / "firmware/experimental/oxi_one_6_0_8_custom_14.bin").read_bytes()
        previous_manifest = json.loads((ROOT / "firmware/experimental/oxi_one_6_0_8_custom_14.json").read_text())
        rows = []
        for old_bpm, new_bpm in ((60, 30), (30, 60)):
            for rate, modulation, correction, variation in ((5,0,0,0), (7,25,1,0),
                                                           (5,-10,0,50), (7,0,1,100)):
                measurements = {}
                for label, image, manifest in (("custom14", previous, previous_manifest),
                                               ("candidate", self.image, self.report)):
                    passes = []
                    for _ in range(2):
                        m = fixture(image, manifest, rate=rate, rate_modulation=modulation,
                                    correction=correction)
                        m.byte(m.seq+0x29D, variation)
                        m.half(TEMPO, old_bpm)
                        m.call(PERIOD, m.seq, 0, modulation)
                        m.call(0x08047BC8, m.seq, 0)
                        m.half(TEMPO, new_bpm)
                        stack = []
                        hook = m.uc.hook_add(UC_HOOK_CODE,
                            lambda uc, pc, size, user: stack.append(uc.reg_read(UC_ARM_REG_SP)))
                        m.start_at(100000)
                        m.uc.hook_del(hook)
                        passes.append({"instructions": len(stack), "peak_stack_bytes": max(stack)-min(stack)})
                    self.assertEqual(passes[0], passes[1])
                    measurements[label] = passes[0]
                # The new bridge and native calculator fit beneath the larger
                # existing Start callees in these supplied-source workloads.
                self.assertLessEqual(measurements["candidate"]["peak_stack_bytes"],
                                     measurements["custom14"]["peak_stack_bytes"])
                rows.append({"old_bpm": old_bpm, "new_bpm": new_bpm, "rate_index": rate,
                    "rate_modulation": modulation, "correction": correction,
                    "rate_variation": variation, "measurements": measurements})
        self.coverage["native_start_resources"] = {"workloads": rows, "fresh_passes_per_image": 2,
            "metric": "Reached instructions and stack-pointer span during native per-sequencer Start",
            "limits": "Supplied modulation/random values and hardware boundaries; not CPU cycles, jitter, complete boot or whole-device stack margin"}


if __name__ == "__main__":
    unittest.main()
