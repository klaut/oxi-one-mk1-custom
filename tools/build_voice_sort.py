"""Bounded allocation compaction and ascending-voice option, offline only."""
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_GRP_JUMP, CS_GRP_CALL
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC

from build_allocation_repair import build_repair, SOURCE, ROOT, BASE, sha
from build_allocation_repair import CAPACITY
from build_unison_candidate import EXTERNALS as UNISON_EXTERNALS
from build_domino_patch import thumb_branch
from oxi_syx import Firmware
from thumb_link import compile_thumb, link

# Exact Custom19/Unison-repaired instructions. Used literal words between
# blocks are retained; the four unused pool fragments have separate entries.
# Only the named entries remain externally callable.
BLOCKS = (
    (0x080196ca, 0x0801976a, "864086fde851e021f633b591a576cae42736309acc4cea8040646957382ef610", "voice_gate_acquire"),
    (0x0801981a, 0x08019834, "369979125b34edf3c80ffe8ac6b23ee7ec8273e9d50b985eb1df0072fd6e0c94", "voice_cv_acquire"),
    (0x08019864, 0x080198e0, "889b390ad3173455ee569f2db707dc0df6e3eb3aac0c46d2d422a1512c30babf", None),
    (0x08019c1c, 0x08019d54, "2906d552f00b1b516d2e6730325351a841b4a85e8862c723beae1eaee485ee5e", None),
    (0x08019092, 0x0801913c, "433a0192a115dae2552219ed8bcc56b14ca1abf99156eeebfd9e7070143fb65f", "voice_gate_release"),
    (0x08019222, 0x080192b2, "1564bf9d21f2874b87fe0f64e654962d89f5ee7bb8f43bdc114520c76deca3da", "voice_cv_release"),
    (0x080193c2, 0x08019426, "4e11596cd82a960f02404b23ada5a284eee936aadd1299a5e1130841aa70a81f", None),
    (0x080194aa, 0x080194d6, "45b7f814aa8083808c6406136a0f5284ecb4b2080175c6403669cf7f65d1a948", None),
    (0x0801a458, 0x0801a5c8, "2afdd636fd64874247264de754772d606116cc2c0c85776f2d60dba3573d6251", "voice_cleanup_assignment"),
    (0x0801aa14, 0x0801aa9e, "ee114366f81f69b98065d399f87d02960430808ff5a24197f45ff982c6cefa54", "voice_reset_startup_bridge"),
    (0x08019850, 0x08019858, "572c6625384d982492adf1534b2a34ae711f27e7cbde508da0bea5262235e734", None),
    (0x08019bec, 0x08019bf0, "9607569ae793a09c7a2f5ec9028feaba66b2df91f71c432e5efc6a33b0189dd8", None),
    (0x08019314, 0x08019318, "9607569ae793a09c7a2f5ec9028feaba66b2df91f71c432e5efc6a33b0189dd8", None),
    (0x08019320, 0x08019324, "3a059228a56f001b37c70d1e6f9791fa82ab2675ffdcbc5692c85b95555ec312", None),
)

EXTERNALS = {
    "gate_on_continue": 0x0801976b, "note_on_return": 0x0801968b,
    "cv_on_continue": 0x080198e1, "gate_on_entry": 0x080196bf,
    "gate_off_continue": 0x0801913d, "cv_off_continue": 0x080192b3,
    "gate_off_entry": 0x08019077,
    "native_reset_startup_continue": 0x0801aa9f,
    "native_capacity": 0x08019e2d,
}

LITERAL_POOLS = ((0x08019834, 0x08019864), (0x08019bec, 0x08019c1c),
                 (0x08019304, 0x08019324))


def audit_reclaimed(image, blocks, *, replaced_sources=()):
    """Reject surviving immediate branches, literal loads, and pointer words.

    This is a conservative static reference check, not whole-program proof.
    Replacement entry points are the only surviving references allowed.
    """
    inside = lambda a: any(start <= a < end for start, end, _, _ in blocks)
    entries = {a for a, _, _, symbol in blocks if symbol}
    d = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    d.detail = True
    d.skipdata = True
    for a, z in ((BASE, 0x08063264), (0x08078328, BASE + len(image))):
        for i in d.disasm(image[a-BASE:z-BASE], a):
            if not i.id or inside(i.address) or i.address in replaced_sources or any(a <= i.address < b for a,b in LITERAL_POOLS): continue
            if i.group(CS_GRP_JUMP) or i.group(CS_GRP_CALL):
                for op in i.operands:
                    if op.type == ARM_OP_IMM and inside(op.imm) and op.imm not in entries:
                        raise ValueError(f"Surviving branch enters recovered code: {i.address:#x} -> {op.imm:#x}")
            for op in i.operands:
                if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC:
                    target = ((i.address + 4) & ~3) + op.mem.disp
                    if inside(target):
                        raise ValueError(f"Surviving literal read enters recovered code: {i.address:#x} -> {target:#x}")
    for offset in range(0, len(image) - 3, 2):
        if inside(BASE + offset): continue
        target = struct.unpack_from("<I", image, offset)[0]
        if inside(target & ~1) and target & ~1 not in entries:
            raise ValueError(f"Possible pointer to recovered code at {BASE + offset:#x}: {target:#x}")


def build_compact(original, *, sorted_option=False):
    _, source, manifest = build_repair(original)
    for a, b, digest, _ in BLOCKS:
        if digest and sha(source[a-BASE:b-BASE]) != digest:
            raise ValueError(f"Allocation block changed at {a:#x}")
    audit_reclaimed(source, BLOCKS)
    ranges = [(a + (4 if symbol else 0), b) for a, b, _, symbol in BLOCKS]
    objects = [("voice_slots.c", compile_thumb(ROOT / "patch/voice_slots.c"))]
    objects.append(("voice_reset.c", compile_thumb(ROOT / "patch/voice_reset.c")))
    for bridge in (1, 2, 3, 4, 6):
        objects.append((f"voice_slot_bridges_{bridge}.S", compile_thumb(
            ROOT / "patch/voice_slot_bridges.S", defines=(f"BRIDGE={bridge}",))))
    externals = dict(EXTERNALS)
    hooks = []
    if sorted_option:
        for name in ("voice_sorted.c", "voice_sorted_bridges.S"):
            objects.append((name, compile_thumb(ROOT / "patch" / name)))
        ranges += [tuple(int(v,16) for v in r) for r in manifest["free_ranges"]]
        externals.update({"native_note_on": 0x08019529, "native_note_off": 0x08018fb9,
            "native_gate": 0x08016a45, "native_indexed_on": 0x08019563,
            "native_indexed_off": 0x08018fd7, "note_off_return": 0x08019081,
            "domino_on_adapter": 0x08078329, "domino_off_adapter": 0x08078349})
        externals.update({"native_sequence_stop": 0x080316c3, "native_setting": 0x0801627d})
        hooks = [(0x08019554, "voice_sorted_on_bridge"),
                 (0x08018fcc, "voice_sorted_off_bridge"),
                 (0x08038ee4, "voice_sorted_stop"),
                 (0x08016488, "voice_sorted_setting")]
        ranges += [(0x0801648c,0x08016494)]
        audit_reclaimed(source, ((0x08016488,0x08016494,None,"voice_sorted_setting"),))
        # Repack only our new allocation helpers to use the bounded holes.
        # Existing Domino sections and native output routines retain addresses.
        a, b = CAPACITY
        audit_reclaimed(source, (*BLOCKS, (a,b,None,"voice_capacity")),
                        replaced_sources=(0x0801936e, 0x08019492))
        ranges = [(x,y) for x,y in ranges if y <= a or x >= b]
        ranges.append((a+4,b))
        for name in ("voice_capacity.c", "unison_release.S"):
            objects.append((name, compile_thumb(ROOT / "patch" / name)))
        externals.update(UNISON_EXTERNALS)
        hooks += [(a,"voice_capacity"), (0x0801936e,"unison_cv_fallback"),
                  (0x08019492,"unison_gate_fallback")]
        manifest["sections"] = [s for s in manifest["sections"] if not a <= s["address"] < b]
    result = link(objects, ranges, externals=externals, small_section_search=1000000, small_section_threshold=256)
    image = bytearray(source)
    # Fill only explicitly recovered native blocks. Existing tiny padding holes
    # can be odd-sized and retain their original padding if no section fits.
    if sorted_option:
        image[CAPACITY[0]-BASE:CAPACITY[1]-BASE] = b"\x00\xbf" * ((CAPACITY[1]-CAPACITY[0])//2)
        image[0x0801648c-BASE:0x08016494-BASE] = b"\x00\xbf" * 4
    for a, b, _, symbol in BLOCKS:
        image[a-BASE:b-BASE] = b"\x00\xbf" * ((b-a)//2)
        if symbol:
            image[a-BASE:a-BASE+4] = thumb_branch(a, result.symbols[symbol] & ~1)
    for c in result.chunks:
        image[c["address"]-BASE:c["address"]-BASE+len(c["data"])] = c["data"]
    for address, symbol in hooks:
        image[address-BASE:address-BASE+4] = thumb_branch(address, result.symbols[symbol] & ~1)
    chunks = [{k: len(v) if k == "data" else v for k,v in c.items()} for c in result.chunks]
    manifest["sections"] += chunks
    manifest["symbols"].update({k: hex(v) for k,v in result.symbols.items()})
    old_free = [] if sorted_option else [tuple(int(v,16) for v in r) for r in manifest["free_ranges"]]
    manifest["free_ranges"] = [[hex(a),hex(b)] for a,b in sorted(old_free+result.free_ranges)]
    manifest["free_bytes"] = sum(b-a for a,b in old_free+result.free_ranges)
    manifest["compaction_blocks"] = [[hex(a),hex(b),sha(source[a-BASE:b-BASE]),s] for a,b,_,s in BLOCKS]
    # The compact helpers replace the intermediate build's in-place slot
    # accounting fragments. Keep those only as explicitly historical metadata.
    repair = manifest["unison_repair"]
    repair["intermediate_accounting_reference"] = repair.pop("accounting")
    repair["current_accounting"] = "Shared voice_acquire and voice_release helpers; active slots counted once"
    if sorted_option:
        manifest["capacity_compaction"]["current_entry"] = hex(CAPACITY[0])
        manifest["capacity_compaction"]["current_body"] = hex(result.symbols["voice_capacity"] & ~1)
        manifest["capacity_compaction"]["placement"] = "Entry branch plus globally packed allocation helpers"
    manifest["permitted_allocation_regions"] += [[hex(a),hex(b)] for a,b,_,_ in BLOCKS]
    manifest["permitted_allocation_regions"] += [[hex(a),hex(a+4)] for a,_ in hooks]
    if sorted_option:
        manifest["permitted_allocation_regions"] += [[hex(a),hex(b)] for a,b in ranges]
    image = bytes(image)
    syx = Firmware("mki", image).encode()
    manifest["image_sha256"] = sha(image)
    manifest["output_syx_sha256"] = sha(syx)
    manifest["sorted_voice_option"] = sorted_option
    # All differences from the repaired parent must belong to declared blocks,
    # hooks, or the parent's already-audited free ranges.
    allowed = [(int(a,16),int(b,16)) for a,b in manifest["permitted_allocation_regions"]]
    if any(x != y and not any(a <= BASE+i < b for a,b in allowed)
           for i,(x,y) in enumerate(zip(source,image))):
        raise ValueError("Change outside the declared allocation regions")
    return syx, image, manifest


if __name__ == "__main__":
    _, _, report = build_compact(SOURCE.read_bytes())
    print({k: report[k] for k in ("image_sha256", "free_bytes", "free_ranges")})
