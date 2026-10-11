"""Execute allocation changes in bounded native Thumb fixtures, without I/O.

CV conversion/release, output workers, gate shadow and Stop execute. Hardware
transfer/calibration, pad scanning and rendering retain the documented fixture
substitutions. This does not establish physical timing, voltage or persistence.
"""
import hashlib
from itertools import permutations
import json
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from build_voice_sort import build_compact, SOURCE, BASE
from build_allocation_repair import build_repair
from firmware_machine import FirmwareMachine, SP
from unison_acceptance import RepairMachine, ALLOCATORS
from emulate_domino import MAP, SEQ
from unicorn.arm_const import *


def build():
    return build_compact(SOURCE.read_bytes(), sorted_option=True)


class SortedVoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.syx, cls.image, cls.report = build()
        _, cls.repaired, _ = build_repair(SOURCE.read_bytes())
        cls.coverage = {}

    def held(self, m):
        r = m.read(ALLOCATORS[0] + m.sequence*18, 18)
        return [n & 127 for n in r[:r[17]]]

    def assert_outputs(self, m, held, cv, gates=None, *, inversion=0):
        gates = cv if gates is None else gates
        s = m.snapshot()
        for port, (owner, rank) in enumerate(cv):
            if owner != m.sequence: continue
            active = rank < len(held)
            self.assertEqual(bool(s["cv_active"][port]), active, (port, held, s))
            if active: self.assertEqual(s["cv_notes"][port], held[rank], (port, held, s))
        for port, (owner, rank) in enumerate(gates):
            if owner != m.sequence: continue
            if rank == 85: rank = 0
            active = rank < len(held)
            self.assertEqual(bool(s["gate_active"][port]), active, (port, held, s))
            self.assertEqual((s["gate_shadow"] >> port)&1, active ^ inversion, (port, held, s))
            self.assertEqual(s["gate_notes"][port], held[rank] if active else -1)

    def test_every_arrival_order_and_release_order_all_sequencers(self):
        cases = 0
        notes = (57, 60, 64, 69)
        for mode in (1, 2):
            for sequence in range(4):
                for order in permutations(notes):
                    m = RepairMachine(self.image, mode, 3, sequence=sequence)
                    mapping = [(sequence, i) for i in range(4)]
                    held = set()
                    for note in order:
                        m.on(note); held.add(note)
                        self.assertEqual(self.held(m), sorted(held))
                        self.assert_outputs(m, sorted(held), mapping)
                    # Rotating the reversed arrival order covers every release
                    # permutation without duplicating the same fixture 24 times.
                    for note in order[::-1]:
                        m.off(note); held.remove(note)
                        self.assertEqual(self.held(m), sorted(held))
                        self.assert_outputs(m, sorted(held), mapping)
                    cases += 1
        self.coverage["permutations"] = {"cases": cases, "notes": notes,
            "every_arrival_and_release_order": True, "Poly_Chord_all_four_sequencers": True}

    def test_single_voice_restores_higher_notes_and_inversions_use_lowest(self):
        cases = 0
        for mode in (1,2):
            for sequence in range(4):
                for count in range(1,9):
                    m = RepairMachine(self.image, mode, 3, sequence=sequence, voices=tuple(range(count)))
                    mapping = [(sequence,i) for i in range(count)]
                    notes = [64,67,72,76,79,84,88,91]
                    for note in notes[::-1]: m.on(note)
                    self.assert_outputs(m, notes, mapping)
                    for note in notes:
                        m.off(note)
                        self.assert_outputs(m, notes[notes.index(note)+1:], mapping)
                    cases += 1
        self.coverage["restoration"] = {"cases": cases, "capacities": list(range(1,9)),
            "held_pitches": 8, "first_inversion_C_major_first_voice": 64}

    def test_duplicates_stale_offs_note_bounds_and_eight_note_limit(self):
        m = RepairMachine(self.image, 1, 3, voices=tuple(range(8)))
        mapping = [(0,i) for i in range(8)]
        notes = [0,12,24,36,48,60,72,127]
        for n in notes: m.on(n); m.on(n)
        self.assertEqual(self.held(m), notes)
        for n in (128,255,-1):
            m.on(n); m.off(n)
            self.assertEqual(self.held(m), notes)
        before = m.output_bytes(range(8))
        m.off(61)
        self.assertEqual(m.output_bytes(range(8)), before)
        m.on(64)
        notes = [0,12,24,36,48,60,64,72]
        self.assertEqual(self.held(m), notes)
        m.off(127)
        self.assert_outputs(m, notes, mapping)
        for n in notes[::-1]:
            m.off(n); m.off(n)
        self.assert_outputs(m, [], mapping)
        self.coverage["bounds"] = {"first_release_for_duplicate_attacks": True,
            "MIDI_0_and_127": True, "invalid_and_stale_messages": True,
            "overflow": "Retain eight lowest held pitches; a displaced ninth pitch is forgotten"}

    def test_independent_sparse_duplicate_and_all_gate_assignments(self):
        cases = 0
        for mode in (1,2):
            for sequence in range(4):
                for inversion in (0,1):
                    for voices in ((0,), (3,1,0,2), (0,0,2,2), (7,)):
                        m = RepairMachine(self.image, mode, 3, sequence=sequence)
                        cv = [(sequence,v) for v in voices]
                        gates = [(sequence,85), (sequence,2), (sequence,0)]
                        m.assign(cv, gates)
                        for p in range(len(gates)): m.byte(MAP+72+p,inversion)
                        held = set()
                        for action,n in (("on",64),("on",72),("on",60),("on",67),
                                         ("off",60),("off",72),("off",64),("off",67)):
                            getattr(m,action)(n)
                            held.add(n) if action == "on" else held.remove(n)
                            self.assert_outputs(m,sorted(held),cv,gates,inversion=inversion)
                        m.output_ticks(128)
                        self.assert_outputs(m,[],cv,gates,inversion=inversion)
                        cases += 1
        self.coverage["assignment_maps"] = {"cases": cases, "sparse_and_duplicate_voices": True,
            "independent_CV_gate_maps": True, "ALL_gate_closes_only_when_empty": True,
            "normal_and_inverted": True, "real_output_worker": True}

    def test_note_attributes_velocity_gates_and_one_sided_assignments(self):
        cases = 0
        for mode in (1,2):
            for sequence in range(4):
                m = RepairMachine(self.image,mode,3,sequence=sequence)
                for port in range(4):
                    m.byte(MAP+56+port,2)
                    m.byte(MAP+72+port,64)
                m.byte(MAP+64+3,85)
                m.call(0x08019e2c)
                attributes = {67:(20,23,17),60:(110,76,41),64:(70,50,0)}
                def check_attributes():
                    held = sorted(attributes)
                    for rank,note in enumerate(held):
                        velocity,length,glide = attributes[note]
                        cv = 0x10000000+rank*108
                        self.assertEqual(m.read(cv+20,2),bytes((glide,velocity)))
                        self.assertEqual(m.read(cv+48,1),bytes((length,)))
                    expected = sum((attributes[n][0] >= 64) << i for i,n in enumerate(held))
                    expected |= (attributes[held[0]][0] >= 64) << 3
                    self.assertEqual(m.snapshot()["gate_shadow"],expected)
                for note,(velocity,length,glide) in attributes.items():
                    m.call(0x08019528,m.seq,note,velocity,length,stack=(glide,255))
                check_attributes()
                m.off(60); del attributes[60]
                check_attributes()
                m.call(0x08019528,m.seq,67,95,63,stack=(28,255))
                attributes[67] = (95,63,28)
                check_attributes()
                m.stop_sequence()
                self.assertEqual(m.snapshot()["gate_shadow"],0)
                cases += 1
                for cv,gates in (([],[(sequence,0)]),([],[(sequence,85)]),([(sequence,0)],[])):
                    m = RepairMachine(self.image,mode,3,sequence=sequence)
                    m.assign(cv,gates)
                    for note in (67,60,64): m.on(note)
                    self.assert_outputs(m,[60,64,67],cv,gates)
                    m.off(60)
                    self.assert_outputs(m,[64,67],cv,gates)
                    m.stop_sequence()
                    self.assert_outputs(m,[],cv,gates)
                    cases += 1
        self.coverage["attributes_and_one_sided_maps"] = {"cases":cases,
            "reordered_and_repeated_pitch_keeps_velocity_length_glide":True,
            "velocity_threshold_and_lowest_velocity_ALL_gates":True,
            "CV_only_gate_only_and_ALL_only":True}

    def test_global_sort_setting_retains_other_modes_lru_behavior(self):
        events = 0
        for mode in (0,3,4,5,6):
            for sequence in range(4):
                machines = [RepairMachine(self.image,mode,p,sequence=sequence) for p in (0,3)]
                for action,note in (("on",67),("on",60),("on",64),("off",60),("off",64),("off",67)):
                    for m in machines: getattr(m,action)(note)
                    a,b = machines
                    self.assertEqual(a.output_bytes(range(8)),b.output_bytes(range(8)))
                    self.assertEqual(a.read(ALLOCATORS[0],144),b.read(ALLOCATORS[0],144))
                    events += 1
        self.coverage["SORT_other_modes"] = {"events":events,"mode_numbers":[0,3,4,5,6],
            "same_native_output_and_allocator_state_as_LRU":True}

    def test_mixed_owners_and_stop_do_not_touch_other_outputs(self):
        cases = 0
        for owner in range(4):
            for foreign in range(4):
                if owner == foreign: continue
                m = RepairMachine(self.image,1,3,sequence=owner)
                mapping = [(owner,i) for i in range(4)] + [(foreign,i) for i in range(4)]
                m.assign(mapping)
                m.select(foreign)
                for n in (48,55,52): m.on(n)
                saved = m.output_bytes(range(4,8))
                m.select(owner)
                for n in (60,67,64,57,72):
                    m.on(n)
                    self.assertEqual(m.output_bytes(range(4,8)),saved)
                m.off(57)
                self.assertEqual(m.output_bytes(range(4,8)),saved)
                m.stop_sequence()
                self.assertEqual(m.output_bytes(range(4,8)),saved)
                self.assert_outputs(m,[],mapping)
                m.on(62)
                self.assert_outputs(m,[62],mapping)
                cases += 1
        self.coverage["ownership_and_Stop"] = {"owner_pairs": cases,
            "foreign_CV_gate_bytes_unchanged": True, "Stop_clears_all_sorted_notes": True,
            "reuse_after_Stop": True}

    def test_native_chord_poly_playback_and_midi(self):
        cases = 0
        notes = (67,60,71,64)
        for mode in (1,2):
            for count in (1,3,4):
                m = RepairMachine(self.image,mode,3,voices=tuple(range(count)))
                (m.first_poly_step if mode==1 else m.first_chord_step)(notes)
                self.assertEqual([e[2] for e in m.events if e[0]=="midi_on"],list(notes))
                self.assert_outputs(m,sorted(notes),[(0,i) for i in range(count)])
                m.stop_sequence()
                self.assert_outputs(m,[],[(0,i) for i in range(count)])
                cases += 1
        self.coverage["playback"] = {"cases": cases, "MIDI_order_unchanged": True,
            "actual_per_voice_plays_and_Stop": True, "chord_generation_supplied": True}

    def test_old_modes_exact_repaired_output_and_allocator_state(self):
        rng = random.Random(0x50A7)
        events = 0
        for mode in (0,1,2,4,6):
            for policy in range(3):
                for sequence in range(4):
                    mapping = (0,1,2,3) if sequence%2 else (3,1,0,2)
                    machines = [RepairMachine(b,mode,policy,sequence=sequence,voices=mapping)
                                for b in (self.repaired,self.image)]
                    for _ in range(30):
                        action,n = rng.choice(("on","on","off")),rng.choice((0,57,60,64,67,72,127))
                        for m in machines: getattr(m,action)(n)
                        a,b = machines
                        self.assertEqual(a.output_bytes(range(8)), b.output_bytes(range(8)), (mode,policy,sequence,action,n))
                        self.assertEqual(a.read(ALLOCATORS[0],144),b.read(ALLOCATORS[0],144), (mode,policy,sequence,action,n))
                        events += 1
        self.coverage["old_modes_equivalence"] = {"events": events,
            "modes": ["Mono","Poly","Chord","Matriceal","Domino"],
            "policies": ["LRU","LOW","Unison"], "all_output_and_allocator_bytes": True}

    def test_assignment_cleanup_exact_native_bytes_and_canaries(self):
        rng = random.Random(0xC1EA7)
        machines = [FirmwareMachine(b) for b in (self.repaired,self.image)]
        cases = 0
        for sequence in range(6):
            for mode in (*range(9),255):
                for _ in range(4):
                    mapping = bytearray(rng.randbytes(96))
                    for kind in range(2):
                        for p in range(8):
                            mapping[kind*48+p] = rng.choice((0,1,2,3,255))
                            mapping[kind*48+8+p] = rng.randrange(5)
                            mapping[kind*48+16+p] = rng.choice((*range(10),85,127,128,255))
                    seed = rng.randbytes(160)
                    results = []
                    for m in machines:
                        m.word(0x20006c78,0x20010000)
                        m.write(0x20010000,mapping)
                        m.write(ALLOCATORS[0]-8,seed)
                        for i in range(4): m.byte(SEQ+i*0x638+1,mode)
                        m.call(0x0801a458,sequence)
                        results.append((m.read(0x20010000,96),m.read(ALLOCATORS[0]-8,160)))
                        self.assertEqual(results[-1][1][:8],seed[:8])
                        self.assertEqual(results[-1][1][-8:],seed[-8:])
                    self.assertEqual(*results,(sequence,mode))
                    cases += 1
        self.coverage["assignment_cleanup_equivalence"] = {"cases": cases,
            "all_map_allocator_bytes_and_canaries": True,"ABI_checked": True}

    def test_startup_allocator_initializer_equivalent_live_registers(self):
        rng = random.Random(0xB007)
        live = (UC_ARM_REG_R5,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_SP)
        for _ in range(24):
            seed = rng.randbytes(160)
            values = []
            for b in (self.repaired,self.image):
                m = FirmwareMachine(b)
                m.write(ALLOCATORS[0]-8,seed)
                m.call(0x0801aa14,stop_at=0x0801aa9e,check_abi=False)
                values.append((m.read(ALLOCATORS[0]-8,160),m.read(SP+12,4),
                               tuple(m.uc.reg_read(r) for r in live)))
            self.assertEqual(*values)
        self.coverage["startup_equivalence"] = {"cases":24,
            "all_allocator_bytes_canaries_and_live_registers": True,
            "boundary":"Original initializer block; peripherals and full boot not executed"}

    def test_four_choice_setting_and_transition_cleanup(self):
        m = RepairMachine(self.image,1,3)
        mapping = [(0,i) for i in range(4)]
        for n in (60,64,67): m.on(n)
        m.byte(0x20006e48,3); m.byte(0x20006e4b,24)
        m.call(0x08016488,-3,128)
        self.assertEqual(m.read(0x20000030,1),b"\x00")
        self.assert_outputs(m,[],mapping)
        for base in ALLOCATORS:
            self.assertEqual(m.read(base+8,8),bytes(range(7,-1,-1)))
        for initial in range(4):
            for delta in (-10,-1,0,1,10):
                m.byte(0x20000030,initial)
                m.byte(0x20006e48,initial)
                m.call(0x08016488,delta,128)
                self.assertEqual(m.read(0x20000030,1)[0],max(0,min(3,initial+delta)))
        m.byte(0x20000030,0);m.byte(0x20006e48,0)
        m.call(0x08016488,3,128)
        for n in (67,60,64): m.on(n)
        self.assert_outputs(m,[60,64,67],mapping)
        # The real editor passes the complete table to the renderer; inspect
        # that table without pretending the fixture renders a physical OLED.
        f = FirmwareMachine(self.image)
        f.stub(0x080161f0,0,name="renderer")
        f.byte(0x20006e48,3)
        f.call(0x08016488,0,0)
        event = f.events[-1]
        self.assertEqual(event[2],4)
        self.assertEqual([f.cstring(f.u32(event[1]+4*i)) for i in range(4)],
                         ["LRU","LOW","Unison","SORT"])
        self.coverage["menu"] = {"choices":["LRU","LOW","Unison","SORT"],
            "clamped_real_setting_editor":True,"transitions_clear_notes_and_reset_records":True,
            "entering_or_leaving_SORT_stops_all_four_sequencers":True}

    def test_native_settings_serialization_preserves_sort_value(self):
        import struct
        def literal(address):
            return struct.unpack_from("<I",self.image,address-BASE)[0]
        payload_address = literal(0x080180c0)
        settings = bytes([0]*24+[3]+[0]*52)
        m = FirmwareMachine(self.image)
        m.word(literal(0x0801808c),SEQ)
        m.write(0x20000018,settings)
        m.stub(0x08006ce0,0x13579bdf,name="hardware_CRC_boundary")
        m.call(0x08017f74,stop_at=0x0801801a,check_abi=False)
        payload = m.read(payload_address,116)
        self.assertEqual(payload[0x22:0x22+77],settings)
        restored = FirmwareMachine(self.image)
        restored.write(0x20010000,payload)
        restored.write(0x20000018,b"\xa5"*77)
        restored.stub(0x08016720,0,name="display_configuration_boundary")
        restored.call(0x0801e610,0,0x20010022,stop_at=0x0801e61c,check_abi=False)
        self.assertEqual(restored.read(0x20000018,77),settings)
        self.coverage["settings_serialization"] = {"configuration_bytes":77,
            "SORT_value_preserved_by_native_save_and_restore_copy":True,
            "CRC_display_and_physical_storage_substituted_or_not_reached":True,
            "power_cycle_persistence_verified":False}


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SortedVoiceTests))
    report = {"successful":result.wasSuccessful(),"tests_run":result.testsRun,
        "image_sha256":SortedVoiceTests.report["image_sha256"],
        "coverage":SortedVoiceTests.coverage,"hardware_verified":False,"limits":__doc__.strip(),
        "failures":[{"test":str(t),"traceback":e} for t,e in result.failures+result.errors]}
    (ROOT/"analysis/voice-sorted-validation.json").write_text(json.dumps(report,indent=2)+"\n")
    raise SystemExit(not result.wasSuccessful())
