import json
from pathlib import Path
import time
import unittest

from src.core.models import NarrativeAct, Shot, ShotKind, Storyboard
from src.story.behavioral_pacing_analyzer import (
    DEFAULT_RULES_REL_PATH,
    analyze_storyboard_pacing,
    load_behavioral_pacing_rules,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = REPO_ROOT / DEFAULT_RULES_REL_PATH


def _make_shot(
    shot_id: str,
    act: NarrativeAct = NarrativeAct.SETUP,
    raw_text: str = "Nhân vật bước chậm qua hành lang cũ.",
    duration_frames: int = 120,
    kind: ShotKind = ShotKind.STORY,
    shot_type: str = "medium",
    camera_motion: str = "static",
    sfx_cue: str = "",
) -> Shot:
    return Shot(
        shot_id=shot_id,
        kind=kind,
        narrative_act=act,
        raw_text=raw_text,
        voice_text=raw_text,
        duration_frames=duration_frames,
        duration=round(duration_frames / 24.0, 4),
        shot_type=shot_type,
        camera_motion=camera_motion,
        sfx_cue=sfx_cue,
    )


class TestBehavioralPacingAnalyzer(unittest.TestCase):
    def test_tc_sf1_1_peak_end_ok_with_peak_at_75_percent_and_resonant_ending(self):
        """AC-SF1-1: Đỉnh hồi 3–4 tại ~75% và kết chương trọn vẹn đạt peak_end_ok=True."""
        shots = [
            _make_shot("title", NarrativeAct.HOOK, "Chương 1", 60, ShotKind.TITLE_CARD),
            _make_shot("s1", NarrativeAct.HOOK, "Tại sao cánh cửa phòng số 4 lại khóa từ bên trong?", 120, shot_type="closeup", camera_motion="zoom_in"),
            _make_shot("s2", NarrativeAct.SETUP, "Anh nhìn quanh căn phòng tối.", 120),
            _make_shot("s3", NarrativeAct.SETUP, "Mưa rơi ngoài khung cửa sổ.", 120),
            _make_shot("s4", NarrativeAct.RISING, "Một mảnh giấy rơi ra từ ngăn tủ.", 120),
            _make_shot("s5", NarrativeAct.RISING, "Anh bước tới bàn làm việc.", 120),
            _make_shot("s6", NarrativeAct.RISING, "Bóng đèn chập chờn trên trần.", 120),
            _make_shot("s7", NarrativeAct.RISING, "Tiếng bước chân dừng ngay ngoài cửa.", 120),
            _make_shot("s8", NarrativeAct.CLIMAX, "[EMO: kinh hoàng] Hóa ra chính anh là người viết lá thư đó!", 120, shot_type="extreme_closeup", camera_motion="rapid_zoom_in", sfx_cue="boom_hit"),
            _make_shot("s9", NarrativeAct.RISING, "Sự thật là chiếc chìa khóa vẫn nằm trong túi áo anh.", 120),
            _make_shot("s10", NarrativeAct.CLIFFHANGER, "Điện thoại reo vang giữa đêm tối...", 120, shot_type="closeup", sfx_cue="phone_ring"),
            _make_shot("end", NarrativeAct.CLIFFHANGER, "", 240, ShotKind.END_SCREEN),
        ]
        sb = Storyboard(chapter_id="ch_peak_ok", title="Đêm mưa", shots=shots)
        report = analyze_storyboard_pacing(sb, fps=24)

        self.assertTrue(report["peak_end"]["ok"])
        self.assertTrue(report["peak_end"]["has_peak"])
        self.assertTrue(report["peak_end"]["has_ending_resonance"])
        self.assertEqual(report["peak_end"]["peak_shot_id"], "s8")
        # 60 (title) + 7 * 120 = 900 frame exact math
        self.assertEqual(report["peak_end"]["peak_frame"], 900)
        self.assertAlmostEqual(report["peak_end"]["peak_ratio"], 0.75, places=2)
        codes = {f["code"] for f in report["findings"]}
        self.assertNotIn("MISSING_EMOTIONAL_PEAK", codes)
        self.assertNotIn("ABRUPT_ENDING", codes)

    def test_tc_sf1_1_flat_storyboard_flags_missing_peak_and_abrupt_ending(self):
        """AC-SF1-1: Storyboard phẳng hoàn toàn và kết cụt cảnh báo cả 2 lỗi Peak-End."""
        shots = [
            _make_shot(f"s{i}", NarrativeAct.SETUP, "Anh ngồi yên trên ghế trong phòng.", 120)
            for i in range(1, 9)
        ]
        report = analyze_storyboard_pacing({"chapter_id": "ch_flat", "shots": [s.model_dump() for s in shots]}, fps=24)

        self.assertFalse(report["peak_end"]["ok"])
        codes = {f["code"] for f in report["findings"]}
        self.assertIn("MISSING_EMOTIONAL_PEAK", codes)
        self.assertIn("ABRUPT_ENDING", codes)

    def test_tc_sf1_2_long_video_120s_missing_mid_zeigarnik_loop(self):
        """AC-SF1-2: Video 120s thiếu câu hỏi treo đoạn giữa trả MID_VIDEO_ZEIGARNIK_GAP theo frame."""
        # 24 shots * 120 frames = 2880 frames = 120s @ 24fps
        shots = []
        for i in range(24):
            act = NarrativeAct.HOOK if i == 0 else (NarrativeAct.CLIMAX if i == 18 else NarrativeAct.SETUP)
            txt = "Ai đã xóa đoạn băng camera lúc nửa đêm?" if i == 0 else "Anh đi dọc hành lang dài và im lặng."
            if i == 18:
                txt = "[EMO: kinh hoàng] Sự thật là ổ khóa đã bị thay từ hôm qua!"
            if i == 23:
                act = NarrativeAct.CLIFFHANGER
                txt = "Cánh cửa bỗng bật mở..."
            shots.append(_make_shot(f"s{i:02d}", act=act, raw_text=txt, duration_frames=120))

        report = analyze_storyboard_pacing(Storyboard(chapter_id="ch_120s", shots=shots), fps=24)
        self.assertTrue(report["zeigarnik"]["long_video"])
        self.assertTrue(report["zeigarnik"]["hook_loop_ok"])
        self.assertFalse(report["zeigarnik"]["mid_loop_ok"])
        mid_findings = [f for f in report["findings"] if f["code"] == "MID_VIDEO_ZEIGARNIK_GAP"]
        self.assertEqual(len(mid_findings), 1)
        self.assertEqual(mid_findings[0]["start_frame"], int(round(2880 * 0.35)))
        self.assertEqual(mid_findings[0]["end_frame"], int(round(2880 * 0.70)))
        self.assertAlmostEqual(mid_findings[0]["start_sec"], 42.0, places=1)
        self.assertAlmostEqual(mid_findings[0]["end_sec"], 84.0, places=1)

    def test_tc_sf1_2_short_video_45s_no_zeigarnik_false_positive(self):
        """AC-SF1-2: Chương ngắn <= 60s (45s) không báo giả Zeigarnik gap."""
        # 9 shots * 120 frames = 1080 frames = 45s @ 24fps
        shots = [
            _make_shot(f"s{i}", NarrativeAct.CLIMAX if i == 6 else NarrativeAct.SETUP, "Anh nhìn tấm ảnh cũ.", 120)
            for i in range(9)
        ]
        report = analyze_storyboard_pacing(Storyboard(chapter_id="ch_45s", shots=shots), fps=24)
        self.assertFalse(report["zeigarnik"]["long_video"])
        self.assertEqual(report["zeigarnik"]["gap_count"], 0)
        codes = {f["code"] for f in report["findings"]}
        self.assertNotIn("MID_VIDEO_ZEIGARNIK_GAP", codes)
        self.assertNotIn("HOOK_ZEIGARNIK_GAP", codes)

    def test_tc_sf1_3_false_cliffhanger_bait_and_mit_firewall_and_determinism(self):
        """AC-SF1-3: Mở >=4 câu hỏi treo đóng 0 mạch -> FALSE_CLIFFHANGER_BAIT; xác minh MIT & determinism."""
        shots = [
            {"id": "s1", "act": "HOOK", "shot_size": "closeup", "raw_text": "Tại sao căn nhà lại tắt hết đèn?", "duration_frames": 120},
            {"id": "s2", "act": "RISING", "shot_size": "medium", "raw_text": "Ai đã để lại chiếc hộp gỗ trên bàn?", "duration_frames": 120},
            {"id": "s3", "act": "RISING", "shot_size": "medium", "raw_text": "Bí mật nào đang ẩn giấu sau bức tường?", "duration_frames": 120},
            {"id": "s4", "act": "CLIMAX", "shot_size": "extreme_closeup", "raw_text": "Điều gì đang chờ ở tầng hầm tối om?", "duration_frames": 120, "sfx": "boom"},
            {"id": "s5", "act": "CLIFFHANGER", "shot_size": "closeup", "raw_text": "Liệu anh có kịp thoát ra không?", "duration_frames": 120},
        ]
        sb_dict = {"chapter_id": "ch_bait", "shots": shots}

        t0 = time.perf_counter()
        r1 = analyze_storyboard_pacing(sb_dict, fps=24)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        r2 = analyze_storyboard_pacing(sb_dict, fps=24)

        self.assertEqual(r1, r2)
        self.assertLess(elapsed_ms, 50.0)
        codes = {f["code"] for f in r1["findings"]}
        self.assertIn("FALSE_CLIFFHANGER_BAIT", codes)

        # Kiểm tra tường lửa pháp lý RES-49 (MIT notice + 0 nguồn cấm)
        raw_rules = RULES_FILE.read_text(encoding="utf-8")
        parsed_rules = json.loads(raw_rules)
        self.assertEqual(parsed_rules["_meta"]["license"], "MIT")
        self.assertIn("Nuclear-Marmalade/ux-psychology-skill", raw_rules)
        for forbidden in ("rastian/behavioral-design-skills", "dwmkerr/hacker-laws", "lukasz-madon/awesome-concepts"):
            self.assertNotIn(forbidden, raw_rules)

    def test_rules_loader_fail_safe_on_missing_file(self):
        """BR-SF3-2 preview: Thiếu file rules trả cảnh báo chẩn đoán rõ ràng và dùng mặc định an toàn."""
        rules, warning = load_behavioral_pacing_rules(REPO_ROOT / "config" / "__nonexistent_rules__.json")
        self.assertIsNotNone(warning)
        self.assertIn("config/__nonexistent_rules__.json", warning or "")
        self.assertIn("peak_end", rules)


if __name__ == "__main__":
    unittest.main()
