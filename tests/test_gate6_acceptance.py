import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.doctor import run_doctor


class TestGate6Acceptance(unittest.TestCase):
    def test_cli_doctor_offline_safe_exit_zero(self) -> None:
        proc = subprocess.run(
            [sys.executable, "run_pipeline.py", "doctor"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("CineStory Doctor", proc.stdout)

    def test_doctor_fails_when_required_ffmpeg_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir(parents=True, exist_ok=True)
            (root / "config" / "settings.json").write_text('{"video": {"fps": 24}}', encoding="utf-8")

            with patch("src.core.doctor.shutil.which", return_value=None):
                report = run_doctor(project_root=root)
                self.assertFalse(report.ok)
                self.assertNotEqual(report.exit_code, 0)
                failed_names = {c.name for c in report.checks if c.status == "FAIL"}
                self.assertIn("ffmpeg", failed_names)
                self.assertIn("ffprobe", failed_names)

    def test_cli_help_exposes_wave1_flags(self) -> None:
        proc = subprocess.run(
            [sys.executable, "run_pipeline.py", "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0)
        for flag in ("capcut", "otio", "--export-capcut", "--export-otio"):
            self.assertIn(flag, proc.stdout)


if __name__ == "__main__":
    unittest.main()
