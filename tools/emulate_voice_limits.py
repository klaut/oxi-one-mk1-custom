"""Run the original MkI 6.0.8 CV/Gate limit routines on an ARM emulator.

These are isolated firmware-function tests, not a hardware or full-device
simulation. They never access MIDI, USB, calibration data, or a physical OXI.
"""
import argparse
import json
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                              UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

FLASH_BASE = 0x08004000
CV_ROUTINE = 0x0801866C
GATE_ROUTINE = 0x080185D0
RETURN_ADDRESS = 0x08001000
MODE_ADDRESS = 0x20000100
VOICE_ADDRESS = 0x20000200
MODE_NAMES = ("Mono", "Poly", "Chord", "Multitrack", "Stochastic", "Matriceal", "Domino")


class VoiceLimitEmulator:
    def __init__(self, image: bytes):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0x08000000, 0x100000)
        self.uc.mem_write(FLASH_BASE, image)
        self.uc.mem_map(0x20000000, 0x20000)

    def run(self, mode: int, voice: int, *, gate=False, direction=0) -> int:
        uc = self.uc
        uc.mem_write(MODE_ADDRESS, bytes([mode]))
        uc.mem_write(VOICE_ADDRESS, bytes([voice & 255]))
        uc.reg_write(UC_ARM_REG_R0, MODE_ADDRESS if gate else mode)
        uc.reg_write(UC_ARM_REG_R1, VOICE_ADDRESS)
        uc.reg_write(UC_ARM_REG_R2, direction & 0xFFFFFFFF)
        uc.reg_write(UC_ARM_REG_SP, 0x2001FF00)
        uc.reg_write(UC_ARM_REG_LR, RETURN_ADDRESS | 1)
        uc.emu_start((GATE_ROUTINE if gate else CV_ROUTINE) | 1, RETURN_ADDRESS, count=1000)
        if uc.reg_read(UC_ARM_REG_PC) != RETURN_ADDRESS:
            raise RuntimeError("Routine did not return within its instruction limit")
        return uc.mem_read(VOICE_ADDRESS, 1)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    emulator = VoiceLimitEmulator(args.image.read_bytes())
    rows = []
    for mode, name in enumerate(MODE_NAMES):
        rows.append({"mode": name, "id": mode,
                     "requested_display_voices": list(range(1,9)),
                     "result_cv_display_voices": [emulator.run(mode, v) + 1 for v in range(8)],
                     "result_gate_display_voices": [emulator.run(mode, v, gate=True) + 1 for v in range(8)]})
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
