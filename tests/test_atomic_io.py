import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.atomic_io import (
    atomic_write_json,
    atomic_write_text,
    backup_path_for,
    read_json_with_backup,
)
from src.core.models import Shot, Storyboard
from src.core.state_manager import StateManager


class TestAtomicIO(unittest.TestCase):
    def test_atomic_write_json_creates_backup_and_recovers_on_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            atomic_write_json(target, {"step": 1, "name": "v1"})
            self.assertTrue(target.exists())
            self.assertFalse(backup_path_for(target).exists())

            atomic_write_json(target, {"step": 2, "name": "v2"})
            bak = backup_path_for(target)
            self.assertTrue(bak.exists())
            self.assertEqual(json.loads(bak.read_text(encoding="utf-8"))["step"], 1)

            # Corrupt primary file
            target.write_text("{corrupted json", encoding="utf-8")
            recovered = read_json_with_backup(target)
            self.assertEqual(recovered["step"], 1)

    def test_interrupted_write_preserves_original_and_cleans_tmp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "props.json"
            atomic_write_json(target, {"ok": True, "ver": 1})

            with patch("src.core.atomic_io.os.replace", side_effect=OSError("simulated crash")):
                with self.assertRaises(OSError):
                    atomic_write_json(target, {"ok": False, "ver": 2})

            # Original file remains intact and no .tmp files linger
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["ver"], 1)
            tmps = list(Path(tmp).glob("*.tmp.*"))
            self.assertEqual(tmps, [])

    def test_atomic_write_text_and_state_manager_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "note.txt"
            atomic_write_text(txt_path, "hello")
            atomic_write_text(txt_path, "world")
            self.assertEqual(txt_path.read_text(encoding="utf-8"), "world")
            self.assertEqual(backup_path_for(txt_path).read_text(encoding="utf-8"), "hello")

            state_path = Path(tmp) / "storyboard.json"
            mgr = StateManager(state_file_path=str(state_path))
            sb1 = Storyboard(chapter_id="ch_test", title="T1", shots=[Shot(shot_id="s1")], total_duration=5.0)
            sb2 = Storyboard(chapter_id="ch_test", title="T2", shots=[Shot(shot_id="s1"), Shot(shot_id="s2")], total_duration=10.0)
            mgr.save_state(sb1)
            mgr.save_state(sb2)

            state_path.write_text("<<<BROKEN>>>", encoding="utf-8")
            loaded = mgr.load_state()
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.title, "T1")


if __name__ == "__main__":
    unittest.main()
