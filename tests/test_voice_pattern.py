"""Offline pattern/undo/project acceptance. No device imports or persistent writes."""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"tools"), str(ROOT/"tests")]
from build_voice_pattern import build, parent, IMAGE, RECORD, sha
from build_rhythm_space import baseline
import test_rhythm_space
from oxi_mode_patterns import make_pattern, prepare_receiver, FORMATS, crc_words
from probe_playback_transitions import SERIALIZED as BUF
from voice_pattern_io import decode, legacy_copy, export_project, project_slots, SPECS, CHUNK

ENTRY = 0x080340A8
EXPECTED = {1:8148, 2:3224, 6:2908}


def save(m, op=0, fill=0):
    m.write(BUF-16,b"A"*16+bytes([fill])*8192+b"B"*16)
    n = 4*m.call(ENTRY,m.seq,m.steps,BUF,op,instruction_limit=2_000_000)
    if not 0<n<=8192 or m.read(BUF-16,16)!=b"A"*16 or m.read(BUF+8192,16)!=b"B"*16:
        raise AssertionError("Save outside slot or invalid return")
    if m.read(BUF+n,8192-n)!=bytes([fill])*(8192-n):
        raise AssertionError("Modified end of slot")
    return m.read(BUF,n)


def load(m, blob, op=4):
    slot = blob.ljust(8192,b"\xff")
    m.write(BUF,slot)
    rc = m.call(ENTRY,m.seq,BUF,m.steps,op,instruction_limit=2_000_000)
    if m.read(BUF,8192)!=slot:
        raise AssertionError("Load modified source")
    return rc


def recalc(b):
    return bytes(b[:-4])+crc_words(b[:-4]).to_bytes(4,"little")


class VoicePatterns(unittest.TestCase):
    # Repeat the same 112 playback/Stop comparisons on this candidate.
    test_playback_and_stop = test_rhythm_space.RhythmSpaceTests.test_playback_and_stop

    @classmethod
    def setUpClass(cls):
        cls.old = baseline()
        cls.fw,record = build(parent())
        cls.new = cls.fw
        if cls.fw!=IMAGE.read_bytes() or record!=json.loads(RECORD.read_text()):
            raise AssertionError("Rebuild mismatch")
        cls.symbols = {k:int(v,16)&~1 for k,v in record["symbols"].items()}

    def machine(self, mode, seq=0):
        return prepare_receiver(self.fw,mode,seq,3)

    def put(self,m,step,row,count=3):
        return m.call(self.symbols["va_set_row"],m.seq,step,row,count)

    def get(self,m,step):
        return m.call(self.symbols["va_get_row"],m.seq,step)

    def dense(self,mode,seq=0):
        m = self.machine(mode,seq)
        _,steps,width,_ = SPECS[mode]
        if mode==6:
            m.program((0,4,7,12),note_repeats=3,trigger_repeats=4)
            m.write(m.extra+0x10,bytes((1,9,249)))
        for i in range(steps):
            if mode==1:
                m.call(0x0803DEB4,m.seq,i)
                for note in range(7):
                    self.assertEqual(m.call(0x08040504,m.seq,i,note,0,stack=(1,)),note)
            elif mode==2:
                m.byte(m.steps+20*i+8,i%7)
                m.call(0x0804441C,m.seq,i)
        original = save(m)
        rows = []
        for i in range(steps):
            # Exercise every nibble, including high Chord positions, in storage.
            row = sum((1+(j+i)%width) << (4*j) for j in range(width))
            self.assertTrue(self.put(m,i,row,width))
            rows.append(row)
        return m,rows,original

    def test_all_auto_and_existing_patterns(self):
        for mode in range(7):
            for seq in range(4):
                old,ref = make_pattern(mode,seq,self.old)
                new,m = make_pattern(mode,seq,self.fw)
                self.assertEqual(old,new)
                for op in (0,1):
                    for fill in (0,255):
                        self.assertEqual(save(m,op,fill),save(ref,op,fill))
                if mode not in SPECS:
                    self.assertFalse(self.put(m,0,1))
                    continue
                self.assertTrue(self.put(m,0,0x231))
                self.assertTrue(self.put(m,0,0))
                self.assertEqual(save(m),old)
                for op in range(2,7):
                    self.assertTrue(self.put(m,0,0x312))
                    self.assertTrue(load(m,old,op))
                    self.assertEqual(self.get(m,0),0)
                    self.assertEqual(save(m),old)

    def test_full_patterns_and_recall(self):
        for mode in SPECS:
            for seq in range(4):
                m,rows,original = self.dense(mode,seq)
                blob = save(m)
                self.assertEqual(len(blob),EXPECTED[mode])
                self.assertEqual(decode(blob),rows)
                self.assertEqual(legacy_copy(blob),original)
                self.assertEqual(save(m,1,255),blob)
                for op in range(2,7):
                    with self.subTest(mode=mode,seq=seq,op=op):
                        t = self.machine(mode,seq)
                        self.assertEqual(load(t,blob,op),int.from_bytes(blob[2:4],"little"))
                        self.assertEqual([self.get(t,i) for i in range(len(rows))],rows)
                        self.assertEqual(save(t),blob)
                        self.assertTrue(load(t,original))
                        self.assertFalse(any(self.get(t,i) for i in range(len(rows))))
                        self.assertEqual(save(t),original)
                ref = prepare_receiver(self.old,mode,seq)
                self.assertTrue(load(ref,legacy_copy(blob)))
                self.assertEqual(save(ref),original)

    def test_sparse_mixed_steps_and_switches(self):
        for mode in SPECS:
            m = self.machine(mode,1)
            self.assertTrue(self.put(m,0,0x230))
            self.assertTrue(self.put(m,3,0x102))
            for pos,new,n in [(0,0x223,3),(0,0x9,3),(0,0x123,2),(0,1,9),
                              (SPECS[mode][1],1,3),(0xffffffff,1,3)]:
                self.assertFalse(self.put(m,pos,new,n))
            self.assertEqual(self.get(m,0),0x230)
            if mode in (1,6):
                self.assertFalse(self.put(m,0,0x1000,4))
            if mode in (1,2):
                self.assertFalse(self.put(m,127,1))
            blob = save(m)
            for prior in range(7):
                t = self.machine(prior,1)
                self.assertTrue(load(t,blob,2))
                self.assertEqual(t.u8(t.seq+1),mode)
                self.assertEqual([self.get(t,i) for i in range(4)],[0x230,0,0,0x102])
                self.assertEqual(decode(save(t)),decode(blob))
                t.call(0x0804BC54,t.seq,1)
                self.assertEqual(self.get(t,0),0)
            m.write(BUF,blob.ljust(8192,b"X"))
            self.assertEqual(m.call(ENTRY,m.seq,BUF,BUF+8192,7),8192)
            self.assertEqual(m.read(BUF,8192),m.read(BUF+8192,8192))
            self.assertEqual(self.get(m,0),0x230)

    def test_native_staging_buffer_and_legacy_domino(self):
        slot = 0x20007070
        for mode in SPECS:
            m,rows,_ = self.dense(mode)
            m.write(slot,b"\xff"*8192)
            words = m.call(ENTRY,m.seq,m.steps,slot,0,instruction_limit=2_000_000)
            self.assertEqual(4*words,EXPECTED[mode])
            self.assertEqual(decode(m.read(slot,4*words)),rows)
            t = self.machine(0)
            t.write(slot,m.read(slot,8192))
            self.assertTrue(t.call(ENTRY,t.seq,slot,t.steps,2,instruction_limit=2_000_000))
            self.assertEqual(decode(save(t)),rows)
        # Reconstruct the stock v9 Domino prefix without the Custom22 DEX1
        # block, including the old version, length, alignment and checksum.
        old = bytearray(make_pattern(6,0,self.old)[0][:0x6c7])
        old[1:4] = bytes((9,0xc7,6))
        old[0x545] = 0
        old = recalc(old + bytes(5))
        self.assertTrue(load(t,old))
        self.assertFalse(any(decode(save(t))))

    def test_reject_before_state_change(self):
        for mode in SPECS:
            m = self.machine(mode)
            self.assertTrue(self.put(m,0,0x231))
            blob = save(m)
            base = FORMATS[mode][1]
            changes = [(0,3),(1,254),(1,FORMATS[mode][0]),(2,0),(3,255),
                       (base,0),(base+4,3),(base+5,0),(base+6,55),(base+7,6)]
            if mode==6:
                changes += [(0x6c7,0),(0x6ce,2),(9,1)]
            if mode==2:
                changes += [(4,255)]
            if mode==1:
                changes += [(5,255)]
            bad = []
            for addr,value in changes:
                x = bytearray(blob)
                x[addr] = value
                bad.append(recalc(x))
            for v in ((0x1ffff,130922) if mode==1 else (0x11,0x09)):
                x = bytearray(blob)
                x[base+8:base+11] = v.to_bytes(3,"little")
                bad.append(recalc(x))
            x = bytearray(blob)
            x[base+8:-4] = bytes(len(x)-base-12)
            bad.append(recalc(x))
            bad.append(blob[:-1]+bytes([blob[-1]^1]))
            if mode!=1:
                x = bytearray(blob)
                x[-5] = 1
                bad.append(recalc(x))
            for x in bad:
                with self.assertRaises(ValueError):
                    decode(x)
            for op in range(2,7):
                t = self.machine(2 if mode!=2 else 1)
                self.assertTrue(self.put(t,0,0x123))
                t.start()
                t.output_ticks(12)
                before = t.sequencer_state(),t.output_state(),t.semantic_trace()
                for idx,x in enumerate(bad):
                    self.assertEqual(load(t,x,op),0,(mode,op,idx))
                    self.assertEqual((t.sequencer_state(),t.output_state(),t.semantic_trace()),before)
                self.assertEqual(self.get(t,0),0x123)
            # The host has the actual file length. The firmware receives a
            # fixed-size slot, including any bytes following a partial transfer.
            for x in (blob[:-1],blob+b"\0"):
                with self.assertRaises(ValueError):
                    decode(x)

    def test_undo_redo_and_sequence_isolation(self):
        for mode in SPECS:
            for seq in range(4):
                m = self.machine(mode,seq)
                for i,row in enumerate((0,0x123,0x231)):
                    self.assertTrue(self.put(m,0,row))
                    if i<2:
                        m.call(0x080389D8,m.seq)
                for addr,row in ((0x080364C8,0x123),(0x080364C8,0),
                                 (0x08036434,0x123),(0x08036434,0x231)):
                    self.assertEqual(m.call(addr,seq,instruction_limit=2_000_000),1)
                    self.assertEqual(self.get(m,0),row)
                    self.assertEqual(decode(save(m))[0],row)
        m = self.machine(6)
        for seq in range(4):
            m.select(seq)
            m.program((0,4,7))
            self.assertTrue(self.put(m,0,seq+1))
        for seq in reversed(range(4)):
            m.select(seq)
            self.assertEqual(self.get(m,0),seq+1)
            self.assertEqual(decode(save(m))[0],seq+1)

    def test_ram_guards_and_dormant_playback(self):
        for mode in range(7):
            m = self.machine(mode)
            m.write(m.extra+624,b"L"*16 + b"Z"*516 + b"R"*16)
            m.initialize_mode(mode)
            m.start()
            m.output_ticks(16)
            m.button(21)
            m.output_ticks()
            self.assertEqual(m.read(m.extra+624,548),b"L"*16+b"Z"*516+b"R"*16)
            if mode not in SPECS:
                continue
            self.assertTrue(self.put(m,0,0x231))
            blob = save(m)
            self.assertTrue(load(m,blob))
            self.assertEqual(m.read(m.extra+624,16),b"L"*16)
            self.assertEqual(m.read(m.extra+1156,16),b"R"*16)
            states = []
            for image,data in ((self.old,legacy_copy(blob)),(self.fw,blob)):
                t = prepare_receiver(image,mode,0,3)
                self.assertTrue(load(t,data))
                t.start()
                t.output_ticks(16)
                states.append((t.semantic_trace(),t.output_state()))
                t.button(21)
                t.output_ticks()
                self.assertTrue(t.quiet())
            self.assertEqual(*states)
            self.assertEqual(self.get(t,0),0x231)

    def test_project_copy_in_memory(self):
        # Generate a project in memory. No recordings or user files are needed.
        header = bytearray(7036)
        header[:4] = bytes.fromhex("04007c1b")
        header[4:10] = b"VOICES"
        header[-4:] = crc_words(header[:-4]).to_bytes(4, "little")
        empty = b"\xff" + bytes(CHUNK - 1)
        blocks = [empty] * 64
        for seq, mode in enumerate((1, 2, 6, 1)):
            original = save(self.machine(mode, seq))
            blocks[seq * 16] = original.ljust(CHUNK, b"\0")
        project = bytes(header).ljust(CHUNK, b"\0") + b"".join(blocks)
        before = sha(project)
        self.assertEqual(export_project(project),project)
        self.assertEqual([i for i,_ in project_slots(project)],[0,16,32,48])
        work = bytearray(project)
        # Last pattern of each bank. Never write any project data to disk.
        for seq,mode in enumerate((1,2,6,1)):
            m = self.machine(mode,seq)
            self.assertTrue(self.put(m,0,seq+1))
            blob = save(m)
            start = CHUNK*16*(seq+1)
            work[start:start+CHUNK] = blob.ljust(CHUNK,b"\0")
        export = export_project(bytes(work))
        self.assertEqual(export[:CHUNK],project[:CHUNK])
        self.assertEqual(len(list(project_slots(work))),8)
        for index,blob in project_slots(work):
            m = self.machine(blob[0],index//16)
            self.assertTrue(load(m,blob))
            self.assertEqual(self.get(m,0),1+index//16 if index%16 else 0)
            if index%16==0:
                start = (index+1)*CHUNK
                self.assertEqual(export[start:start+CHUNK],project[start:start+CHUNK])
        for index,blob in project_slots(export):
            self.assertFalse(any(decode(blob)))
            self.assertTrue(load(prepare_receiver(self.old,blob[0],index//16),blob))
        self.assertEqual(sha(project), before)


if __name__=="__main__":
    unittest.main(verbosity=2)
