"""Portable checks for the handoff entry point; no firmware or device required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import build


class CleanBuildEntryTests(unittest.TestCase):
    def invoke(self, *args, optimized=False):
        command = [sys.executable, "-B"]
        if optimized:
            command.append("-O")
        return subprocess.run(command + [str(build.ROOT / "build.py"), *map(str, args)],
                              text=True, capture_output=True)

    def test_wrong_or_truncated_firmware_creates_no_output(self):
        with tempfile.TemporaryDirectory(prefix="oxi input with spaces ") as directory:
            root = Path(directory)
            firmware, output = root / "wrong firmware.syx", root / "result"
            firmware.write_bytes(bytes((0xF0, 0x00, 0xF7)))
            result = self.invoke("--official", firmware, "--out", output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Official MkI input SHA-256 mismatch", result.stderr)
            self.assertFalse(output.exists())

    def test_missing_reference_does_not_silently_reduce_test_suite(self):
        result = self.invoke("--official", "unused.syx", "--test")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--test requires --reference-mkii", result.stderr)

    def test_optimized_python_cannot_disable_acceptance_assertions(self):
        result = self.invoke("--help", optimized=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("assertions must remain enabled", result.stderr)

    def test_tampered_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = b"original source\n"
            (root / "SOURCE_SHA256SUMS").write_text(build.sha(source) + "  module.py\n")
            (root / "module.py").write_bytes(source + b"changed\n")
            with self.assertRaisesRegex(ValueError, "Source checksum mismatch"):
                build.source_inputs(root)

    def test_manifest_cannot_copy_paths_outside_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "SOURCE_SHA256SUMS").write_text("0" * 64 + "  ../outside.py\n")
            with self.assertRaisesRegex(ValueError, "Invalid source manifest entry"):
                build.source_inputs(root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
