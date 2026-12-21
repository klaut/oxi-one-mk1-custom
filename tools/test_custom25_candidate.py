"""Offline Custom25 release tests. No connected OXI or USB is used."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/voices"), str(ROOT / "tools"), str(ROOT / "tests")]
import probe_domino_first_play  # Select the Voices fixture before loading the mode tests.
assert probe_domino_first_play.FirstPlayFixture.watch_domino_flag
import build_custom25 as candidate
import test_custom24_chords as chords
import test_voice_pages as pages
import test_voice_performance as performance
import test_voice_qa as suite


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    candidate.verified()
    values = {k: getattr(candidate, k) for k in ("IMAGE", "RECORD", "build", "parent")}
    target = SimpleNamespace(playback=candidate.previous.previous.qa.playback, **values)
    with (
        patch.object(suite, "qa", target),
        patch.object(suite, "EditorRegression", pages.Editor),
        patch.multiple(performance, **values),
        patch.object(performance.Performance, "corrected_strum", True),
        patch.object(chords, "fw", candidate),
    ):
        tests = unittest.TestSuite(
            unittest.defaultTestLoader.loadTestsFromModule(mod)
            for mod in (suite, performance, chords)
        )
        tests.addTests(
            unittest.defaultTestLoader.loadTestsFromTestCase(pages.FixedPages)
        )
        if tests.countTestCases() < 66:
            raise AssertionError("Incomplete test discovery")
        result = unittest.TextTestRunner(verbosity=2).run(tests)
        if not result.wasSuccessful() or result.skipped:
            raise SystemExit(1)
    candidate.verified()


if __name__ == "__main__":
    main()
