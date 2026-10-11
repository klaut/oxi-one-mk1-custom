"""Native MkI tempo calculation and sequence Start in a bounded RAM fixture.

Unlike the earlier repeat fixtures, the period calculator is not replaced.
Tempo/rate/source RAM and clock instants are supplied; MIDI/CV hardware and
unrelated UI services retain the established substitutes. No device access.
"""
import struct

from domino_repeat_reference import FullMkIClockPlayback
from review_domino_reference import linked, ACC_OFF
from test_domino_extended_playback import STEPS, EXTRA

TEMPO = 0x20000014
START = 0x0803A0B0
PERIOD = 0x08047978


class NativePeriodPlayback(FullMkIClockPlayback):
    def __init__(self, *args, **kwargs):
        self.period_calls = []
        super().__init__(*args, **kwargs)

    def _hook(self, uc, address, size, user):
        if address == PERIOD:
            from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2
            self.period_calls.append({"bpm": self.u16(TEMPO),
                "lane": uc.reg_read(UC_ARM_REG_R1),
                "rate_modulation": uc.reg_read(UC_ARM_REG_R2)})
            return  # Execute the native instructions, including rate variation.
        super()._hook(uc, address, size, user)

    def u16(self, address):
        return struct.unpack("<H", self.uc.mem_read(address, 2))[0]

    def start_at(self, when):
        self.word(0x200092C8, when)
        self.word(0x2000A108, when)
        self.call(START, when, self.seq, 1, max_instructions=300000)

    def plan(self, lane):
        address = EXTRA + 0x40 + lane * 180
        count = self.byte_at(address)
        return [{"velocity": self.byte_at(address + 12 + i*12),
                 "on": self.read_word(address + 16 + i*12),
                 "off": self.read_word(address + 20 + i*12)} for i in range(count)]


def fixture(image, manifest=None, *, sequence=0, rate=5, correction=0,
            rate_modulation=0, note_repeats=4, trigger_repeats=4):
    m = NativePeriodPlayback(image, linked(manifest) if manifest else None,
                            sequence=sequence)
    m.byte(m.seq + 0xC4, correction)
    m.byte(m.seq + 0x24, rate)
    m.modulations[5] = rate_modulation
    m.program(0, (48, 52, 55), gate=50, velocity=75)
    m.byte(m.seq + 0xF6, 0)
    m.byte(m.seq + 0xF5, 3)
    for index in (1, 2, 3):
        m.byte(STEPS + index*17, 0)
    if manifest:
        m.settings(ACC_OFF)
        m.extension(0, 0, note_repeats)
        m.extension(0, 1, trigger_repeats | 3 << 4)
        m.extension(0, 2, 3)
        m.extension(0, 3, 13)
    return m


def stopped_tempo_change(m, old_bpm, new_bpm, *, when=100000):
    m.half(TEMPO, old_bpm)
    m.call(PERIOD, m.seq, 0, m.modulations.get(5, 0))
    old_interval = m.u16(m.seq + 0x44)
    m.byte(0x20006E19, 0)
    m.call(0x08047BC8, m.seq, 0)
    m.half(TEMPO, new_bpm)
    m.period_calls.clear()
    m.start_at(when)
    return {"old_bpm": old_bpm, "new_bpm": new_bpm,
            "old_interval": old_interval,
            "start_interval": m.u16(m.seq + 0x44),
            "start_period_calls": list(m.period_calls),
            "first_deadline": m.read_word(m.seq + 0x74),
            "start_anchor": m.read_word(m.seq + 0x54)}
