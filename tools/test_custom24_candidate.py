"""Run the Voices checks using the image decoded from the local Custom24 SysEx."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices fixture before loading the mode tests.
assert probe_domino_first_play.FirstPlayFixture.watch_domino_flag
import build_custom24 as candidate
import test_voice_qa as suite
import test_voice_performance as performance


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    candidate.verified()
    values = {k: getattr(candidate, k) for k in ("IMAGE", "RECORD", "build", "parent")}
    target = SimpleNamespace(playback=candidate.previous.qa.playback, **values)
    with (
        patch.object(suite, "qa", target),
        patch.multiple(performance, **values),
        patch.object(performance.Performance, "corrected_strum", True),
    ):
        tests = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromModule(mod)
            for mod in (suite, performance)
        )
        assert tests.countTestCases() >= 55
        result = unittest.TextTestRunner(verbosity=2).run(tests)
        if not result.wasSuccessful() or result.skipped:
            raise SystemExit(1)
    candidate.verified()


if __name__ == "__main__":
    main()
