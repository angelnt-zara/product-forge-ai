"""Tests del wrapper de timing local, sin red ni credenciales."""

from __future__ import annotations

import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from daily_timing import run_timed_command


class DailyTimingTest(unittest.TestCase):
    def test_records_span_and_saves_output_without_copying_payload_to_metadata(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory) / "timing"
            metadata = run_timed_command(
                [sys.executable, "-c", "print('ok'); print('note', file=__import__('sys').stderr)"],
                output_dir=output_dir,
                kind="local_script",
            )

            self.assertEqual("local_script", metadata["kind"])
            self.assertEqual(0, metadata["returncode"])
            self.assertGreaterEqual(metadata["duration_ms"], 0)
            self.assertNotIn("command", metadata)
            self.assertEqual("ok\n", (output_dir / "stdout.bin").read_text())
            self.assertEqual("note\n", (output_dir / "stderr.bin").read_text())
            self.assertEqual(json.loads((output_dir / "timing.json").read_text()), metadata)
            self.assertEqual(0o600, stat.S_IMODE((output_dir / "timing.json").stat().st_mode))

    def test_preserves_nonzero_exit_code(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            metadata = run_timed_command(
                [sys.executable, "-c", "raise SystemExit(7)"],
                output_dir=Path(temporary_directory) / "timing",
            )

        self.assertEqual(7, metadata["returncode"])
        self.assertFalse(metadata["timed_out"])

    def test_rejects_empty_command_and_unknown_span_kind(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory) / "timing"
            with self.assertRaisesRegex(ValueError, "Indica un comando"):
                run_timed_command([], output_dir=output_dir)
            with self.assertRaisesRegex(ValueError, "Tipo de span"):
                run_timed_command([sys.executable], output_dir=output_dir, kind="unknown")


if __name__ == "__main__":
    unittest.main()
