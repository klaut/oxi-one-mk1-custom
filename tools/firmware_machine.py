"""Isolated Thumb-function runner for the feature audit, with explicit stubs.

No device interfaces, no complete-system or electrical emulation. Optional
peripheral memory is plain test RAM and cannot establish peripheral behavior.
"""
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

BASE = 0x08004000
RETURN = 0x08001000
SP = 0x2003F000
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
         UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)


class FirmwareMachine:
    def __init__(self, image, *, mki_init=True, peripheral_ram=False):
        self.image = image
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0x08000000, 0x100000)
        self.uc.mem_write(BASE, image)
        self.uc.mem_map(0x20000000, 0x40000)
        self.uc.mem_map(0x10000000, 0x10000)
        if peripheral_ram:
            self.uc.mem_map(0x40000000, 0x100000)
        if mki_init:
            self.uc.mem_write(0x20000000, image[0x08077FD0 - BASE:0x08078328 - BASE])
        self.uc.reg_write(UC_ARM_REG_C1_C0_2, 0xF << 20)
        self.uc.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.events = []
        self.stubs = {}
        self.hooks = []

    def write(self, address, data):
        self.uc.mem_write(address, bytes(data))

    def read(self, address, size):
        return bytes(self.uc.mem_read(address, size))

    def byte(self, address, value):
        self.write(address, bytes([value & 255]))

    def u8(self, address):
        return self.read(address, 1)[0]

    def half(self, address, value):
        self.write(address, struct.pack("<H", value & 0xFFFF))

    def u16(self, address):
        return struct.unpack("<H", self.read(address, 2))[0]

    def word(self, address, value):
        self.write(address, struct.pack("<I", value & 0xFFFFFFFF))

    def u32(self, address):
        return struct.unpack("<I", self.read(address, 4))[0]

    def cstring(self, address, limit=80):
        return self.read(address, limit).split(b"\0", 1)[0].decode("ascii", "replace")

    def stub(self, address, result=0, *, name=None):
        if address in self.stubs:
            self.stubs[address] = (result, name)
            return
        self.stubs[address] = (result, name)

        def hook(uc, pc, size, user):
            action, label = self.stubs[pc]
            args = tuple(uc.reg_read(reg) for reg in REGS)
            if label:
                self.events.append((label, *args))
            value = action(self, args) if callable(action) else action
            uc.reg_write(UC_ARM_REG_R0, (value or 0) & 0xFFFFFFFF)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

        self.hooks.append(self.uc.hook_add(UC_HOOK_CODE, hook, begin=address, end=address))

    def call(self, address, *args, stack=(), instruction_limit=500000,
             check_abi=True, stop_at=None):
        """Run to return, or stop before an explicitly named non-returning boundary.

        A stop_at run checks only the path to that address. It cannot check the
        function's return ABI or any behavior at/after the boundary.
        """
        uc = self.uc
        for reg, value in zip(SAVED, range(0xAA000004, 0xAA00000C)):
            uc.reg_write(reg, value)
        before = tuple(uc.reg_read(r) for r in SAVED)
        for index, reg in enumerate(REGS):
            uc.reg_write(reg, (args[index] if index < len(args) else 0) & 0xFFFFFFFF)
        for index, value in enumerate(stack):
            self.word(SP + index * 4, value)
        uc.reg_write(UC_ARM_REG_SP, SP)
        uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        try:
            uc.emu_start(address | 1, stop_at or RETURN, count=instruction_limit)
        except Exception as error:
            raise RuntimeError(f"Function {address:#x} failed at PC {uc.reg_read(UC_ARM_REG_PC):#x}") from error
        if uc.reg_read(UC_ARM_REG_PC) != (stop_at or RETURN):
            raise AssertionError(f"Function {address:#x} exceeded its instruction bound")
        if check_abi and stop_at is None and (uc.reg_read(UC_ARM_REG_SP) != SP or tuple(uc.reg_read(r) for r in SAVED) != before):
            raise AssertionError(f"Function {address:#x} corrupted SP or saved registers")
        return uc.reg_read(UC_ARM_REG_R0)
