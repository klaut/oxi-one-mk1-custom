"""Native TIM5 setup/Start/Stop/IRQ with an explicit bounded timer model.

The STM32 timer model supplies ARR preload/shadow and status-register effects;
Unicorn executes the actual MkI instructions that configure and use them.
It is not a chip, interrupt-latency, boot or whole-device timing emulator.
"""
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC

from firmware_machine import FirmwareMachine

TIM5 = 0x40000C00
HANDLE = 0x20006F04
TEMPO = 0x20000014  # Native units are tenths of a BPM.
SOURCE_POINTER = 0x200001B8
CLOCK_PENDING = 0x20009F08
GLOBAL_START = 0x0802B64C
TIMER_STOP = 0x0800C9B8
TIMER_IRQ = 0x0801BC80
BOOT_SETUP = (0x0801C876, 0x0801C8F4)
CR1, DIER, SR, EGR, CNT, PSC, ARR = 0, 0x0C, 0x10, 0x14, 0x24, 0x28, 0x2C
ARPE, CEN, UDIS, URS, UIF, UIE = 0x80, 1, 2, 4, 1, 1


class TimerPreloadModel:
    """Register semantics only; timer events occur when the test requests them.

    RM0090 sections 18.3.1/18.3.2 and the TIM2--5 register descriptions define
    the preload transfer. SR is write-zero-to-clear; EGR UG is a write event.
    The fixture uses an upcounter and update IRQ only. It rejects writes of
    unsupported width, and never substitutes firmware branches or calculations.
    """
    def __init__(self, machine):
        self.machine = machine
        self.registers = {offset: 0 for offset in range(0, 0x54, 4)}
        self.registers[ARR] = 0xFFFFFFFF
        self.active_arr = 0xFFFFFFFF
        self.active_psc = 0
        self.writes, self.updates = [], []
        machine.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_READ, self._read,
                                                 begin=TIM5, end=TIM5+0x53))
        machine.hooks.append(machine.uc.hook_add(UC_HOOK_MEM_WRITE, self._write,
                                                 begin=TIM5, end=TIM5+0x53))

    def _read(self, uc, access, address, size, value, user):
        offset = address-TIM5
        if size != 4 or offset not in self.registers:
            raise AssertionError(("Unsupported timer register read", hex(address), size))
        self.machine.word(address, self.registers[offset])

    def _write(self, uc, access, address, size, value, user):
        offset = address-TIM5
        if size != 4 or offset not in self.registers:
            raise AssertionError(("Unsupported timer register write", hex(address), size))
        value &= 0xFFFFFFFF
        self.writes.append({"pc": hex(uc.reg_read(UC_ARM_REG_PC)),
                            "offset": hex(offset), "value": value})
        if offset == SR:
            self.registers[SR] &= value
        elif offset == EGR:
            if value & 1:
                self.registers[CNT] = 0
                self._update("software_UG")
        else:
            self.registers[offset] = value
            if offset in (CR1, ARR) and not self.registers[CR1] & ARPE:
                self.active_arr = self.registers[ARR]

    def _update(self, cause):
        if not self.registers[CR1] & UDIS:
            self.active_arr = self.registers[ARR]
            self.active_psc = self.registers[PSC]
            if cause == "overflow" or not self.registers[CR1] & URS:
                self.registers[SR] |= UIF
            self.updates.append({"cause": cause, "active_arr": self.active_arr,
                                 "active_psc": self.active_psc,
                                 "update_flag": bool(self.registers[SR] & UIF)})

    @property
    def irq_pending(self):
        return bool(self.registers[DIER] & UIE and self.registers[SR] & UIF)

    def overflow(self):
        if not self.registers[CR1] & CEN:
            raise AssertionError("Cannot overflow a stopped timer")
        counts = self.active_arr+1-self.registers[CNT]
        if counts <= 0:
            raise AssertionError("Fixture counter outside active period")
        self.registers[CNT] = 0
        self._update("overflow")
        return counts


class NativeClockStart(FirmwareMachine):
    def __init__(self, image):
        super().__init__(image, peripheral_ram=True)
        self.timer = TimerPreloadModel(self)
        # Execute the boot timer-configuration slice. Ready state bypasses the
        # peripheral clock/NVIC MSP call; these electrical resources are supplied.
        self.byte(HANDLE+0x3D, 1)
        self.call(BOOT_SETUP[0], stop_at=BOOT_SETUP[1], check_abi=False)
        self.boot_writes = list(self.timer.writes)
        assert self.u32(HANDLE) == TIM5
        assert self.timer.registers[CR1] == ARPE
        assert self.timer.registers[PSC] == 83
        assert self.timer.registers[ARR] == self.timer.active_arr == 20833
        assert self.u8(HANDLE+0x3D) == 1
        # Supply the post-boot state with its initialization IRQ consumed.
        # Subsequent overflow/flag handling executes the native IRQ handler.
        self.timer.registers[SR] = 0
        self.boot_boundary = "MSP clock/NVIC setup supplied; boot update IRQ already consumed"
        self.word(0x20006F88, 0x20020000)  # Supplied empty project/UI state.
        # These callees do not configure TIM5. Keep native GPIO Start, deadline
        # setup, timer start, transport-state update and the update IRQ path.
        for address, name in ((0x08017ADC, "independent_clock_output_reset"),
                              (0x08043998, "independent_LFO_reset"),
                              (0x08027D9C, "sequencer_start_boundary"),
                              (0x08060590, "UI_refresh_boundary")):
            self.stub(address, name=name)
        self.word(0x2000A108, 100000)

    def source(self, index):
        self.byte(self.u32(SOURCE_POINTER), index)

    def start(self, bpm, *, source=0):
        native = round(bpm*10)
        if native != bpm*10 or not 200 <= native <= 3000:
            raise ValueError("Use a device-supported tempo in 0.1 BPM units")
        self.half(TEMPO, native)
        self.source(source)
        self.call(GLOBAL_START)

    def stop(self):
        self.call(TIMER_STOP)
        self.call(0x0802B5D8, 0)
        self.byte(CLOCK_PENDING, 0)

    def clock_overflow(self):
        counts = self.timer.overflow()
        assert self.timer.irq_pending
        self.byte(CLOCK_PENDING, 0)
        self.call(TIMER_IRQ)
        assert not self.timer.irq_pending
        assert self.u8(CLOCK_PENDING) == 1
        return counts

    def transition(self, old_bpm, new_bpm, *, source=0):
        self.start(old_bpm)
        # An actual overflow transfers the primed tempo to the active period.
        self.clock_overflow()
        self.stop()
        old_active = self.timer.active_arr
        before = dict(self.timer.registers)
        self.timer.writes.clear()
        self.timer.updates.clear()
        self.start(new_bpm, source=source)
        row = {"previous_bpm": old_bpm, "new_bpm": new_bpm,
               "previous_native_tempo": round(old_bpm*10),
               "new_native_tempo": round(new_bpm*10), "clock_source_index": source,
               "old_active_arr": old_active,
               "programmed_arr": self.timer.registers[ARR],
               "active_arr_at_start": self.timer.active_arr,
               "start_writes": list(self.timer.writes),
               "software_update_events_during_start": list(self.timer.updates),
               "pending_update_irq_at_start": self.timer.irq_pending,
               "manual_first_clock_pending": self.u8(CLOCK_PENDING),
               "timer_registers_before": {hex(k): v for k, v in before.items()},
               "timer_registers_after": {hex(k): v for k, v in self.timer.registers.items()}}
        if source == 0:
            row["first_three_period_counts"] = [self.clock_overflow() for _ in range(3)]
            expected = 25000000//round(new_bpm*10)+1
            row["expected_period_counts"] = expected
            row["all_periods_match_new_tempo"] = all(n == expected for n in row["first_three_period_counts"])
        return row
