"""State fixtures for the installable Unison candidate's offline acceptance.

Allocator/release, envelope math, gate RAM writes, output worker and sequencer
Stop execute their actual instructions. Calibration and physical transfers keep
the explicit substitutions in probe_unison_release. No register intervention,
firmware instruction skipping, device discovery or device I/O is performed.
"""
from probe_unison_release import ALLOCATORS, UnisonMachine
from emulate_domino import SEQ, MAP


class RepairMachine(UnisonMachine):
    def __init__(self, image, mode=1, allocation=2, *, sequence=0,
                 voices=(0, 1, 2, 3)):
        super().__init__(image, mode, allocation, sequence=sequence, voices=voices)
        # The original fixture initializes one sequencer. Give all four valid
        # buffers for mixed-ownership and Stop tests; keep its selected buffers.
        for index in range(4):
            if index == sequence:
                continue
            seq = SEQ + index * 0x638
            self.write(seq, bytes((index, mode)))
            self.word(seq + 4, 0x1000DFCC - index * 0x1F00)
            self.word(seq + 8, 0x1000700C + index * 0x4B0)
            self.write(seq + 12, b"\xff" * 8)
            self.write(seq + 0x1C, bytes((50,)) * 8)
            self.word(seq + 0x94, 0xFFFFFFFF)
            self.byte(seq + 0x272, 60)
            self.byte(seq + 0x273, 1)
            for base in ALLOCATORS:
                self.write(base + index * 18,
                           bytes(8) + bytes(range(7, -1, -1)) + bytes((0, 0)))

    def _hook(self, uc, address, size, user):
        if address in (0x0801936E, 0x08019492):
            # Historical probe logging interprets these as the stock selector.
            # The candidate has a real branch here. Execute it without the old
            # observation or its optional register-intervention experiment.
            self.instructions += 1
            return
        super()._hook(uc, address, size, user)

    def select(self, index):
        self.sequence = index
        self.seq = SEQ + index * 0x638

    def assign(self, cv, gates=None):
        """Supply assignments at a stopped boundary; entries are (owner, voice)."""
        gates = cv if gates is None else gates
        self.write(MAP, b"\xff" * 96)
        for entries, offsets in ((cv, (0, 8, 16, 24, 32, 40)),
                                 (gates, (48, 56, 64, 72))):
            for port, (owner, voice) in enumerate(entries):
                for offset, value in zip(offsets, (owner, 0, voice, 0, 0, 0)):
                    self.byte(MAP + offset + port, value)
                self.byte(0x10000000 + port * 108 + 0x30, 50)
        self.output_count = max(len(cv), len(gates))
        self.call(0x08019E2C)

    def output_bytes(self, ports):
        return [(self.read(0x10000000 + port * 108, 108),
                 self.read(0x10000360 + port * 4, 4),
                 (self.read(self.gate_shadow, 1)[0] >> port) & 1)
                for port in ports]
