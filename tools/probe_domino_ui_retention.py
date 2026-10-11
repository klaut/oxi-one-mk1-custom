"""Characterize r11 editor retention without contacting hardware.

Runs real scanning/aging, editor dispatch, undo capture and Stop/reset paths.
Electrical samples, encoder deltas, display/output boundaries and hardware CRC
are supplied or substituted. This does not reproduce the owner's one-off Tie
reversion, run the complete main loop or establish physical timing.
"""
from pathlib import Path
import hashlib
import json
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from test_domino_extended_ui import ScannedDominoUIFixture
from test_domino_ui import ENCODERS
from test_domino_voice_mode import record

DIGEST = "d05aba23d33b855135a9552603a26101b19ddc00fb1b49fc7be8fbb728cf9882"
STEP_BASES = (0x1000DFCC, 0x1000C0CC, 0x1000A1CC, 0x100082CC)


class RetentionFixture(ScannedDominoUIFixture):
    def stub(self, address, *args, **kwargs):
        if address == 0x08038B90:
            return  # Keep the original undo-capture path live.
        return super().stub(address, *args, **kwargs)

    def __init__(self, image, sequence):
        super().__init__(image, sequence, real_page_leds=True)
        # Use boot-assigned buffers so pattern RAM cannot overlap the undo ring.
        for index, steps in enumerate(STEP_BASES):
            seq = 0x10001860 + index * 0x638
            self.word(seq + 4, steps)
            self.word(seq + 8, 0x1000700C + index * 0x4B0)
        self.steps, self.extra = self.u32(self.seq + 4), self.u32(self.seq + 8)
        self.stub(0x08006CE0, lambda m, a: zlib.crc32(m.read(a[0], a[1] * 4)))
        for address in (0x0805771C, 0x08055588, 0x08055510,
                        0x0805FF7C, 0x08022614, 0x080229B8):
            self.stub(address)
        self.call(0x08005084)
        self.write(0x2001CFAC, bytes(44))
        self.write(0x2001CFD8, b"\xff" * 9)
        self.byte(0x20000278, 0)
        self.call(0x08044148, self.seq, 0)
        self.write(self.steps, record((0,)) * 64)
        self.frames(10)

    def page_forward(self, pad):
        self.frames(12, (pad,), (2,))
        self.frames(12, (pad,))

    def reopen(self, pad):
        self.frames(12)
        self.frames(100, (pad,))


def main():
    image = (ROOT / "firmware/experimental/oxi_one_6_0_8_domino_cv_r11.bin").read_bytes()
    assert hashlib.sha256(image).hexdigest() == DIGEST, "Requires the pinned r11 image"
    results = []
    for sequence in range(4):
        for label, entry in (("Stop", 0x08047BC8), ("transport reset", 0x08038EE4)):
            m = RetentionFixture(image, sequence)
            note, trigger = (0, 7), (0, 5)
            m.reopen(note)
            for _ in range(3):
                m.page_forward(note)
            assert m.title().endswith("Accum 4/5")
            m.reopen(trigger)
            for _ in range(2):
                m.page_forward(trigger)
            assert m.title().endswith("Motion 3/3")
            assert m.values()[1] == "Off"
            m.word(0x200092C8, 1000)
            m.byte(ENCODERS + 1, 1)  # First clockwise edit, with real undo capture.
            m.frame((trigger,))
            assert m.values()[1] == "On" and m.u8(m.steps) & 4
            m.reopen(trigger)
            assert m.title().endswith("Motion 3/3") and m.values()[1] == "On"
            m.reopen((1, 5))
            assert m.title().endswith("Motion 3/3") and m.values()[1] == "Off"
            m.reopen(note)
            assert m.title().endswith("Accum 4/5")
            m.frames(12)
            before = m.read(m.steps, 0x840)
            assert m.read(m.extra + 0x20, 2) == bytes((3, 2))
            m.call(entry, m.seq, 0)
            assert m.read(m.extra + 0x20, 2) == bytes(2)
            assert m.read(m.steps, 0x840) == before
            m.reopen(note)
            assert m.title().endswith("Note Step 1 1/5")
            m.reopen(trigger)
            assert m.title().endswith("Trig Step 1 1/3")
            for _ in range(2):
                m.page_forward(trigger)
            assert m.values()[1] == "On"
            results.append({"sequencer": sequence + 1, "boundary": label,
                            "first_tie_edit_retained": True,
                            "pages_retained_without_transport": True,
                            "both_pages_reset_to_one": True,
                            "pattern_and_tie_retained": True})
    report = {"successful": True, "image_sha256": DIGEST, "cases": results,
              "scope": __doc__.strip(), "lost_tie_reproduced": False}
    output = ROOT / "analysis/domino-r11-ui-retention.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: {len(results)} bounded r11 cases; Stop/reset clear both pages but retain Tie")
    print(f"Report: {output}")


if __name__ == "__main__":
    main()
