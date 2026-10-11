"""Scanned Stop, Shift/encoder tempo edit and Play with native timer setup.

This extends the clock fixture's UI coverage; it does not make its peripheral
model into a chip emulator. Custom16 still passes this model despite its failed
physical capture. Electrical samples, timer events and output I/O are supplied.
"""
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

from domino_start_clock_playback import ClockedPlayFixture, NOW
from domino_start_clock_reference import (
    HANDLE, TEMPO, CLOCK_PENDING, CR1, CEN, ARR, SR, TIMER_IRQ)
from test_domino_ui import ENCODERS

BACKUP_TEMPO = 0x200001E0
TEMPO_SETTER = 0x0802A180


class EditedClockPlayFixture(ClockedPlayFixture):
    def stub(self, address, *args, **kwargs):
        # A real Shift press/release is needed for the global tempo editor.
        if address in (0x08055AE8, 0x08055BE8):
            return
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence):
        super().__init__(image, sequence)
        # Include the later channel setup omitted by the original timer slice.
        # TIM3 has no selected slave mode; its master settings are also zero.
        self.byte(0x20009D84+0x3D, 1)
        self.call(0x0801C766, stop_at=0x0801C876, check_abi=False)
        self.byte(HANDLE+0x3D, 1)
        self.call(0x0801C876, stop_at=0x0801C91E, check_abi=False)
        self.timer.registers[SR] = 0  # Consumed initialization IRQ supplied.
        self.boot_timer_state = {
            "TIM3_CR1": self.u32(0x40000400),
            "TIM3_CR2": self.u32(0x40000404),
            "TIM3_SMCR": self.u32(0x40000408),
            "TIM5_CR1": self.timer.registers[CR1],
            "TIM5_CR2": self.timer.registers[4],
            "TIM5_SMCR": self.timer.registers[8],
            "TIM5_CCER": self.timer.registers[0x20],
        }
        assert self.boot_timer_state["TIM3_SMCR"] == 0
        assert self.boot_timer_state["TIM5_SMCR"] == 0
        assert self.boot_timer_state["TIM5_CCER"] == 0
        self.tempo_writes = []
        self.transport_trace = []
        self.hooks.append(self.uc.hook_add(
            UC_HOOK_MEM_WRITE, self._tempo_write, begin=TEMPO, end=TEMPO+1))
        self.hooks.append(self.uc.hook_add(
            UC_HOOK_CODE, self._transport, begin=0x0802A0C0, end=0x0802C52C))

    def _tempo_write(self, uc, access, address, size, value, user):
        self.tempo_writes.append({"pc": hex(uc.reg_read(UC_ARM_REG_PC)),
                                  "size": size, "value": value})

    def _transport(self, uc, address, size, user):
        if address in (0x0802A0C0, 0x0802B64C, 0x0802C1FC, 0x0802C52C):
            self.transport_trace.append(hex(address))

    def prime_and_start(self, old_bpm, new_bpm):
        old, new = round(old_bpm*10), round(new_bpm*10)
        assert 200 <= old <= 3000 and 200 <= new <= 3000
        self.call(TEMPO_SETTER, old)
        self.word(0x200092C8, NOW-40000)
        self.word(0x2000A108, NOW-40000)
        self.frames(12, panels=(25,))
        self.frames(12)
        assert self.u8(0x20006E19) == 2 and self.timer.registers[CR1] & CEN
        self.timer.overflow()
        self.call(TIMER_IRQ)
        self.tick(NOW-39000)
        self.frames(12, panels=(21,))
        self.frames(12)
        assert self.u8(0x20006E19) == 0 and not self.timer.registers[CR1] & CEN
        assert self.gates == [0]*8
        before = self.read(self.steps, 0x440)
        self.tempo_writes.clear()
        self.transport_trace.clear()
        self.timer.writes.clear()
        self.frames(12, panels=(17,))
        # Encoder electrical deltas are supplied; the actual native global
        # editor writes TEMPO, its nudge backup, ARR and sequencer intervals.
        edits = []
        remaining = new-old
        while remaining:
            delta = max(-100, min(100, remaining))
            self.word(0x200092C8, NOW-38000+len(edits)*600)
            self.byte(ENCODERS, delta)
            previous = self.u16(TEMPO)
            self.frame(panels=(17,))
            assert self.u16(TEMPO) == previous+delta
            edits.append({"delta": delta, "native_tempo": self.u16(TEMPO)})
            remaining -= delta
        self.frames(100)
        assert self.u16(TEMPO) == new and self.u32(BACKUP_TEMPO) == new
        assert not self.timer.registers[CR1] & CEN
        stopped = {"tempo": self.u16(TEMPO), "backup": self.u32(BACKUP_TEMPO),
                   "programmed_arr": self.timer.registers[ARR],
                   "active_arr": self.timer.active_arr}
        edit_writes = list(self.timer.writes)
        self.timer.writes.clear()
        self.timer.updates.clear()
        self.word(0x200092C8, NOW)
        self.word(0x2000A108, NOW)
        starts = self.start_entries
        self.frames(12, panels=(25,))
        self.frames(12)
        assert self.start_entries == starts+1
        assert self.u8(0x20006E19) == 2 and self.timer.registers[CR1] & CEN
        assert self.u16(TEMPO) == new and self.u32(BACKUP_TEMPO) == new
        assert self.read(self.steps,0x440) == before
        self.ui_transition = {
            "sequencer": self.u8(self.seq)+1, "previous_bpm": old_bpm, "new_bpm": new_bpm,
            "encoder_edits": edits, "native_tempo_writes": list(self.tempo_writes),
            "stopped_state": stopped, "edit_timer_writes": edit_writes,
            "start_timer_writes": list(self.timer.writes),
            "start_update_events": list(self.timer.updates),
            "active_arr_at_start": self.timer.active_arr,
            "pending_irq_at_start": self.timer.irq_pending,
            "manual_first_clock_pending": self.u8(CLOCK_PENDING),
            "transport_trace": list(self.transport_trace),
            "boot_timer_state": self.boot_timer_state,
            "pattern_retained": True,
        }
        return before
