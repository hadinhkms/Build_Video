import time
import unittest

from src.core.models import Caption, NarrativeAct, Shot, ShotKind, Storyboard
from src.core.pacing_linter import check_attention_reset, lint_behavioral_pacing
from src.story.behavioral_pacing_analyzer import extract_normalized_shots
from src.story.cognitive_load_guard import check_subtitle_cognitive_load


def _shot(
    shot_id: str,
    frames: int = 144,
    act: NarrativeAct = NarrativeAct.SETUP,
    kind: ShotKind = ShotKind.STORY,
    shot_type: str = "medium",
    camera_motion: str = "static",
    character_id: str = "nam",
    environment_id: str = "phong_khach",
    sfx_cue: str = "",
    raw_text: str = "Anh đứng lặng nhìn ra cửa sổ.",
) -> Shot:
    return Shot(
        shot_id=shot_id,
        kind=kind,
        narrative_act=act,
        raw_text=raw_text,
        voice_text=raw_text,
        duration_frames=frames,
        duration=round(frames / 24.0, 4),
        shot_type=shot_type,
        camera_motion=camera_motion,
        character_id=character_id,
        environment_id=environment_id,
        sfx_cue=sfx_cue,
    )


class TestCognitiveLoadAndPacingLinter(unittest.TestCase):
    def test_tc_sf2_1_attention_stagnation_vs_dynamic_rhythm(self):
        """AC-SF2-1: 3 cảnh tĩnh lặp cùng plate/camera/shot_size kéo dài 18s -> ATTENTION_STAGNATION."""
        stagnant_shots = [
            _shot("s1", frames=144),  # 6s
            _shot("s2", frames=144),  # 6s
            _shot("s3", frames=144),  # 6s -> total 18s > 15s
        ]
        norm = extract_normalized_shots({"shots": stagnant_shots})
        findings = check_attention_reset(norm, fps=24, max_stagnant_sec=15.0)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "ATTENTION_STAGNATION")
        self.assertEqual(findings[0]["start_frame"], 0)
        self.assertEqual(findings[0]["end_frame"], 432)

        # Đổi cỡ cảnh/camera hoặc Foley mỗi 7s -> 0 cảnh báo
        dynamic_shots = [
            _shot("d1", frames=168, shot_type="wide", camera_motion="zoom_out"),
            _shot("d2", frames=168, shot_type="medium", camera_motion="zoom_in"),
            _shot("d3", frames=168, shot_type="medium", camera_motion="zoom_in", sfx_cue="door_creak"),
            _shot("d4", frames=168, shot_type="closeup", camera_motion="static"),
        ]
        norm_dyn = extract_normalized_shots({"shots": dynamic_shots})
        self.assertEqual(check_attention_reset(norm_dyn, fps=24, max_stagnant_sec=15.0), [])

    def test_tc_sf2_2_subtitle_cps_cluster_hyper_cut_and_non_dialogue_safety(self):
        """AC-SF2-2: Cụm 10 từ trong 1.2s (>18 CPS), 4 shot 2.5s liên tiếp, và title_card duration 0 an toàn."""
        shots = [
            _shot("title_card", frames=0, kind=ShotKind.TITLE_CARD, raw_text="Chương 1"),
            _shot("s1", frames=60, shot_type="wide"),    # 2.5s
            _shot("s2", frames=60, shot_type="medium"),  # 2.5s
            _shot("s3", frames=60, shot_type="closeup"), # 2.5s
            _shot("s4", frames=60, shot_type="wide"),    # 2.5s -> 4 consecutive rapid cuts
            _shot("end_screen", frames=0, kind=ShotKind.END_SCREEN, raw_text=""),
        ]
        captions_by_shot = {
            "title_card": [{"text": "Chương 1", "start": 1.0, "end": 1.0}],
            "s1": [
                Caption(
                    text="Anh không thể tin vào mắt mình khi thấy lá thư này",
                    start=0.0,
                    end=1.2,
                    highlight=[],
                )
            ],
            "s2": [{"text": "Bình thường thôi", "start": 0.5, "end": 0.5}],  # end <= start safe
            "end_screen": [{"text": "Hết chương", "start": 0.0, "end": 0.0}],
        }
        findings = check_subtitle_cognitive_load(captions_by_shot, shots, fps=24)
        codes = {f["code"] for f in findings}
        self.assertIn("SUBTITLE_CPS_OVERLOAD", codes)
        self.assertIn("SUBTITLE_CLUSTER_TOO_LONG", codes)
        self.assertIn("HYPER_CUT_FATIGUE", codes)
        # Không phát sinh cảnh báo nào cho title_card hay end_screen
        non_story_hits = [f for f in findings if f["shot_id"] in {"title_card", "end_screen"}]
        self.assertEqual(non_story_hits, [])

    def test_tc_sf2_3_unified_lint_behavioral_pacing_with_and_without_captions(self):
        """AC-SF2-3: lint_behavioral_pacing() tổng hợp Phase 1+2 tất định, chạy an toàn khi captions_by_shot=None."""
        shots = [
            _shot("title", frames=60, act=NarrativeAct.HOOK, kind=ShotKind.TITLE_CARD, raw_text="Chương 1"),
            _shot("s1", frames=150, act=NarrativeAct.SETUP),
            _shot("s2", frames=150, act=NarrativeAct.SETUP),
            _shot("s3", frames=150, act=NarrativeAct.SETUP),  # 18.75s stagnant
            _shot("end", frames=120, act=NarrativeAct.SETUP, kind=ShotKind.END_SCREEN, raw_text=""),
        ]
        sb = Storyboard(chapter_id="ch_lint", title="Test", shots=shots)

        t0 = time.perf_counter()
        report_no_caps = lint_behavioral_pacing(sb, captions_by_shot=None, fps=24)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        report_no_caps_2 = lint_behavioral_pacing(sb, captions_by_shot=None, fps=24)

        self.assertEqual(report_no_caps, report_no_caps_2)
        self.assertLess(elapsed_ms, 50.0)
        codes = {f["code"] for f in report_no_caps["findings"]}
        self.assertIn("MISSING_EMOTIONAL_PEAK", codes)
        self.assertIn("ABRUPT_ENDING", codes)
        self.assertIn("ATTENTION_STAGNATION", codes)
        self.assertEqual(report_no_caps["summary"]["attention_stagnation_count"], 1)
        self.assertEqual(report_no_caps["summary"]["subtitle_overload_count"], 0)
        self.assertFalse(report_no_caps["summary"]["peak_end_ok"])
        self.assertGreaterEqual(report_no_caps["summary"]["warning_count"], 3)

        # Kết hợp thêm captions quá tải CPS
        caps = {"s1": [{"text": "Một câu phụ đề tiếng Việt rất dài vượt quá tám từ đọc quá nhanh", "start": 0.0, "end": 1.0}]}
        report_with_caps = lint_behavioral_pacing(sb, captions_by_shot=caps, fps=24)
        self.assertEqual(report_with_caps["summary"]["subtitle_overload_count"], 2)


if __name__ == "__main__":
    unittest.main()
