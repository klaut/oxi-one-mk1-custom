"""Offline OXI firmware container reader/writer. Never opens a MIDI device.

Format inferred from five official MkI/MkII release files. Each data packet
contains 2,048 bytes encoded as high/low nibbles, followed by an 8-bit additive
checksum, also nibble encoded. The last packet is a reset command.
Manufacturer/model/command constants agree with OXI-Desktop-OLD's
libs/oxi/oxi_core/OXI_SYSEX_MSG.h. A valid container is not proof of a safe patch.
"""

from dataclasses import dataclass
import argparse
import hashlib
import json
from pathlib import Path

PREFIX = bytes.fromhex("f0 00 21 5b")
MODELS = {"mki": b"\x00\x01", "mkii": b"\x01\x01"}
CHUNK_SIZE = 2048


def unpack_nibbles(data: bytes) -> bytes:
    if len(data) % 2 or any(value > 15 for value in data):
        raise ValueError("Invalid nibble payload")
    return bytes((a << 4) | b for a, b in zip(data[::2], data[1::2]))


def pack_nibbles(data: bytes) -> bytes:
    return bytes(n for value in data for n in (value >> 4, value & 15))


@dataclass(frozen=True)
class Firmware:
    model: str
    image: bytes

    @classmethod
    def parse(cls, data: bytes, expected_model: str | None = None):
        if not data or data[-1] != 0xF7:
            raise ValueError("Missing end-of-message byte")
        packets = data[:-1].split(b"\xf7")
        model = next((name for name, identity in MODELS.items()
                      if data[:6] == PREFIX + identity), None)
        if model is None or (expected_model is not None and model != expected_model):
            raise ValueError(f"Unexpected model: {model}")
        header = PREFIX + MODELS[model] + b"\x00"
        if len(packets) < 2 or packets[-1] != header + b"\x7f":
            raise ValueError("Missing or invalid final reset packet")
        chunks = []
        for index, packet in enumerate(packets[:-1]):
            if len(packet) != 8 + CHUNK_SIZE * 2 + 2:
                raise ValueError(f"Packet {index}: unexpected length {len(packet)}")
            if packet[:8] != header + b"\x7e":
                raise ValueError(f"Packet {index}: inconsistent model or command")
            decoded = unpack_nibbles(packet[8:])
            payload, checksum = decoded[:-1], decoded[-1]
            if sum(payload) & 255 != checksum:
                raise ValueError(f"Packet {index}: checksum mismatch")
            chunks.append(payload)
        return cls(model, b"".join(chunks))

    def encode(self) -> bytes:
        if self.model not in MODELS or not self.image or len(self.image) % CHUNK_SIZE:
            raise ValueError("Unknown model or non-aligned image")
        header = PREFIX + MODELS[self.model] + b"\x00"
        packets = []
        for offset in range(0, len(self.image), CHUNK_SIZE):
            chunk = self.image[offset:offset + CHUNK_SIZE]
            packets.append(header + b"\x7e" + pack_nibbles(chunk + bytes([sum(chunk) & 255])) + b"\xf7")
        return b"".join(packets) + header + b"\x7f\xf7"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("syx", type=Path)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--decode-to", type=Path)
    args = parser.parse_args()
    original = args.syx.read_bytes()
    fw = Firmware.parse(original, args.model)
    identical = fw.encode() == original
    if not identical:
        raise ValueError("Container did not round-trip identically")
    if args.decode_to:
        args.decode_to.parent.mkdir(parents=True, exist_ok=True)
        args.decode_to.write_bytes(fw.image)
    print(json.dumps({"path": str(args.syx), "model": fw.model,
                      "packets": len(fw.image) // CHUNK_SIZE,
                      "image_size": len(fw.image), "round_trip_identical": identical,
                      "syx_sha256": hashlib.sha256(original).hexdigest(),
                      "image_sha256": hashlib.sha256(fw.image).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
