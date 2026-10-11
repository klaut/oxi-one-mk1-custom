"""Bounded repeat references for the MkI Domino parity adaptation.

MkII executes note preparation, articulation, planning, accumulator, random
pitch, per-voice repeat service and release. Scale conversion, modulation
sources, groove and external output are explicit fixtures.
This is a musical call/state oracle, not hardware or complete-system emulation.
"""
import hashlib
from pathlib import Path
import sys

from firmware_machine import FirmwareMachine
from unicorn.arm_const import UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_domino_extended_scheduler import ClockPlayback

REF_SEQ, REF_STEPS, REF_EXTRA = 0x20004000, 0x2000A000, 0x20008000
REF_QUEUES = 0x2002666C
REFERENCE_SHA = "ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413"


def signed(value, bits=32):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


class MkIIRepeatMachine(FirmwareMachine):
    def __init__(self, *, sequence=0, full_clock=False, real_pitch=False):
        image = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        if hashlib.sha256(image).hexdigest() != REFERENCE_SHA:
            raise ValueError("Repeat reference requires pinned MkII 2.2.10")
        super().__init__(image, mki_init=False)
        self.seq = REF_SEQ
        self.full_clock = full_clock
        self.queue_base = REF_QUEUES + sequence * 0x5A0
        self.modulations = {}
        self.percent = 0
        self.raw_random = 0
        self.flow = 0
        self.note_probability = 1
        self.hold = 0
        self.rejected_degrees = set()
        self.now = 100
        self.output = []
        self.source_reads = []
        self.random_reads = []
        self.write(self.seq, bytes((sequence, 6)))
        self.word(self.seq + 8, REF_STEPS)
        self.word(self.seq + 12, REF_EXTRA)
        self.write(self.seq + 0x18, b"\xff" * 8)
        self.byte(self.seq + 0x2BB, 1)
        self.byte(self.seq + 0x803, 1)
        self.byte(self.seq + 0x810, 2)
        self.byte(self.seq + 0x11A, 63)
        self.half(self.seq + 0x58, 1000)
        self.half(self.seq + 0x5A, 1000)
        self.word(self.seq + 0xCC, 0xFFFFFFFF)
        self.write(REF_EXTRA + 0x402, bytes((0, 7, 0, 128, 0)))

        # Actual accumulator and random-pitch instructions consume these
        # controlled inputs; their internal state and branches remain real.
        self.stub(0x0807AE58, lambda m, a: self._random("percent", self.percent))
        self.stub(0x0807ADF8, lambda m, a: self._random("raw", self.raw_random))
        self.stub(0x0807C888, lambda m, a: self.flow)
        self.stub(0x08067DEC, lambda m, a: self.note_probability)
        self.stub(0x0805D496, lambda m, a: self.hold)
        self.stub(0x08030E84, self._modulation)
        for address in (0x08031F8A, 0x080654EC, 0x0806547C, 0x0806555C,
                        0x080604EC, 0x080605A8, 0x080653F4, 0x08065434,
                        0x0805FF14, 0x08061790, 0x080366B0, 0x0805C498,
                        0x08067B1C, 0x08047320, 0x0804FB40):
            self.stub(address)
        if not real_pitch:
            self.stub(0x0805D252)  # Normalization omitted in identity-pitch fixtures.
            self.stub(0x08067210, self._quantize)
            self.stub(0x08067350, self._quantize)
        self.stub(0x08025638, lambda m, a: self.output.append(("midi_on", *a)))
        self.stub(0x0802569C, lambda m, a: self.output.append(("midi_off", *a[:3])))
        self.stub(0x0800BB78, self._cv_on)
        self.stub(0x0800C114, lambda m, a: self.output.append(("cv_off_initial", *a)))
        self.stub(0x0800C4FC, lambda m, a: self.output.append(("cv_off_repeat", *a[:3])))
        # Keep this fixture to the active note burst. Trigger scheduling is
        # compared separately rather than booting an uninitialized sequencer.
        if not full_clock:
            self.stub(0x080482BC)
        else:
            inactive = 0x20030000
            self.byte(inactive + 1, 6)
            self.byte(inactive + 0x2BB, 1)
            self.byte(inactive + 0x7F2, 1)
            self.stub(0x0805BF68, lambda m, a: self.seq if a[0] == sequence else inactive)
            self.stub(0x0801FC6C, 1)  # External clock, no incoming edge in these calls.
            self.stub(0x080111E8, 1)  # Supplied hardware clock pin state.
            self.stub(0x080264AC, lambda m, a: self.now)
            for address in (0x08027918, 0x0801FD9C, 0x08024D3C,
                            0x080262AC, 0x08026478, 0x0802A904,
                            0x0805E150, 0x080603F4):
                self.stub(address)
            self.half(self.u32(0x08026D34), 2)
            self.byte(self.seq + 0xF8, 1)
            self.byte(self.seq + 0x119, 63)
            self.byte(self.seq + 0x12A, 3)

    def _random(self, name, value):
        self.random_reads.append((name, value))
        return value

    def _quantize(self, machine, args):
        if signed(args[1]) in self.rejected_degrees:
            return -1
        return signed(args[1]) + signed(args[2])

    def _modulation(self, machine, args):
        value = self.modulations.get(args[1], 0)
        self.source_reads.append((args[1], value))
        return value

    def _cv_on(self, machine, args):
        sp = self.uc.reg_read(UC_ARM_REG_SP)
        self.output.append(("cv_on", *args, self.u32(sp), self.u32(sp + 4)))

    def program(self, notes=(40, 44, 47, 52), *, index=0, gate=50, glide=0,
                velocity=75, repeats=4, duration=1, c0=0, c1=0,
                initial_random=0, repeat_random=0, repeat_probability=0, offset=0,
                accumulator=(1, 2, 0, 7, 0, 0, 0, -128, 0)):
        step = bytearray(27)
        step[0] = 2
        step[1:5] = bytes(n & 255 for n in notes) + b"\xff" * (4 - len(notes))
        step[5:8] = bytes((len(notes), velocity, gate))
        step[10] = offset & 255
        step[11] = glide
        step[12] = (initial_random & 15) << 4
        step[13] = (repeat_random & 15) << 4 | repeat_probability
        step[15] = repeats | (duration - 1) << 4
        step[17] = (c0 & 15) | (c1 & 15) << 4
        step[18:27] = bytes(n & 255 for n in accumulator)
        self.write(REF_STEPS + index * 27, step)
        self.byte(self.seq + 0x14C, index)

    def clear_observations(self):
        self.output.clear()
        self.source_reads.clear()
        self.random_reads.clear()

    def start(self, when=100):
        self.now = when
        self.word(self.seq + 0x98, when)
        self.clear_observations()
        self.call(0x08047A94, self.seq, 1, when)
        return list(self.output)

    def tick(self, when):
        self.now = when
        self.clear_observations()
        if self.full_clock:
            self.word(self.u32(0x08026D38), when)
            self.call(0x08026AB4)
        else:
            self.call(0x08068FD8, when, self.seq)
            self.call(0x08068F28, when, self.seq)
        return list(self.output)

    def plan(self, voice=1):
        queue = self.queue_base + voice * 180
        return [(self.u8(queue + 12 + i * 12), self.u32(queue + 16 + i * 12),
                 self.u32(queue + 20 + i * 12)) for i in range(self.u8(queue))]

    def pitches(self):
        return [event[2] for event in self.output if event[0] == "midi_on"]

    def accumulator_state(self, index=0):
        return self.read(REF_STEPS + index * 27 + 18, 9), self.read(REF_EXTRA + 0x402, 5)


class ObservedMkIPlayback(ClockPlayback):
    """Actual MkI clock and output routes with observable modulation inputs."""
    def __init__(self, *args, **kwargs):
        self.source_reads = []
        self.random_reads = []
        self.hold_override = None
        self.rejected_degrees = set()
        super().__init__(*args, **kwargs)

    def _hook(self, uc, address, size, user):
        from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2
        if not self.real_pitch and address in (0x0803EC44, 0x0803F000):
            degree = signed(uc.reg_read(UC_ARM_REG_R1))
            self._ret(-1 if degree in self.rejected_degrees else degree + signed(uc.reg_read(UC_ARM_REG_R2)))
            return
        if address == 0x08047B90 and self.hold_override is not None:
            self._ret(self.hold_override)
            return
        if address == 0x08055A6C:
            self.random_reads.append(("percent", self.percent))
        if address == 0x08055AA0:
            self.random_reads.append(("raw", self.raw_random))
        if address == 0x080433EC:
            target = uc.reg_read(UC_ARM_REG_R1)
            self.source_reads.append((target, self.modulations.get(target, 0)))
        super()._hook(uc, address, size, user)

    def tick(self, when):
        self.source_reads.clear()
        self.random_reads.clear()
        return super().tick(when)


class NativeMkIModulationPlayback(ObservedMkIPlayback):
    """Execute the stock modulation router and Domino MOD-source lookup.

    LFO sample bytes and MOD lane values are supplied in their actual RAM
    locations. No value is returned by a modulation-router substitute. Source
    generation and analog/MIDI input acquisition remain outside this fixture.
    """
    def _hook(self, uc, address, size, user):
        from unicorn.arm_const import UC_ARM_REG_R1
        if address == 0x080433EC:
            self.source_reads.append((uc.reg_read(UC_ARM_REG_R1), "native router"))
            return
        super()._hook(uc, address, size, user)

    def sources(self, *, pitch=2, octave=1, velocity=5, gate=10, glide=7):
        self.byte(self.seq + 0x323, 1)
        self.byte(self.seq + 0x324, 0)
        self.byte(self.seq + 0x325, -3)
        self.byte(self.seq + 0x334, pitch + 3)
        self.byte(self.seq + 0x32D, 2)
        self.byte(self.seq + 0x32E, 0)
        self.byte(self.seq + 0x32F, 0)
        self.byte(self.seq + 0x335, octave)
        for lane, (target, value) in enumerate(((0, velocity), (3, gate), (8, glide))):
            self.byte(self.seq + 0x158 + lane, target)
            self.byte(self.seq + 0x160 + lane, 100)
            self.byte(self.seq + 0x188 + lane, 1)
            self.byte(self.seq + 0x1D0 + lane, 0)
            from test_domino_extended_playback import STEPS
            self.byte(STEPS + 13 + lane, value)


class FullMkIClockPlayback(ObservedMkIPlayback):
    """Real top clock, trigger advancement and deadline preparation.

    Supply a constant clock period instead of generating it from tempo/rate
    inputs, matching the full-clock MkII fixture. The project notification
    pointer names a bounded RAM fixture. No alternate clock code is injected.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.byte(self.seq + 0xC4, 1)
        self.word(self.read_word(0x0803987C), 0x20016000)

    def _hook(self, uc, address, size, user):
        if address == 0x08047978:
            self._ret()
            return
        super()._hook(uc, address, size, user)


class MkIIEditorMachine(MkIIRepeatMachine):
    """Real field resolver and editors; display and pad count are fixtures."""
    def __init__(self):
        super().__init__()
        for address in (0x08086A54, 0x0801A7EA, 0x08087D0C, 0x0801AEA4,
                        0x0801ADBC, 0x0800F8E0):
            self.stub(address)
        self.stub(0x08036448)
        self.stub(0x08079548, 1)
        self.stub(0x0805D4D0, 0x20034000)
        self.stub(0x0805C304)
        self.stub(0x08035D78)
        self.encoders, self.buttons, self.pointers = 0x20032000, 0x20032100, 0x20032200

    def edit(self, field, delta=0, reset=False, *, trigger=False):
        self.write(self.encoders, bytes(4))
        self.write(self.buttons, bytes(12))
        selectors = 0x20032300
        self.write(selectors, bytes(4))
        self.call(0x08038E94, self.seq, 0, 0, 0, stack=(self.pointers,))
        if field < 8:
            encoder = field % 4
        else:
            encoder = {8: 0, 9: 1, 10: 2, 11: 3, 12: 1, 13: 3, 14: 2, 15: 1}[field]
        self.byte(self.encoders + encoder, delta)
        self.byte(self.buttons + 8 + encoder, int(reset))
        if field < 4:
            repeat = REF_STEPS + (14 if trigger else 15)
            contour = REF_STEPS + (16 if trigger else 17)
            self.call(0x08039DBC, self.seq, repeat, contour, self.encoders,
                      stack=(self.buttons, selectors))
        elif field < 8:
            self.write(self.u32(0x080387DC), b"\1" * 4)
            self.call(0x080386AC, self.seq, *(self.u32(self.pointers + i * 4) for i in (6, 7, 8)),
                      stack=(self.encoders, self.buttons))
        elif field == 15 or (field in (10, 11) and self.u8(REF_EXTRA + 0x402)):
            self.write(self.u32(0x0803982C), b"\1" * 4)
            # No selected range: this call changes only the global controls.
            self.byte(self.seq + 0x131, 1)
            self.byte(self.seq + 0x139, 0)
            self.call(0x08039708, self.seq, self.buttons, self.encoders, 0)
        else:
            choices = bytearray(4)
            if field in (12, 13, 14):
                choices[encoder] = 1
            self.write(self.u32(0x0805EEA8), choices)
            self.call(0x0805EC2C, self.seq, self.encoders, self.buttons, 0)
