"""Custom21 acceptance for CV-05 and cross-mode false repeat releases.

Native Thumb, scanned UI, output worker, parser and clock fixtures execute;
their documented peripheral substitutions remain. No device I/O is performed.
"""
import hashlib
from itertools import permutations, product
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
import build_custom21 as build
import test_allocation_repair as capacity_tests
import test_voice_sorted as sorted_tests
import test_domino_gate_selection as retained_tests
import prepare_custom20_midi_qa as clips
from native_mode_qa import NativeModeFixture, MODE_NAMES
from probe_playback_transitions import TransitionFixture, MAP, SERIALIZED
from oxi_syx import Firmware


def state_digest(machine):
    return hashlib.sha256(machine.read(machine.seq, 0x638) +
                          machine.read(machine.steps, 0x1f00) +
                          machine.read(machine.extra, 0x4b0)).hexdigest()


def persistent_history(image, wires):
    machine = clips.ClockedModeFixture(image, 6, 2)
    start = machine.start_clock
    history = []

    def observe():
        history.append({"mode": machine.mode, "load_events": list(machine.note_trace)})
        start()

    machine.start_clock = observe
    for mode, wire in enumerate(wires):
        machine.note_trace.clear()
        with patch.object(clips, "ClockedModeFixture", return_value=machine):
            playback = clips.preflight(image, mode, wire)
        history[-1].update(playback=playback, state_sha256=state_digest(machine))
    return history


class Custom21TransitionTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.parent_syx = build.SOURCE.read_bytes()
        cls.parent = Firmware.parse(cls.parent_syx, "mki").image
        cls.syx, cls.image, cls.report = build.build_custom21(cls.parent_syx)
        cls.coverage = {}

    def assert_quiet(self, machine):
        state = machine.snapshot()
        self.assertEqual(state["cv_active"], [0] * 8)
        self.assertEqual(state["gate_active"], [0] * 8)
        self.assertEqual(state["gate_shadow"], 0)

    def test_pinned_build_roundtrip_bounds_reproducibility_and_unchanged_domino(self):
        self.assertEqual(build.sha(self.parent), build.SOURCE_IMAGE_SHA)
        self.assertEqual(build.build_custom21(self.parent_syx), (self.syx, self.image, self.report))
        for wrong in (self.syx, self.parent_syx[:-1], Firmware("mkii", self.parent).encode()):
            with self.assertRaisesRegex(ValueError, "pinned, unmodified Custom20"):
                build.build_custom21(wrong)
        self.assertEqual(Firmware.parse(self.syx, "mki").image, self.image)
        self.assertEqual(len(self.image), len(self.parent))
        self.assertEqual(len(self.syx), len(self.parent_syx))
        allowed = [tuple(int(v, 16) for v in r) for r in self.report["permitted_custom21_regions"]]
        self.assertTrue(all(any(a <= build.BASE+i < b for a,b in allowed)
                            for i,(x,y) in enumerate(zip(self.parent,self.image)) if x != y))
        spans = sorted((s["address"], s["address"] + s["data"]) for s in self.report["sections"])
        self.assertTrue(all(b <= c for (_,b),(c,_) in zip(spans,spans[1:])))
        free = [tuple(int(v,16) for v in r) for r in self.report["free_ranges"]]
        self.assertTrue(all(b <= c or a >= d for a,b in free for c,d in spans))
        self.assertEqual(sum(b-a for a,b in free), self.report["free_bytes"])
        previous = json.loads(build.SOURCE.with_suffix(".json").read_text())
        retained = [s for s in previous["sections"] if s not in previous["allocation_sections"]]
        for s in retained:
            a, size = s["address"]-build.BASE, s["data"]
            self.assertEqual(self.parent[a:a+size],self.image[a:a+size])
        self.coverage["build"] = {"reproducible": True, "wrong_input_rejected": True,
            "retained_Domino_sections": len(retained),
            "native_Domino_code_change":"Guarded 4-byte validated prefix-load instruction",
            "free_bytes": self.report["free_bytes"],
            "additional_persistent_RAM": 0, "container_and_image_sizes_unchanged": True}

    def test_compact_capacity_all_752_native_state_cases_and_canaries(self):
        test = capacity_tests.AllocationRepairTests()
        test.parent, test.image, test.coverage = self.parent, self.image, {}
        test.test_capacity_updater_exact_native_state_and_canaries()
        self.coverage.update(test.coverage)

    def test_compact_cleanup_and_startup_all_native_state_and_register_cases(self):
        test = sorted_tests.SortedVoiceTests()
        test.repaired, test.image, test.coverage = self.parent, self.image, {}
        test.test_assignment_cleanup_exact_native_bytes_and_canaries()
        test.test_startup_allocator_initializer_equivalent_live_registers()
        self.coverage.update(test.coverage)

    def test_historical_custom20_stale_output_controls_remain_reproducible(self):
        cases = 0
        for old,new in permutations(range(4),2):
            for side,column in (("cv",0),("gate",8)):
                m = TransitionFixture(self.parent, old)
                m.program(tied=True)
                m.start()
                m.assignment_scan(column, 7-new)
                m.button(21)
                m.output_ticks()
                self.assertEqual(m.snapshot()[side+"_active"][0], 1)
                self.assertEqual(m.snapshot()[side+"_notes"][0], 60)
                cases += 1
        self.coverage["historical_CV05_controls"] = {"reproductions": cases, "image": "Custom20"}

    def test_scanned_live_owner_changes_all_ports_and_sequencer_pairs(self):
        cases = 0
        for old,new in permutations(range(4),2):
            for port,side in product(range(8),("cv","gate")):
                m = TransitionFixture(self.image,old)
                m.assign([(old,0)] * 8)
                m.program((0,),tied=True)
                m.start()
                self.assertEqual(m.snapshot()[side+"_active"], [1]*8)
                saved = m.read(m.steps,0x840)
                m.assignment_scan(port+(8 if side == "gate" else 0),7-new)
                after = m.snapshot()
                expected = [1]*8
                expected[port] = 0
                self.assertEqual(after[side+"_active"],expected)
                other = "gate" if side == "cv" else "cv"
                self.assertEqual(after[other+"_active"],[1]*8)
                self.assertEqual(after["gate_shadow"],255 if side == "cv" else 255 ^ (1 << port))
                self.assertEqual(m.u8(MAP+(48 if side == "gate" else 0)+port),new)
                self.assertFalse(m.midi("midi_on") or m.midi("midi_off"))
                self.assertEqual(m.read(m.steps,0x840),saved)
                m.button(21)
                for when in (1501,3000):
                    m.tick(when)
                    self.assertFalse(m.midi("midi_on"))
                m.output_ticks()
                self.assert_quiet(m)
                cases += 1
        self.coverage["scanned_CV05_acceptance"] = {"cases": cases,
            "all_eight_ports": True,"all_twelve_ordered_owner_pairs": True,
            "independent_CV_and_gate": True,"unrelated_outputs_and_MIDI_preserved": True,
            "scanned_Stop_and_real_output_worker": True}

    def test_live_owner_change_across_all_seven_modes_and_four_policies(self):
        cases = 0
        for mode,policy,side in product(range(7),range(4),("cv","gate")):
            old = (mode+policy) % 4
            m = NativeModeFixture(self.image,mode,old,policy)
            m.start()
            before = m.snapshot()
            # Multitrack/Matriceal drive gates directly without the Poly gate
            # note ledger. Observe their actual gate shadow as well.
            activity = (before["cv_active"] if side == "cv" else
                        [(before["gate_shadow"] >> p) & 1 for p in range(8)])
            port = activity.index(1)
            m.assignment_scan(port+(8 if side == "gate" else 0),7-((old+1)%4))
            after = m.snapshot()
            for kind in ("cv","gate"):
                expected = list(before[kind+"_active"])
                if kind == side: expected[port] = 0
                self.assertEqual(after[kind+"_active"],expected,(mode,policy,side))
            self.assertEqual(after["gate_shadow"], before["gate_shadow"] &
                             (~(1 << port) if side == "gate" else 255))
            m.button(21)
            m.output_ticks()
            self.assert_quiet(m)
            cases += 1
        self.coverage["all_mode_assignment_acceptance"] = {"cases": cases,
            "modes": MODE_NAMES,"allocation_values": [0,1,2,3]}

    def test_one_scan_reassigns_multiple_independent_outputs_without_touching_the_pattern(self):
        m = TransitionFixture(self.image)
        m.assign([(0,0)]*8)
        m.program((0,),tied=True)
        m.start()
        saved = m.read(m.steps,0x840)
        m.byte(0x200000F8,11)
        m.trace.clear()
        # Four physical samples stay within the scanner's simultaneous-pad
        # capacity. Individual coverage above visits every CV and gate port.
        columns = (2,5,9,15)
        m.frames(12,tuple((column,6) for column in columns))
        m.frames(12)
        for side,offset,changed in (("cv",0,(2,5)),("gate",48,(1,7))):
            self.assertEqual(m.read(MAP+offset,8),bytes(int(p in changed) for p in range(8)))
            self.assertEqual(m.snapshot()[side+"_active"],[int(p not in changed) for p in range(8)])
        self.assertFalse(m.midi("midi_on") or m.midi("midi_off"))
        self.assertEqual(m.read(m.steps,0x840),saved)
        m.button(21)
        m.output_ticks()
        self.assert_quiet(m)
        self.coverage["simultaneous_assignment"] = {"changed_outputs":4,"passed":True}

    def test_disconnect_inverted_gates_and_idle_scans_do_not_reclose_new_notes(self):
        cases = 0
        for side,inverted in product(("cv","gate"),(0,1)):
            m = TransitionFixture(self.image)
            m.assign([(0,0)]*8)
            for port in range(8): m.byte(MAP+72+port,inverted)
            m.program((0,),tied=True)
            m.start()
            column = 0 if side == "cv" else 8
            m.assignment_scan(column,7)  # Same owner toggles the assignment off.
            self.assertEqual(m.u8(MAP+(0 if side == "cv" else 48)),255)
            self.assertEqual(m.snapshot()[side+"_active"][0],0)
            if side == "gate": self.assertEqual(m.u8(m.gate_shadow)&1,inverted)
            # Reassign and play a fresh note. Empty UI scans must compare with
            # their own starting state, not repeatedly apply an undo snapshot.
            m.assignment_scan(column,7)
            # Native reassignment selects the next available voice (Voice 2).
            # Supply two voices so the newly assigned port receives a note.
            self.assertEqual(m.u8(MAP+(16 if side == "cv" else 64)),1)
            m.program((0,4),tied=True)
            m.button(21)
            m.start()
            before = m.snapshot()
            self.assertEqual(before[side+"_active"][0],1)
            m.byte(0x200000F8,11)
            m.frames(36)
            self.assertEqual(m.snapshot(),before)
            cases += 1
        self.coverage["disconnect_and_idle_scans"] = {"cases":cases,"normal_and_inverted_gates":True}

    def test_real_persistent_seven_mode_history_has_no_unowned_load_releases(self):
        wires = [clips.make_clip(self.parent,mode) for mode in range(7)]
        for mode,wire in enumerate(wires):
            self.assertEqual(clips.make_clip(self.image,mode),wire)
        old = persistent_history(self.parent,wires)
        new = persistent_history(self.image,wires)
        self.assertEqual([s["load_events"] for s in old[:6]],[[]]*6)
        self.assertEqual(old[6]["load_events"],[
            {"time":10.25,"kind":"off","channel":3,"note":10,"velocity":0}]*2)
        self.assertEqual([s["load_events"] for s in new],[[]]*7)
        for a,b in zip(old,new):
            self.assertEqual(a["playback"],b["playback"])
            self.assertEqual(a["state_sha256"],b["state_sha256"])
        self.coverage["persistent_mode_history"] = {"old":old,"candidate":new,
            "real_native_loads_clocked_playback_and_Stop":True,
            "same_complete_playback_traces_and_post_Stop_RAM":True}

    def test_velocity_gate_threshold_is_not_mistaken_for_gate_inversion(self):
        cases = 0
        for gate_type,parameter,new_owner in product((0,2),(0,1,64),(1,255)):
            m = TransitionFixture(self.image)
            m.assign([(0,0)]*8)
            m.byte(MAP+56,gate_type)
            m.byte(MAP+72,parameter)
            m.program((0,),tied=True)
            m.start()
            self.assertEqual(m.u8(m.gate_shadow)&1,
                             1 ^ int(gate_type == 0 and parameter == 1))
            m.assignment_scan(8,7-new_owner if new_owner != 255 else 7)
            self.assertEqual(m.u8(MAP+48),new_owner)
            self.assertEqual(m.snapshot()["gate_active"][0],0)
            expected_idle = int(gate_type == 0 and parameter == 1)
            self.assertEqual(m.u8(m.gate_shadow)&1,expected_idle)
            m.output_ticks()
            self.assertEqual(m.gate_transfers[-1]&1,expected_idle)
            cases += 1
        self.coverage["gate_type_and_polarity"] = {"cases":cases,
            "velocity_thresholds":[0,1,64],"normal_inverted_and_disconnected":True}

    def test_loading_still_releases_real_owned_domino_repeats(self):
        test = retained_tests.Custom19RegressionTests()
        test.image,test.coverage = self.image,{}
        test.test_loading_releases_sounding_repeats_before_resetting_queue_ownership()
        test.test_native_mute_and_cross_mode_import_release_active_repeats()
        self.coverage.update(test.coverage)

    def test_legacy_and_extended_loads_clear_stale_mask_before_nested_stop(self):
        donors = []
        for image in ((ROOT/"firmware/experimental/oxi_one_6_0_8_domino_cv_r7.bin").read_bytes(),self.image):
            donor = TransitionFixture(image)
            donor.program()
            donor.call(0x080340A8,donor.seq,0,SERIALIZED,0)
            donors.append(donor.read(SERIALIZED,8192))
        self.assertEqual([blob[1] for blob in donors],[9,10])
        cases = 0
        for blob,old_mode,op,sequence in product(donors,(4,5),(2,3,4,5,6),range(4)):
            m = NativeModeFixture(self.image,old_mode,sequence)
            # Explicit stale shared-buffer control. The real seven-mode
            # playback history is independently covered without this seed.
            m.byte(m.extra+0x2f,10)
            m.write(m.extra+0x30,bytes((10,))*4)
            m.write(SERIALIZED,blob)
            m.trace.clear()
            self.assertGreater(m.call(0x080340A8,m.seq,SERIALIZED,m.steps,op),0)
            self.assertEqual(m.u8(m.seq+1),6)
            self.assertEqual(m.u8(m.extra+0x2f),0)
            self.assertFalse(m.midi("midi_on") or m.midi("midi_off"))
            m.output_ticks()
            self.assert_quiet(m)
            cases += 1
        self.coverage["cross_mode_legacy_extended_loads"] = {"cases":cases,
            "versions":[9,10],"operations":[2,3,4,5,6],"all_four_slots":True,
            "stale_shared_header_explicitly_seeded":True,"nested_Stop_cannot_emit_false_releases":True}

    def test_rejected_domino_records_do_not_apply_the_new_load_hook(self):
        donor = TransitionFixture(self.image)
        donor.program()
        donor.call(0x080340A8,donor.seq,0,SERIALIZED,0)
        good = donor.read(SERIALIZED,8192)
        cases = 0
        for initial,op,bad_offset in product((4,5,6),(3,4),(1,20,0x6c7,0x6ce)):
            states = []
            for image in (self.parent,self.image):
                m = NativeModeFixture(image,initial)
                m.byte(m.extra+0x2f,10)
                m.write(m.extra+0x30,bytes((10,))*4)
                blob = bytearray(good)
                blob[bad_offset] ^= 1
                m.write(SERIALIZED,blob)
                self.assertEqual(m.call(0x080340A8,m.seq,SERIALIZED,m.steps,op),0)
                states.append((m.sequencer_state(),m.output_state(),m.semantic_trace()))
            self.assertEqual(*states,(initial,op,bad_offset))
            cases += 1
        self.coverage["rejected_load_controls"] = {"cases":cases,
            "checksum_length_or_extension_schema_rejections_match_Custom20":True}


if __name__ == "__main__":
    unittest.main(verbosity=2)
