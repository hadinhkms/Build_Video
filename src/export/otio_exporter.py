"""Pure-Python OpenTimelineIO (OTIO 0.14-era JSON schema v1) exporter."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence

from pydantic import BaseModel, Field

from src.core.atomic_io import atomic_write_json
from src.core.contracts import RenderProps, Scene


class OtioSkip(BaseModel):
    track: str
    type: str
    reason: str


class OtioExportResult(BaseModel):
    otio_path: Path
    fps: int
    total_frames: int
    tracks: int
    clips: int
    gaps: int
    captions: int
    skipped: List[OtioSkip] = Field(default_factory=list)


def rational_time(value: float, rate: int) -> Dict[str, Any]:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": rate, "value": value}


def time_range(start_frames: float, duration_frames: float, rate: int) -> Dict[str, Any]:
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": rational_time(start_frames, rate),
        "duration": rational_time(duration_frames, rate),
    }


def _gap(duration_frames: int, rate: int) -> Dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Gap.1",
        "name": "",
        "source_range": time_range(0, duration_frames, rate),
        "effects": [],
        "markers": [],
        "metadata": {},
    }


def _caption_marker(text: str, start_frames: int, duration_frames: int, rate: int, scene_id: str) -> Dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Marker.1",
        "color": "YELLOW",
        "marked_range": time_range(start_frames, duration_frames, rate),
        "name": text,
        "metadata": {
            "Resolve_OTIO": {"Keywords": [], "Note": text},
            "cinestory": {"kind": "caption", "text": text, "scene_id": scene_id},
        },
    }


def _resolve_target_url(src: Optional[str], roots: Sequence[Path]) -> Optional[str]:
    if not src:
        return None
    p = Path(src)
    if p.is_absolute():
        return str(p.resolve()) if p.exists() else None
    for root in roots:
        cand = root / src
        if cand.exists():
            return str(cand.resolve())
    return None


def _media_reference(name: str, target_url: Optional[str], avail_frames: int, fps: int) -> Dict[str, Any]:
    if target_url:
        return {
            "OTIO_SCHEMA": "ExternalReference.1",
            "name": name,
            "target_url": target_url,
            "available_range": time_range(0, avail_frames, fps) if avail_frames > 0 else None,
            "metadata": {},
        }
    return {"OTIO_SCHEMA": "MissingReference.1", "name": name, "metadata": {}}


def _sec_to_frames(sec: float, fps: int) -> int:
    return int(round(float(sec) * fps))


def _record_non_portable_effects(scene: Scene, skipped: List[OtioSkip]) -> None:
    if scene.effects.rain != "off":
        skipped.append(
            OtioSkip(
                track=f"Video:{scene.id}",
                type=f"effects.rain:{scene.effects.rain}",
                reason="Hiệu ứng hạt mưa Remotion không có chuẩn tương đương trong OTIO",
            )
        )
    if scene.effects.flicker:
        skipped.append(
            OtioSkip(
                track=f"Video:{scene.id}",
                type="effects.flicker",
                reason="Hiệu ứng flicker Remotion không có chuẩn tương đương trong OTIO",
            )
        )
    if scene.grade is not None:
        skipped.append(
            OtioSkip(
                track=f"Video:{scene.id}",
                type="grade.css_filter",
                reason="CSS color grade không có chuẩn tương đương trong OTIO",
            )
        )
    if scene.mouth_envelope is not None:
        skipped.append(
            OtioSkip(
                track=f"Video:{scene.id}",
                type="mouth_envelope",
                reason="Mouth-rig envelope không có chuẩn tương đương trong OTIO",
            )
        )


def build_otio_timeline(
    props: RenderProps,
    asset_roots: Optional[Sequence[Path]] = None,
    captions_mode: Literal["markers", "skip"] = "markers",
) -> tuple[Dict[str, Any], OtioExportResult]:
    """Build an OTIO 0.14-era Timeline.1 JSON dict from RenderProps (pure-Python)."""
    roots = list(asset_roots) if asset_roots is not None else [
        Path.cwd(),
        Path.cwd() / "remotion" / "public",
        Path.cwd() / "output" / props.chapter_id,
    ]
    fps = props.fps

    video_children: List[Dict[str, Any]] = []
    voice_children: List[Dict[str, Any]] = []
    markers: List[Dict[str, Any]] = []
    skipped: List[OtioSkip] = []
    clips_count = 0
    gaps_count = 0
    captions_count = 0

    cursor_frames = 0
    for scene in props.scenes:
        dur_frames = int(scene.duration_in_frames)
        v = scene.visual
        vis_src = v.clip_src if v.mode == "clip" else (v.background_src or v.image_src)
        vis_url = _resolve_target_url(vis_src, roots)
        vis_name = Path(vis_src).name if vis_src else scene.id

        vis_effects: List[Dict[str, Any]] = []
        if v.mode == "clip" and v.clip_fit and v.clip_fit.playback_rate != 1.0:
            vis_effects.append({
                "OTIO_SCHEMA": "LinearTimeWarp.1",
                "effect_name": "LinearTimeWarp",
                "name": "speed",
                "time_scalar": v.clip_fit.playback_rate,
                "metadata": {},
            })

        video_children.append({
            "OTIO_SCHEMA": "Clip.1",
            "name": vis_name,
            "source_range": time_range(0, dur_frames, fps),
            "media_reference": _media_reference(vis_name, vis_url, dur_frames, fps),
            "effects": vis_effects,
            "markers": [],
            "metadata": {"cinestory": {"scene_id": scene.id, "kind": scene.kind, "act": scene.act}},
        })
        clips_count += 1

        if scene.audio and scene.audio.src:
            aud_url = _resolve_target_url(scene.audio.src, roots)
            aud_name = Path(scene.audio.src).name
            src_start_f = _sec_to_frames(scene.audio.start_in_file_sec, fps)
            raw_aud_f = _sec_to_frames(scene.audio.duration_sec, fps)
            aud_dur_f = dur_frames if abs(raw_aud_f - dur_frames) <= 1 else max(1, raw_aud_f)
            voice_children.append({
                "OTIO_SCHEMA": "Clip.1",
                "name": aud_name,
                "source_range": time_range(src_start_f, aud_dur_f, fps),
                "media_reference": _media_reference(aud_name, aud_url, src_start_f + aud_dur_f, fps),
                "effects": [],
                "markers": [],
                "metadata": {"cinestory": {"scene_id": scene.id, "speaker": scene.speaker}},
            })
            clips_count += 1
            if aud_dur_f < dur_frames:
                voice_children.append(_gap(dur_frames - aud_dur_f, fps))
                gaps_count += 1
        else:
            voice_children.append(_gap(dur_frames, fps))
            gaps_count += 1

        if captions_mode == "markers":
            for cap in scene.captions:
                c_start_f = cursor_frames + _sec_to_frames(cap.start, fps)
                c_dur_f = max(1, _sec_to_frames(cap.end - cap.start, fps))
                markers.append(_caption_marker(cap.text, c_start_f, c_dur_f, fps, scene.id))
                captions_count += 1
        elif scene.captions:
            skipped.append(
                OtioSkip(
                    track=f"Subtitles:{scene.id}",
                    type="captions",
                    reason="captions_mode='skip'; giữ nguyên phụ đề tại video.srt",
                )
            )

        _record_non_portable_effects(scene, skipped)
        cursor_frames += dur_frames

    tracks: List[Dict[str, Any]] = [
        {
            "OTIO_SCHEMA": "Track.1",
            "kind": "Video",
            "name": "Main Video",
            "children": video_children,
            "effects": [],
            "markers": [],
            "metadata": {},
        },
        {
            "OTIO_SCHEMA": "Track.1",
            "kind": "Audio",
            "name": "Voice TTS",
            "children": voice_children,
            "effects": [],
            "markers": [],
            "metadata": {},
        },
    ]

    if props.bgm and props.bgm.src:
        bgm_url = _resolve_target_url(props.bgm.src, roots)
        bgm_name = Path(props.bgm.src).name
        bgm_frames = _sec_to_frames(props.bgm.cut_at_sec, fps) if props.bgm.cut_at_sec else cursor_frames
        bgm_frames = max(1, min(bgm_frames, cursor_frames))
        tracks.append({
            "OTIO_SCHEMA": "Track.1",
            "kind": "Audio",
            "name": "BGM",
            "children": [{
                "OTIO_SCHEMA": "Clip.1",
                "name": bgm_name,
                "source_range": time_range(0, bgm_frames, fps),
                "media_reference": _media_reference(bgm_name, bgm_url, bgm_frames, fps),
                "effects": [],
                "markers": [],
                "metadata": {"cinestory": {"volume": props.bgm.volume, "ducked_volume": props.bgm.ducked_volume}},
            }],
            "effects": [],
            "markers": [],
            "metadata": {},
        })
        clips_count += 1

    timeline = {
        "OTIO_SCHEMA": "Timeline.1",
        "name": props.title or props.chapter_id,
        "global_start_time": rational_time(0, fps),
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": tracks,
            "effects": [],
            "markers": markers,
            "metadata": {},
        },
        "metadata": {
            "cinestory": {
                "chapter_id": props.chapter_id,
                "schema_version": props.schema_version,
                "skipped": [s.model_dump() for s in skipped],
            }
        },
    }

    result = OtioExportResult(
        otio_path=Path(f"{props.chapter_id}.otio"),
        fps=fps,
        total_frames=cursor_frames,
        tracks=len(tracks),
        clips=clips_count,
        gaps=gaps_count,
        captions=captions_count,
        skipped=skipped,
    )
    return timeline, result


def export_otio_timeline(
    props: RenderProps,
    output_path: Path,
    asset_roots: Optional[Sequence[Path]] = None,
    captions_mode: Literal["markers", "skip"] = "markers",
) -> OtioExportResult:
    """Export RenderProps to an .otio file using atomic_write_json."""
    timeline, result = build_otio_timeline(props, asset_roots=asset_roots, captions_mode=captions_mode)
    out = atomic_write_json(output_path, timeline)
    result.otio_path = out
    return result
