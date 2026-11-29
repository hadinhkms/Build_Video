import json
import unittest
from pathlib import Path

from src.story.hook_scorer import load_hooks_config, score_hook

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HOOKS_CFG = PROJECT_ROOT / "config" / "hooks_vi.json"


class TestHookScorer(unittest.TestCase):
    def test_hooks_vi_has_21_formulas(self):
        data = json.loads(HOOKS_CFG.read_text(encoding="utf-8"))
        hooks = load_hooks_config(HOOKS_CFG)
        self.assertEqual(len(hooks), 21)
        self.assertEqual(len(data["hooks"]), 21)
        for h in hooks:
            self.assertIn("id", h)
            self.assertIn("name", h)
            self.assertIn("keywords", h)
            self.assertIn("category", h)
            self.assertIn("example", h)

    def test_strong_hook_outscores_filler_vague_hook(self):
        weak = score_hook("Hôm nay video này thực sự rất hay", hooks_config_path=HOOKS_CFG)
        strong = score_hook(
            "3 giây trước khi cánh cửa sập xuống, Minh nhận ra chiếc chìa khóa đã biến mất.",
            hooks_config_path=HOOKS_CFG,
        )
        self.assertGreater(strong["score"], weak["score"] + 25)
        self.assertGreaterEqual(strong["score"], 70)
        self.assertLess(weak["score"], 50)
        self.assertTrue(len(weak["filler_hits"]) >= 2)
        self.assertTrue(len(strong["matched_formulas"]) >= 1)

    def test_weakest_link_formula_applied(self):
        res = score_hook("Xin chào các bạn ơi, hôm nay chúng ta xem chuyện rất hay", hooks_config_path=HOOKS_CFG)
        axes = res["axes"]
        expected = int(round(0.6 * (sum(axes.values()) / 5.0) + 0.4 * min(axes.values())))
        self.assertEqual(res["score"], expected)


if __name__ == "__main__":
    unittest.main()
