"""All seven MkI modes through native playback, scanning, release and Stop.

This extends TransitionFixture's bounded CPU execution. Mode reset, Poly note
entry, Chord generation, Matriceal/Stochastic playback, scanned transport,
the top-level clock service, CV envelopes, allocation and gate RAM execute.
Clock intervals/deadlines and random inputs are supplied; hardware, display
and independent modulation keep that fixture's documented substitutions.
No device I/O, boot, interrupt timing, electrical or saved-flash claim.
"""
from pathlib import Path
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]
from probe_playback_transitions import TransitionFixture
from emulate_voice_limits import MODE_NAMES

IMAGES = {
    "custom19": ("ec0d2a63fba4dfa8d3b17450b9357f348b20dfbc338169cb54bc5a07ba409cb5", 19),
    "custom20": ("086c9533dc3352af7c29c931d1876850e0058e72467a80a26408bd9dab6e4a3e", 20),
}
FIRST_NOTES = ((60,), (67, 60, 64), (60, 63, 67), (60, 61, 62, 63),
               (60, 61), (60, 63, 66, 69), (60, 64, 67))


def pinned_images():
    result = {}
    for label, (digest, version) in IMAGES.items():
        image = (ROOT / f"firmware/experimental/oxi_one_6_0_8_custom_{version}.bin").read_bytes()
        if hashlib.sha256(image).hexdigest() != digest:
            raise ValueError(f"Changed {label} image")
        result[label] = image
    return result


class NativeModeFixture(TransitionFixture):
    # The Domino-specific observer changes Poly's conditional stores in
    # Unicorn 2.1.4. Mode comparisons only consume the completed state.
    # See probe_poly_seventh.py for the paired control on identical bytes.
    watch_domino_flag = False

    def __init__(self, image, mode, sequence=0, allocation=0, voices=8):
        super().__init__(image, sequence, allocation)
        self.initialize_mode(mode)
        self.assign([(sequence, i) for i in range(voices)])

    def initialize_mode(self, mode):
        self.mode = mode
        self.byte(self.seq + 1, mode)
        # Native boot sets Poly's capacity before pattern initialization.
        if mode == 1:
            self.byte(self.extra + 0x33, 7)
        self.call(0x0804BC54, self.seq, 1)
        self.byte(self.seq + 0x2D5, 0)
        self.byte(self.seq + 0x273, 1)  # Chromatic pitch mapping.
        self.byte(self.seq + 0x272, 60)
        self.byte(self.seq + 0x2E4, self.sequence)
        self.write(self.seq + 0x2E6, bytes((2,)) * 8)
        self.write(self.seq + 0x24, bytes((5,)) * 8)
        self.write(self.seq + 0x2C, bytes((127,)) * 8)
        self.stub(0x08055A6C, 0)
        self.stub(0x08055AA0, 37)
        if mode == 0:
            for step in range(8):
                self.byte(self.steps + step * 20 + 8, (0, 4, 7, 12)[step % 4])
        elif mode == 1:
            for step in range(8):
                for pitch in (7, 0, 4):
                    self.call(0x08040504, self.seq, step, pitch, 0, stack=(1,))
        elif mode == 2:
            for step in range(8):
                self.byte(self.steps + step * 20 + 8, step % 4)
                self.call(0x0804441C, self.seq, step)
        elif mode == 3:
            self.write(self.extra + 8, bytes(8))
            self.write(self.extra + 0x10, bytes(range(36, 44)))
            for step in range(8):
                self.byte(self.steps + step * 57, 15)
        elif mode == 4:
            self.write(self.extra + 8, bytes((7,)) * 12)
        elif mode == 5:
            self.write(self.steps + 0x270, bytes(4))
            for lane in range(4):
                self.byte(self.steps + 0x26C + lane, lane * 3)
                self.byte(self.steps + 0x268 + lane, 0)
                for step in range(16):
                    self.byte(self.steps + 0x2A0 + lane * 0x150 + step * 21 + 8, 0)
        else:
            self.program()

    def arm_first_clock(self):
        self.write(self.seq + 0x106, bytes(8))
        self.write(self.seq + 0xE5, bytes((7,)) * 8)
        if self.mode == 6:
            self.byte(self.seq + 0xE6, 63)
        self.write(self.seq + 0x258, bytes((1,)) * 8)
        self.write(self.seq + 0x260, bytes((1,)) * 8)
        for lane in range(8):
            self.half(self.seq + 0x44 + lane * 2, 1000)
            self.word(self.seq + 0x74 + lane * 4, 1000)
        self.byte(0x20000018, 1)

    def semantic_trace(self):
        # The MIDI-off ABI has three arguments; r3 contains unrelated scratch.
        return [e[:4] if e[0] == "midi_off" else e for e in self.trace]

    def output_state(self):
        return (self.read(0x10000000, 8 * 108),
                self.read(0x10000360, 8 * 4), self.u8(self.gate_shadow))

    def sequencer_state(self):
        return (self.read(self.seq, 0x638), self.read(self.steps, 0x1F00),
                self.read(self.extra, 0x4B0))

    def quiet(self):
        s = self.snapshot()
        return not (s["gate_shadow"] or any(s["cv_active"]) or any(s["gate_active"]))
