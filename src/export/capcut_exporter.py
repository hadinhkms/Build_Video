"""Pure-Python CapCut Desktop Draft Exporter (draft_content.json & draft_info.json)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.core.atomic_io import atomic_write_json
from src.core.contracts import RenderProps, Scene
from src.export.capcut_locator import locate_capcut_draft_dir
from src.export.capcut_models import (
    CapCutExportResult,
    det_uuid,
    make_segment,
    make_track,
    register_speed,
    sec_to_us,
)


def _resolve_existing_asset(src: Optional[str], roots: Sequence[Path]) -> Optional[Path]:
    if not src:
        return None
    p = Path(src)
    if p.is_absolute():
        return p.resolve() if p.exists() else None
    for root in roots:
        cand = root / src
        if cand.exists():
            return cand.resolve()
    return None


def _check_asset(
    src: Optional[str],
    roots: Sequence[Path],
    missing_assets: List[str],
    strict_assets: bool,
) -> Optional[Path]:
    if not src:
        return None
    resolved = _resolve_existing_asset(src, roots)
    if resolved is None:
        missing_assets.append(src)
        if strict_assets:
            raise FileNotFoundError(f"Missing CapCut asset: {src}")
    return resolved


def _append_visual_track_item(
    track: Dict[str, Any],
    videos: List[Dict[str, Any]],
    speeds: List[Dict[str, Any]],
    seed: str,
    path: Path,
    cursor_us: int,
    dur_us: int,
    props: RenderProps,
    is_clip: bool,
    render_index: int,
) -> None:
    mat_id = det_uuid(f"mat:{seed}:{path}")
    videos.append({
        "id": mat_id,
        "path": str(path),
        "material_name": path.name,
        "type": "video" if is_clip else "photo",
        "photo_mode": not is_clip,
        "duration": dur_us,
        "width": props.width,
        "height": props.height,
    })
    spd_id = register_speed(speeds, seed, 1.0)
    track["segments"].append(
        make_segment(
            det_uuid(f"seg:{seed}"), mat_id, cursor_us, dur_us, 0, dur_us,
            speed=1.0, volume=0.0 if is_clip else 1.0, speed_id=spd_id, render_index=render_index, is_visual=True,
        )
    )


def _append_scene(
    scene: Scene,
    idx: int,
    cursor_us: int,
    scene_dur_us: int,
    props: RenderProps,
    roots: Sequence[Path],
    tracks: Dict[str, Dict[str, Any]],
    mats: Dict[str, List[Dict[str, Any]]],
    missing: List[str],
    strict: bool,
) -> None:
    v = scene.visual
    main_src = v.clip_src if v.mode == "clip" else (v.background_src or v.image_src)
    main_path = _check_asset(main_src, roots, missing, strict)
    if main_path is not None:
        _append_visual_track_item(
            tracks["video"], mats["videos"], mats["speeds"], f"vis:{idx}",
            main_path, cursor_us, scene_dur_us, props, v.mode == "clip", 0,
        )

    if v.mode == "layered":
        char_path = _check_asset(v.character_src, roots, missing, strict)
        if char_path is not None:
            _append_visual_track_item(
                tracks["overlay"], mats["videos"], mats["speeds"], f"char:{idx}",
                char_path, cursor_us, scene_dur_us, props, False, 1,
            )

    if scene.audio and scene.audio.src:
        aud_path = _check_asset(scene.audio.src, roots, missing, strict)
        if aud_path is not None:
            src_start_us = sec_to_us(scene.audio.start_in_file_sec)
            raw_dur_us = sec_to_us(scene.audio.duration_sec)
            if raw_dur_us <= 0:
                target_dur_us, source_dur_us = scene_dur_us, scene_dur_us
            elif abs(raw_dur_us - scene_dur_us) <= 45_000:
                target_dur_us, source_dur_us = scene_dur_us, raw_dur_us
            else:
                target_dur_us, source_dur_us = raw_dur_us, raw_dur_us
            mat_id = det_uuid(f"mat:voice:{idx}:{aud_path}")
            mats["audios"].append({
                "id": mat_id, "path": str(aud_path), "name": aud_path.name,
                "duration": source_dur_us, "type": "extract_music",
            })
            spd_id = register_speed(mats["speeds"], f"voice:{idx}", 1.0)
            tracks["voice"]["segments"].append(
                make_segment(
                    det_uuid(f"seg:voice:{idx}"), mat_id, cursor_us, target_dur_us,
                    src_start_us, source_dur_us, speed=1.0, volume=1.0, speed_id=spd_id, is_visual=False,
                )
            )

    for s_idx, sfx in enumerate(scene.sfx):
        sfx_path = _check_asset(sfx.src, roots, missing, strict)
        if sfx_path is None:
            continue
        dur_us = sec_to_us(sfx.duration_sec) if sfx.duration_sec else scene_dur_us
        mat_id = det_uuid(f"mat:sfx:{idx}:{s_idx}:{sfx_path}")
        mats["audios"].append({
            "id": mat_id, "path": str(sfx_path), "name": sfx_path.name,
            "duration": dur_us, "type": "sound",
        })
        spd_id = register_speed(mats["speeds"], f"sfx:{idx}:{s_idx}", 1.0)
        tracks["sfx"]["segments"].append(
            make_segment(
                det_uuid(f"seg:sfx:{idx}:{s_idx}"), mat_id, cursor_us + sec_to_us(sfx.start_sec),
                dur_us, 0, dur_us, speed=1.0, volume=sfx.volume, speed_id=spd_id, is_visual=False,
            )
        )

    for c_idx, cap in enumerate(scene.captions):
        c_start = sec_to_us(cap.start)
        if c_start >= scene_dur_us:
            continue
        c_dur = min(max(1, sec_to_us(cap.end - cap.start)), scene_dur_us - c_start)
        mat_id = det_uuid(f"mat:text:{idx}:{c_idx}:{cap.text}")
        mats["texts"].append({
            "id": mat_id, "type": "subtitle", "content": cap.text,
            "font_size": 8.0, "text_color": "#FFFFFF", "alignment": 1,
        })
        tracks["text"]["segments"].append(
            make_segment(
                det_uuid(f"seg:text:{idx}:{c_idx}"), mat_id, cursor_us + c_start, c_dur, 0, c_dur,
                speed=1.0, volume=1.0, is_visual=True,
            )
        )


def _build_draft_payload(
    props: RenderProps,
    asset_roots: Sequence[Path],
    strict_assets: bool = False,
) -> Tuple[Dict[str, Any], List[str], int, int]:
    missing: List[str] = []
    mats: Dict[str, List[Dict[str, Any]]] = {"videos": [], "audios": [], "texts": [], "speeds": []}
    tracks = {
        "video": make_track(det_uuid("track:video:main"), "video", "Main Video", True),
        "overlay": make_track(det_uuid("track:video:overlay"), "video", "Character Overlay", False),
        "voice": make_track(det_uuid("track:audio:voice"), "audio", "Voice TTS", True),
        "sfx": make_track(det_uuid("track:audio:sfx"), "audio", "Foley SFX", False),
        "bgm": make_track(det_uuid("track:audio:bgm"), "audio", "BGM", False),
        "text": make_track(det_uuid("track:text:subtitles"), "text", "Subtitles", False),
    }

    cursor_us = 0
    for idx, scene in enumerate(props.scenes):
        scene_dur_us = sec_to_us(scene.duration_in_frames / float(props.fps))
        _append_scene(scene, idx, cursor_us, scene_dur_us, props, asset_roots, tracks, mats, missing, strict_assets)
        cursor_us += scene_dur_us

    if props.bgm and props.bgm.src:
        bgm_path = _check_asset(props.bgm.src, asset_roots, missing, strict_assets)
        if bgm_path is not None:
            bgm_dur_us = sec_to_us(props.bgm.cut_at_sec) if props.bgm.cut_at_sec else cursor_us
            bgm_dur_us = min(bgm_dur_us, cursor_us) if cursor_us > 0 else bgm_dur_us
            mat_id = det_uuid(f"mat:bgm:{bgm_path}")
            mats["audios"].append({
                "id": mat_id, "path": str(bgm_path), "name": bgm_path.name,
                "duration": bgm_dur_us, "type": "music",
            })
            spd_id = register_speed(mats["speeds"], "bgm:0", 1.0)
            vol = props.bgm.ducked_volume if props.bgm.duck_intervals else props.bgm.volume
            tracks["bgm"]["segments"].append(
                make_segment(det_uuid("seg:bgm:0"), mat_id, 0, bgm_dur_us, 0, bgm_dur_us, 1.0, vol, spd_id, is_visual=False)
            )

    active_tracks = [tracks["video"]]
    if tracks["overlay"]["segments"]:
        active_tracks.append(tracks["overlay"])
    active_tracks.append(tracks["voice"])
    for key in ("sfx", "bgm", "text"):
        if tracks[key]["segments"]:
            active_tracks.append(tracks[key])

    ratio = "16:9" if (props.width, props.height) == (1920, 1080) else (
        "9:16" if (props.width, props.height) == (1080, 1920) else f"{props.width}:{props.height}"
    )
    draft = {
        "id": det_uuid(f"draft:{props.chapter_id}"),
        "name": props.title or props.chapter_id,
        "duration": cursor_us,
        "fps": props.fps,
        "canvas_config": {"width": props.width, "height": props.height, "ratio": ratio},
        "tracks": active_tracks,
        "materials": {
            **mats,
            "material_animations": [],
            "audio_fades": [],
            "transitions": [],
            "canvases": [{"id": det_uuid("canvas:main"), "type": "canvas_color", "color": "#000000"}],
        },
        "platform": {"app_source": "cinestory", "app_version": "5.0.0", "os": "windows"},
    }
    video_us = sum(s["target_timerange"]["duration"] for s in tracks["video"]["segments"])
    voice_us = sum(s["target_timerange"]["duration"] for s in tracks["voice"]["segments"])
    return draft, missing, video_us, voice_us


def export_capcut_draft(
    props: RenderProps,
    output_dir: Optional[Path] = None,
    project_root: Optional[Path] = None,
    asset_roots: Optional[Sequence[Path]] = None,
    strict_assets: bool = False,
) -> CapCutExportResult:
    """Export RenderProps to a CapCut Desktop draft directory (draft_content.json & draft_info.json)."""
    root = Path(project_root) if project_root else Path.cwd()
    if output_dir is not None:
        draft_dir = Path(output_dir)
        is_fallback = False
    else:
        loc = locate_capcut_draft_dir(chapter_id=props.chapter_id, project_root=root)
        draft_dir = loc.project_dir
        is_fallback = loc.is_fallback

    draft_dir.mkdir(parents=True, exist_ok=True)
    roots = list(asset_roots) if asset_roots is not None else [
        root, root / "remotion" / "public", root / "output" / props.chapter_id,
    ]
    draft_payload, missing, video_us, voice_us = _build_draft_payload(props, roots, strict_assets=strict_assets)
    info_payload = {
        "draft_id": draft_payload["id"],
        "draft_name": draft_payload["name"],
        "tm_duration": draft_payload["duration"],
        "fps": draft_payload["fps"],
        "canvas_config": draft_payload["canvas_config"],
        "tracks": draft_payload["tracks"],
        "materials": draft_payload["materials"],
    }
    content_path = atomic_write_json(draft_dir / "draft_content.json", draft_payload)
    info_path = atomic_write_json(draft_dir / "draft_info.json", info_payload)
    return CapCutExportResult(
        draft_dir=draft_dir,
        draft_content_path=content_path,
        draft_info_path=info_path,
        is_fallback=is_fallback,
        duration_us=draft_payload["duration"],
        video_target_us=video_us,
        voice_target_us=voice_us,
        track_count=len(draft_payload["tracks"]),
        missing_assets=missing,
    )
