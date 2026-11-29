import json
import tempfile
import unittest
from pathlib import Path

from src.core.contracts import (
    Bgm,
    Caption,
    ClipFit,
    Effects,
    Grade,
    Rect,
    RenderProps,
    Scene,
    SceneAudio,
    Style,
    Visual,
)
from src.export.otio_exporter import export_otio_timeline


class TestOtioExporter(unittest.TestCase):
    def test_otio_schema_v1_markers_timewarp_and_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clip_f = root / "clip.mp4"
            img_f = root / "bg.png"
            wav_f = root / "voice.wav"
            bgm_f = root / "bgm.wav"
            for f in (clip_f, img_f, wav_f, bgm_f):
                f.write_bytes(b"DUMMY")

            s1 = Scene(
                id="s1",
                kind="story",
                act="HOOK",
                raw_text="Xin chào",
                voice_text="Xin chào",
                speaker="narrator",
                is_dialogue=False,
                on_screen_character_id=None,
                environment_id="env1",
                shot_type="medium",
                camera_motion="zoom_in",
                duration_in_frames=48,
                audio=SceneAudio(src=str(wav_f), start_in_file_sec=0.0, duration_sec=2.0),
                words=[],
                captions=[Caption(text="Xin chào", start=0.1, end=1.5, highlight=[])],
                sfx=[],
                visual=Visual(
                    mode="clip",
                    image_src=None,
                    background_src=None,
                    character_src=None,
                    clip_src=str(clip_f),
                    character_anchor=None,
                    crop_rect=None,
                    clip_duration_sec=1.5,
                    clip_fit=ClipFit(playback_rate=0.75, freeze_at_frame=None, loop=False),
                ),
                effects=Effects(rain="window", rain_region=Rect(x=0.1, y=0.1, w=0.3, h=0.3), flicker=True),
                grade=Grade(css_filter="contrast(1.1)", overlay_gradient=None, overlay_blend="overlay", contact_shadow_opacity=0.2),
            )
            s2 = Scene(
                id="s2",
                kind="end_screen",
                act="CLIFFHANGER",
                raw_text="Hết",
                voice_text="",
                speaker="narrator",
                is_dialogue=False,
                on_screen_character_id=None,
                environment_id="env1",
                shot_type="wide",
                camera_motion="static",
                duration_in_frames=24,
                audio=None,
                words=[],
                captions=[],
                sfx=[],
                visual=Visual(
                    mode="full_image",
                    image_src=str(img_f),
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
                chapter_id="ch_otio",
                title="OTIO Test",
                fps=24,
                width=1920,
                height=1080,
                scenes=[s1, s2],
                ambience=[],
                bgm=Bgm(src=str(bgm_f), volume=0.25, ducked_volume=0.1, duck_intervals=[], cut_at_sec=3.0),
                style=Style(subtitles=True, letterbox_ratio=2.39, grain=True),
            )

            otio_path = root / "ch_otio.otio"
            res = export_otio_timeline(props, otio_path, asset_roots=[root], captions_mode="markers")
            self.assertTrue(otio_path.exists())
            self.assertEqual(res.total_frames, 72)
            self.assertEqual(res.captions, 1)
            self.assertEqual(res.gaps, 1)

            doc = json.loads(otio_path.read_text(encoding="utf-8"))
            self.assertEqual(doc["OTIO_SCHEMA"], "Timeline.1")
            self.assertEqual(doc["global_start_time"], {"OTIO_SCHEMA": "RationalTime.1", "rate": 24, "value": 0})
            stack = doc["tracks"]
            self.assertEqual(stack["OTIO_SCHEMA"], "Stack.1")
            self.assertEqual(len(stack["markers"]), 1)
            marker = stack["markers"][0]
            self.assertEqual(marker["OTIO_SCHEMA"], "Marker.1")
            self.assertEqual(marker["metadata"]["Resolve_OTIO"]["Note"], "Xin chào")

            video_track = stack["children"][0]
            voice_track = stack["children"][1]
            self.assertEqual(video_track["OTIO_SCHEMA"], "Track.1")
            self.assertEqual(video_track["children"][0]["effects"][0]["OTIO_SCHEMA"], "LinearTimeWarp.1")
            self.assertEqual(voice_track["children"][1]["OTIO_SCHEMA"], "Gap.1")

            # Duration ±1 frame between Video and Voice tracks
            v_frames = sum(c["source_range"]["duration"]["value"] for c in video_track["children"])
            a_frames = sum(c["source_range"]["duration"]["value"] for c in voice_track["children"])
            self.assertLessEqual(abs(v_frames - a_frames), 1)

            # Non-portable effects explicitly reported in skipped
            skipped_types = {s.type for s in res.skipped}
            self.assertIn("effects.rain:window", skipped_types)
            self.assertIn("effects.flicker", skipped_types)
            self.assertIn("grade.css_filter", skipped_types)


if __name__ == "__main__":
    unittest.main()
