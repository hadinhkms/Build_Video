import json
import tempfile
import unittest
from pathlib import Path

from src.packaging.shorts_extractor import extract_shorts_candidates

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
HOOKS_CFG = PROJECT_ROOT / "config" / "hooks_vi.json"


class TestShortsExtractor(unittest.TestCase):
    def test_extracts_climax_cliffhanger_candidate_in_20_to_58s(self):
        props_path = FIXTURES / "sample_render_props.json"
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "shorts_candidates.json"
            res = extract_shorts_candidates(
                props_path=props_path,
                output_path=out_json,
                hooks_config_path=HOOKS_CFG,
            )
            self.assertTrue(out_json.exists())
            saved = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(saved["candidates"]), 1)
            top = saved["candidates"][0]
            self.assertGreaterEqual(top["duration_sec"], 20.0)
            self.assertLessEqual(top["duration_sec"], 58.0)
            self.assertIn(top["act"], {"CLIMAX", "CLIFFHANGER"})
            self.assertIn("hook_score", top)
            self.assertIn("suggested_title", top)

    def test_short_video_under_20s_returns_empty_with_reason(self):
        short_props = {
            "chapterId": "short_01",
            "title": "Đoạn Quá Ngắn",
            "fps": 24,
            "scenes": [
                {"id": "s1", "kind": "story", "act": "HOOK", "rawText": "Câu ngắn.", "durationInFrames": 240},
            ],
        }
        res = extract_shorts_candidates(props_data=short_props, hooks_config_path=HOOKS_CFG)
        self.assertEqual(res["candidates"], [])
        self.assertIn("< 20s", res["reason"])


if __name__ == "__main__":
    unittest.main()
