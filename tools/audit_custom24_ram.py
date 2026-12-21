"""Exercise volatile import on the decoded MkI candidate. No hardware access."""

import json
from pathlib import Path
import sys
from itertools import product

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices fixture before loading the mode tests.
assert probe_domino_first_play.FirstPlayFixture.watch_domino_flag
from build_custom24 import verified, PACKAGE
from build_rhythm_space import sha, require
from test_voice_playback import MODES, SWAP, machine, save, get
from voice_pattern_io import legacy_copy, decode
from oxi_mode_patterns import prepare_receiver
from oxi_remote_pattern import PREFIX, encode
from test_oxi_remote_pattern import feed


def main():
    require(__debug__, "Enable checks")
    image = verified()
    cases = []
    for mode, idx, chunk in product(MODES, range(4), (32, 64, 256)):
        b = save(machine(mode, SWAP[mode], idx, image=image))
        assert decode(b)[0] == SWAP[mode]
        m = prepare_receiver(image, 0, idx, 3)
        neighbours = [0x10001860 + 0x638 * i for i in range(4) if i != idx]

        def other():
            return [
                (m.read(m.u32(s + 4), 0x1F00), m.read(m.u32(s + 8), 1200))
                for s in neighbours
            ]

        before = other()
        for target, row in ((b, SWAP[mode]), (legacy_copy(b), 0)):
            w = PREFIX + bytes([5, 11, idx, 0]) + encode(target) + b"\xf7"
            feed(m, w, chunk)
            assert m.u8(m.seq + 1) == mode and get(m) == row and save(m) == target
            assert before == other(), "Different sequencer affected"
        cases.append(dict(mode=mode, sequencer=idx + 1, chunk=chunk, bytes=len(b)))
    result = dict(
        scope=__doc__,
        syx_sha256=sha(PACKAGE.read_bytes()),
        image_sha256=sha(image),
        cases=cases,
        checks="Exact extended load and legacy restore, assignment row and serialized bytes, unchanged step and auxiliary buffers of other sequencers.",
    )
    out = ROOT / "analysis/custom24-qa"
    out.mkdir(exist_ok=True)
    (out / "ram-import.json").write_text(json.dumps(result, indent=2) + "\n")
    print(len(cases), "extended imports and legacy restorations passed")


if __name__ == "__main__":
    main()
