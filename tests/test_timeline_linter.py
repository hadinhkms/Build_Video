import tempfile
import unittest
from pathlib import Path

from src.core.contracts import (
    Bgm,
    Caption,
    Effects,
    RenderProps,
    Scene,
    SceneAudio,
    Style,
    Visual,
    Word,
)
from src.core.timeline_linter import autofix_render_props, lint_render_props


def _make_scene(
    scene_id: str,
    frames: int,
    img_path: str,
    audio_path: str | None = None,
    audio_dur: float = 0.0,
    captions: list[Caption] | None = None,
    words: list[Word] | None = None,
) -> Scene:
    return Scene(
        id=scene_id,
        kind="story",
        act="SETUP",
        raw_text="text",
        voice_text="text",
        speaker="narrator",
        is_dialogue=False,
        on_screen_character_id=None,
        environment_id="env1",
        shot_type="medium",
        camera_motion="zoom_in",
        duration_in_frames=frames,
        audio=SceneAudio(src=audio_path, start_in_file_sec=0.0, duration_sec=audio_dur) if audio_path else None,
        words=words or [],
        captions=captions or [],
        sfx=[],
        visual=Visual(
            mode="full_image",
            image_src=img_path,
            background_src=None,
            character_src=None,
            clip_src=None,
            character_anchor=None,
            crop_rect=None,
        ),
        effects=Effects(rain="off", rain_region=None, flicker=False),
        grade=None,
    )


class TestTimelineLinter(unittest.TestCase):
    def test_detects_all_four_issue_categories_and_autofix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "bg.png"
            wav = root / "voice.wav"
            img.write_bytes(b"PNG")
            wav.write_bytes(b"RIFF")

            # Scene 1: 48 frames (2.0s) but audio is 5.0s -> causes VOICE_OVERLAP with Scene 3 (starts at 4.0s)
            # Also has out-of-bounds and non-monotonic captions
            s1 = _make_scene(
                "s1",
                48,
                str(img),
                str(wav),
                audio_dur=5.0,
                captions=[
                    Caption(text="b", start=1.5, end=2.8, highlight=[]),
                    Caption(text="a", start=0.2, end=0.8, highlight=[]),
                ],
                words=[Word(text="w1", start=0.0, end=2.5)],
            )
            # Scene 2: silent 48 frames (2.0s > 1.5s) -> AUDIO_GAP_NO_FILL, plus missing image
            s2 = _make_scene("s2", 48, str(root / "missing.png"), None)
            # Scene 3: voiced after silent 2.0s gap
            s3 = _make_scene("s3", 48, str(img), str(wav), audio_dur=2.0)

            props = RenderProps(
                schema_version=1,
                chapter_id="ch_lint",
                title="Lint Test",
                fps=24,
                width=1920,
                height=1080,
                scenes=[s1, s2, s3],
                ambience=[],
                bgm=None,
                style=Style(subtitles=True, letterbox_ratio=2.39, grain=True),
            )

            report = lint_render_props(props, asset_roots=[root])
            codes = {i.code for i in report.issues}
            self.assertFalse(report.ok)
            self.assertIn("VOICE_OVERLAP", codes)
            self.assertIn("AUDIO_GAP_NO_FILL", codes)
            self.assertIn("SUBTITLE_OUT_OF_BOUNDS", codes)
            self.assertIn("SUBTITLE_NON_MONOTONIC", codes)
            self.assertIn("MISSING_ASSET", codes)

            # Autofix should fix subtitle bounds & order without mutating original props
            fixed, fixes = autofix_render_props(props)
            self.assertTrue(len(fixes) >= 1)
            self.assertEqual(props.scenes[0].captions[0].text, "b")  # original untouched
            self.assertEqual(fixed.scenes[0].captions[0].text, "a")
            self.assertLessEqual(fixed.scenes[0].captions[1].end, 2.0)

            fixed_report = lint_render_props(fixed, asset_roots=[root])
            fixed_codes = {i.code for i in fixed_report.issues}
            self.assertNotIn("SUBTITLE_OUT_OF_BOUNDS", fixed_codes)
            self.assertNotIn("SUBTITLE_NON_MONOTONIC", fixed_codes)

    def test_clean_timeline_with_bgm_passes_with_zero_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "bg.png"
            wav = root / "voice.wav"
            bgm = root / "bgm.wav"
            for f in (img, wav, bgm):
                f.write_bytes(b"DATA")

            s1 = _make_scene("s1", 48, str(img), str(wav), audio_dur=2.0, captions=[Caption(text="ok", start=0.1, end=1.8, highlight=[])])
            s2 = _make_scene("s2", 48, str(img), None)  # 2.0s silent, but covered by BGM
            props = RenderProps(
                schema_version=1,
                chapter_id="ch_clean",
                title="Clean",
                fps=24,
                width=1920,
                height=1080,
                scenes=[s1, s2],
                ambience=[],
                bgm=Bgm(src=str(bgm), volume=0.3, ducked_volume=0.1, duck_intervals=[], cut_at_sec=None),
                style=Style(subtitles=True, letterbox_ratio=2.39, grain=True),
            )
            report = lint_render_props(props, asset_roots=[root])
            self.assertTrue(report.ok)
            self.assertEqual(report.errors_count, 0)
            self.assertEqual(report.warnings_count, 0)


if __name__ == "__main__":
    unittest.main()
