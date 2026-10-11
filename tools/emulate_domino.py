"""Bounded off-device execution of MkI firmware paths with Unicorn.

Executes the actual Thumb playback, output-routing, selector, reset and stop
instructions. MIDI, GPIO gate writes, CV envelope release and external musical
helpers are instrumented/stubbed. This is NOT boot, timing, voltage, peripheral,
USB-update or hardware validation. Never opens a device.
"""
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

BASE = 0x08004000
RETURN = 0x08001000
SEQ = 0x10001860
MAP = 0x20010000
STEPS = 0x20011000
EXTRA = 0x20012000
SP = 0x2001F000
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
         UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)


class DominoEmulator:
    def __init__(self, image, *, sequence=0, voices=(0, 1, 2, 3)):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc = self.uc
        uc.mem_map(0x08000000, 0x100000)
        uc.mem_write(BASE, image)
        uc.mem_map(0x20000000, 0x20000)
        uc.mem_map(0x10000000, 0x10000)
        uc.mem_write(0x20000000, image[0x08077FD0 - BASE:0x08078328 - BASE])
        uc.reg_write(UC_ARM_REG_C1_C0_2, 0xF << 20)
        uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.seq = SEQ + 0x638 * sequence
        self.events = []
        self.last_domino_notes = ()
        self.gates = [0] * 8
        self.trace = []
        self.write(self.seq, bytes([sequence, 6]))
        self.word(self.seq + 4, STEPS)
        self.word(self.seq + 8, EXTRA)
        self.write(self.seq + 0xC, b"\xff" * 8)
        self.write(self.seq + 0x1C, bytes([50]) * 8)
        self.word(self.seq + 0x94, 0xFFFFFFFF)
        self.byte(self.seq + 0x2E4, 1)
        self.byte(self.seq + 0x2E6, 2)
        self.word(0x20006C78, MAP)
        self.write(MAP, b"\xff" * 96)
        for port, voice in enumerate(voices):
            self.byte(MAP + port, sequence)
            self.byte(MAP + 8 + port, 0)
            self.byte(MAP + 16 + port, voice)
            self.byte(MAP + 24 + port, 0)
            self.byte(MAP + 32 + port, 0)
            self.byte(MAP + 40 + port, 0)
            self.byte(MAP + 48 + port, sequence)
            self.byte(MAP + 56 + port, 0)
            self.byte(MAP + 64 + port, voice)
            self.byte(MAP + 72 + port, 0)
            self.byte(0x10000000 + port * 0x6C + 0x30, 50)
        for allocator in (0x2000983C, 0x20009884):
            addr = allocator + sequence * 18
            self.write(addr, bytes(8) + bytes(range(7, -1, -1)) + bytes([len(voices), 0]))
        self.byte(0x20000018 + 0x18, 0)
        uc.hook_add(UC_HOOK_CODE, self._hook)

    def write(self, address, data):
        self.uc.mem_write(address, data)

    def byte(self, address, value):
        self.write(address, bytes([value & 255]))

    def word(self, address, value):
        self.write(address, struct.pack("<I", value & 0xFFFFFFFF))

    def read_word(self, address):
        return struct.unpack("<I", self.uc.mem_read(address, 4))[0]

    def _ret(self, result=0):
        self.uc.reg_write(UC_ARM_REG_R0, result & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def _hook(self, uc, address, size, user):
        self.trace.append(address)
        if len(self.trace) > 40:
            self.trace.pop(0)
        args = tuple(uc.reg_read(r) for r in REGS)
        if address == 0x0802907C:
            self.events.append(("midi_on", *args))
            self._ret()
        elif address == 0x08028FF8:
            self.events.append(("midi_off", *args[:3]))
            self._ret()
        elif address == 0x08019528:
            sp = uc.reg_read(UC_ARM_REG_SP)
            self.events.append(("cv_on", *args, self.read_word(sp), self.read_word(sp + 4)))
        elif address == 0x08018FB8:
            self.events.append(("cv_off", *args))
        elif address == 0x08016A44:
            self.events.append(("gate", *args[:3]))
            self.gates[args[1]] = args[0]
            self._ret()
        elif address == 0x080169B8:
            self.events.append(("envelope_release", args[0], args[1]))
            self.byte(args[0] + 0x16, 0)
            self._ret()
        elif address in (0x080159B0, 0x080433EC, 0x08037500, 0x08047F5C,
                         0x08043904, 0x08029200, 0x08029910):
            self._ret(0)
        elif address == 0x08036B98:
            self._ret(1)  # deterministic probability succeeds
        elif address in (0x0803EC44, 0x0803F000):
            self._ret(args[1])  # identity scale quantization
        elif address == 0x0803F744 or address == 0x0803F700:
            self._ret(0)  # transpose / velocity variation
        elif address == 0x08036708:
            self._ret(1000)  # deterministic clock deadline

    def call(self, address, *args, stack=(), max_instructions=100000):
        uc = self.uc
        for reg, val in zip(SAVED, range(0xAA000004, 0xAA00000C)):
            uc.reg_write(reg, val)
        before = tuple(uc.reg_read(r) for r in SAVED)
        for reg, value in zip(REGS, args):
            uc.reg_write(reg, value & 0xFFFFFFFF)
        for index, value in enumerate(stack):
            self.word(SP + 4 * index, value)
        uc.reg_write(UC_ARM_REG_SP, SP)
        uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        try:
            uc.emu_start(address | 1, RETURN, count=max_instructions)
        except Exception as error:
            raise RuntimeError(f"Emulation failed at {uc.reg_read(UC_ARM_REG_PC):#x}; "
                               f"last PCs: {[hex(x) for x in self.trace]}") from error
        if uc.reg_read(UC_ARM_REG_PC) != RETURN:
            raise AssertionError("Routine did not return within its instruction budget")
        if uc.reg_read(UC_ARM_REG_SP) != SP or tuple(uc.reg_read(r) for r in SAVED) != before:
            raise AssertionError("Stack or callee-saved registers were corrupted")

    def step(self, notes=(60, 64, 67, 72), *, gate=50, glide=0, velocity=100,
             previous_gate=50, previous_active=False, previous_notes=None):
        self.write(STEPS, bytes(0x22))
        self.byte(STEPS, 2)
        self.write(STEPS + 1, bytes(notes) + b"\xff" * (4 - len(notes)))
        self.byte(STEPS + 5, len(notes))
        self.byte(STEPS + 6, velocity)
        self.byte(STEPS + 7, gate)
        self.byte(STEPS + 9, 100)
        self.byte(STEPS + 12, glide)
        self.byte(STEPS + 17, 2 if previous_active else 0)
        previous_notes = self.last_domino_notes if previous_notes is None else previous_notes
        self.write(STEPS + 18, bytes(previous_notes) + b"\xff" * (4 - len(previous_notes)))
        self.byte(STEPS + 22, len(previous_notes))
        self.byte(STEPS + 24, previous_gate)
        self.byte(self.seq + 0x107, 0)
        self.byte(self.seq + 0xE6, 1)
        self.byte(self.seq + 0xF6, 15)
        self.byte(self.seq + 0x258, 1)
        self.call(0x0803B5E0, 100, self.seq)
        self.last_domino_notes = tuple(notes)

    def pitches(self):
        return [struct.unpack("<h", self.uc.mem_read(0x10000000 + i * 0x6C + 0x18, 2))[0]
                for i in range(8)]
