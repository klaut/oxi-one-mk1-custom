"""Execute the linked MkI image against supplied clocks and panel scans.

The sequencer, indexed CV math, gate state, output worker and release
handlers run in Thumb. MIDI sends and peripheral transfers are observed
at software boundaries. No device, flash, hardware timer or analogue I/O.
"""
import json
from itertools import product, permutations
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"), str(ROOT/"tests")]
import test_voice_editor as editor
from test_voice_editor import MODES, get, put, open_page, turn, record
from test_voice_pattern import load, save
from build_voice_playback import IMAGE, RECORD, build, parent
from build_rhythm_space import baseline
from emulate_domino import MAP

SWAP = {1:0x302, 2:0x230, 6:0x230}
LANES = {1:0x08037540, 2:0x08037C58}
NONE = [None]*8


def machine(mode, row=0, seq=0, policy=3, image=None):
    m = editor.machine(mode, seq, policy, image or IMAGE.read_bytes())
    if row:
        put(m, row)
    return m


def notes(m, side="cv"):
    state = m.snapshot()
    return [p if a else None for p,a in zip(state[side+"_notes"], state[side+"_active"])]


def midi(m):
    return [e for e in m.semantic_trace() if e[0].startswith("midi")]


def on(m,pitch):
    m.call(0x08019528, m.seq, pitch, 98, 50, stack=(0,254 if m.mode==6 else 255))


def off(m,pitch):
    m.call(0x08018FB8, m.seq, pitch, 254 if m.mode==6 else 255, 50)


def live(m,pitch):
    if pitch>0:
        m.call(0x0802AB18, m.seq, pitch, 96, 255, stack=(255,0,0,0))
    else:
        m.call(0x0802A534, m.seq, -pitch, 255, 255, stack=(0,0))


def enter(m):
    m.button(25)
    m.arm_first_clock()


def sequence(m, pitch, lane, velocity=80, length=50, glide=0):
    # A single already-approved sequenced attack, without a MIDI send.
    m.call(SYMBOLS["vp_sequence"],m.seq,pitch,velocity,length,stack=(glide,lane))


SYMBOLS = {k:int(v,16)&~1 for k,v in json.loads(RECORD.read_text())["symbols"].items()}


class EditorRegression(editor.Editor):
    @classmethod
    def setUpClass(cls):
        swap = patch.object(editor, "IMAGE", IMAGE)
        swap.start()
        cls.addClassCleanup(swap.stop)


class Regression(editor.Regression):
    @classmethod
    def setUpClass(cls):
        cls.old = baseline()
        cls.new, rec = build(parent())
        cls.fw = cls.new
        if cls.new!=IMAGE.read_bytes() or rec!=json.loads(RECORD.read_text()):
            raise AssertionError("Rebuild mismatch")
        cls.symbols = {k:v&~1 for k,v in editor.EXTERNALS.items() if k.startswith("va_")}

    def test_ram_guards_and_dormant_playback(self):
        # Supersede the editor-only expectation that SORT ignores manual
        # notes. Keep the guard checks and compare dormant policies instead.
        for mode in range(7):
            m = self.machine(mode)
            m.write(m.extra+524,b"L"*116+b"Z"*516+b"R"*16)
            m.initialize_mode(mode)
            m.start()
            m.output_ticks(16)
            m.button(21)
            m.output_ticks()
            self.assertEqual(m.read(m.extra+524,648),b"L"*116+b"Z"*516+b"R"*16)
            if mode not in MODES:
                continue
            self.assertTrue(self.put(m,0,0x231))
            blob = save(m)
            self.assertTrue(load(m,blob))
            m.start()
            m.output_ticks(8)
            m.button(21)
            m.output_ticks()
            self.assertEqual(m.read(m.extra+524,4),b"L"*4)
            self.assertEqual(m.read(m.extra+624,16),b"L"*16)
            self.assertEqual(m.read(m.extra+1156,16),b"R"*16)
            self.assertEqual(get(m),0x231)
            for seq,policy in product(range(4), range(3)):
                a=machine(mode,seq=seq,policy=policy,image=self.old)
                b=machine(mode,0x231,seq,policy)
                for t in (a,b):
                    t.start()
                    t.output_ticks(16)
                self.assertEqual((a.semantic_trace(),a.output_state()),(b.semantic_trace(),b.output_state()))
                for t in (a,b):
                    t.button(21)
                    t.output_ticks()
                    self.assertTrue(t.quiet())
                self.assertEqual(get(b),0x231)


class Playback(unittest.TestCase):
    def check(self,m,expected):
        expected=list(expected)+NONE[len(expected):]
        for side in ("cv","gate"):
            self.assertEqual(notes(m,side),expected,(m.mode,side,m.sequence))
        self.assertEqual(m.snapshot()["gate_shadow"],
                         sum(1<<i for i,p in enumerate(expected) if p is not None))

    def stop(self,m):
        m.button(21)
        m.output_ticks()
        self.assertTrue(m.quiet(),m.snapshot())
        self.assertEqual(m.u32(m.extra+528),0)
        m.trace.clear()
        m.tick(9001)
        m.output_ticks(16)
        self.assertFalse(midi(m))
        self.assertTrue(m.quiet())

    def test_build_guards(self):
        fw=parent()
        for offset in (0,0x08037782-0x08004000,len(fw)-1):
            b=bytearray(fw)
            b[offset]^=1
            with self.assertRaises(ValueError):
                build(bytes(b))

    def test_scanned_knobs_pattern_reload_native_play_and_midi(self):
        for mode,seq in product(MODES,range(4)):
            m=machine(mode,seq=seq)
            pads=open_page(m)
            turn(m,pads,1,3)
            turn(m,pads,2,2)
            m.frames(12)
            self.assertEqual(get(m),SWAP[mode])
            blob=save(m)
            t=machine(mode,seq=seq)
            self.assertTrue(load(t,blob))
            orig=machine(mode,seq=seq,image=baseline())
            for x in (orig,t):
                x.start()
                x.output_ticks(8)
            third=63 if mode==2 else 64
            self.check(t,[60,67,third])
            self.assertEqual(t.gate_transfers[-1],7)
            self.assertEqual(midi(t),midi(orig))
            for x in (orig,t):
                x.tick(1501)
                x.output_ticks()
            self.assertEqual(midi(t),midi(orig))
            self.assertTrue(t.quiet())
            self.stop(t)

    def test_full_poly_chord_domino_all_sequencers(self):
        for mode,seq in product(MODES,range(4)):
            m=machine(mode,seq=seq)
            if mode==1:
                for note in (1,2,3,5):
                    m.call(0x08040504,m.seq,0,note,0,stack=(1,))
                put(m,0x1234567)
                expected=[65,63,62,61,64,60,67]
            elif mode==2:
                m.byte(m.extra+257,5)
                put(m,0x12345678)
                expected=[87,84,79,75,72,67,63,60]
            else:
                m.program((0,4,7,11))
                put(m,0x1234)
                expected=[71,67,64,60]
            m.start()
            m.output_ticks(8)
            self.check(m,expected)
            self.stop(m)

    def test_chord_inversion_and_poly_storage_identity(self):
        m=machine(2,0x312)
        m.byte(m.extra+129,2)
        m.start()
        self.check(m,[60,55,63])
        self.stop(m)
        m=machine(1,0x302)
        m.call(0x08040504,m.seq,0,-2,0,stack=(1,))
        self.assertEqual(get(m),0x302)
        m.start()
        self.check(m,[58,67,64,60])
        self.stop(m)

    def test_simultaneous_reservations_then_delayed_attack(self):
        # G, C, E in storage order. C wants V1, E wants V3.
        for order in permutations(range(3)):
            m=machine(1,0x310)
            m.byte(m.seq+0x106,0)
            for i in order:
                sequence(m,[67,60,64][i],i)
            self.check(m,[60,67,64])
            m.output_ticks(8)
            held=m.read(0x10000000+108,108)
            off(m,60)
            self.assertEqual(m.read(0x10000000+108,108),held)
            self.check(m,[None,67,64])
        m=machine(1,0x310)
        m.byte(m.seq+0x106,0)
        sequence(m,67,0)
        m.output_ticks(8)
        held=m.read(0x10000000,108)
        sequence(m,60,1)
        self.check(m,[67])
        self.assertEqual(m.read(0x10000000,108),held)
        off(m,67)
        self.check(m,[60])

    def test_all_three_note_choices_and_arrival_orders(self):
        # Exhaust the legal rows for V1..V4 plus Auto on this three-note
        # fixture. Derive expected outputs independently of the firmware.
        for mode in (1,2):
            m=machine(mode)
            m.byte(m.seq+0x106,0)
            pitches=[67,60,64] if mode==1 else [60,63,67]
            if mode==2:
                m.call(0x080457cc,m.seq,0)
            cases=0
            for row in product(range(5),repeat=3):
                chosen=[v for v in row if v]
                if len(set(chosen))!=len(chosen):
                    continue
                put(m,sum(v<<(4*i) for i,v in enumerate(row)))
                expected=NONE.copy()
                for v,p in zip(row,pitches):
                    if v:
                        expected[v-1]=p
                for p in sorted(p for v,p in zip(row,pitches) if not v):
                    expected[expected.index(None)]=p
                for order in permutations(range(3)):
                    for lane in order:
                        sequence(m,pitches[lane],lane)
                    self.check(m,expected)
                    m.output_ticks(8)
                    for lane in order:
                        off(m,pitches[lane])
                    self.check(m,[])
                    cases+=1
            self.assertEqual(cases,438)

    def test_arpeggio_source_after_sort_and_octave(self):
        for mode,idx in product((1,2),range(3)):
            a=machine(mode,image=baseline())
            m=machine(mode,0x123)
            for t in (a,m):
                t.byte(t.seq+0xe5,0)
                t.byte(t.seq+0x106,1)
                if mode==2:
                    t.call(0x080457cc,t.seq,0)
                t.byte(t.seq+0x5e8,1)
                t.byte(t.seq+0x634,50)
                t.word(t.seq+0x624,1000)
                t.word(t.seq+0x628,1)
                t.byte(t.seq+0x261,1)
                def index(f,args):
                    f.byte(f.seq+0x60d,1)
                    return idx
                t.stub(0x08046ed8,index)
                t.call(LANES[mode],t.seq,1)
            self.assertEqual(midi(m),midi(a))
            expected=NONE.copy()
            expected[([1,0,2] if mode==1 else [2,1,0])[idx]]=[72,75,79][idx]
            self.check(m,expected)
            m.call(0x08038ee4,m.seq)
            m.output_ticks()
            self.assertTrue(m.quiet())

    def test_rejected_attacks_never_reserve(self):
        for mode in MODES:
            m=machine(mode,1)
            enter(m)
            if mode==1:
                m.stub(0x08037500,lambda t,a:int(a[1]==67))
            elif mode==2:
                draws=iter([100,0,0])
                m.stub(0x08055a6c,lambda t,a:next(draws,0))
            else:
                m.stub(0x08036b98,lambda t,a:int(a[3]!=1))
            m.tick(1000)
            self.check(m,{1:[60,64],2:[63,67],6:[]}[mode])
            self.stop(m)

    def test_live_handlers_wait_and_expiry(self):
        for mode,early in product(MODES,(False,True)):
            m=machine(mode,1)
            enter(m)
            live(m,55)
            m.output_ticks(8)
            held=notes(m)
            m.tick(1000)
            m.output_ticks(8)
            self.assertEqual(notes(m)[0],held[0])
            open_page(m)
            self.assertIn("V1 busy",m.title())
            m.frames(12)
            if early:
                live(m,-55)
                self.assertEqual(notes(m)[0],67 if mode==1 else 60)
            m.tick(1501)
            m.output_ticks()
            if not early:
                m.trace.clear()
                live(m,-55)
                self.assertFalse([e for e in m.trace if e[:2]==("gate",1)])
            self.stop(m)

    def test_explicit_wait_priority_attributes_limit_and_stale_off(self):
        m=machine(1,0x300)
        m.assign([(0,i) for i in range(3)])
        m.byte(m.seq+0x106,0)
        for p in (60,64,67):
            on(m,p)
        m.output_ticks(8)
        sequence(m,69,2,96,41,29)
        on(m,50)
        on(m,70)
        on(m,72)
        on(m,74)
        on(m,49)  # ninth distinct pitch
        sequence(m,60,2)  # conflicting assignment cannot move C
        self.check(m,[60,64,67])
        off(m,67)
        self.check(m,[60,64,69])
        self.assertEqual(m.read(0x10000000+216+20,2),bytes((29,96)))
        off(m,67)
        self.check(m,[60,64,69])
        off(m,60)
        self.check(m,[50,64,69])
        m.call(0x08038ee4,m.seq)
        m.output_ticks()
        self.assertTrue(m.quiet())

    def test_simultaneous_deadlines_do_not_pulse_waiters(self):
        for mode in MODES:
            m=machine(mode,1)
            m.assign([(0,0),(0,1)])
            m.start()
            m.output_ticks(8)
            m.trace.clear()
            m.tick(1501)
            self.assertFalse([e for e in m.trace if e[:2]==("gate",1)])
            m.output_ticks()
            self.assertTrue(m.quiet())

    def test_split_duplicate_sparse_velocity_inversion_and_all(self):
        for mode in MODES:
            m=machine(mode,SWAP[mode])
            m.assign([(0,2),(0,0),(0,2)],[(0,1),(0,0),(0,85),(0,2)])
            m.byte(MAP+72,1)
            m.byte(MAP+56+3,2)
            m.byte(MAP+72+3,80)
            m.call(0x08019e2c)
            m.start()
            m.output_ticks(8)
            third=63 if mode==2 else 64
            self.assertEqual(notes(m)[:3],[third,60,third])
            self.assertEqual(notes(m,"gate")[:4],[67,60,60,third])
            self.assertEqual(m.snapshot()["gate_shadow"],6)
            off(m,60)
            self.assertEqual(notes(m,"gate")[2],third)
            m.button(21)
            m.output_ticks()
            self.assertFalse(any(m.snapshot()["cv_active"]+m.snapshot()["gate_active"]))
            self.assertEqual(m.snapshot()["gate_shadow"],1)

    def test_unrouted_manual_does_not_fall_back(self):
        for mode in MODES:
            m=machine(mode,4)
            m.assign([(0,0),(0,1),(0,2)])
            m.start()
            self.check(m,[60,64] if mode==1 else [63 if mode==2 else 64,67])
            self.assertEqual(len(midi(m)),3)
            self.stop(m)

    def test_all_only_velocity_gate_includes_auto_notes(self):
        for mode in MODES:
            m=machine(mode,SWAP[mode])
            m.assign([],[(0,85)])
            m.byte(MAP+56,2)
            m.byte(MAP+72,64)
            m.call(0x08019e2c)
            m.start()
            m.output_ticks(8)
            self.assertEqual(notes(m),NONE)
            self.assertEqual(notes(m,"gate")[0],60)
            self.assertEqual(m.snapshot()["gate_shadow"],1)
            off(m,60)
            self.assertEqual(notes(m,"gate")[0],63 if mode==2 else 64)
            self.stop(m)

    def test_four_concurrent_sequences_with_shared_pitches(self):
        m=machine(1)
        modes=[1,2,6,1]
        for i,mode in enumerate(modes):
            m.select(i)
            m.initialize_mode(mode)
            if mode==1:
                m.call(0x0803deb4,m.seq,0)
                for pitch in (0,4):
                    m.call(0x08040504,m.seq,0,pitch,0,stack=(1,))
            elif mode==6:
                m.program((0,4))
            put(m,0x12)
        m.assign([(i,v) for i in range(4) for v in range(2)])
        m.button(25)
        for i,mode in enumerate(modes):
            m.select(i)
            m.mode=mode
            m.arm_first_clock()
        m.tick(1000)
        m.output_ticks(8)
        expected=[64,60,63,60,64,60,64,60]
        self.check(m,expected)
        for i in (1,3,2):
            m.select(i)
            m.call(0x08038ee4,m.seq)
            m.output_ticks(8)
            expected[2*i:2*i+2]=[None,None]
            self.check(m,expected)
        self.stop(m)

    def test_setting_transition_releases_and_restores_program(self):
        for mode in MODES:
            m=machine(mode,SWAP[mode])
            m.start()
            m.output_ticks(8)
            m.byte(0x20006e48,3)
            m.byte(0x20006e4b,24)
            m.call(0x08016488,-3,128)
            m.output_ticks()
            self.assertTrue(m.quiet())
            self.assertEqual(m.u8(0x20000030),0)
            self.assertEqual(get(m),SWAP[mode])
            m.byte(0x20006e48,0)
            m.call(0x08016488,3,128)
            m.button(21)
            m.start()
            self.check(m,[60,67,63 if mode==2 else 64])
            self.stop(m)

    def test_scanned_reassignment_cancels_wait_without_moving_other_voices(self):
        for mode,column in product(MODES,(0,8)):
            m=machine(mode,1)
            enter(m)
            on(m,55)
            m.output_ticks(8)
            m.tick(1000)
            m.output_ticks(8)
            before=notes(m)
            m.assignment_scan(column,6)
            self.assertEqual(notes(m)[1:],before[1:])
            self.assertEqual(notes(m,"gate")[1:],before[1:])
            self.assertIsNone(notes(m,"gate" if column else "cv")[0])
            m.trace.clear()
            off(m,55)
            self.assertFalse([e for e in m.trace if e[:2]==("gate",1)])
            self.stop(m)

    def test_stop_mute_load_and_reset_with_waiting_note(self):
        for mode,action in product(MODES,("stop","mute","flag","legacy","assigned","reset","mode")):
            m=machine(mode,1)
            blob=save(m) if action=="assigned" else save(machine(mode))
            enter(m)
            on(m,55)
            m.output_ticks(8)
            m.tick(1000)
            m.output_ticks(8)
            m.trace.clear()
            if action=="stop":
                self.stop(m)
            elif action=="mute":
                m.call(0x08047bc8,m.seq,0)
            elif action=="flag":
                m.byte(m.seq+0x2d6,1)
                m.tick(1010)
            elif action in ("legacy","assigned"):
                self.assertTrue(load(m,blob))
            else:
                if action=="mode":
                    m.byte(m.seq+1,0)
                m.call(0x0804bc54,m.seq,1)
            m.output_ticks()
            self.assertFalse([e for e in m.trace if e[:2]==("gate",1)],(mode,action))
            self.assertTrue(m.quiet(),(mode,action,m.snapshot()))
            self.assertEqual(m.u32(m.extra+528),0)

    def test_domino_transposed_repeats_and_trigger_advance(self):
        for seq in range(4):
            m=machine(6,seq=seq)
            m.program((0,4,7,11),note_repeats=4)
            put(m,0x1234)
            m.start()
            self.check(m,[71,67,64,60])
            m.byte(m.seq+0x2e2,2)
            for when in (1126,1251,1376,1501,1626,1751,1876):
                m.tick(when)
                m.output_ticks(8)
                self.check(m,[71,67,64,62] if when%250==1 else [])
            self.stop(m)
            m=machine(6,seq=seq)
            m.program((0,4,7,11),trigger_repeats=3)
            for n,row in enumerate((0x1234,0x2341,0x3412)):
                put(m,row,n)
            m.start()
            for when,expected in [(1334,[60,71,67,64]),(1367,[60,71,67,64]),(1667,[64,60,71,67])]:
                m.tick(when)
                m.output_ticks(8)
                self.check(m,expected)
            self.stop(m)

    def test_domino_accum_moves_the_repeated_root_on_v4(self):
        a=machine(6,image=baseline())
        b=machine(6)
        for t in (a,b):
            t.program((0,4,7,11),note_repeats=4)
            t.write(t.steps+0x446,bytes([1,0,0,7,249,0,0,0,0]))
        put(b,0x1234)
        for t in (a,b):
            t.start()
        self.check(b,[72,68,65,61])
        for when in (1126,1251,1376,1501,1626,1751,1876):
            for t in (a,b):
                t.tick(when)
                t.output_ticks(8)
            self.assertEqual(midi(a),midi(b))
            self.check(b,[72,68,65,61+(when-1000)//250] if when%250==1 else [])
        self.stop(b)

    def test_domino_leg_shared_tie_and_replacement(self):
        for initial in (0,0x123):
            m=machine(6,initial)
            m.byte(m.steps+7,101)
            m.write(m.steps+17,record((4,5,7)))
            put(m,0x301 if initial else 0x103,1)
            m.start()
            m.output_ticks(8)
            before=notes(m)
            m.byte(m.seq+0x107,1)
            m.byte(m.seq+0xe6,0)
            m.trace.clear()
            m.call(0x0800f598,m.seq,2000)
            self.check(m,[67,64,65] if initial else [65,64,67])
            self.assertEqual(midi(m),[("midi_on",0,65,75,2),("midi_off",0,60,2)])
            self.assertEqual([e[2] for e in m.trace if e[0]=="gate"],[before.index(60)])
            self.stop(m)
        m=machine(6,0x123)
        m.byte(m.steps+7,100)
        put(m,0x321,1)
        m.start()
        m.output_ticks(8)
        m.byte(m.seq+0x107,1)
        m.byte(m.seq+0xe6,0)
        m.trace.clear()
        m.call(0x0800f598,m.seq,2000)
        self.assertEqual(m.trace,[])
        self.check(m,[67,64,60])
        self.stop(m)

    def test_tied_poly_chord_and_edit_next_attack(self):
        for mode in (1,2):
            m=machine(mode,0x213)
            m.frames(100,((0,7),))
            m.frames(12,((0,7),(3,7)))
            m.frames(12,((0,7),))
            m.frames(12)
            m.start()
            m.output_ticks(8)
            before=notes(m)
            put(m,0x321)
            m.tick(1501)
            m.output_ticks(8)
            self.check(m,[None,None,67] if mode==1 else before)
            self.stop(m)


if __name__=="__main__":
    unittest.main(verbosity=2)
