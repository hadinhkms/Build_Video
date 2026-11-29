import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.models import RenderProps, Shot, ShotKind, NarrativeAct, Storyboard
from src.packaging.timestamps import generate_youtube_timestamps
from src.packaging.youtube import YouTubePackager
from src.pipeline.context import PipelineContext
from src.pipeline.runner import execute_pipeline
from src.pipeline.stage_video_master import run_stage_package

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


class TestYouTubePackagingPipeline(unittest.TestCase):
    def test_timestamps_always_anchored_at_00_00(self):
        props_data = json.loads((FIXTURES / "sample_render_props.json").read_text(encoding="utf-8"))
        props = RenderProps.model_validate(props_data)
        ts = generate_youtube_timestamps(props.scenes, fps=props.fps)
        self.assertIsNotNone(ts)
        lines = ts.splitlines()
        self.assertTrue(lines[1].startswith("00:00 - "))

    def test_youtube_metadata_contains_advisory_lint_and_hook_score(self):
        props_data = json.loads((FIXTURES / "sample_render_props.json").read_text(encoding="utf-8"))
        props = RenderProps.model_validate(props_data)
        with tempfile.TemporaryDirectory() as tmp:
            out_meta = Path(tmp) / "youtube_metadata.json"
            packager = YouTubePackager(project_root=PROJECT_ROOT, config_dir=PROJECT_ROOT / "config")
            meta = packager.generate_metadata(props=props, output_path=out_meta)
            self.assertTrue(out_meta.exists())
            self.assertIn("lint_warnings", meta)
            self.assertIn("title_lint", meta)
            self.assertIn("hook_score", meta)
            self.assertGreaterEqual(meta["hook_score"]["score"], 60)

    def test_run_stage_package_ffmpeg_fallback_without_render_props(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            inp = tmp_path / "ff_chap.txt"
            inp.write_text("Nội dung test.", encoding="utf-8")
            ctx = PipelineContext.create(
                chapter_file=str(inp),
                output_name="final.mp4",
                tts_provider=None,
                renderer="ffmpeg",
                stage="package",
                title="Bí Ẩn Đêm Mưa",
                env=None,
                frames=None,
                bench=None,
            )
            ch_dir = tmp_path / "output" / "ff_chap"
            ch_dir.mkdir(parents=True, exist_ok=True)
            ctx.chapter_dir = ch_dir
            ctx.storyboard_path = ch_dir / "storyboard.json"
            ctx.state_mgr = type(ctx.state_mgr)(str(ctx.storyboard_path))

            sb = Storyboard(
                chapter_id="ff_chap",
                title="Bí Ẩn Đêm Mưa",
                shots=[
                    Shot(shot_id="s1", kind=ShotKind.STORY, narrative_act=NarrativeAct.HOOK, raw_text="3 giây trước khi cửa sập, Minh mất chìa khóa.", voice_text="...", duration=12.0),
                    Shot(shot_id="s2", kind=ShotKind.STORY, narrative_act=NarrativeAct.SETUP, raw_text="Phòng khóa kín.", voice_text="...", duration=12.0),
                    Shot(shot_id="s3", kind=ShotKind.STORY, narrative_act=NarrativeAct.CLIMAX, raw_text="Sự thật được phơi bày.", voice_text="...", duration=22.0),
                ],
            )
            ctx.state_mgr.save_state(sb)
            with patch.object(YouTubePackager, "export_thumbnail_base") as mock_thumb:
                ok = run_stage_package(ctx)
            self.assertTrue(ok)
            mock_thumb.assert_not_called()
            self.assertTrue((ch_dir / "youtube_metadata.json").exists())
            self.assertTrue((ch_dir / "shorts_candidates.json").exists())

    def test_execute_pipeline_all_runs_package_for_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "chap.txt"
            inp.write_text("Nội dung test.", encoding="utf-8")
            with patch("src.pipeline.runner.run_stage_script", return_value=True), \
                 patch("src.pipeline.runner.run_stage_audio", return_value=True), \
                 patch("src.pipeline.runner.run_stage_assets", return_value=True), \
                 patch("src.pipeline.runner.run_stage_props", return_value=True), \
                 patch("src.pipeline.runner.run_stage_video", return_value=True), \
                 patch("src.pipeline.runner.run_stage_master", return_value=True), \
                 patch("src.pipeline.runner.run_stage_package", return_value=True) as mock_pkg:
                ok = execute_pipeline(chapter_file=str(inp), renderer="ffmpeg", stage="all")
            self.assertTrue(ok)
            mock_pkg.assert_called_once()


if __name__ == "__main__":
    unittest.main()
