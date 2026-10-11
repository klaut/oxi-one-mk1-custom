"""RAM-transfer protocol controls against exact Custom18 native instructions.

The physical USB, UI, global stop and CRC peripheral are replaced. Pattern
validation, seven-bit receive decoder and active-pattern loader execute natively.
Persistent-write boundaries raise errors. These are not hardware passes.
"""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tests')]
from oxi_remote_pattern import (image_bytes, crc_words, encode, decode,
    make_pattern, ram_frame, validate_frame, validate_pattern, PREFIX)
from test_domino_voice_mode import storage_machine


def native_receiver(sequence=0):
    m, seq, steps, extra = storage_machine(image_bytes(), sequence)
    m.stub(0x08006ce0, lambda m, a: crc_words(m.read(a[0], a[1] * 4)))
    m.stub(0x0802c52c, name='global_stop_boundary')
    m.stub(0x08020d0c, name='transfer_ui')
    m.stub(0x08020a1c)
    m.stub(0x08059f24, lambda m, a: m.byte(0x200000f8, a[0]), name='ui_mode')
    m.stub(0x08054418, name='reply')
    def disallowed(m, args):
        raise AssertionError('Persistent-write routine reached')
    for address in (0x0802426c, 0x080243a4, 0x08024488, 0x0803313c,
                    0x08022f94, 0x080232d8, 0x08054f44, 0x08054f24):
        m.stub(address, disallowed)
    return m, seq, steps, extra


def feed(m, wire, chunk):
    for start in range(0, len(wire), chunk):
        data = wire[start:start+chunk]
        m.write(0x20022000, data)
        m.call(0x08054604, 0x20022000, len(data), 1)


class RemotePatternTests(unittest.TestCase):
    def test_real_saved_data_crc_and_codec(self):
        for name in ('project-header', 'pattern'):
            path=ROOT/f'analysis/live-usb-custom18-readonly-{name}-2026-10-10.jsonl'
            rows=[json.loads(line) for line in path.read_text().splitlines()]
            wire=bytes.fromhex(next(r['hex'] for r in rows if r.get('event')=='project_reply'))
            blob=decode(wire[10:-1])
            self.assertEqual(encode(blob),wire[10:-1])
            self.assertEqual(crc_words(blob[:-4]),int.from_bytes(blob[-4:],'little'))

    def test_native_complete_ram_load_all_fixtures_sequences_fragmentation(self):
        for case in ('B1','B2','B3','B4','B5','H1'):
            blob, source=make_pattern(case)
            for sequence in range(4):
                for chunk in (3, 64, 4096):
                    with self.subTest(case=case, sequence=sequence, chunk=chunk):
                        m,seq,steps,extra=native_receiver(sequence)
                        m.write(steps,b'\xa5'*0x840)
                        m.byte(seq+0x2e4,2+sequence)
                        feed(m,ram_frame(blob,sequence),chunk)
                        self.assertEqual(m.read(steps,0x440),source.read(source.steps,0x440))
                        expected=bytearray(source.read(source.steps+0x440,0x400))
                        for step in range(64):expected[step*16+13:step*16+15]=b'\x80\0'
                        self.assertEqual(m.read(steps+0x440,0x400),expected)
                        self.assertEqual(m.u8(seq+0x2e4),2+sequence)
                        self.assertEqual(m.read(seq+0x140,4),b'\xff'*4)
                        self.assertEqual(m.u8(0x200000f8),6)
                        self.assertTrue(any(e[:3]==('reply',5,0x53) for e in m.events))

    def test_selected_sequencer_command_targets_current_index(self):
        blob,source=make_pattern('B3')
        wire=ram_frame(blob,selected=True)
        self.assertEqual(validate_frame(wire),(0,blob))
        for selected in range(4):
            for chunk in (3,64):
                m,seq,steps,extra=native_receiver(selected)
                m.byte(0x2000706d,selected)
                m.write(steps,b'\xa5'*0x840)
                feed(m,wire,chunk)
                self.assertEqual(m.read(steps,0x440),source.read(source.steps,0x440))
                self.assertEqual(m.read(steps+0x440,0x400),source.read(source.steps+0x440,0x400))
                self.assertEqual(m.u8(0x2000706d),selected)

    def test_bad_checksum_does_not_change_pattern_despite_native_ack(self):
        blob,_=make_pattern()
        bad=bytearray(blob);bad[20]^=1
        for sequence in range(4):
            m,seq,steps,extra=native_receiver(sequence)
            before=m.read(steps,0x840)
            wire=PREFIX+bytes((5,11,sequence,0))+encode(bad)+b'\xf7'
            feed(m,wire,64)
            self.assertEqual(m.read(steps,0x840),before)
            self.assertTrue(any(e[:3]==('reply',5,0x53) for e in m.events))

    def test_host_rejects_bad_or_persistent_commands(self):
        blob,_=make_pattern()
        valid=ram_frame(blob)
        self.assertEqual(validate_frame(valid),(0,blob))
        for command in (0,1,2,3,4,5,6,7,8,9,10,13):
            wire=bytearray(valid);wire[7]=command
            with self.assertRaises(ValueError):validate_frame(wire)
        for sequence in (-1,4,15,255):
            with self.assertRaises(ValueError):ram_frame(blob,sequence)
        for offset in (0,1,2,3,20,len(blob)-1):
            bad=bytearray(blob);bad[offset]^=1
            with self.assertRaises(ValueError):validate_pattern(bad)
        for bad in (b'\x01',b'\x80\0',b'\x02\0'):
            with self.assertRaises(ValueError):decode(bad)


if __name__=='__main__':
    unittest.main(verbosity=2)
