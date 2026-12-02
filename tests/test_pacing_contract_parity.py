import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from pydantic import ValidationError

from src.core.models import NarrativeAct, PacingSummary, RenderProps, Shot, ShotKind, Storyboard
from src.export.pacing_report_writer import write_pacing_report
from src.export.remotion_props import RemotionPropsExporter

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PROPS_PATH = REPO_ROOT / "remotion" / "src" / "fixtures" / "render_props.sample.json"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
ISO_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
ABS_PATH_RE = re.compile(r"[A-Za-z]:\\|/Users/|/home/")


def _sample_storyboard(fixtures_dir: Path) -> Storyboard:
    shots = [
        Shot(
            shot_id="title_card",
            kind=ShotKind.TITLE_CARD,
            narrative_act=NarrativeAct.HOOK,
            raw_text="Chương 1: Đêm mưa",
            voice_text="",
            duration_frames=60,
            duration=2.5,
            shot_type="wide",
            camera_motion="static",
        ),
        Shot(
            shot_id="shot_01",
            kind=ShotKind.STORY,
            narrative_act=NarrativeAct.HOOK,
            raw_text="Tại sao cánh cửa phòng lại mở hé giữa đêm mưa?",
            voice_text="Tại sao cánh cửa phòng lại mở hé giữa đêm mưa?",
            duration_frames=130,
            duration=round(130 / 24, 4),
            audio_file=str(fixtures_dir / "shot_01.mp3"),
            shot_type="wide",
            camera_motion="zoom_out",
        ),
        Shot(
            shot_id="shot_03a",
            kind=ShotKind.STORY,
            parent_id="shot_03",
            narrative_act=NarrativeAct.CLIMAX,
            raw_text="[EMO: kinh hoàng] Hóa ra sự thật nằm ngay dưới tấm thảm!",
            voice_text="Hóa ra sự thật nằm ngay dưới tấm thảm!",
            duration_frames=89,
            duration=round(89 / 24, 4),
            audio_file=str(fixtures_dir / "shot_03.mp3"),
            audio_start_in_file_sec=0.0,
            shot_type="closeup",
            camera_motion="rapid_zoom_in",
            sfx_cue="boom_hit",
        ),
        Shot(
            shot_id="end_screen",
            kind=ShotKind.END_SCREEN,
            narrative_act=NarrativeAct.CLIFFHANGER,
            raw_text="",
            voice_text="",
            duration_frames=240,
            duration=10.0,
            shot_type="wide",
            camera_motion="static",
        ),
    ]
    return Storyboard(chapter_id="test_pacing_ch", title="Chương 1: Đêm mưa", shots=shots)


class TestPacingContractParity(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.fixtures_dir = REPO_ROOT / "tests" / "fixtures" / "sample_chapter"
        self.exporter = RemotionPropsExporter(project_root=str(REPO_ROOT))

    def tearDown(self):
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_tc_sf3_1_atomic_report_and_byte_determinism(self):
        """AC-SF3-1 & BR-SF3-1: Xuất props tạo pacing_report.json nguyên tử, 2 lần chạy khớp từng byte, 0 timestamp/UUID/path."""
        sb = _sample_storyboard(self.fixtures_dir)
        words_01 = json.loads((self.fixtures_dir / "shot_01.words.json").read_text(encoding="utf-8"))
        words_map = {"shot_01": words_01}
        settings = {"video": {"fps": 24, "width": 1920, "height": 1080}, "visuals": {"letterbox_ratio": 2.39}}

        out_a = self.temp_dir / "run_a"
        out_b = self.temp_dir / "run_b"
        props_a = self.exporter.export(storyboard=sb, settings=settings, output_dir=out_a, words_map=words_map)
        props_b = self.exporter.export(storyboard=sb, settings=settings, output_dir=out_b, words_map=words_map)

        rep_a = (out_a / "pacing_report.json").read_bytes()
        rep_b = (out_b / "pacing_report.json").read_bytes()
        self.assertEqual(rep_a, rep_b)

        props_bytes_a = (out_a / "render_props.json").read_bytes()
        props_bytes_b = (out_b / "render_props.json").read_bytes()
        self.assertEqual(props_bytes_a, props_bytes_b)

        # Kiểm tra không chứa timestamp, UUID hay đường dẫn tuyệt đối (BR-SF3-1)
        rep_text = rep_a.decode("utf-8")
        self.assertIsNone(UUID_RE.search(rep_text))
        self.assertIsNone(ISO_TS_RE.search(rep_text))
        self.assertIsNone(ABS_PATH_RE.search(rep_text))

        # Kiểm tra pacing_summary được gắn và valid D4
        self.assertIsNotNone(props_a.pacing_summary)
        self.assertEqual(props_a.pacing_summary, props_b.pacing_summary)
        parsed = json.loads(props_bytes_a.decode("utf-8"))
        self.assertIn("pacingSummary", parsed)
        self.assertIn("peakEndOk", parsed["pacingSummary"])
        # Không sót file tạm .tmp
        leftover_tmps = list(out_a.glob("*.tmp*"))
        self.assertEqual(leftover_tmps, [])

    def test_tc_sf3_2_pydantic_contract_parity_valid_and_invalid(self):
        """AC-SF3-2: Pydantic validate payload cũ (không pacingSummary), null, camelCase hợp lệ và reject sai kiểu/snake_case/extra."""
        base_payload = json.loads(SAMPLE_PROPS_PATH.read_text(encoding="utf-8"))

        # 1. Payload cũ không có pacingSummary -> PASS
        self.assertNotIn("pacingSummary", base_payload)
        parsed_legacy = RenderProps.model_validate_json(json.dumps(base_payload), by_name=False)
        self.assertIsNone(parsed_legacy.pacing_summary)

        # 2. Payload có pacingSummary = null -> PASS
        with_null = {**base_payload, "pacingSummary": None}
        parsed_null = RenderProps.model_validate_json(json.dumps(with_null), by_name=False)
        self.assertIsNone(parsed_null.pacing_summary)

        # 3. Payload có pacingSummary camelCase hợp lệ -> PASS
        valid_summary = {
            "peakEndOk": True,
            "zeigarnikGaps": 0,
            "attentionStagnationCount": 1,
            "subtitleOverloadCount": 0,
            "warningCount": 1,
        }
        with_summary = {**base_payload, "pacingSummary": valid_summary}
        parsed_ok = RenderProps.model_validate_json(json.dumps(with_summary), by_name=False)
        self.assertIsInstance(parsed_ok.pacing_summary, PacingSummary)
        self.assertTrue(parsed_ok.pacing_summary.peak_end_ok)
        self.assertEqual(parsed_ok.pacing_summary.attention_stagnation_count, 1)

        # 4. Payload sai: snake_case, sai kiểu (strict), số âm, extra key -> REJECT
        invalid_cases = [
            ("snake_case_root", {**base_payload, "pacing_summary": valid_summary}),
            ("snake_case_inner", {**base_payload, "pacingSummary": {**valid_summary, "peak_end_ok": True}}),
            ("string_bool", {**base_payload, "pacingSummary": {**valid_summary, "peakEndOk": "true"}}),
            ("negative_int", {**base_payload, "pacingSummary": {**valid_summary, "zeigarnikGaps": -1}}),
            ("float_int", {**base_payload, "pacingSummary": {**valid_summary, "warningCount": 1.5}}),
            ("extra_timestamp", {**base_payload, "pacingSummary": {**valid_summary, "generatedAt": "2026-12-03T00:00:00Z"}}),
        ]
        for label, payload in invalid_cases:
            with self.subTest(case=label):
                with self.assertRaises(ValidationError):
                    RenderProps.model_validate_json(json.dumps(payload), by_name=False)

    def test_tc_sf3_3_missing_rules_failsafe_preserves_storyboard_and_opt_out_meta(self):
        """AC-SF3-3 & BR-SF3-2: Thiếu rules config cảnh báo rõ đường dẫn, không hỏng storyboard.json; hỗ trợ tắt pacingSummary."""
        sb = _sample_storyboard(self.fixtures_dir)
        sb_file = self.temp_dir / "storyboard.json"
        sb_before = json.dumps(sb.model_dump(mode="json"), ensure_ascii=False, indent=2)
        sb_file.write_text(sb_before, encoding="utf-8")

        missing_rules = self.temp_dir / "config" / "behavioral_pacing_rules.json"
        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            report_path, report, summary = write_pacing_report(
                storyboard=sb,
                output_dir=self.temp_dir,
                captions_by_shot=None,
                fps=24,
                rules_path=missing_rules,
                include_summary=False,
            )

        self.assertTrue(report_path.exists())
        self.assertIsNone(summary)
        # Cảnh báo chẩn đoán rõ đường dẫn file thiếu ở stderr & finding trong report
        self.assertIn("behavioral_pacing_rules.json", err_buf.getvalue())
        codes = {f["code"] for f in report["findings"]}
        self.assertIn("MISSING_PACING_RULES_CONFIG", codes)
        # pacing_report.json vẫn không chứa đường dẫn tuyệt đối (BR-SF3-1)
        self.assertIsNone(ABS_PATH_RE.search(report_path.read_text(encoding="utf-8")))
        # storyboard.json bất biến 100%
        self.assertEqual(sb_file.read_text(encoding="utf-8"), sb_before)


if __name__ == "__main__":
    unittest.main()
