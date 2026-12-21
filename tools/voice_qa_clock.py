"""MkI clock and output checks for supplied RAM patterns, entirely offline.

Execute the native timer IRQ, master clock, Play/Stop scans and CV worker.
Timer instants, random draws, panel inputs, the CRC peripheral and physical
outputs are supplied. The model does not measure device CPU time or jitter.
"""

import heapq
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from domino_start_clock_playback import NOW, ClockedPlayFixture
from domino_start_clock_reference import TIMER_IRQ
from native_mode_qa import NativeModeFixture
from oxi_mode_patterns import crc_words
from test_voice_playback import midi, notes


class ClockedVoices(NativeModeFixture, ClockedPlayFixture):
    def stub(self, address, *args, **kwargs):
        if address in (0x08036B98, 0x0803F700):
            return  # Keep native probability and velocity handling.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, mode, sequence, policy=3):
        super().__init__(image, mode, sequence, policy)
        self.stub(0x08006CE0, lambda t, a: crc_words(t.read(a[0], a[1] * 4)))

    def deadlines_for(self, seq):
        for i in range(16):
            yield self.u32(seq + 0x74 + i * 4)
        if self.u8(seq + 1) == 6:
            for lane in (0, 1):
                base = self.u32(seq + 8) + 0x40 + lane * 180
                for i in range(self.u8(base + 1), min(self.u8(base), 14)):
                    yield self.u32(base + 16 + 12 * i)
                    yield self.u32(base + 20 + 12 * i)

    def play(self, seqs, bpm, ticks, owners=None, *, poll_ticks=None):
        """Ticks are 100 us. Optional periodic scans also service overdue lanes."""
        self.prime_and_start(bpm, bpm)
        end = NOW + ticks
        pending = [NOW, end]
        if poll_ticks is not None:
            if not isinstance(poll_ticks, int) or poll_ticks < 1:
                raise ValueError("Expected a positive scan interval in ticks")
            pending.extend(range(NOW + poll_ticks, end, poll_ticks))
            heapq.heapify(pending)
        seen = set()
        counts = self.timer.active_arr + 1
        clock = NOW + (counts + 99) // 100
        heapq.heappush(pending, clock)
        events = []
        samples = []
        active = Counter()

        def collect(t):
            for kind, c, p, v, *_ in midi(self):
                on = kind == "midi_on"
                events.append((t - NOW, kind[5:], c, p, v if on else 0))
                active[c, p] += 1 if on else -1
                assert active[c, p] >= 0 and (owners is None or active[c, p] <= 1), (
                    events[-8:]
                )
            self.trace.clear()
            self.output_ticks(8)
            cv = notes(self)
            assert cv == notes(self, "gate"), (t, cv, notes(self, "gate"))
            mask = sum(1 << i for i, p in enumerate(cv) if p is not None)
            assert self.gate_transfers[-1] == mask, (t, cv, self.gate_transfers[-1])
            if owners is not None:
                for j, p in enumerate(cv):
                    if p is not None:
                        assert active[owners[j], p], (
                            "orphaned output",
                            t,
                            j,
                            p,
                            events[-12:],
                        )
            samples.append((t - NOW, cv, mask))
            self.trace.clear()

        self.trace.clear()
        while pending:
            t = heapq.heappop(pending)
            if t in seen or t > end:
                continue
            seen.add(t)
            if t == clock:
                self.timer.overflow()
                self.call(TIMER_IRQ)
                counts += self.timer.active_arr + 1
                clock = NOW + (counts + 99) // 100
                heapq.heappush(pending, clock)
            self.tick(t)
            collect(t)
            for seq in seqs:
                for x in self.deadlines_for(seq):
                    for d in (x, x + 1):
                        if t < d <= end and d not in seen:
                            heapq.heappush(pending, d)
        self.button(21)
        collect(end)
        assert self.quiet() and not any(active.values()), (self.snapshot(), active)
        for t in (end + 1, end + 10000, end + 20000):
            self.tick(t)
            assert not midi(self)
            collect(t)
            assert self.quiet()
        return events, samples
