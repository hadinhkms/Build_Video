import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from src.core.contracts import (
    Bgm,
    Caption,
    CharacterAnchor,
    Effects,
    RenderProps,
    Scene,
    SceneAudio,
    Sfx,
    Style,
    Visual,
)
from src.export.capcut_exporter import export_capcut_draft
from src.export.capcut_locator import locate_capcut_draft_dir


def _write_dummy_wav(path: Path, duration_sec: float = 2.0, sample_rate: int = 16000) -> None:
    n_frames = int(round(duration_sec * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * n_frames, *([0] * n_frames)))


class TestGate5Acceptance(unittest.TestCase):
    def test_locator_fallback_and_windows_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            loc_fb = locate_capcut_draft_dir("ch_01", project_root=root, localappdata=str(root / "no_appdata"))
            self.assertTrue(loc_fb.is_fallback)
            self.assertEqual(loc_fb.source, "fallback")
            self.assertEqual(loc_fb.project_dir, root / "output" / "ch_01" / "capcut_draft")

            capcut_root = root / "appdata" / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"
            capcut_root.mkdir(parents=True, exist_ok=True)
            loc_cc = locate_capcut_draft_dir("ch_01", project_root=root, localappdata=str(root / "appdata"))
            self.assertFalse(loc_cc.is_fallback)
            self.assertEqual(loc_cc.source, "capcut")
            self.assertEqual(loc_cc.project_dir, capcut_root / "ch_01")

    def test_capcut_exporter_schema_sync_and_asset_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bg = root / "bg.png"
            char = root / "char.png"
            v1 = root / "v1.wav"
            v2 = root / "v2.wav"
            sfx_f = root / "thunder.wav"
            bgm_f = root / "bgm.wav"
            bg.write_bytes(b"PNG_DUMMY")
            char.write_bytes(b"PNG_CHAR")
            _write_dummy_wav(v1, 2.0)
            _write_dummy_wav(v2, 2.5)
            _write_dummy_wav(sfx_f, 1.0)
            _write_dummy_wav(bgm_f, 4.5)

            s1 = Scene(
                id="shot_01",
                kind="story",
                act="HOOK",
                raw_text="Cảnh 1",
                voice_text="Cảnh một",
                speaker="narrator",
                is_dialogue=False,
                on_screen_character_id="hero",
                environment_id="env1",
                shot_type="medium",
                camera_motion="zoom_in",
                duration_in_frames=48,  # 2.0s @ 24fps
                audio=SceneAudio(src=str(v1), start_in_file_sec=0.0, duration_sec=2.0),
                words=[],
                captions=[Caption(text="Cảnh một", start=0.1, end=1.8, highlight=[])],
                sfx=[Sfx(src=str(sfx_f), start_sec=0.2, volume=0.7, duration_sec=1.0, fade_in_sec=0.0, fade_out_sec=0.1)],
                visual=Visual(
                    mode="layered",
                    image_src=None,
                    background_src=str(bg),
                    character_src=str(char),
                    clip_src=None,
                    character_anchor=CharacterAnchor(x=0.5, y=1.0, height=0.8),
                    crop_rect=None,
                ),
                effects=Effects(rain="off", rain_region=None, flicker=False),
                grade=None,
            )
            s2 = Scene(
                id="shot_02",
                kind="story",
                act="SETUP",
                raw_text="Cảnh 2",
                voice_text="Cảnh hai",
                speaker="narrator",
                is_dialogue=False,
                on_screen_character_id=None,
                environment_id="env1",
                shot_type="wide",
                camera_motion="static",
                duration_in_frames=60,  # 2.5s @ 24fps
                audio=SceneAudio(src=str(v2), start_in_file_sec=0.0, duration_sec=2.49),
                words=[],
                captions=[Caption(text="Cảnh hai", start=0.0, end=2.0, highlight=[])],
                sfx=[],
                visual=Visual(
                    mode="full_image",
                    image_src=str(bg),
                    background_src=None,
                    character_src=None,
                    clip_src=None,
                    character_anchor=None,
                    crop_rect=None,
                ),
                effects=Effects(rain="off", rain_region=None, flicker=False),
                grade=None,
            )

            props = RenderProps(
                schema_version=1,
                chapter_id="ch_gate5",
                title="Gate 5 Hermetic",
                fps=24,
                width=1920,
                height=1080,
                scenes=[s1, s2],
                ambience=[],
                bgm=Bgm(src=str(bgm_f), volume=0.3, ducked_volume=0.1, duck_intervals=[(0.0, 4.5)], cut_at_sec=4.5),
                style=Style(subtitles=True, letterbox_ratio=2.39, grain=True),
            )

            res = export_capcut_draft(props, output_dir=root / "draft_out", project_root=root)
            self.assertTrue(res.draft_content_path.exists())
            self.assertTrue(res.draft_info_path.exists())
            self.assertEqual(res.missing_assets, [])

            # Microsecond sync <= 1,000 us between main Video track and main Voice track
            self.assertLessEqual(abs(res.video_target_us - res.voice_target_us), 1000)

            draft = json.loads(res.draft_content_path.read_text(encoding="utf-8"))
            for key in ("tracks", "materials", "duration", "fps", "canvas_config"):
                self.assertIn(key, draft)
            self.assertEqual(draft["fps"], 24)
            self.assertEqual(draft["duration"], 4_500_000)

            # All material paths exist on disk and audio paths are original WAV (no AAC re-encode)
            for mat in draft["materials"]["videos"]:
                self.assertTrue(Path(mat["path"]).exists())
            for mat in draft["materials"]["audios"]:
                self.assertTrue(Path(mat["path"]).exists())
                self.assertTrue(mat["path"].endswith(".wav"))

    def test_missing_asset_is_reported_never_dangling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s1 = Scene(
                id="s_miss",
                kind="story",
                act="HOOK",
                raw_text="x",
                voice_text="x",
                speaker="narrator",
                is_dialogue=False,
                on_screen_character_id=None,
                environment_id="env1",
                shot_type="wide",
                camera_motion="static",
                duration_in_frames=24,
                audio=SceneAudio(src="missing_audio.wav", start_in_file_sec=0.0, duration_sec=1.0),
                words=[],
                captions=[],
                sfx=[],
                visual=Visual(
                    mode="full_image",
                    image_src="missing_img.png",
                    background_src=None,
                    character_src=None,
                    clip_src=None,
                    character_anchor=None,
                    crop_rect=None,
                ),
                effects=Effects(rain="off", rain_region=None, flicker=False),
                grade=None,
            )
            props = RenderProps(
                schema_version=1,
                chapter_id="ch_miss",
                title="Missing",
                fps=24,
                width=1920,
                height=1080,
                scenes=[s1],
                ambience=[],
                bgm=None,
                style=Style(subtitles=True, letterbox_ratio=2.39, grain=True),
            )
            res = export_capcut_draft(props, output_dir=root / "draft_miss", project_root=root, asset_roots=[root])
            self.assertEqual(len(res.missing_assets), 2)
            draft = json.loads(res.draft_content_path.read_text(encoding="utf-8"))
            self.assertEqual(draft["materials"]["videos"], [])
            self.assertEqual(draft["materials"]["audios"], [])


if __name__ == "__main__":
    unittest.main()
