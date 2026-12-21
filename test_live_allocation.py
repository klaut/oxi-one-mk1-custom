"""Run the two published SORT examples against the packaged MkI SysEx offline."""
import hashlib
from itertools import product
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from oxi_syx import Firmware
from unison_acceptance import RepairMachine

C, E, F, G, A = 60, 64, 65, 67, 69
SORT = 3


class LiveAllocationExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lock = json.loads((ROOT / "build-lock.json").read_bytes())
        package = (ROOT / f"OXI_ONE_MkI_{lock['release']}.syx").read_bytes()
        if hashlib.sha256(package).hexdigest() != lock["stages"]["custom_25"]["syx_sha256"]:
            raise ValueError("Unexpected Custom25 package")
        cls.image = Firmware.parse(package, "mki").image

    def check_outputs(self, machine, *voices):
        state = machine.snapshot()
        for side in ("cv", "gate"):
            active = state[side + "_active"]
            notes = state[side + "_notes"]
            self.assertEqual(tuple(n if a else None for n, a in zip(notes, active)), voices)
        mask = sum(1 << i for i, n in enumerate(voices) if n is not None)
        self.assertEqual(state["gate_shadow"], mask)

    def check_example(self, *, together, replacements):
        for mode, seq in product((1, 2), range(4)):
            with self.subTest(mode=mode, sequencer=seq + 1):
                m = RepairMachine(self.image, mode, SORT, sequence=seq)
                for pitch in (C, E, G):
                    m.on(pitch)
                    if not together:
                        m.output_ticks(1)
                m.output_ticks(8)
                self.check_outputs(m, C, E, G, None)
                held = m.output_bytes((0, 2))
                m.events.clear()
                m.off(E)
                self.check_outputs(m, C, None, G, None)
                for note, expected in replacements:
                    m.on(note)
                    self.check_outputs(m, *expected)
                    self.assertEqual(m.output_bytes((0, 2)), held)
                self.assertEqual([e[2] for e in m.events if e[0] == "gate"],
                                 [1, 1, 3] if len(replacements) == 2 else [1, 1])
                for pitch in (C, G, *(n for n, _ in replacements)):
                    m.off(pitch)
                self.check_outputs(m, None, None, None, None)
                m.on(E)
                self.check_outputs(m, E, None, None, None)

    def test_f_fills_voice_two_before_a_uses_voice_four(self):
        self.check_example(together=False, replacements=[
            (F, (C, F, G, None)),
            (A, (C, F, G, A)),
        ])

    def test_higher_a_fills_voice_two_without_moving_g(self):
        self.check_example(together=True, replacements=[(A, (C, A, G, None))])


if __name__ == "__main__":
    unittest.main(verbosity=2)
