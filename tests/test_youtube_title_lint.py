import unittest
from pathlib import Path

from src.packaging.title_lint import lint_youtube_packaging, load_max_text_words

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestYouTubeTitleLint(unittest.TestCase):
    def test_clean_title_and_complementary_thumbnail_passes(self):
        res = lint_youtube_packaging(
            title="Bí Mật Tầng Hầm Số 4",
            thumbnail_text="KHÓA KÍN TỪ BÊN TRONG",
            config_dir=PROJECT_ROOT / "config",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["metrics"]["max_text_words"], 5)

    def test_title_length_thresholds_40_60_100(self):
        r45 = lint_youtube_packaging("A" * 45, "Bí ẩn", max_text_words=5)
        self.assertIn("title_exceeds_40_mobile", [w["code"] for w in r45["warnings"]])

        r65 = lint_youtube_packaging("A" * 65, "Bí ẩn", max_text_words=5)
        self.assertIn("title_exceeds_60_desktop", [w["code"] for w in r65["warnings"]])

        r105 = lint_youtube_packaging("A" * 105, "Bí ẩn", max_text_words=5)
        self.assertIn("title_exceeds_100", [w["code"] for w in r105["warnings"]])

    def test_thumbnail_max_text_words_from_config(self):
        max_w = load_max_text_words(PROJECT_ROOT / "config")
        self.assertEqual(max_w, 5)
        res = lint_youtube_packaging(
            title="Đêm Mưa Rừng Sâu",
            thumbnail_text="Sáu từ vượt ngưỡng chuẩn rồi",
            config_dir=PROJECT_ROOT / "config",
        )
        self.assertFalse(res["ok"])
        self.assertIn("thumbnail_too_many_words", [w["code"] for w in res["warnings"]])

    def test_vietnamese_unicode_word_overlap_over_50_percent(self):
        res = lint_youtube_packaging(
            title="Vụ Án Căn Phòng Khóa Kín Đêm Mưa",
            thumbnail_text="Căn Phòng Khóa Kín",
            max_text_words=5,
        )
        self.assertFalse(res["ok"])
        codes = [w["code"] for w in res["warnings"]]
        self.assertIn("title_thumbnail_overlap", codes)
        self.assertGreater(res["metrics"]["word_overlap_ratio"], 0.5)


if __name__ == "__main__":
    unittest.main()
