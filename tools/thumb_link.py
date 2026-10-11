"""Small fail-closed ELF relocator for bounded Thumb patch sections.

Only allocated code and read-only data are accepted. The caller supplies exact
free ranges in its pinned image; this tool never discovers free space itself.
Unsupported relocations, unresolved symbols, writable state, or overflow abort.
"""
from dataclasses import dataclass
import io
from pathlib import Path
import struct
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile


@dataclass
class LinkedSections:
    chunks: list
    symbols: dict
    free_ranges: list


def compile_thumb(source, *, clang="clang", defines=()):
    """Compile freestanding Cortex-M4 code without a platform linker/runtime."""
    with tempfile.TemporaryDirectory(prefix="oxi-thumb-") as directory:
        output = Path(directory) / "patch.o"
        subprocess.run([
            clang, "--target=arm-none-eabi", "-mcpu=cortex-m4", "-mthumb", "-mno-movt",
            "-Oz", "-ffreestanding", "-fno-builtin", "-fno-jump-tables", "-fno-unwind-tables",
            "-fomit-frame-pointer",
            "-ffunction-sections", "-fdata-sections", "-Wall", "-Wextra", "-Werror",
            *(f"-D{define}" for define in defines),
            "-c", str(source), "-o", str(output),
        ], check=True)
        return output.read_bytes()


def branch_delta(data):
    first, second = struct.unpack("<HH", data)
    sign = (first >> 10) & 1
    i1 = 1 ^ ((second >> 13) & 1) ^ sign
    i2 = 1 ^ ((second >> 11) & 1) ^ sign
    value = (sign << 24) | (i1 << 23) | (i2 << 22) | ((first & 0x3FF) << 12) | ((second & 0x7FF) << 1)
    return value - (1 << 25) if sign else value


def encode_branch_delta(delta, *, link):
    if delta & 1 or not -(1 << 24) <= delta < (1 << 24):
        raise ValueError("Unaligned or out-of-range Thumb relocation")
    value = delta & 0x1FFFFFF
    sign, i1, i2 = (value >> 24) & 1, (value >> 23) & 1, (value >> 22) & 1
    first = 0xF000 | (sign << 10) | ((value >> 12) & 0x3FF)
    second = (0xD000 if link else 0x9000) | ((1 ^ i1 ^ sign) << 13) | ((1 ^ i2 ^ sign) << 11) | ((value >> 1) & 0x7FF)
    return struct.pack("<HH", first, second)


def place_sections(allocated, ranges, *, small_section_search=0, small_section_threshold=32):
    """Pack whole sections, respecting each ELF alignment and exact free bounds.

    Historical profiles retain deterministic best fit. An explicit bounded
    search may repack sections smaller than the selected threshold (32 bytes
    by default) when fragmentation defeats
    best fit. No section or supplied range is split, enlarged or discovered.
    """
    ordered = sorted(allocated, key=lambda item: (-item[1].header.sh_size, item[0]))
    sizes = [s.header.sh_size for _, s in ordered]
    alignments = [max(2 if s.header.sh_flags & 4 else 1, s.header.sh_addralign) for _, s in ordered]
    if any(alignment & (alignment-1) for alignment in alignments):
        raise ValueError("Section alignment must be a power of two")

    def choices(free, index):
        size, alignment = sizes[index], alignments[index]
        return sorted((end - start, (start + alignment - 1) & -alignment, position)
                      for position, (start, end) in enumerate(free)
                      if ((start + alignment - 1) & -alignment) + size <= end)

    def placed(free, index, choice):
        _, address, position = choice
        start, end = free[position]
        result = free[:position] + free[position + 1:]
        if start < address: result.append((start, address))
        if address + sizes[index] < end: result.append((address + sizes[index], end))
        return sorted(result)

    free, addresses = list(ranges), {}
    for index, (key, section) in enumerate(ordered):
        if small_section_search and sizes[index] < small_section_threshold:
            failed, visits = set(), [0]

            def search(remaining, cursor):
                visits[0] += 1
                if visits[0] > small_section_search:
                    raise ValueError("Bounded small-section placement search exhausted")
                if cursor == len(ordered):
                    return {}, remaining
                max_align = max(alignments[cursor:])
                # Future placement depends on capacity and alignment, not a
                # bin's absolute address. Cache equivalent failed states.
                state = cursor, tuple(sorted((end-start, start % max_align)
                                             for start, end in remaining))
                if state in failed:
                    return None
                # Small holes can hold only small sections. This necessary
                # capacity bound rejects impossible branches before exploring
                # permutations; it never selects a placement or relaxes bounds.
                capacities = [end-start for start, end in remaining]
                needed = sum(sizes[cursor:])
                for threshold in set(sizes[cursor:]):
                    large = sum(n for n in capacities if n >= threshold)
                    small = min(sum(n for n in capacities if n < threshold),
                                sum(n for n in sizes[cursor:] if n < threshold))
                    if needed > large+small:
                        failed.add(state)
                        return None
                # Identical capacity/alignment bins are interchangeable for
                # placement. Keep the first address to make the result stable.
                equivalents = set()
                for choice in choices(remaining, cursor):
                    _, address, position = choice
                    start, end = remaining[position]
                    signature = end-start, start % max_align
                    if signature in equivalents:
                        continue
                    equivalents.add(signature)
                    result = search(placed(remaining, cursor, choice), cursor+1)
                    if result is not None:
                        selected, final_free = result
                        selected[ordered[cursor][0]] = address
                        return selected, final_free
                failed.add(state)
                return None

            result = search(free, index)
            if result is None:
                raise ValueError("No placement fits the bounded small-section ranges")
            selected, free = result
            addresses.update(selected)
            return addresses, free
        possible = choices(free, index)
        if not possible:
            raise ValueError(f"No patch range fits {section.name}: {sizes[index]} bytes, {sum(e-s for s,e in free)} total free")
        addresses[key] = possible[0][1]
        free = placed(free, index, possible[0])
    return addresses, free


def link(objects, ranges, *, externals=None, small_section_search=0, small_section_threshold=32):
    """Link ELF bytes inside non-overlapping [start, end) ranges.

    Chunks include their source object/section for a reviewable patch manifest.
    Function symbols retain their Thumb bit; hook writers clear it for B.W/BL.
    """
    free = sorted(tuple(r) for r in ranges)
    for index, (start, end) in enumerate(free):
        if start >= end or (index and start < free[index - 1][1]):
            raise ValueError("Invalid or overlapping patch ranges")
    files = [(label, ELFFile(io.BytesIO(data))) for label, data in objects]
    sections, allocated, addresses = {}, [], {}
    for file_index, (label, elf) in enumerate(files):
        if elf.header.e_machine != "EM_ARM" or not elf.little_endian or elf.elfclass != 32:
            raise ValueError("Expected a little-endian ARM32 ELF object")
        for section_index, section in enumerate(elf.iter_sections()):
            if not section.header.sh_flags & 2 or not section.header.sh_size:
                continue
            if section.name.startswith(".ARM.exidx"):
                continue  # No unwinding is used by these freestanding routines.
            if section.header.sh_flags & 1 or section.header.sh_type != "SHT_PROGBITS":
                raise ValueError(f"Writable or unsupported section: {label}:{section.name}")
            key = file_index, section_index
            sections[key] = bytearray(section.data())
            allocated.append((key, section))
    addresses, free = place_sections(allocated, free, small_section_search=small_section_search,
                                    small_section_threshold=small_section_threshold)

    globals_ = dict(externals or {})
    for file_index, (label, elf) in enumerate(files):
        for symbol in elf.get_section_by_name(".symtab").iter_symbols():
            key = file_index, symbol.entry.st_shndx
            if symbol.entry.st_info.bind == "STB_GLOBAL" and key in addresses:
                if symbol.name in globals_:
                    raise ValueError(f"Duplicate symbol: {symbol.name}")
                globals_[symbol.name] = addresses[key] + symbol.entry.st_value

    def symbol_address(file_index, symbol):
        section = symbol.entry.st_shndx
        if section == "SHN_ABS":
            return symbol.entry.st_value
        if section == "SHN_UNDEF":
            if symbol.name not in globals_:
                raise ValueError(f"Unresolved patch symbol: {symbol.name}")
            return globals_[symbol.name]
        key = file_index, section
        if key not in addresses:
            raise ValueError(f"Reference to an unallocated section: {symbol.name}")
        return addresses[key] + symbol.entry.st_value

    for file_index, (label, elf) in enumerate(files):
        for relocation_section in elf.iter_sections():
            if relocation_section.header.sh_type not in ("SHT_REL", "SHT_RELA"):
                continue
            key = file_index, relocation_section.header.sh_info
            if key not in addresses:
                continue
            if relocation_section.header.sh_type != "SHT_REL":
                raise ValueError("Explicit-addend relocations are not supported")
            symbols = elf.get_section(relocation_section.header.sh_link)
            data = sections[key]
            for relocation in relocation_section.iter_relocations():
                offset, kind = relocation.entry.r_offset, relocation.entry.r_info_type
                if offset + 4 > len(data):
                    raise ValueError("Relocation lies outside its section")
                symbol = symbol_address(file_index, symbols.get_symbol(relocation.entry.r_info_sym))
                place = addresses[key] + offset
                if kind == 2:  # R_ARM_ABS32
                    addend = struct.unpack_from("<I", data, offset)[0]
                    struct.pack_into("<I", data, offset, (symbol + addend) & 0xFFFFFFFF)
                elif kind in (10, 30):  # R_ARM_THM_CALL / R_ARM_THM_JUMP24
                    addend = branch_delta(data[offset:offset + 4])
                    delta = (symbol & ~1) + addend - place
                    data[offset:offset + 4] = encode_branch_delta(delta, link=kind == 10)
                else:
                    raise ValueError(f"Unsupported ARM relocation {kind} in {label}:{relocation_section.name}")
    chunks = []
    for key, section in allocated:
        chunks.append({"address": addresses[key], "data": bytes(sections[key]),
                       "object": files[key[0]][0], "section": section.name})
    chunks.sort(key=lambda item: item["address"])
    return LinkedSections(chunks, globals_, free)
