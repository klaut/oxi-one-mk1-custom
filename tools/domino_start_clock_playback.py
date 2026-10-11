"""Interleave native TIM5 IRQ, top clock and Domino repeats after scanned Play.

Register effects and interrupt instants come from TimerPreloadModel. Source
generation, electrical scan samples, MIDI/CV outputs and unrelated services
retain the explicit FirstPlayFixture boundaries. No device is accessed.
"""
from collections import defaultdict, deque
import heapq

from probe_domino_first_play import FirstPlayFixture
from test_domino_voice_mode import record
from domino_start_clock_reference import (TimerPreloadModel, HANDLE, BOOT_SETUP,
    TEMPO, SOURCE_POINTER, CLOCK_PENDING, GLOBAL_START, TIMER_STOP, TIMER_IRQ,
    CR1, ARR, SR, CEN)

NOW = 100000


class ClockedPlayFixture(FirstPlayFixture):
    def stub(self, address, *args, **kwargs):
        if address in (0x0801C004, 0x080433EC):
            return  # Native timer enable and modulation/rate-source router.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence):
        super().__init__(image, sequence)
        self.timer = TimerPreloadModel(self)
        self.byte(HANDLE+0x3D, 1)
        self.call(BOOT_SETUP[0], stop_at=BOOT_SETUP[1], check_abi=False)
        self.timer.registers[SR] = 0  # Supplied post-boot consumed update IRQ.
        self.stub(0x08028B90, name="outgoing_clock")
        self.byte(self.u32(SOURCE_POINTER), 0)
        self.byte(self.u32(SOURCE_POINTER)+1, 1)
        self.byte(0x20000018, 1)
        self.byte(self.seq+0x272, 48)
        # Supply both the active and queued rate banks as a loaded 1/16
        # pattern does; the first master pulse applies the queued bank.
        self.write(self.seq+0x24, bytes((5,))*16)
        self.byte(self.seq+0xC4, 0)
        self.byte(self.seq+0xF6, 0)
        self.byte(self.seq+0xF5, 3)
        self.byte(self.extra+1, 1)
        self.write(self.steps, record((0,4,7))*64)
        for index in (1,2,3):
            self.byte(self.steps+index*17, 0)
        self.write(self.steps+0x440, bytes((4, 4 | 3 << 4, 3, 13)))

    def prime_and_start(self, old_bpm, new_bpm):
        self.half(TEMPO, old_bpm*10)
        self.word(0x200092C8, NOW-1000)
        self.word(0x2000A108, NOW-1000)
        self.call(GLOBAL_START)
        self.timer.overflow()  # Warm the previous ARR as a priming run does.
        self.call(TIMER_IRQ)
        self.call(TIMER_STOP)
        self.byte(0x20006E19, 0)
        self.call(0x08047BC8, self.seq, 0)
        self.byte(CLOCK_PENDING, 0)
        self.half(TEMPO, new_bpm*10)
        self.word(0x200001E0, new_bpm*10)  # Unheld tempo-nudge restore value.
        self.word(0x200092C8, NOW)
        self.word(0x2000A108, NOW)
        before = self.read(self.steps, 0x440)
        starts = self.start_entries
        self.frames(12, panels=(25,))
        self.frames(12)
        assert self.start_entries == starts+1
        assert self.u8(0x20006E19) == 2
        assert self.read(self.steps, 0x440) == before
        assert self.timer.registers[CR1] & CEN
        return before

    def deadlines(self):
        values = [self.u32(self.seq+0x74), self.u32(self.seq+0x94)]
        for lane in (0,1):
            address = self.extra+0x40+lane*180
            for i in range(self.u8(address+1), min(14, self.u8(address))):
                values.extend((self.u32(address+16+i*12), self.u32(address+20+i*12)))
        return values


def play_case(image, *, sequence=0, old_bpm=30, new_bpm=60,
              fixture_class=ClockedPlayFixture):
    m = fixture_class(image, sequence)
    pattern = m.prime_and_start(old_bpm, new_bpm)
    # Native seq intervals and ARR share a 100:1 count ratio at 1/16: six
    # timer overflows per note step. Timer instants are rounded up to the
    # sequencer's integer clock; this does not simulate instruction latency.
    period = 1500000//(new_bpm*10)
    limit = NOW+period*9+5
    pending, visited = [NOW, limit], set()
    next_clock_counts = m.timer.active_arr+1
    next_clock = NOW+(next_clock_counts+99)//100
    heapq.heappush(pending, next_clock)
    active, pairs, output, clocks = defaultdict(deque), [], [], []

    def collect(when, stopped=False):
        for event in m.events:
            if event[0] == "outgoing_clock":
                clocks.append(when)
            elif event[0] == "midi_on":
                _, channel, note, velocity, *rest = event
                if active[(channel,note)]:
                    raise AssertionError(("overlapping note", when, event))
                active[(channel,note)].append((when,velocity))
                output.append((when,note,velocity))
            elif event[0] == "midi_off":
                _, channel, note, *rest = event
                if not active[(channel,note)]:
                    raise AssertionError(("unmatched release", when, event))
                started, velocity = active[(channel,note)].popleft()
                pairs.append({"note":note,"on":started,"off":when,
                              "velocity":velocity,"released_by_stop":stopped})

    while pending:
        when = heapq.heappop(pending)
        if when in visited or when > limit:
            continue
        visited.add(when)
        if when == next_clock:
            m.timer.overflow()
            m.call(TIMER_IRQ)
            next_clock_counts += m.timer.active_arr+1
            next_clock = NOW+(next_clock_counts+99)//100
            heapq.heappush(pending, next_clock)
        m.tick(when)
        collect(when)
        for deadline in m.deadlines():
            for value in (deadline, deadline+1):
                if when < value <= limit and value not in visited:
                    heapq.heappush(pending, value)
    held = sum(map(len,active.values()))
    m.events.clear()
    m.call(TIMER_STOP)
    m.byte(0x20006E19, 0)
    m.call(0x08047BC8, m.seq, 0)
    collect(limit, True)
    assert not any(active.values())
    assert m.gates == [0]*8
    assert m.read(m.steps,0x440) == pattern
    for when in (limit+1,limit+1000,limit+10000):
        m.tick(when)
        assert not any(event[0] == "midi_on" for event in m.events)
    attacks = []
    for when,note,velocity in output:
        if not attacks or when != attacks[-1]["when"]:
            attacks.append({"when":when,"notes":[],"velocities":[]})
        attacks[-1]["notes"].append(note)
        attacks[-1]["velocities"].append(velocity)
    result = {"sequencer":sequence+1,"previous_bpm":old_bpm,"new_bpm":new_bpm,
            "native_tempo_units":"0.1 BPM", "sequencer_interval_ticks":period,
            "timer_counts_per_sequencer_tick":100,
            "attacks":attacks,"pairs":pairs,"outgoing_clock_ticks":clocks,
            "visited_service_boundaries":len(visited),"stop_released_notes":held,
            "post_stop_silence":True,"pattern_records_unchanged":True}
    if hasattr(m, "ui_transition"):
        result["ui_transition"] = m.ui_transition
    return result
