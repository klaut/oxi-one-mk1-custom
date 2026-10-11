"""Verified Custom18 pattern codec and volatile-only transfer construction.

No device I/O. Pattern bytes come from the exact candidate's native serializer.
Commands 5/11 and 5/12 load one sequencer's active RAM through 0x08054ed0; saved slots,
project headers, configuration, calibration and firmware are never written.
"""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tests')]
IMAGE = ROOT / 'firmware/experimental/oxi_one_6_0_8_custom_18.bin'
IMAGE_SHA = 'e2234053fef30fda00e3f54a8c660b7ddc907320a6f8717d41111c27665fca31'
PREFIX = bytes.fromhex('f0 00 21 5b 00 01')


def image_bytes():
    image = IMAGE.read_bytes()
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('Custom18 image hash mismatch')
    return image


def crc_words(data):
    if len(data) % 4:
        raise ValueError('CRC input must contain complete words')
    crc = 0xffffffff
    for start in range(0, len(data), 4):
        crc ^= int.from_bytes(data[start:start+4], 'little')
        for _ in range(32):
            crc = ((crc << 1) ^ (0x04c11db7 if crc & 0x80000000 else 0)) & 0xffffffff
    return crc


def encode(data):
    out = bytearray()
    for start in range(0, len(data), 7):
        part = data[start:start+7]
        out.append(sum((b >> 7) << bit for bit, b in enumerate(part)))
        out.extend(b & 127 for b in part)
    return bytes(out)


def decode(data):
    if any(b > 127 for b in data) or len(data) % 8 == 1:
        raise ValueError('Invalid seven-bit payload')
    out = bytearray()
    for start in range(0, len(data), 8):
        for bit, low in enumerate(data[start+1:start+8]):
            out.append(low | (((data[start] >> bit) & 1) << 7))
    if encode(out) != data:
        raise ValueError('Non-canonical seven-bit payload')
    return bytes(out)


def validate_pattern(blob):
    if len(blob) < 8 or len(blob) > 8192 or blob[0] != 6 or blob[1] != 10:
        raise ValueError('Only Custom18 Domino v10 patterns are permitted')
    length = int.from_bytes(blob[2:4], 'little')
    words = (length + 3) // 4
    if length != 0xacf or len(blob) != words * 4 + 4:
        raise ValueError('Unexpected Domino pattern length')
    if blob[0x6c7:0x6cb] != b'DEX1':
        raise ValueError('Missing Domino extension marker')
    if crc_words(blob[:-4]) != int.from_bytes(blob[-4:], 'little'):
        raise ValueError('Pattern checksum mismatch')
    return blob


def ram_frame(blob, sequence=0, *, selected=False):
    validate_pattern(blob)
    if type(sequence) is not int or not 0 <= sequence < 4:
        raise ValueError('Sequencer index must be 0..3')
    if selected and sequence != 0:
        raise ValueError('Selected-sequencer frames require a zero placeholder')
    return PREFIX + bytes((5, 12 if selected else 11, sequence, 0)) + encode(blob) + b'\xf7'


def validate_frame(wire):
    if len(wire) < 12 or wire[:7] != PREFIX + bytes((5,)) or wire[7] not in (11, 12) or wire[9] != 0 or wire[-1] != 247:
        raise ValueError('Only volatile pattern-load commands 5/11 and 5/12 are permitted')
    blob = validate_pattern(decode(wire[10:-1]))
    if ram_frame(blob, wire[8], selected=wire[7] == 12) != wire:
        raise ValueError('Noncanonical RAM load')
    return wire[8], blob


def make_pattern(case='B3', sequence=0):
    from investigate_domino_batch_b import CorrectedFixture
    from test_domino_voice_mode import BLOB
    machine = CorrectedFixture(image_bytes(), sequence, 'B3' if case == 'H1' else case)
    if case == 'H1':
        from test_domino_voice_mode import record
        from test_domino_extended_format import DEFAULT
        machine.byte(machine.seq + 0xf5, 3)  # Four adjacent active trigger steps.
        machine.byte(machine.seq + 0xf6, 3)  # Four note steps.
        machine.write(machine.steps + 0x440, DEFAULT * 64)
        for index, notes in enumerate(((0,4,7),(0,5,9),(0,5),(2,5,9))):
            machine.write(machine.steps + index * 17, record(notes))
            machine.byte(machine.steps + index * 17, 3)
            machine.byte(machine.steps + index * 17 + 7, 101)
            machine.write(machine.steps + 0x440 + index * 16, bytes((1,1)))
    # Store channel 3; native load operation 6 preserves existing device routing.
    # Disable the four modulation destinations in the generated fixture.
    machine.byte(machine.seq + 0x2e4, 2)
    machine.write(machine.seq + 0x140, b'\xff' * 4)
    machine.stub(0x08006ce0, lambda m, a: crc_words(m.read(a[0], a[1] * 4)))
    words = machine.call(0x080340a8, machine.seq, 0, BLOB, 0)
    blob = machine.read(BLOB, words * 4)
    validate_pattern(blob)
    return blob, machine


def build_fixtures(destination, *, selected=False):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    output = []
    for case in ('B1', 'B2', 'B3', 'B4', 'B5'):
        blob, _ = make_pattern(case)
        wire = ram_frame(blob, selected=selected)
        path = destination / f'{case}-volatile-{"selected" if selected else "seq1"}.syx'
        path.write_bytes(wire)
        output.append({'case': case, 'path': str(path.relative_to(ROOT)),
                       'bytes': len(wire), 'sha256': hashlib.sha256(wire).hexdigest(),
                       'decoded_bytes': len(blob), 'destination': 'selected sequencer active RAM only' if selected else 'sequencer 1 active RAM only'})
    report = {'release': '6.0.8-custom.18', 'image_sha256': IMAGE_SHA,
              'fixtures': output, 'persistent_writes': False,
              'limits': 'Native serializer output; hardware loading/playback not yet verified.'}
    (destination / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--selected', action='store_true')
    args=parser.parse_args()
    print(json.dumps(build_fixtures(args.destination, selected=args.selected), indent=2))
