"""Build experimental r11 for precisely MkI 6.0.8 without contacting a device.

Component builds support bounded comparisons; build_extended enables every
component, verifies its permitted changes and encodes the MkI SysEx container.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN, CS_GRP_JUMP, CS_GRP_CALL
from capstone.arm import ARM_OP_IMM

from build_domino_patch import BASE, CAVE, END, DOMINO_INLINE, SOURCE_SHA256, assemble, build, thumb_branch
from oxi_syx import Firmware, CHUNK_SIZE
from thumb_link import compile_thumb, link

ROOT = Path(__file__).resolve().parents[1]

# Optional offline optimization profiles. Default builds remain the historical
# r8-r11 images. Both reserved regions are inside already-audited replacements;
# Parity additionally uses the exact-guarded copy blocks listed below.
OPTIMIZATION_PROFILES = {
    "space": ("OXI_OPT_SPACE",),
    "space_idle": ("OXI_OPT_SPACE", "OXI_OPT_IDLE"),
    "domino_parity": ("OXI_OPT_SPACE", "OXI_OPT_IDLE", "OXI_DOMINO_PARITY"),
    "domino_repairs": ("OXI_OPT_SPACE", "OXI_OPT_IDLE", "OXI_DOMINO_PARITY", "OXI_DOMINO_REPAIRS"),
    "domino_trigger_c0": ("OXI_OPT_SPACE", "OXI_OPT_IDLE", "OXI_DOMINO_PARITY", "OXI_DOMINO_REPAIRS", "OXI_DOMINO_TRIGGER_C0"),
    "domino_trigger_gate": ("OXI_OPT_SPACE", "OXI_OPT_IDLE", "OXI_DOMINO_PARITY", "OXI_DOMINO_REPAIRS", "OXI_DOMINO_TRIGGER_C0", "OXI_DOMINO_TRIGGER_GATE"),
    "domino_start_tempo": ("OXI_OPT_SPACE", "OXI_OPT_IDLE", "OXI_DOMINO_PARITY", "OXI_DOMINO_REPAIRS", "OXI_DOMINO_TRIGGER_C0", "OXI_DOMINO_TRIGGER_GATE", "OXI_DOMINO_START_TEMPO"),
}
OPTIMIZATION_PROFILES["domino_start_clock"] = (
    *OPTIMIZATION_PROFILES["domino_start_tempo"], "OXI_DOMINO_START_CLOCK")
OPTIMIZATION_PROFILES["domino_start_clock_update"] = (
    *OPTIMIZATION_PROFILES["domino_start_clock"], "OXI_DOMINO_START_CLOCK_UPDATE")
OPTIMIZATION_PROFILES["domino_legato"] = (
    *OPTIMIZATION_PROFILES["domino_start_clock_update"], "OXI_DOMINO_LEG")
OPTIMIZED_IDENTITY_REGION = (0x0800F800, 0x0800F810)
OPTIMIZED_CODE_RESERVE = (0x08034340, 0x080343A0)
PARITY_COPY_BLOCKS = (
    (1, 0x0802EA14, 0x0802EAF4, "4efc17190cbcb0c0832f02b65479adc4bf0048d45966c6c17f69036a38f6550a"),
    (2, 0x0802EB1A, 0x0802EBFA, "9bd8b1d3ef72591651b46a0a68c5bb82ef5e826128b6a64f095b32134ef5a972"),
    (3, 0x08033FB4, 0x0803406A, "283ca6195e00531a57fb2efa924cd3fa5b91ecd276458d0f7fa3056eb82e0784"),
)
LEGATO_COPY_BLOCK = (4, 0x0803565A, 0x0803571E,
    "c4104a1824b4d17568bdfd3c2454de6d471e9c1d7fcc0b9e3c6558443b6b9d1f")
LEGATO_COPY_BLOCKS = (LEGATO_COPY_BLOCK,
    (5, 0x0803128C, 0x080312CE, "0c64305ec74774048b39768b8ca53512d3d1e22a76aa20216b68e06465d9c505"))


def parity_copy_blocks(image, *, clang="clang", blocks=PARITY_COPY_BLOCKS):
    check_entries(image, tuple((start, end) for _, start, end, _ in blocks))
    chunks, free, reports = [], [], []
    for direction, start, end, expected in blocks:
        if hashlib.sha256(image[start - BASE:end - BASE]).hexdigest() != expected:
            raise ValueError("Changed audited copy block")
        obj = compile_thumb(ROOT / "patch/domino_parity_copy.S", clang=clang,
                            defines=(f"OXI_COPY_BLOCK={direction}",))
        linked = link([("domino_parity_copy.S", obj)], [(start, end)],
                      externals={"parity_memcpy": 0x08063065, "parity_continue": end | 1})
        if len(linked.chunks) != 1 or linked.chunks[0]["address"] != start:
            raise ValueError("Audited copy block moved from its guarded entry")
        chunks.extend(linked.chunks)
        free.extend(linked.free_ranges)
        reports.append({"range": [hex(start), hex(end)], "original_sha256": expected,
                        "replacement_sha256": hashlib.sha256(linked.chunks[0]["data"]).hexdigest(),
                        "replacement_bytes": len(linked.chunks[0]["data"]),
                        "extra_temporary_stack_bytes": 8})
    return chunks, free, reports


def reserve_ranges(ranges, reserved):
    result = list(ranges)
    for start, end in reserved:
        containing = [(a, b) for a, b in result if a <= start < end <= b]
        if len(containing) != 1:
            raise ValueError("Optimization reservation is outside an audited free range")
        a, b = containing[0]
        result.remove((a, b))
        if a < start: result.append((a, start))
        if end < b: result.append((end, b))
    return sorted(result)


def firmware_symbols():
    source = (ROOT / "patch/domino_firmware_calls.h").read_text()
    symbols = {name: int(address, 16) for name, address in
               re.findall(r"extern void (firmware_(0x[0-9A-F]+))\(void\);", source)}
    if any(address & 1 != 1 or not BASE < address < 0x08063264 for address in symbols.values()):
        raise ValueError("Firmware call symbol is outside the pinned MkI code region")
    return symbols

# Current-format save branches only. Load and conversion branches are kept.
SAVE_REGIONS = (
    (0x08031556, 0x080317A4),  # Common settings
    (0x08034172, 0x080343A0),  # Multitrack
    (0x08034488, 0x080345D4),  # Mono
    (0x080345D4, 0x0803463C),  # Domino prefix
    (0x080348C4, 0x08034AA8),  # Chord
    (0x08034AA8, 0x08034CD8),  # Poly
    (0x08034CD8, 0x08034E1A),  # Stochastic
    (0x08034E1A, 0x08034FB2),  # Matriceal
)
UNUSED_SAVE_REGIONS = ((0x0803471C, 0x08034734),)  # Domino save tail, now included above
INIT_REGION = (0x08044148, 0x080441F8)
PREPARE_REGION = (0x08039E4C, 0x08039F70)
NOTE_EDITOR_REGION = (0x0800F594, 0x0800F810)
TRIGGER_EDITOR_REGION = (0x08044038, 0x0804411C)
EDIT_REGIONS = (
    (0x080497BA, 0x08049814, "domino_copy_step_bridge"),
    (0x0804974A, 0x0804975E, "domino_clipboard_export_bridge"),
    (0x0804FD06, 0x0804FD16, "domino_clipboard_import_bridge"),
    (0x0804A062, 0x0804A0B6, "domino_shift_mod_bridge"),
)
COPY_REGIONS = (
    (0x08031300, 0x08031380, "domino_multi_load_copies"),
    (0x0803185E, 0x08031938, "domino_common_load_copies"),
    (0x08031982, 0x080319C2, "domino_common_load_mod_copies"),
    (0x08031A30, 0x08031A94, "domino_common_load_tail_copies"),
    (0x080351BE, 0x0803522E, "domino_mono_load_parameters"),
    (0x080354BE, 0x0803554A, "domino_chord_load_parameters"),
    (0x080357B4, 0x08035854, "domino_poly_load_parameters"),
    (0x08035C2C, 0x08035CCC, "domino_matriceal_load_parameters"),
    (0x08035EE0, 0x08035F50, "domino_stochastic_load_parameters"),
    (0x08035108, 0x08035184, "domino_mono_load_steps"),
    (0x080352C8, 0x08035344, "domino_chord_load_steps"),
    (0x08035AEC, 0x08035B32, "domino_matriceal_load_steps"),
    (0x08035B5E, 0x08035B9C, "domino_matriceal_load_copies"),
)
# Complete Domino articulation control-flow graph in the original image.
# Its only incoming instruction is the replaced branch at 0x0803b716.
EMITTER_REGIONS = (
    (0x0803CE0A, 0x0803D052), (0x0803D07A, 0x0803D1B6),
    (0x0803D57A, 0x0803D65C), (0x0803D85E, 0x0803D868),
    (0x0803D962, 0x0803D988), (0x0803D9A4, 0x0803D9B0),
    (0x0803D9C0, 0x0803D9F4), (0x0803DA5A, 0x0803DA88),
    (0x0803DAC8, 0x0803DB34), (0x0803DB5A, 0x0803DB78),
    (0x0807836E, 0x0807839C),  # Old extra-voice note-on adapters
    (0x08078420, 0x08078534),  # Old tie adapter, including its private literals
)


def check_entries(image, regions=None):
    if regions is None:
        regions = SAVE_REGIONS + tuple((a, b) for a, b, _ in COPY_REGIONS)
    disassembler = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    disassembler.detail = True
    disassembler.skipdata = True
    data = image[:0x08063264 - BASE]
    for instruction in disassembler.disasm(data, BASE):
        if not instruction.id or not (instruction.group(CS_GRP_JUMP) or instruction.group(CS_GRP_CALL)):
            continue
        for operand in instruction.operands:
            if operand.type != ARM_OP_IMM:
                continue
            for start, end in regions:
                if start < operand.imm < end and not start <= instruction.address < end:
                    raise ValueError(f"External branch enters replaced save block: {instruction.address:#x} -> {operand.imm:#x}")


def check_emitter_entries(image):
    disassembler = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    disassembler.detail = True
    disassembler.skipdata = True
    inside = lambda address: any(start <= address < end for start, end in EMITTER_REGIONS)
    instructions = list(disassembler.disasm(image[:0x08063264 - BASE], BASE))
    instructions.extend(disassembler.disasm(image[CAVE - BASE:], CAVE))
    for instruction in instructions:
        if not instruction.id or inside(instruction.address) or instruction.address == 0x0803B716:
            continue
        if instruction.group(CS_GRP_JUMP) or instruction.group(CS_GRP_CALL):
            for operand in instruction.operands:
                if operand.type == ARM_OP_IMM and inside(operand.imm):
                    raise ValueError(f"External entry to replaced Domino articulation: {instruction.address:#x} -> {operand.imm:#x}")


def build_candidate(original, *, clang="clang", include_core=True, include_format=False, include_ui=False,
                    include_playback=False, include_emitter=False, revision="r11", optimization=None):
    if revision not in ("r8", "r9", "r10", "r11"):
        raise ValueError("Extension revision must be r8, r9, r10 or r11")
    if include_ui and not include_format:
        raise ValueError("The step editor requires initialized, serialized extension fields")
    if include_playback and not (include_core and include_format):
        raise ValueError("Playback requires the accumulator core and initialized extension fields")
    if include_emitter and not include_playback:
        raise ValueError("The compact articulation path requires initialized playback extensions")
    if optimization is not None:
        if optimization not in OPTIMIZATION_PROFILES:
            raise ValueError("Unknown optimization profile")
        if revision != "r11" or not all((include_core, include_format, include_ui, include_playback, include_emitter)):
            raise ValueError("Optimization requires the complete r11 feature set")
    defines = OPTIMIZATION_PROFILES.get(optimization, ())
    parity = "OXI_DOMINO_PARITY" in defines

    def compile_source(name):
        return compile_thumb(ROOT / "patch" / name, clang=clang, defines=defines)
    _, baseline, manifest = build(original, clang=clang, revision="r7")
    check_entries(baseline)
    _, baseline_symbols, _, inline = assemble(clang, "r7")
    ranges = [(start + 4, end) for start, end in SAVE_REGIONS]
    ranges.extend(UNUSED_SAVE_REGIONS)
    ranges.extend((start + 4, end) for start, end, _ in COPY_REGIONS)
    for section, (start, end) in DOMINO_INLINE.items():
        # The r7 common marker adapter has no callers after common-save compaction.
        unused = baseline_symbols["domino_save_voice"] if section == ".text.domino_save" else start + len(inline[section])
        ranges.append((unused, end))
    if include_format:
        check_entries(baseline, (INIT_REGION,))
        ranges.append((INIT_REGION[0] + 4, INIT_REGION[1]))
        check_entries(baseline, tuple((a, b) for a, b, _ in EDIT_REGIONS))
        ranges.extend((a + 4, b) for a, b, _ in EDIT_REGIONS)
    if include_ui:
        check_entries(baseline, (NOTE_EDITOR_REGION, TRIGGER_EDITOR_REGION))
        for start, end in (NOTE_EDITOR_REGION, TRIGGER_EDITOR_REGION): ranges.append((start + 4, end))
    if include_emitter:
        check_emitter_entries(baseline)
        check_entries(baseline, (PREPARE_REGION,))
        ranges.append((PREPARE_REGION[0] + 4, PREPARE_REGION[1]))
        ranges.extend(EMITTER_REGIONS)
    if optimization is not None:
        reserved = (OPTIMIZED_IDENTITY_REGION,) if parity else (OPTIMIZED_IDENTITY_REGION, OPTIMIZED_CODE_RESERVE)
        ranges = reserve_ranges(ranges, reserved)
    copy_chunks, copy_reports = [], []
    copy_blocks = PARITY_COPY_BLOCKS + (LEGATO_COPY_BLOCKS if "OXI_DOMINO_LEG" in defines else ())
    if parity:
        copy_chunks, copy_free, copy_reports = parity_copy_blocks(baseline, clang=clang, blocks=copy_blocks)
        ranges.extend(copy_free)
    objects = [(name, compile_source(name)) for name in
               ("domino_extended_storage.c", "domino_extended_hooks.S", "domino_extended_format.c")]
    if include_core:
        objects.append(("domino_extended.c", compile_source("domino_extended.c")))
    if include_format:
        for name in ("domino_extended_edit.c", "domino_extended_edit_hooks.S"):
            objects.append((name, compile_source(name)))
    if include_ui:
        ui_source = f"domino_extended_ui_{revision}.c" if revision in ("r8", "r9", "r10") else "domino_extended_ui.c"
        objects.append(("domino_extended_ui.c", compile_source(ui_source)))
    if include_playback:
        objects.append(("domino_extended_playback.c", compile_source("domino_extended_playback.c")))
        objects.append(("domino_extended_repeat.c", compile_source("domino_extended_repeat.c")))
    if include_emitter:
        for name in ("domino_extended_emitter.c", "domino_extended_emitter_hooks.S", "domino_extended_scheduler.c"):
            objects.append((name, compile_source(name)))
    clock_search = 200000 if "OXI_DOMINO_START_CLOCK" in defines else 0
    clock_threshold = 48 if "OXI_DOMINO_START_CLOCK_UPDATE" in defines else 32
    linked = link(objects, ranges, externals=firmware_symbols(), small_section_search=clock_search,
                  small_section_threshold=clock_threshold)
    if optimization is not None and not parity:
        linked.free_ranges = sorted([*linked.free_ranges, OPTIMIZED_CODE_RESERVE])
    image = bytearray(baseline)
    if copy_chunks:
        for _, start, end, _ in copy_blocks:
            image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
        for chunk in copy_chunks:
            image[chunk["address"] - BASE:chunk["address"] - BASE + len(chunk["data"])] = chunk["data"]
    for start, end in SAVE_REGIONS:
        image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
        symbol = "domino_common_save_bridge" if start == 0x08031556 else "domino_save_bridge"
        image[start - BASE:start - BASE + 4] = thumb_branch(start, linked.symbols[symbol] & ~1)
    for start, end, symbol in COPY_REGIONS:
        image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
        image[start - BASE:start - BASE + 4] = thumb_branch(start, linked.symbols[symbol] & ~1)
    for start, end in UNUSED_SAVE_REGIONS:
        image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
    if include_format:
        start, end = INIT_REGION
        image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
        for start, end, _ in EDIT_REGIONS:
            image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
    if include_ui:
        for start, end in (NOTE_EDITOR_REGION, TRIGGER_EDITOR_REGION):
            image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
    if include_emitter:
        for start, end in EMITTER_REGIONS + (PREPARE_REGION,):
            image[start - BASE:end - BASE] = b"\x00\xbf" * ((end - start) // 2)
    for chunk in linked.chunks:
        offset = chunk["address"] - BASE
        image[offset:offset + len(chunk["data"])] = chunk["data"]
    hooks = []
    if include_format:
        for address, _, symbol in EDIT_REGIONS:
            image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols[symbol] & ~1)
            hooks.append({"address": hex(address), "symbol": symbol, "call": False})
        for address, symbol, call in (
            (0x080340A8, "domino_serializer_guard", False),
            (0x080343A4, "domino_common_format", True),
            (0x0803445E, "domino_common_format", True),
            (0x08044148, "domino_initialize", False),
        ):
            image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols[symbol] & ~1, link=call)
            hooks.append({"address": hex(address), "symbol": symbol, "call": call})
        version_offset = linked.symbols["domino_save_versions"] + 6 - BASE
        if image[version_offset] != 9:
            raise ValueError("Unexpected Domino save version")
        image[version_offset] = 10
        for address, expected, replacement in (
            (0x0803473A, b"\x09\x2b", b"\x0a\x2b"),  # largest accepted Domino version
        ):
            offset = address - BASE
            if image[offset:offset + 2] != expected:
                raise ValueError(f"Unexpected format instruction at {address:#x}")
            image[offset:offset + 2] = replacement
    if include_ui:
        for address, symbol in ((0x0800F594, "domino_note_editor"), (0x08044038, "domino_trigger_editor")):
            image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols[symbol] & ~1)
            hooks.append({"address": hex(address), "symbol": symbol, "call": False})
        address = 0x0805A954
        image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols["domino_input_activity"] & ~1, link=True)
        hooks.append({"address": hex(address), "symbol": "domino_input_activity", "call": True})
    if include_playback and not include_emitter:
        for address, symbol, expected in (
            (0x0803D592, "domino_note_probability", 0x08036B98),
            (0x0803D5D0, "domino_pitch_offset", 0x08047F5C),
            (0x0803CFE8, "domino_pitch_offset", 0x08047F5C),
            (0x0803D14C, "domino_pitch_offset", 0x08047F5C),
        ):
            offset = address - BASE
            if image[offset:offset + 4] != thumb_branch(address, expected, link=True):
                raise ValueError(f"Unexpected playback call at {address:#x}")
            image[offset:offset + 4] = thumb_branch(address, linked.symbols[symbol] & ~1, link=True)
            hooks.append({"address": hex(address), "symbol": symbol, "call": True})
        # The r7 HARMON tie adapter uses one absolute call to normalization.
        import struct
        target = struct.pack("<I", 0x08047F5D)
        start, end = CAVE - BASE, END - BASE
        if image[start:end].count(target) != 1:
            raise ValueError("Expected one HARMON tie normalization literal")
        offset = image.index(target, start, end)
        image[offset:offset + 4] = struct.pack("<I", linked.symbols["domino_pitch_offset"])
        hooks.append({"address": hex(BASE + offset), "symbol": "domino_pitch_offset", "literal": True})
    if include_emitter:
        address = 0x0803B716
        if image[address - BASE:address - BASE + 4] != baseline[address - BASE:address - BASE + 4]:
            raise ValueError("Articulation branch was overwritten before hook installation")
        image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols["domino_play_step_bridge"] & ~1)
        hooks.append({"address": hex(address), "symbol": "domino_play_step_bridge", "call": False})
        for address, symbol in (
            (0x08039E4C, "domino_prepare_trigger"),
            (0x0803B5E0, "domino_tick_bridge"),
            (0x08038EE4, "domino_reset_bridge"),
            (0x08047BC8, "domino_stop_bridge"),
        ):
            image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols[symbol] & ~1)
            hooks.append({"address": hex(address), "symbol": symbol, "call": False})
        if "OXI_DOMINO_START_TEMPO" in defines:
            address = 0x0803A44E
            if image[address - BASE:address - BASE + 4] != bytes.fromhex("b4f84410"):
                raise ValueError("Unexpected native Domino Start interval load")
            symbol = "domino_start_tempo_bridge"
            image[address - BASE:address - BASE + 4] = thumb_branch(address, linked.symbols[symbol] & ~1, link=True)
            hooks.append({"address": hex(address), "symbol": symbol, "call": True,
                          "original_bytes": "b4f84410", "scope": "Domino-only native sequence Start"})
        if "OXI_DOMINO_START_CLOCK" in defines:
            address = 0x0802B6FA
            if image[address-BASE:address-BASE+4] != thumb_branch(address, 0x0802A0C0, link=True):
                raise ValueError("Unexpected internal-clock Start call")
            if image[address-BASE-6:address-BASE] != bytes.fromhex("b3fbf1f3d362"):
                raise ValueError("Unexpected internal-clock period calculation/store")
            symbol = "domino_start_clock_bridge"
            image[address-BASE:address-BASE+4] = thumb_branch(address, linked.symbols[symbol] & ~1, link=True)
            hooks.append({"address": hex(address), "symbol": symbol, "call": True,
                          "original_bytes": "fef7e1fc",
                          "scope": "Global internal-clock Start only; external clock branches and running tempo edits unchanged"})
    assert len(image) == END - BASE
    report = {
        "status": "in development; component validation only; not released",
        "baseline_syx_sha256": manifest["output_syx_sha256"],
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "free_bytes": sum(end - start for start, end in linked.free_ranges),
        "format_enabled": include_format,
        "ui_enabled": include_ui,
        "playback_enabled": include_playback,
        "compact_emitter_enabled": include_emitter,
        "hooks": hooks,
        "sections": [{k: len(v) if k == "data" else v for k, v in chunk.items()} for chunk in linked.chunks],
    }
    if optimization is not None:
        report.update({"optimization_profile": optimization,
            "reserved_identity_region": [hex(a) for a in OPTIMIZED_IDENTITY_REGION],
            "contiguous_code_reserve": [] if parity else [hex(a) for a in OPTIMIZED_CODE_RESERVE],
            "free_ranges": [[hex(a), hex(b)] for a, b in linked.free_ranges]})
    if clock_search:
        report["small_section_placement"] = {
            "strategy": "bounded deterministic repacking below 32 bytes",
            "search_node_limit": clock_search, "ranges_added_or_enlarged": False,
            "historical_profiles_use_original_best_fit": True}
    if copy_reports:
        report["copy_block_compaction"] = copy_reports
    return bytes(image), linked, report


def build_extended(original, *, clang="clang", revision="r11", optimization=None):
    image, linked, report = build_candidate(original, clang=clang, include_format=True,
        include_ui=True, include_playback=True, include_emitter=True, revision=revision, optimization=optimization)
    _, baseline, inherited = build(original, clang=clang, revision="r7")
    if inherited["output_syx_sha256"] != "761314b1c34ccc48b6ac55cb2628d0527f64b089a2a3dae373cab53d6a4247e2":
        raise ValueError("The r7 baseline no longer matches its recorded image")
    source = Firmware.parse(original, "mki").image
    _, symbols, _, inline = assemble(clang, "r7")
    allowed = list(SAVE_REGIONS + UNUSED_SAVE_REGIONS + EMITTER_REGIONS)
    if optimization in ("domino_parity", "domino_repairs", "domino_trigger_c0", "domino_trigger_gate", "domino_start_tempo", "domino_start_clock", "domino_start_clock_update", "domino_legato"):
        allowed += [(start, end) for _, start, end, _ in PARITY_COPY_BLOCKS]
    if optimization == "domino_legato":
        allowed.extend((row[1], row[2]) for row in LEGATO_COPY_BLOCKS)
    allowed += [(start, end) for start, end, _ in COPY_REGIONS + EDIT_REGIONS]
    allowed += [INIT_REGION, PREPARE_REGION, NOTE_EDITOR_REGION, TRIGGER_EDITOR_REGION]
    for name, (start, end) in DOMINO_INLINE.items():
        unused = symbols["domino_save_voice"] if name == ".text.domino_save" else start + len(inline[name])
        allowed.append((unused, end))
    allowed += [(int(hook["address"], 16), int(hook["address"], 16) + 4) for hook in report["hooks"]]
    allowed.append((0x0803473A, 0x0803473C))
    for offset, (old, new) in enumerate(zip(baseline, image)):
        if old != new and not any(start <= BASE + offset < end for start, end in allowed):
            raise ValueError(f"Unreviewed change outside the extension regions: {BASE + offset:#x}")
    for start, end in ((BASE, BASE + 0x200), (0x08077FD0, CAVE)):
        if image[start - BASE:end - BASE] != source[start - BASE:end - BASE]:
            raise ValueError("Vector table or initialized SRAM changed")
    syx = Firmware("mki", image).encode()
    if len(syx) != len(original) or Firmware.parse(syx, "mki").image != image:
        raise ValueError("The MkI container size or round trip changed")
    report.update({
        "status": f"experimental {revision}; hardware validation pending",
        "base": "official MkI 6.0.8", "revision": revision, "model": "mki",
        "input_syx_sha256": SOURCE_SHA256,
        "output_syx_sha256": hashlib.sha256(syx).hexdigest(),
        "image_bytes": len(image), "syx_bytes": len(syx), "packets": len(image) // CHUNK_SIZE,
        "changed_image_bytes": sum(a != b for a, b in zip(source, image)),
        "changed_bytes_from_r7": sum(a != b for a, b in zip(baseline, image)),
        "symbols": {name: hex(address) for name, address in linked.symbols.items()},
        "permitted_r8_regions": [[hex(start), hex(end)] for start, end in sorted(set(allowed))],
        "pattern_format": {"Domino": 10, "bytes": 0xACF,
            "compatibility": "Loads older Domino records; older firmware rejects version 10"},
        "validation_limits": "Container and bounded instruction checks do not prove bootloader, physical I/O, timing or storage behavior",
    })
    return syx, image, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--revision", choices=("r8", "r9", "r10", "r11"), default="r11")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--clang", default="clang")
    args = parser.parse_args()
    if args.output is None:
        args.output = ROOT / f"firmware/experimental/oxi_one_6_0_8_domino_cv_{args.revision}.syx"
    syx, image, report = build_extended(args.input.read_bytes(), clang=args.clang, revision=args.revision)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(syx)
    args.output.with_suffix(".bin").write_bytes(image)
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items()
                     if key not in ("symbols", "sections", "hooks", "permitted_r8_regions")}, indent=2))


if __name__ == "__main__":
    main()
