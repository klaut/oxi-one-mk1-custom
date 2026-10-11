"""Strict MkI Custom19/20 pattern codec for all seven modes; no device I/O.

Native serializers supply the payloads. Only explicit-index volatile loads
are constructed. The format table is checked against native serializers and
loaders in test_custom20_mode_patterns.py. Persistent destinations are rejected.
"""
from native_mode_qa import NativeModeFixture, pinned_images
from oxi_remote_pattern import PREFIX, crc_words, encode, decode
from probe_playback_transitions import SERIALIZED

# mode: (format version, unpadded payload length)
FORMATS = ((9, 0x886), (11, 0x1EB8), (10, 0xA8A), (10, 0x1F98),
           (9, 0xA1C), (9, 0xC22), (10, 0xACF))


def validate_pattern(blob):
    if len(blob) < 8 or blob[0] >= len(FORMATS):
        raise ValueError("Unknown MkI pattern mode")
    version, length = FORMATS[blob[0]]
    if blob[1] != version or int.from_bytes(blob[2:4], "little") != length:
        raise ValueError("Unexpected MkI pattern version or length")
    if len(blob) != ((length + 3) // 4) * 4 + 4:
        raise ValueError("Truncated or trailing MkI pattern bytes")
    if blob[0] == 6 and (blob[0x6C7:0x6CB] != b"DEX1" or blob[0x6CE] != 1):
        raise ValueError("Bad Domino extension schema")
    if crc_words(blob[:-4]) != int.from_bytes(blob[-4:], "little"):
        raise ValueError("Bad pattern checksum")
    return blob


def ram_frame(blob, sequence):
    validate_pattern(blob)
    if type(sequence) is not int or not 0 <= sequence < 4:
        raise ValueError("Sequencer index must be 0..3")
    return PREFIX + bytes((5, 11, sequence, 0)) + encode(blob) + b"\xf7"


def validate_frame(wire):
    if len(wire) < 12 or wire[:8] != PREFIX + bytes((5, 11)) or wire[9] or wire[-1] != 0xF7:
        raise ValueError("Only explicit-index volatile pattern loads are permitted")
    blob = validate_pattern(decode(wire[10:-1]))
    if ram_frame(blob, wire[8]) != wire:
        raise ValueError("Noncanonical volatile frame")
    return wire[8], blob


def make_pattern(mode, sequence=2, image=None):
    if image is None:
        image = pinned_images()["custom20"]
    m = NativeModeFixture(image, mode, sequence)
    m.stub(0x08006CE0, lambda m, a: crc_words(m.read(a[0], a[1] * 4)))
    words = m.call(0x080340A8, m.seq, 0, SERIALIZED, 0)
    return validate_pattern(m.read(SERIALIZED, words * 4)), m


def prepare_receiver(image, mode, sequence, allocation=0):
    m = NativeModeFixture(image, mode, sequence, allocation)
    m.stub(0x08006CE0, lambda m, a: crc_words(m.read(a[0], a[1] * 4)))
    for address in (0x08020D0C, 0x08020A1C):
        m.stub(address)
    m.stub(0x08054418, name="reply")
    m.stub(0x08059F24, lambda m, a: m.byte(0x200000F8, a[0]))

    def forbidden(m, args):
        raise AssertionError("Persistent write reached during volatile transfer")
    for address in (0x0802426C, 0x080243A4, 0x08024488, 0x0803313C,
                    0x080232D8, 0x08054F44, 0x08054F24):
        m.stub(address, forbidden)
    return m
