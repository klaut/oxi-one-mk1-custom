"""Inspect local MkI pattern bytes or export a separate Custom22-compatible copy.

Only raw pattern files or the 65-block MkI project layout are accepted.
No device access, in-place editing, SysEx construction or upload.
"""
import argparse
from itertools import permutations
import json
from math import perm
from pathlib import Path
import struct

from oxi_mode_patterns import FORMATS, validate_pattern
from oxi_remote_pattern import crc_words

SPECS = {1: ("Poly",128,7,17), 2: ("Chord",128,8,32), 6: ("Domino",64,4,16)}
CHUNK, HEADER = 12288, 7036
MASKS = sorted(range(128), key=lambda m: (m.bit_count(),m))


def poly_rows():
    """Independent enumeration in the order used by the 17-bit format."""
    for mask in MASKS:
        occupied = [slot for slot in range(7) if mask & (1 << slot)]
        for voices in permutations(range(1,8),len(occupied)):
            yield sum(v << (4*s) for s,v in zip(occupied,voices))


def poly_decode(code):
    for mask in MASKS:
        count = mask.bit_count()
        block = perm(7,count)
        if code >= block:
            code -= block
            continue
        remaining = list(range(1,8))
        row = 0
        for pos in range(7):
            if mask & (1 << pos):
                count -= 1
                digit,code = divmod(code,perm(len(remaining)-1,count))
                row |= remaining.pop(digit) << (4*pos)
        return row
    raise ValueError("Reserved Poly code")


def aligned(n):
    return (n+3) & ~3


def decode(blob):
    """Return all assignment rows as little-endian nibbles, including Auto."""
    if len(blob) < 8 or blob[0] not in SPECS:
        raise ValueError("Expected a Poly, Chord or Domino pattern")
    mode, version, size = struct.unpack_from("<BBH",blob)
    old,base = FORMATS[mode]
    name,steps,voices,bits = SPECS[mode]
    if version == old:
        validate_pattern(blob)
        return [0]*steps
    n = steps*bits//8
    if (version != old+1 or size != base+8+n or len(blob)!=aligned(size)+4 or
            len(blob)>8192 or blob[base:base+8]!=struct.pack("<4sBBH",b"VAS1",1,bits,n)
            or any(blob[size:-4]) or crc_words(blob[:-4])!=int.from_bytes(blob[-4:],"little")):
        raise ValueError(f"Invalid {name} voice extension or checksum")
    if mode==6 and (blob[0x6c7:0x6cb]!=b"DEX1" or blob[0x6ce]!=1):
        raise ValueError("Invalid Domino settings block")
    packed = int.from_bytes(blob[base+8:size],"little")
    result = []
    for i in range(steps):
        row = (packed >> (i*bits)) & ((1 << bits)-1)
        if mode == 1:
            row = poly_decode(row)
        used = set()
        for pos in range(voices):
            v = (row >> (4*pos)) & 15
            if not v:
                continue
            if v>voices or v in used:
                raise ValueError(f"Invalid or repeated voice on step {i+1}")
            if ((mode==1 and blob[5+55*i+pos]==255) or
                    (mode==2 and blob[4+12*i]==255) or
                    (mode==6 and not pos < blob[4+17*i+5] <= 4)):
                raise ValueError(f"Assignment on empty note or step {i+1}")
            used.add(v)
        result.append(row)
    if not any(result):
        raise ValueError("All-Auto data must use the original version")
    return result


def legacy_copy(blob):
    """Drop only the voice extension. Preserve DEX1 and all musical fields."""
    decode(blob)
    version,n = FORMATS[blob[0]]
    if blob[1]==version:
        return blob
    body = bytearray(blob[:n])
    struct.pack_into("<BH",body,1,version,n)
    body += bytes(aligned(n)-n)
    return validate_pattern(bytes(body)+struct.pack("<I",crc_words(body)))


def project_slots(project):
    if (len(project)!=65*CHUNK or project[:4]!=b"\x04\x00\x7c\x1b" or
        crc_words(project[:HEADER-4])!=int.from_bytes(project[HEADER-4:HEADER],"little")):
        raise ValueError("Unsupported MkI project header or size")
    for index in range(64):
        start = (index+1)*CHUNK
        block = project[start:start+CHUNK]
        if block == b"\xff"+bytes(CHUNK-1):
            continue
        size = aligned(int.from_bytes(block[2:4],"little"))+4
        if size>8192:
            raise ValueError("Oversize pattern")
        blob = block[:size]
        if blob[0] in SPECS:
            decode(blob)
        else:
            validate_pattern(blob)
        yield index,blob


def export_project(project):
    out = bytearray(project)
    for index,blob in project_slots(project):
        if blob[0] in SPECS and blob[1]!=FORMATS[blob[0]][0]:
            start = (index+1)*CHUNK
            out[start:start+len(blob)] = legacy_copy(blob).ljust(len(blob),b"\0")
    return bytes(out)


def describe(blob):
    rows = decode(blob)
    name,_,width,_ = SPECS[blob[0]]
    return dict(mode=name, version=blob[1], steps={
        i+1:[(r >> (4*j)) & 15 for j in range(width)] for i,r in enumerate(rows) if r})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("--export-custom22",type=Path,
                        help="Write a new copy without manual assignments. Never overwrites files.")
    args = parser.parse_args()
    data = args.source.read_bytes()
    project = len(data)==65*CHUNK
    if args.export_custom22:
        out = export_project(data) if project else legacy_copy(data)
        with args.export_custom22.open("xb") as f:
            f.write(out)
        print("Saved a separate Custom22 copy without manual voice assignments.")
    elif project:
        print(json.dumps({f"SQ{i//16+1} pattern {i%16+1}":describe(b)
                          for i,b in project_slots(data) if b[0] in SPECS},indent=2))
    else:
        print(json.dumps(describe(data),indent=2))
