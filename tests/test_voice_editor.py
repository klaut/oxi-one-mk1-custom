"""Execute the linked editor, scan dispatcher, clipboard and storage in RAM.

Synthetic panel samples, encoder deltas and clock. OLED, physical output,
peripherals and CRC retain NativeModeFixture's offline test boundaries.
"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"),str(ROOT/"tests")]
import test_voice_pattern as storage
from build_voice_editor import build, parent, IMAGE, RECORD, EXTERNALS
from build_rhythm_space import baseline
from native_mode_qa import NativeModeFixture
from oxi_mode_patterns import crc_words
from test_domino_ui import ENCODERS, PADS
from test_domino_voice_mode import record
from test_domino_extended_edit import CLIPBOARD, PAD_EVENT, CONTROL, INDIRECT, STAGING, pad
from voice_pattern_io import legacy_copy, decode

MODES=(1,2,6)
STRIDE={1:62,2:20,6:17}
WIDTH={1:7,2:8,6:4}
COPY,PASTE=19,23

def machine(mode,seq=0,policy=3,image=None):
    m=NativeModeFixture(image or IMAGE.read_bytes(),mode,seq,policy)
    m.stub(0x08006CE0,lambda t,a:crc_words(t.read(a[0],a[1]*4)))
    m.half(m.seq+0x5e4,65535)
    m.word(0x200092c8,1000)
    return m

def put(m,row,n=0):
    if m.call(EXTERNALS['va_set_row'],m.seq,n,row,WIDTH[m.mode])!=1:
        raise AssertionError((m.mode,n,row))

def get(m,n=0):
    return m.call(EXTERNALS['va_get_row'],m.seq,n)

def turn(m,pads,index,delta):
    m.byte(ENCODERS+index,delta)
    m.frames(2,pads)

def open_page(m,col=0,row=7,frames=100):
    pads=((col,row),)
    m.frames(frames,pads)
    for _ in range(5 if m.mode==6 else 1):
        m.button(2,pads)
    return pads

def modified(m,panel,pads=(),button=None):
    m.frames(12,(),(panel,))
    m.frames(12,pads,(panel,) if button is None else (panel,button))
    m.frames(12,(),(panel,))
    m.frames(12)

def tap(m,col,row,t):
    m.word(0x200092c8,t)
    m.frames(12,((col,row),))
    m.frames(12)

class Regression(storage.VoicePatterns):
    """Re-run all storage and Custom22 output comparisons on this image."""
    @classmethod
    def setUpClass(cls):
        cls.old=baseline()
        cls.new,rec=build(parent())
        cls.fw=cls.new
        if cls.new!=IMAGE.read_bytes() or rec!=json.loads(RECORD.read_text()):
            raise AssertionError("Rebuild mismatch")
        cls.symbols={k:v&~1 for k,v in EXTERNALS.items() if k.startswith("va_")}

class Editor(unittest.TestCase):
    def test_held_step_sorted_notes_skip_click_undo_save_and_reopen(self):
        for mode in MODES:
            for seq in range(4):
                with self.subTest(mode=mode,seq=seq):
                    m=machine(mode,seq)
                    before=storage.save(m)
                    route=m.read(0x20010000,96)
                    pads=open_page(m)
                    self.assertIn("Voices 6/6" if mode==6 else "Voices 1/1",m.title())
                    self.assertEqual(m.labels(),['C3','D#3' if mode==2 else 'E3','G3',''])
                    turn(m,pads,1,3)
                    turn(m,pads,2,2)
                    self.assertIn("CV2 G2",m.title())
                    self.assertEqual(m.values(),['Auto','V3','V2',''])
                    turn(m,pads,0,2)
                    self.assertEqual(m.values()[0],"V4")
                    turn(m,pads,0,-1)
                    self.assertEqual(m.values()[0],"V1")
                    m.button(16,pads)
                    self.assertEqual(m.values(),['Auto','V3','V2',''])
                    turn(m,pads,3,7)
                    m.frames(12)
                    row=0x302 if mode==1 else 0x230
                    self.assertEqual(get(m),row)
                    after=storage.save(m)
                    self.assertEqual(legacy_copy(after),before)
                    self.assertEqual(m.read(0x20010000,96),route)
                    self.assertEqual(m.call(0x80364c8,seq),1)
                    self.assertEqual(storage.save(m),before)
                    self.assertEqual(m.call(0x8036434,seq),1)
                    self.assertEqual(storage.save(m),after)
                    t=machine(mode,seq)
                    self.assertTrue(storage.load(t,after))
                    open_page(t)
                    self.assertEqual(t.values(),['Auto','V3','V2',''])
                    t.button(2,pads)
                    self.assertEqual(t.labels()[0],"Vel")
                    t.frames(12)
                    self.assertEqual(storage.save(t),after)
                    if mode!=6:
                        t.frames(100,pads)
                        self.assertEqual(t.labels()[0],"Vel")

    def test_short_release_does_not_toggle_or_transpose(self):
        for mode in (1,2):
            for length in (79,100,145,220):
                m=machine(mode)
                before=storage.save(m)
                pads=open_page(m,frames=length)
                self.assertIn('Voices',m.title())
                turn(m,pads,2,5)
                m.frames(12)
                self.assertEqual(legacy_copy(storage.save(m)),before)
                self.assertEqual(m.call(0x80364c8,0),1)
                self.assertEqual(storage.save(m),before)

    def test_full_second_page_final_step_and_dormant_modes(self):
        for mode in MODES:
            m=machine(mode)
            if mode==1:
                for pitch in (1,2,3,5):
                    m.call(0x8040504,m.seq,0,pitch,0,stack=(1,))
            elif mode==2:
                m.byte(m.extra+0x101,5)
            else:
                m.program((0,4,7,12))
            n=31 if mode==6 else 127
            m.call(0x8049760,m.seq,0,n,0,stack=(255,1))
            if mode!=6: m.byte(0x20009345,7)
            pads=open_page(m,15,6 if mode==6 else 7)
            if mode!=6:
                self.assertIn("1/2",m.title())
                m.button(2,pads)
                self.assertIn('2/2',m.title())
            self.assertEqual(m.labels()[2 if mode==1 else 3],
                             {1:'G3',2:'D#5',6:'C4'}[mode])
            turn(m,pads,2 if mode==1 else 3,127)
            self.assertEqual(get(m,n),{1:7,2:0x80000000,6:0x4000}[mode])
            if mode==1:self.assertEqual(m.values()[3],'')
            m.frames(12)
            self.assertEqual(decode(storage.save(m))[n],get(m,n))
            for policy in (0,1,2):
                t=machine(mode,policy=policy)
                put(t,0x123)
                original=storage.save(t)
                pads=open_page(t)
                turn(t,pads,0,3)
                t.button(20,pads)
                self.assertIn('Use SORT',t.title())
                t.frames(12)
                self.assertEqual(storage.save(t),original)

    def test_split_duplicate_and_missing_routes(self):
        m=machine(1)
        m.assign([(0,0),(0,2),(0,2)],[(0,2),(0,1)])
        pads=open_page(m)
        for expected in ('No Gate','No CV','CV23 G1','Unrouted'):
            turn(m,pads,0,1)
            self.assertIn(expected,m.title())

    def test_no_chord_type_or_trigger_page_takeover(self):
        m=machine(2)
        m.byte(0x20009346,1)
        pads=open_page(m)
        self.assertNotIn('Voices',m.title())
        self.assertEqual(m.u8(m.extra+1156),0)
        m=machine(6)
        pads=((0,5),)
        m.frames(100,pads)
        for title in ('1/3','2/3','3/3','1/3'):
            self.assertIn(title,m.title())
            m.button(2,pads)
        self.assertEqual(get(m),0)
        m.frames(12)
        pads=((0,7),)
        m.frames(100,pads)
        for title in ('1/6','Repeat 2/6','Motion 3/6','Accum 4/6','AccOpts 5/6','Voices 6/6','1/6'):
            self.assertIn(title,m.title())
            m.button(2,pads)

    def test_poly_lower_insert_remove_reuse_steal_and_octave(self):
        m=machine(1)
        m.call(0x803deb4,m.seq,0)
        for pitch in (7,4):m.call(0x8040504,m.seq,0,pitch,0,stack=(1,))
        put(m,0x32)
        tap(m,0,0,1500)
        m.word(0x200092c8,2000)
        self.assertEqual(get(m),0x32)
        open_page(m)
        self.assertEqual(m.labels(),['C3','E3','G3',''])
        self.assertEqual(m.values(),['Auto','V3','V2',''])
        m.frames(12)
        tap(m,0,4,2500)
        self.assertEqual(get(m),2)
        tap(m,0,5,3000)
        self.assertEqual(get(m),2)
        m=machine(1)
        for pitch in (1,2,3,5):
            m.call(0x8040504,m.seq,0,pitch,0,stack=(1,))
        put(m,0x7654321)
        tap(m,0,6,3000)
        self.assertEqual(get(m),0x7654320)
        self.assertEqual(m.u8(m.steps+7),6)
        m=machine(1)
        put(m,0x312)
        pads=((0,7),)
        m.frames(160,pads)
        turn(m,pads,1,1)
        m.frames(12)
        self.assertEqual((m.u8(m.steps+21),get(m)),(1,0x312))
        m.call(0x803deb4,m.seq,0)
        self.assertEqual(get(m),0)

    def test_chord_inversion_shrink_expand_delete(self):
        m=machine(2)
        m.byte(m.extra+129,2)
        put(m,0x312)
        open_page(m)
        self.assertEqual(m.labels(),['G2','C3','D#3',''])
        self.assertEqual(m.values(),['V2','V1','V3',''])
        m.frames(12)
        m=machine(2)
        m.byte(m.extra+257,5)
        put(m,0x87654321)
        m.byte(0x20009346,1)
        pads=((0,7),)
        m.frames(100,pads)
        turn(m,pads,0,-1)
        self.assertEqual(get(m),0x7654321)
        turn(m,pads,0,1)
        self.assertEqual(get(m),0x7654321)
        m.frames(12)
        m.byte(0x20009346,0)
        tap(m,0,m.u8(m.steps+8),3000)
        self.assertEqual((m.u8(m.steps+8),get(m)),(255,0))
        self.assertEqual(len(storage.save(m)),2704)

    def test_domino_note_compaction_mono_replacement_and_delete(self):
        for mono in (0,1):
            m=machine(6)
            m.byte(m.extra+1,mono)
            put(m,0x312)
            pads=((0,7),)
            m.frames(160,pads)
            m.frames(12,pads+((5 if mono else 4,0),))
            m.frames(12,pads)
            self.assertEqual(m.read(m.steps+1,5),bytes((5,255,255,255,1) if mono else (0,7,255,255,2)))
            self.assertEqual(get(m),0 if mono else 0x32)
            if not mono:
                m.frames(12,pads+((5,0),))
                m.frames(12,pads)
                self.assertEqual(get(m),0x32)
            m.frames(12)
            tap(m,0,7,2500)
            self.assertEqual(get(m),0)
            self.assertFalse(m.u8(m.steps)&2)
            self.assertEqual(len(storage.save(m)),2772)

    def test_scanned_step_copy_changed_source_and_page(self):
        for mode in MODES:
            m=machine(mode)
            put(m,0x312)
            put(m,0x123,5)
            # An empty row in a Poly column selects all notes.
            row={1:1,2:0,6:7}[mode]
            modified(m,COPY,((0,row),))
            put(m,0)
            modified(m,PASTE,((5,row),))
            self.assertEqual(get(m,5),0x312)
            self.assertEqual(get(m),0)
            self.assertEqual(m.call(0x80364c8,0),1)
            self.assertEqual(get(m,5),0x123)
            self.assertEqual(m.call(0x8036434,0),1)
            self.assertEqual(get(m,5),0x312)
            put(m,0x231)
            modified(m,COPY,button=2)
            modified(m,PASTE,button=6)
            self.assertEqual((get(m,16),get(m,21)),(0x231,0x312))
            self.assertEqual(decode(storage.save(m))[21],0x312)

    def test_individual_poly_relative_paste_conflict_and_move(self):
        m=machine(1)
        put(m,0x372)
        modified(m,COPY,((0,0),))
        put(m,0)
        modified(m,PASTE,((4,3),))
        self.assertEqual(m.u8(m.steps+4*62+10),3)
        self.assertEqual(get(m,4),0x7000)
        put(m,0x371,5)
        modified(m,PASTE,((5,3),))
        self.assertEqual(get(m,5),0x371)
        self.assertEqual(m.u8(m.steps+5*62+10),3)
        modified(m,COPY,((4,3),))
        modified(m,PASTE,((6,2),))
        tap(m,4,3,3500)
        self.assertEqual((get(m,4),get(m,6)),(0,0x7000))
        self.assertEqual(m.u8(m.steps+6*62+10),2)
        self.assertEqual(decode(storage.save(m))[6],0x7000)

    def test_ties_and_edit_from_continuation(self):
        for mode in (1,2):
            m=machine(mode)
            put(m,0x213)
            m.frames(100,((0,7),))
            m.frames(12,((0,7),(3,7)))
            m.frames(12,((0,7),))
            m.frames(12)
            self.assertEqual([get(m,i) for i in range(4)],
                             [0x213,3,3,3] if mode==1 else [0x213]*4)
            m.word(0x200092c8,2000)
            pads=open_page(m,col=1)
            turn(m,pads,2,1)
            m.frames(12)
            rows=[get(m,i) for i in range(5)]
            self.assertEqual(rows,[0x214,4,4,4,0] if mode==1 else [0x413]*4+[0])
            self.assertEqual(decode(storage.save(m))[:5],rows)

    def test_clipboard_capacity_and_bounds(self):
        for mode in MODES:
            m=machine(mode)
            m.word(INDIRECT,m.seq)
            m.word(0x20006f54,PAD_EVENT)
            nbytes={1:59,2:15,6:35}[mode]
            size=min(64,3648//nbytes)
            expected=[]
            if mode==1:
                for pitch in (1,2,3,5):
                    m.call(0x8040504,m.seq,0,pitch,0,stack=(1,))
            for n in range(size):
                if n:m.call(0x8049760,m.seq,0,n,0,stack=(255,1))
                choice=n%WIDTH[mode]+1
                put(m,choice,n)
                expected.append(choice)
                m.write(STAGING,b'Z'*80)
                length=m.call(0x8049524,m.seq,STAGING,n,-1 if mode==1 else 0)
                self.assertEqual(length,nbytes)
                self.assertEqual(m.read(STAGING+length,80-length),b'Z'*(80-length))
                self.assertEqual(m.call(0x80550a4,m.seq,n,0,255,stack=(STAGING,length)),1)
            self.assertEqual(m.u32(CLIPBOARD+0x150),size)
            self.assertEqual(m.u32(CLIPBOARD+8),3648-size*nbytes)
            self.assertEqual(m.call(0x80550a4,m.seq,0,0,255,stack=(STAGING,length)),0)
            for n in range(size):put(m,0,n)
            pad(m,0)
            if mode!=6:m.byte(0x20006f51,0)
            m.call(0x804e61c,0,CONTROL,1,0,stack=(INDIRECT,),instruction_limit=2000000)
            self.assertEqual([get(m,n) for n in range(size)],expected)
            self.assertEqual(decode(storage.save(m))[:size],expected)
            last=63 if mode==6 else 127
            pad(m,63 if mode==6 else 15)
            if mode!=6:
                m.byte(0x20009345,7)
                m.byte(0x20006f51,0)
            guard=m.read(m.extra+1200,16)
            m.call(0x804e61c,0,CONTROL,1,0,stack=(INDIRECT,),instruction_limit=2000000)
            self.assertEqual(get(m,last),expected[0])
            self.assertEqual(m.read(m.extra+1200,16),guard)
            self.assertEqual([get(m,n) for n in range(min(last,size))],expected[:last])

    def test_native_copy_shift_wrap_transpose_duplicate_and_guards(self):
        for mode in MODES:
            for seq in range(4):
                m=machine(mode,seq)
                lane=int(mode==6)
                lo,hi=14,17
                m.byte(m.seq+0xed+lane,lo)
                m.byte(m.seq+0xf5+lane,hi)
                for i in range(4):
                    n=lo+i
                    m.call(0x8049760,m.seq,0,n,0,stack=(255,1))
                    p=m.steps+n*STRIDE[mode]
                    m.byte(p+{1:7,2:8,6:1}[mode],i+1)
                    if mode==6:
                        m.byte(p,2|(i&1))
                        m.byte(p+8,i+11)
                        m.byte(m.steps+0x440+n*16,i+2)
                        m.byte(m.steps+0x441+n*16,i+3)
                    put(m,i+1,n)
                guard=m.read(m.extra+1200,12)
                for direction,expected in ((0,[2,3,4,1]),(3,[1,2,3,4])):
                    m.call(0x8049cf4,m.seq,direction,254)
                    self.assertEqual([get(m,n) for n in range(lo,hi+1)],expected)
                    for i,v in enumerate(expected):
                        n=lo+i
                        p=m.steps+n*STRIDE[mode]
                        self.assertEqual(m.u8(p+{1:7,2:8,6:1}[mode]),v)
                        if mode==6:
                            self.assertEqual((m.u8(p),m.u8(p+8)),(2|(i&1),i+11))
                            self.assertEqual(m.read(m.steps+0x440+n*16,2),bytes([v+1,i+3]))
                m.call(0x804a9dc,m.seq,0)
                self.assertEqual(m.u8(m.seq+0xf5+lane),21)
                self.assertEqual([get(m,n) for n in range(18,22)],[1,2,3,4])
                if mode!=6:
                    for direction in (1,2):
                        m.call(0x8049cf4,m.seq,direction,254)
                        self.assertEqual([get(m,n) for n in range(14,22)],[1,2,3,4]*2)
                before=m.sequencer_state()
                limit=64 if mode==6 else 128
                for src,dst in ((-1,0),(0,-1),(limit,0),(0,limit)):
                    m.call(0x8049760,m.seq,src,dst,0,stack=(255,1))
                self.assertEqual(before,m.sequencer_state())
                self.assertEqual(m.read(m.extra+1200,12),guard)
                self.assertTrue(storage.save(m))

    def test_sequence_copy_and_chord_to_poly_warning(self):
        # Same boundaries as benchmark_domino_parity.complete_matriceal_copy.
        for src,dst in ((1,1),(2,2),(6,6),(2,1)):
            m=machine(src)
            put(m,0x312)
            if src==6:m.byte(m.steps+1,9)
            m.select(1)
            m.initialize_mode(dst)
            put(m,0x123)
            for address in (0x8047bc8,0x804b514,0x804c344,0x8047ab0,0x8031044):
                m.stub(address)
            messages=[]
            m.stub(0x8022614,lambda t,a:messages.append(t.cstring(a[2])))
            m.call(0x80337a0,m.seq,0x10001860,instruction_limit=2000000)
            self.assertEqual(get(m),0x312 if src==dst else 0)
            if dst==6:self.assertEqual(m.u8(m.steps+1),9)
            if dst!=src:
                self.assertIn("Cross-mode Auto",messages)
                self.assertEqual(m.u8(m.steps+61),3)
            m.select(0)
            self.assertEqual(get(m),0x312)

    def test_domino_keyboard_capture_and_pitch_change(self):
        m=machine(6)
        put(m,0x312)
        notes=((7,0),(0,0),(3,0))
        m.frames(20,notes)
        m.frames(14,notes+((0,7),))
        m.frames(12,notes)
        m.frames(12)
        self.assertEqual(m.read(m.steps+1,5),bytes((7,3,0,255,3)))
        self.assertEqual(get(m),0x203)
        m.word(0x200092c8,2500)
        pads=((0,7),)
        m.frames(160,pads)
        turn(m,pads,1,1)
        m.frames(12)
        self.assertEqual(m.read(m.steps+1,3),bytes((8,4,1)))
        self.assertEqual(get(m),0x203)

    def test_domino_copy_one_pitch_merge_move_and_undo(self):
        for k in range(4):
            m=machine(6)
            m.program((0,4,7,10))
            put(m,0x4321)
            pads=open_page(m)
            for buttons in ((COPY,),(COPY,16+4*k),(COPY,),()):
                m.frames(12,pads,buttons)
            m.frames(12)
            self.assertEqual(get(m),0x4321)
            # Remove just the captured note from the source via the keyboard.
            pitch=(0,4,7,10)[k]
            m.frames(165,pads)
            m.frames(12,pads+((pitch,0),))
            m.frames(12,pads)
            m.frames(12)
            self.assertEqual(m.u8(m.steps+5),3)
            self.assertNotIn(pitch,m.read(m.steps+1,3))
            self.assertEqual(get(m),sum(v<<(i*4) for i,v in enumerate(
                [v for v in (1,2,3,4) if v!=k+1])))
            target=m.steps+17
            m.write(target,record((2,)))
            put(m,0,1)
            saved=m.read(target,17)
            modified(m,PASTE,((1,7),))
            self.assertEqual(m.read(target+1,5),bytes((2,pitch,255,255,2)))
            self.assertEqual(m.read(target+6,11),saved[6:])
            self.assertEqual(get(m,1),(k+1)<<4)
            self.assertEqual(m.call(0x80364c8,0),1)
            self.assertEqual(m.read(target,17),saved)
            self.assertEqual(get(m,1),0)
            self.assertEqual(m.call(0x8036434,0),1)
            self.assertEqual(get(m,1),(k+1)<<4)
            original=storage.save(m)
            modified(m,PASTE,((1,7),))
            modified(m,PASTE,((2,7),))
            self.assertEqual(storage.save(m),original)

    def test_automatic_poly_seventh_regression(self):
        from probe_poly_seventh import exercise
        for seq in range(4):
            self.assertEqual(exercise(baseline(),seq,NativeModeFixture),
                             exercise(IMAGE.read_bytes(),seq,NativeModeFixture))


if __name__=="__main__":
    unittest.main(verbosity=2)
