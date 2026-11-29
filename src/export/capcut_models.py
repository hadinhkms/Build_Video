"""Data models and low-level builders for CapCut Desktop Draft JSON."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


def sec_to_us(seconds: float) -> int:
    """Convert seconds to CapCut integer microseconds (1s = 1,000,000 us)."""
    return int(round(float(seconds) * 1_000_000))


def det_uuid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"cinestory:capcut:{seed}"))


class CapCutExportResult(BaseModel):
    draft_dir: Path
    draft_content_path: Path
    draft_info_path: Path
    is_fallback: bool
    duration_us: int
    video_target_us: int
    voice_target_us: int
    track_count: int
    missing_assets: List[str] = Field(default_factory=list)


def make_track(track_id: str, track_type: str, name: str, is_default_name: bool = True) -> Dict[str, Any]:
    return {
        "id": track_id,
        "type": track_type,
        "name": name,
        "attribute": 0,
        "segments": [],
        "is_default_name": is_default_name,
        "flag": 0,
    }


def make_segment(
    seg_id: str,
    material_id: str,
    target_start_us: int,
    target_dur_us: int,
    source_start_us: int,
    source_dur_us: int,
    speed: float = 1.0,
    volume: float = 1.0,
    speed_id: Optional[str] = None,
    render_index: int = 0,
    is_visual: bool = True,
) -> Dict[str, Any]:
    extra_refs = [speed_id] if speed_id else []
    clip = (
        {
            "alpha": 1.0,
            "rotation": 0.0,
            "scale": {"x": 1.0, "y": 1.0},
            "transform": {"x": 0.0, "y": 0.0},
        }
        if is_visual
        else None
    )
    return {
        "id": seg_id,
        "material_id": material_id,
        "target_timerange": {"start": target_start_us, "duration": target_dur_us},
        "source_timerange": {"start": source_start_us, "duration": source_dur_us},
        "speed": speed,
        "volume": volume,
        "visible": True,
        "clip": clip,
        "extra_material_refs": extra_refs,
        "render_index": render_index,
    }


def register_speed(speeds: List[Dict[str, Any]], seed: str, speed: float) -> str:
    sid = det_uuid(f"speed:{seed}")
    speeds.append({"id": sid, "mode": 0, "speed": speed, "type": "speed"})
    return sid
