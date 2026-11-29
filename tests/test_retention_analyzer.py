import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCRIPT = PROJECT_ROOT / "scripts" / "analyze_retention.py"


class TestRetentionAnalyzer(unittest.TestCase):
    def test_cli_valid_bom_csv_and_srt_mapping(self):
        csv_path = FIXTURES / "sample_retention.csv"
        srt_path = FIXTURES / "sample_video.srt"
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--csv", str(csv_path), "--srt", str(srt_path), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("hook_leak_pct", data)
        self.assertIn("cliffs", data)
        self.assertIn("slide_rate", data)
        self.assertAlmostEqual(data["hook_leak_pct"], 17.5, places=1)
        self.assertGreaterEqual(len(data["cliffs"]), 2)
        for cliff in data["cliffs"]:
            self.assertIn("time_sec", cliff)
            self.assertIn("drop_pct", cliff)
            self.assertIn("subtitle_text", cliff)
            self.assertTrue(len(cliff["subtitle_text"]) > 0)

    def test_cli_empty_or_invalid_csv_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_csv = Path(tmp) / "empty.csv"
            empty_csv.write_text("", encoding="utf-8")
            proc_empty = subprocess.run(
                [sys.executable, str(SCRIPT), "--csv", str(empty_csv), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertNotEqual(proc_empty.returncode, 0)
            self.assertTrue(len(proc_empty.stderr.strip()) > 0)

            bad_csv = Path(tmp) / "bad_cols.csv"
            bad_csv.write_text("col_a,col_b\n1,2\n3,4\n", encoding="utf-8")
            proc_bad = subprocess.run(
                [sys.executable, str(SCRIPT), "--csv", str(bad_csv), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertNotEqual(proc_bad.returncode, 0)
            self.assertTrue(len(proc_bad.stderr.strip()) > 0)


if __name__ == "__main__":
    unittest.main()
