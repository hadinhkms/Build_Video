"""Deterministic Vietnamese Subtitle Cognitive Load & Hyper-Cut Guard (0-LLM)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
import unicodedata

from src.story.behavioral_pacing_analyzer import (
    extract_normalized_shots,
    load_behavioral_pacing_rules,
)

_WORD_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_MULTI_SPACE_RE = re.compile(r"\s+")


def _caption_fields(cap: Any) -> tuple[str, float, float]:
    if isinstance(cap, dict):
        text = cap.get("text", "")
        start = cap.get("start", 0.0)
        end = cap.get("end", 0.0)
    else:
        text = getattr(cap, "text", "")
        start = getattr(cap, "start", 0.0)
        end = getattr(cap, "end", 0.0)
    try:
        s_val = float(start or 0.0)
    except (TypeError, ValueError):
        s_val = 0.0
    try:
        e_val = float(end or 0.0)
    except (TypeError, ValueError):
        e_val = 0.0
    return unicodedata.normalize("NFC", str(text or "")).strip(), s_val, e_val


def _normalize_shot_list(shots: List[Any]) -> List[Dict[str, Any]]:
    if shots and isinstance(shots[0], dict) and "start_frame" in shots[0] and "end_frame" in shots[0]:
        return shots
    return extract_normalized_shots({"shots": shots})


def _make_finding(
    code: str,
    shot_id: Optional[str],
    start_frame: int,
    end_frame: int,
    fps: int,
    message: str,
    severity: str = "WARN",
) -> Dict[str, Any]:
    safe_fps = float(fps if fps > 0 else 24)
    return {
        "code": code,
        "severity": severity,
        "shot_id": shot_id,
        "start_frame": int(start_frame),
        "end_frame": int(end_frame),
        "start_sec": round(start_frame / safe_fps, 2),
        "end_sec": round(end_frame / safe_fps, 2),
        "message": message,
    }


def check_subtitle_cognitive_load(
    captions_by_shot: Optional[Dict[str, Any]],
    shots: List[Any],
    rules: Optional[Dict[str, Any]] = None,
    fps: int = 24,
) -> List[Dict[str, Any]]:
    """Kiểm tra tải nhận thức phụ đề (CPS, từ/cụm NFC) và nhịp cắt dồn dập (hyper-cut)."""
    safe_fps = int(fps) if int(fps) > 0 else 24
    cfg_root = rules if rules is not None else load_behavioral_pacing_rules()[0]
    cfg = cfg_root.get("cognitive_load", {})

    max_cps = float(cfg.get("max_subtitle_cps", 18.0))
    max_words = int(cfg.get("max_words_per_cluster", 7))
    split_min_sec = float(cfg.get("split_min_duration_sec", 2.5))
    hyper_tol_sec = float(cfg.get("hyper_cut_tolerance_sec", 0.2))
    hyper_limit = int(cfg.get("hyper_cut_consecutive_shots", 4))

    norm_shots = _normalize_shot_list(shots or [])
    cap_map = captions_by_shot or {}
    findings: List[Dict[str, Any]] = []

    rapid_run: List[Dict[str, Any]] = []

    def _flush_rapid_run() -> None:
        if len(rapid_run) >= hyper_limit:
            f0 = rapid_run[0]["start_frame"]
            f1 = rapid_run[-1]["end_frame"]
            findings.append(
                _make_finding(
                    code="HYPER_CUT_FATIGUE",
                    shot_id=rapid_run[0]["shot_id"],
                    start_frame=f0,
                    end_frame=f1,
                    fps=safe_fps,
                    message=(
                        f"{len(rapid_run)} cảnh liên tiếp cắt nhanh sát ngưỡng "
                        f"{split_min_sec:.1f}s (frame {f0}–{f1}) gây mỏi mắt."
                    ),
                )
            )
        rapid_run.clear()

    for shot in norm_shots:
        kind = shot.get("kind", "story")
        frames = int(shot.get("duration_frames", 0) or 0)
        if kind != "story" or frames <= 0:
            _flush_rapid_run()
            continue

        shot_id = shot["shot_id"]
        shot_f0 = int(shot["start_frame"])
        shot_f1 = int(shot["end_frame"])
        shot_dur_sec = frames / float(safe_fps)

        if shot_dur_sec <= (split_min_sec + hyper_tol_sec):
            rapid_run.append(shot)
        else:
            _flush_rapid_run()

        shot_captions = cap_map.get(shot_id) or []
        for idx, raw_cap in enumerate(shot_captions):
            text, c_start, c_end = _caption_fields(raw_cap)
            if not text:
                continue

            words = _WORD_RE.findall(text)
            cap_dur = c_end - c_start
            cap_f0 = shot_f0 + max(0, int(round(max(0.0, c_start) * safe_fps)))
            cap_f1 = (
                shot_f0 + min(frames, int(round(max(c_start, c_end) * safe_fps)))
                if cap_dur > 0.0
                else shot_f1
            )

            if len(words) > max_words:
                findings.append(
                    _make_finding(
                        code="SUBTITLE_CLUSTER_TOO_LONG",
                        shot_id=shot_id,
                        start_frame=cap_f0,
                        end_frame=max(cap_f0, cap_f1),
                        fps=safe_fps,
                        message=(
                            f"Shot {shot_id} caption[{idx}] có {len(words)} từ "
                            f"(vượt ngưỡng {max_words} từ/cụm)."
                        ),
                    )
                )

            if cap_dur > 0.0:
                compact = _MULTI_SPACE_RE.sub(" ", text)
                cps = round(len(compact) / cap_dur, 2)
                if cps > max_cps:
                    findings.append(
                        _make_finding(
                            code="SUBTITLE_CPS_OVERLOAD",
                            shot_id=shot_id,
                            start_frame=cap_f0,
                            end_frame=max(cap_f0, cap_f1),
                            fps=safe_fps,
                            message=(
                                f"Shot {shot_id} caption[{idx}] đạt {cps:.2f} CPS "
                                f"(vượt ngưỡng {max_cps:.1f} ký tự/giây)."
                            ),
                        )
                    )

    _flush_rapid_run()
    return findings
