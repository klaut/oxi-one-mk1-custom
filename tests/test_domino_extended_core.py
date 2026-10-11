"""Compare new extension components with the actual MkII instructions.

The candidate components execute at synthetic unused test addresses until they
are integrated into a bounded MkI image. This is component evidence only: no
menu, scheduler, device, timing or firmware-fit claim follows from these tests.
The MkII modulation helper returns zero; both random helpers use the same
injected samples. All accumulator instructions and state mutations are real.
"""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from firmware_machine import FirmwareMachine
from thumb_link import compile_thumb, link

SEQ, EXTRA, STEPS = 0x20004000, 0x20008000, 0x2000A000
ACCUM, GLOBAL = 0x20014000, 0x20015000


def octets(values):
    return bytes(value & 255 for value in values)


class DominoExtendedCoreTests(unittest.TestCase):
    coverage = {}

    @classmethod
    def setUpClass(cls):
        cls.mkii = (ROOT / "firmware/decoded/OXI_ONE_MKII_2_2_10.bin").read_bytes()
        if hashlib.sha256(cls.mkii).hexdigest() != "ce2f546b31bee0745849f9463a70af6879962970f87f4fb4b3acd67176042413":
            raise ValueError("Accumulator comparison requires the pinned MkII 2.2.10 image")
        cls.object = compile_thumb(ROOT / "patch/domino_extended.c")
        cls.candidate = link([("domino_extended.c", cls.object)],
                             [(0x08080000, 0x08080100), (0x08081000, 0x080810C8)],
                             externals={"firmware_0x08055A6D": 0x08055A6D})

    def machines(self, linked=None):
        candidate = FirmwareMachine(b"", mki_init=False)
        for chunk in (linked or self.candidate).chunks:
            candidate.write(chunk["address"], chunk["data"])
        reference = FirmwareMachine(self.mkii, mki_init=False)
        reference.byte(SEQ + 1, 6)
        reference.word(SEQ + 8, STEPS)
        reference.word(SEQ + 12, EXTRA)
        reference.stub(0x08030E84, 0)  # Independent modulation targets.
        return candidate, reference

    def compare_sequence(self, candidate, reference, accumulator, global_, events, *, linked=None):
        candidate.write(ACCUM, octets(accumulator))
        candidate.write(GLOBAL, octets(global_))
        reference.write(STEPS + 18, octets(accumulator))
        reference.write(EXTRA + 0x402, octets(global_))
        entry = (linked or self.candidate).symbols["domino_accumulator_advance"]
        for repeat, triggered, random in events:
            candidate.stub(0x08055A6C, random)
            reference.stub(0x0807AE58, random)
            actual = candidate.call(entry, ACCUM, GLOBAL, repeat, triggered)
            expected = reference.call(0x0805E8F4, SEQ, 0, repeat, triggered)
            context = (accumulator, global_, repeat, triggered, random)
            self.assertEqual(actual, expected, context)
            self.assertEqual(candidate.read(ACCUM, 9), reference.read(STEPS + 18, 9), context)
            self.assertEqual(candidate.read(GLOBAL, 5), reference.read(EXTRA + 0x402, 5), context)

    def test_all_modes_trigger_types_directions_and_random_boundaries_against_mkii(self):
        candidate, reference = self.machines()
        samples = (0, 60, 61, 80, 81, 99, 100)
        events = [(index % 3, (index // 3) % 2, samples[index % len(samples)])
                  for index in range(24)]
        cases = 0
        for mode in range(7):
            for trigger in range(4):
                for untriggered in range(2):
                    for global_enabled in range(2):
                        for increment in (-24, -1, 0, 1, 24):
                            for upper, lower in ((7, 0), (28, -28)):
                                accumulator = (increment, trigger, mode, upper, lower, 0,
                                               untriggered, -128, 0)
                                global_ = (global_enabled, upper, lower, -128, 0)
                                self.compare_sequence(candidate, reference, accumulator, global_, events)
                                cases += 1
        self.coverage["accumulator_reference"] = {
            "initial_states": cases, "events_compared": cases * len(events),
            "modes": 7, "trigger_types": 4, "global_and_per_step": True,
            "random_samples": samples,
            "limits": "Component comparison with zero modulation and injected random samples",
        }

    def test_signed_byte_limits_and_both_directions_of_relocated_calls(self):
        # Reverse the larger/smaller slots: the same ELF call now branches forward.
        reversed_ = link([("domino_extended.c", self.object)],
                         [(0x08080000, 0x080800C8), (0x08081000, 0x08081100)],
                         externals={"firmware_0x08055A6D": 0x08055A6D})
        cases = 0
        for linked in (self.candidate, reversed_):
            candidate, reference = self.machines(linked)
            for mode in range(7):
                for current in (-128, -127, -28, -1, 0, 1, 28, 126, 127):
                    for direction in range(2):
                        for increment in (-24, 24):
                            accumulator = (increment, 0, mode, 7, -7, 0, 0, current, direction)
                            self.compare_sequence(candidate, reference, accumulator, (0, 7, -7, -128, 0),
                                                  [(0, 1, 61), (1, 1, 0), (2, 1, 99)], linked=linked)
                            cases += 1
        self.coverage["signed_state_and_relocation"] = {"cases": cases, "events_compared": cases * 3}


if __name__ == "__main__":
    unittest.main()
