"""Build an OFFLINE experimental Domino CV patch for precisely MkI 6.0.8.

Rejects any other input. Does not connect to, discover, or flash a device.
Uses clang only as a Thumb assembler; rejects relocations in its output.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from oxi_syx import Firmware

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x08004000
CAVE = 0x08078328
END = 0x08078800
SOURCE_SHA256 = "d02247daecdb1f81f7459f57bac6508da104afc367bc61aa3851d1fb187ea9ef"
DOMINO_INLINE = {
    ".text.domino_save": (0x080345D4, 0x0803471C),
    ".text.domino_load": (0x08034740, 0x0803489E),
}


def thumb_branch(source, target, *, link=False):
    """Encode a Thumb-2 B.W/BL immediate; range and alignment checked."""
    delta = target - (source + 4)
    if delta & 1 or not -(1 << 24) <= delta < (1 << 24):
        raise ValueError("Unaligned or out-of-range Thumb branch")
    value = delta & 0x1FFFFFF
    sign, i1, i2 = (value >> 24) & 1, (value >> 23) & 1, (value >> 22) & 1
    j1, j2 = 1 ^ i1 ^ sign, 1 ^ i2 ^ sign
    first = 0xF000 | sign << 10 | (value >> 12) & 0x3FF
    second = (0xD000 if link else 0x9000) | j1 << 13 | j2 << 11 | (value >> 1) & 0x7FF
    return struct.pack("<HH", first, second)


def assemble(clang="clang", revision="r1"):
    if revision not in ("r1", "r2", "r3", "r4", "r5", "r6", "r7"):
        raise ValueError("Unknown patch revision")
    source = {"r1": "domino_cv.S", "r2": "domino_cv_r2.S",
              "r3": "domino_cv_r3.S", "r4": "domino_cv_r4.S",
              "r5": "domino_cv_r5.S", "r6": "domino_cv_r6.S",
              "r7": "domino_cv_r7.S"}[revision]
    with tempfile.TemporaryDirectory(prefix="oxi-domino-assemble-") as temp:
        obj = Path(temp) / "domino.o"
        subprocess.run([clang, "--target=arm-none-eabi", "-mcpu=cortex-m4", "-mthumb",
                        "-c", str(ROOT / "patch" / source), "-o", str(obj)], check=True)
        elf = ELFFile(io.BytesIO(obj.read_bytes()))
        if any(s.name.startswith((".rel.", ".rela.")) and s.num_relocations()
               for s in elf.iter_sections() if s.header.sh_type in ("SHT_REL", "SHT_RELA")):
            raise ValueError("Unresolved payload relocations")
        payload = elf.get_section_by_name(".text").data()
        transpose_section = elf.get_section_by_name(".text.transpose")
        transpose = transpose_section.data() if transpose_section is not None else b""
        sections = list(elf.iter_sections())
        section_bases = {i: DOMINO_INLINE[s.name][0] if s.name in DOMINO_INLINE else CAVE
                         for i, s in enumerate(sections)}
        inline = {name: elf.get_section_by_name(name).data() for name in DOMINO_INLINE
                  if elf.get_section_by_name(name) is not None}
        symbols = {s.name: section_bases[s.entry.st_shndx] + (s.entry.st_value & ~1)
                   for s in elf.get_section_by_name(".symtab").iter_symbols()
                   if s.entry.st_info.bind == "STB_GLOBAL" and s.entry.st_shndx != "SHN_UNDEF"}
    return payload, symbols, transpose, inline


def build(original: bytes, *, clang="clang", revision="r1"):
    if hashlib.sha256(original).hexdigest() != SOURCE_SHA256:
        raise ValueError("Input is not the pinned, unmodified official MkI 6.0.8 .syx")
    firmware = Firmware.parse(original, "mki")
    image = bytearray(firmware.image)
    if BASE + len(image) != END:
        raise ValueError("Unexpected firmware image length")
    # Reset's initialized SRAM image ends exactly at CAVE, before packet padding.
    data_begin, data_end, data_flash = (struct.unpack_from("<I", image, a - BASE)[0]
                                      for a in (0x08060D34, 0x08060D38, 0x08060D3C))
    if data_flash + data_end - data_begin != CAVE or any(image[CAVE - BASE:]):
        raise ValueError("Payload area is not the expected zero-filled packet padding")
    payload, symbols, transpose, inline = assemble(clang, revision)
    if CAVE + len(payload) > END:
        raise ValueError("Payload would extend beyond existing firmware packets")
    edits = []

    def edit(address, before, after, reason):
        before = bytes.fromhex(before) if isinstance(before, str) else before
        after = bytes.fromhex(after) if isinstance(after, str) else after
        if len(before) != len(after) or image[address - BASE:address - BASE + len(before)] != before:
            raise ValueError(f"Unexpected bytes at {address:#010x}")
        image[address - BASE:address - BASE + len(before)] = after
        edits.append({"address": f"0x{address:08x}", "before": before.hex(),
                      "after": after.hex(), "reason": reason})

    edit(0x08018682, "09", "04", "Domino CV selector accepts four voices")
    edit(0x080185FA, "0428", "0528", "Include Domino in gate validation table")
    edit(0x08068E6A, "0000", "0400", "Domino gate count in table padding")
    edit(0x0801861E, "0528e0d1", "0628e0d8", "Increment gate voice through four voices then ALL")
    edit(0x0801863E, "0528d0d1", "0628d0d8", "Decrement gate voice from ALL to voice four")
    edit(0x08068E84, "01000000", "04000000", "Keep valid Domino CV/Gate assignments on mode change")
    for address, before, label, link in (
        (0x08019554, "052a40f09d80", "cv_on_dispatch", False),
        (0x08018FCC, "052840d1", "cv_off_dispatch", False),
        (0x0803D044, "ecf71af8", "extra_on_r7", True),
        (0x0803D19C, "ebf76eff", "extra_on_r5", True),
        (0x08039CA2, "eff7a9f9", "extra_off_r5", True),
        (0x08039118, "eff76eff", "extra_off_r4", True),
        (0x08047BC8, "2de9f043", "stop_dispatch", False),
    ):
        branch = thumb_branch(address, symbols[label], link=link)
        if len(bytes.fromhex(before)) == 6:
            branch += b"\x00\xbf"  # unreachable alignment NOP
        edit(address, before, branch, label)
    if revision in ("r2", "r3", "r4", "r5", "r6", "r7"):
        edit(0x0803D638, "00f09f81", thumb_branch(0x0803D638, symbols["domino_tie_compare"]),
             "Compare all stored pitches and count before extending an unchanged TIE"
             if revision == "r2" else
             "Compare count and all pitches, including sounding HARMON voices, before extending TIE")
    if revision in ("r3", "r4", "r5", "r6", "r7"):
        # Both paths already implement HARMON for other follower modes. Remove
        # only their four Domino exclusions, retaining master validation and
        # the existing pending/confirmed-scale and serialization behavior.
        for address, before, after, reason in (
            (0x0804B544, "59d1", "59e0", "Allow Domino HARMON in direct/confirmed scale selection"),
            (0x0804B5DC, "b4d0", "00bf", "Allow Domino HARMON at the direct scale lower bound"),
            (0x0804B876, "56d0", "00bf", "Allow Domino HARMON when turning the Scale encoder"),
            (0x0804B8AC, "e8d1", "e8e7", "Allow Domino HARMON at the encoder lower bound"),
        ):
            edit(address, before, after, reason)
    if revision in ("r4", "r5", "r6", "r7"):
        # Only live-note entry/release and held-note cleanup calls are marked.
        # Sequenced Domino voices keep r3's indexed routing, including its
        # legacy 0xff -> Voice 1 contract. No held-note/pattern data is changed.
        for address, before, label, reason in (
            (0x0802AFF6, "eef797fa", "domino_live_on", "Allocate independent CV/Gate voices for live Domino notes"),
            (0x0802A7E8, "eef796fe", "domino_live_off_default", "Release the allocated live key without closing other held keys"),
            (0x0802B350, "eef7e2f8", "domino_live_off_default", "Release a toggled live note in latch mode"),
            (0x08029766, "eff7d7fe", "domino_live_off_default", "Release allocated live notes in held-note cleanup"),
            (0x080297EA, "eff7e5fb", "domino_live_off", "Release allocated notes in deferred held-note cleanup"),
            (0x08029A2E, "eff7c3fa", "domino_live_off", "Release allocated live notes when stopping or clearing the held-note list"),
        ):
            edit(address, before, thumb_branch(address, symbols[label], link=True), reason)
        for address, before, label, link in (
            (0x080197EA, "fdf72bf9", "domino_indexed_gate_on", True),
            (0x08019006, "fdf7d7fc", "domino_cv_release_guard", True),
            (0x080192F8, "fdf75efb", "domino_cv_release_guard", True),
            (0x08019046, "93f94820", "domino_indexed_gate_off_guard", False),
            (0x08019202, "92f94820", "domino_allocated_gate_off_guard", False),
        ):
            edit(address, before, thumb_branch(address, symbols[label], link=link), label)
    if revision in ("r5", "r6", "r7"):
        for address, before, after, reason in (
            (0x0804B8E0, "0c29", "1f29", "Chord Scale encoder accepts all 31 named scales"),
            (0x0804B8E4, "0c23", "1f23", "Chord Scale encoder upper limit is 31"),
            (0x0804B5AA, "0b2a", "1e2a", "Direct Chord scale selection accepts IDs 1 through 31"),
            (0x080457F6, "0b2a", "1e2a", "Generate stored chords in every named scale"),
            (0x08037146, "0b2e", "1e2e", "Generate modulated chords in every named scale"),
            (0x0801158A, "0b2b", "1e2b", "Show chord names for all scales in the grid editor"),
            (0x0801258C, "0b2b", "1e2b", "Enable the Chord step editor for all named scales"),
            (0x0801263A, "0b2b", "1e2b", "Enable chord variation and voicing edits in every scale"),
            (0x08045A86, "0b2b", "1e2b", "Show chord names for all scales in the step display"),
            (0x080487B6, "0b2b", "1e2b", "Enable Chord edit controls for every named scale"),
            # Confirmed conversion can yield an octave root (degree 8).
            # Unconfirmed switching retains Chromatic's degrees 8..11. The
            # new quality adapter normalizes these by the actual scale size.
            (0x0800D812, "072d", "0b2d", "Accept retained high roots in Chord keyboard generation"),
            (0x08010348, "072f", "0b2f", "Preview retained high roots"),
            (0x080126D4, "072b", "0b2b", "Edit chord type and voicing at retained high roots"),
            (0x08037186, "bcf1070f", "bcf10b0f", "Modulate retained high roots"),
            (0x08045800, "072f", "0b2f", "Generate a stored chord at retained high roots"),
            (0x080458A4, "072c", "0b2c", "Name a stored chord at retained high roots"),
            (0x08045F6C, "0728", "0b28", "Apply global Chord edits to retained high roots"),
        ):
            edit(address, before, after, reason)
        for scale in range(13, 32):
            address = 0x08076DE4 + scale * 20
            count = image[address + 16 - BASE]
            notes = image[address + 4 - BASE:address + 4 + count - BASE]
            expanded = bytes(notes[i % count] + 12 * (i // count) for i in range(12))
            before = bytes(image[address + 4 - BASE:address + 16 - BASE])
            if before != expanded:
                edit(address + 4, before, expanded,
                     f"Complete scale {scale}'s octave repeats without changing its pitch set")
        for address, before, label in (
            (0x080451A4, "3570ddb1", "extended_chord_quality"),
            (0x0803718C, "072ec8bf", "extended_chord_root_wrap"),
        ):
            edit(address, before, thumb_branch(address, symbols[label]), label)
    if revision in ("r6", "r7"):
        if len(transpose) != 28:
            raise ValueError("Transpose replacement must fit the original 28-byte block")
        edit(0x08048422, "94f97302f6f793fd019b094a82fb0312db17c3eb620300fb0350d4e7",
             transpose, "Retain Domino's complete signed MIDI-transpose degree, including octaves")
    elif transpose:
        raise ValueError("Unexpected transpose section in an earlier revision")
    if revision == "r7":
        if set(inline) != set(DOMINO_INLINE):
            raise ValueError("Missing Domino menu sections")
        for name, (start, end) in DOMINO_INLINE.items():
            code = inline[name]
            if len(code) > end - start or len(code) % 2:
                raise ValueError(f"{name} does not fit its original Domino block")
            code += b"\x00\xbf" * ((end - start - len(code)) // 2)
            edit(start, firmware.image[start - BASE:end - BASE], code,
                 "Compact equivalent Domino serialization and place Mono/Poly adapters")
        for address, before, label, link in (
            (0x080083F2, "97f90230", "domino_voice_setup", False),
            (0x080316CE, "002386f8bc30", "domino_save_voice", False),
            (0x080442CC, "19f80820", "domino_voice_add", True),
            (0x0805C948, "baf1040f", "domino_voice_capture_limit", True),
        ):
            branch = thumb_branch(address, symbols[label], link=link)
            branch += b"\x00\xbf" * ((len(bytes.fromhex(before)) - len(branch)) // 2)
            edit(address, before, branch, label)
        edit(0x080441CA, "8af80020", "aaf80020",
             "Initialize Domino's existing alignment byte to Poly during reset")
    elif inline:
        raise ValueError("Unexpected menu sections in an earlier revision")
    edit(CAVE, bytes(len(payload)), payload, "Original Thumb adapters in existing packet padding")
    patched = Firmware("mki", bytes(image)).encode()
    if Firmware.parse(patched, "mki").image != bytes(image):
        raise ValueError("Patched container failed round-trip validation")
    manifest = {"status": "experimental; hardware untested; offline validation required",
                "base": "official MkI 6.0.8", "revision": revision,
                "input_syx_sha256": SOURCE_SHA256,
                "output_syx_sha256": hashlib.sha256(patched).hexdigest(),
                "image_sha256": hashlib.sha256(image).hexdigest(),
                "image_bytes": len(image), "payload_bytes": len(payload),
                "changed_image_bytes": sum(a != b for a, b in zip(image, firmware.image)),
                "symbols": {k: f"0x{v:08x}" for k, v in symbols.items()}, "edits": edits}
    return patched, bytes(image), manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--revision", choices=("r1", "r2", "r3", "r4", "r5", "r6", "r7"), default="r1")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--clang", default="clang")
    args = parser.parse_args()
    patched, image, manifest = build(args.input.read_bytes(), clang=args.clang, revision=args.revision)
    output = args.output or ROOT / f"firmware/experimental/oxi_one_6_0_8_domino_cv_{args.revision}.syx"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(patched)
    output.with_suffix(".bin").write_bytes(image)
    output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: v for k, v in manifest.items() if k not in ("edits", "symbols")}, indent=2))


if __name__ == "__main__":
    main()
