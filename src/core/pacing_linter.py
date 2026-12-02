"""Unified Behavioral Pacing Linter (Attention Reset + Phase 1 + Phase 2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from src.story.behavioral_pacing_analyzer import (
    analyze_storyboard_pacing,
    extract_normalized_shots,
    load_behavioral_pacing_rules,
)
from src.story.cognitive_load_guard import check_subtitle_cognitive_load

PacingSeverity = Literal["INFO", "WARN", "ERROR"]

_SUBTITLE_OVERLOAD_CODES = frozenset({
    "SUBTITLE_CPS_OVERLOAD",
    "SUBTITLE_CLUSTER_TOO_LONG",
    "HYPER_CUT_FATIGUE",
})


def _visual_signature(shot: Dict[str, Any]) -> Tuple[str, str, str, str]:
    return (
        shot.get("shot_type", ""),
        shot.get("camera_motion", ""),
        shot.get("character_id", ""),
        shot.get("environment_id", ""),
    )


def check_attention_reset(
    shots: List[Dict[str, Any]],
    fps: int = 24,
    max_stagnant_sec: float = 15.0,
) -> List[Dict[str, Any]]:
    """Phát hiện chuỗi cảnh tĩnh kéo dài > max_stagnant_sec không đổi visual/Foley."""
    safe_fps = int(fps) if int(fps) > 0 else 24
    findings: List[Dict[str, Any]] = []

    run_start_frame = 0
    run_end_frame = 0
    run_frames = 0
    run_sig: Optional[Tuple[str, str, str, str]] = None
    run_first_shot_id: Optional[str] = None

    def _flush() -> None:
        nonlocal run_frames, run_sig, run_first_shot_id
        if run_frames > 0:
            dur_sec = run_frames / float(safe_fps)
            if dur_sec > max_stagnant_sec:
                findings.append({
                    "code": "ATTENTION_STAGNATION",
                    "severity": "WARN",
                    "shot_id": run_first_shot_id,
                    "start_frame": run_start_frame,
                    "end_frame": run_end_frame,
                    "start_sec": round(run_start_frame / float(safe_fps), 2),
                    "end_sec": round(run_end_frame / float(safe_fps), 2),
                    "message": (
                        f"Chuỗi khung hình phẳng kéo dài {dur_sec:.1f}s "
                        f"(> {max_stagnant_sec:.1f}s, frame {run_start_frame}–{run_end_frame}) "
                        "không đổi cỡ cảnh, camera, nhân vật, bối cảnh hay Foley."
                    ),
                })
        run_frames = 0
        run_sig = None
        run_first_shot_id = None

    for shot in shots:
        frames = int(shot.get("duration_frames", 0) or 0)
        if shot.get("kind", "story") != "story" or frames <= 0:
            _flush()
            continue

        sig = _visual_signature(shot)
        has_foley_reset = bool(shot.get("sfx_cue"))
        if run_sig is None or sig != run_sig or has_foley_reset:
            _flush()
            run_sig = sig
            run_start_frame = int(shot["start_frame"])
            run_end_frame = int(shot["end_frame"])
            run_frames = frames
            run_first_shot_id = shot.get("shot_id")
        else:
            run_end_frame = int(shot["end_frame"])
            run_frames += frames

    _flush()
    return findings


def _chapter_id_of(storyboard: Any) -> str:
    if isinstance(storyboard, dict):
        return str(storyboard.get("chapter_id") or "unknown_chapter")
    return str(getattr(storyboard, "chapter_id", None) or "unknown_chapter")


def _normalize_severity(raw: str) -> PacingSeverity:
    val = str(raw or "WARN").upper()
    if val in ("INFO", "WARN", "ERROR"):
        return val  # type: ignore[return-value]
    return "WARN"


def lint_behavioral_pacing(
    storyboard: Any,
    captions_by_shot: Optional[Dict[str, Any]] = None,
    fps: int = 24,
    rules_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Tổng hợp báo cáo lint tâm lý hành vi (Phase 1 Peak-End/Zeigarnik + Phase 2 Attention/CPS)."""
    safe_fps = int(fps) if int(fps) > 0 else 24
    rules, rules_warning = load_behavioral_pacing_rules(rules_path)
    shots = extract_normalized_shots(storyboard)

    phase1 = analyze_storyboard_pacing(storyboard, fps=safe_fps, rules=rules)
    max_stagnant = float(rules.get("attention_reset", {}).get("max_stagnant_sec", 15.0))
    stagnation_findings = check_attention_reset(shots, fps=safe_fps, max_stagnant_sec=max_stagnant)
    cognitive_findings = check_subtitle_cognitive_load(
        captions_by_shot=captions_by_shot,
        shots=shots,
        rules=rules,
        fps=safe_fps,
    )

    all_findings: List[Dict[str, Any]] = []
    if rules_warning:
        all_findings.append({
            "code": "MISSING_PACING_RULES_CONFIG",
            "severity": "WARN",
            "shot_id": None,
            "start_frame": 0,
            "end_frame": 0,
            "start_sec": 0.0,
            "end_sec": 0.0,
            "message": rules_warning,
        })

    for item in phase1["findings"]:
        all_findings.append({
            "code": item["code"],
            "severity": _normalize_severity(item["severity"]),
            "shot_id": item.get("shot_id"),
            "start_frame": int(item["start_frame"]),
            "end_frame": int(item["end_frame"]),
            "start_sec": float(item["start_sec"]),
            "end_sec": float(item["end_sec"]),
            "message": str(item["message"]),
        })

    for item in stagnation_findings + cognitive_findings:
        entry = dict(item)
        entry["severity"] = _normalize_severity(entry.get("severity", "WARN"))
        all_findings.append(entry)

    all_findings.sort(key=lambda x: (x["start_frame"], x["end_frame"], x["code"], x.get("shot_id") or ""))

    info_cnt = sum(1 for f in all_findings if f["severity"] == "INFO")
    warn_cnt = sum(1 for f in all_findings if f["severity"] == "WARN")
    err_cnt = sum(1 for f in all_findings if f["severity"] == "ERROR")
    stagnation_cnt = sum(1 for f in all_findings if f["code"] == "ATTENTION_STAGNATION")
    subtitle_cnt = sum(1 for f in all_findings if f["code"] in _SUBTITLE_OVERLOAD_CODES)

    return {
        "schema_version": 1,
        "chapter_id": _chapter_id_of(storyboard),
        "fps": safe_fps,
        "total_frames": phase1["total_frames"],
        "total_duration_sec": phase1["total_duration_sec"],
        "ok": err_cnt == 0,
        "counts": {"info": info_cnt, "warn": warn_cnt, "error": err_cnt},
        "summary": {
            "peak_end_ok": bool(phase1["peak_end"]["ok"]),
            "zeigarnik_gaps": int(phase1["zeigarnik"]["gap_count"]),
            "attention_stagnation_count": stagnation_cnt,
            "subtitle_overload_count": subtitle_cnt,
            "warning_count": warn_cnt + err_cnt,
        },
        "peak_end": phase1["peak_end"],
        "zeigarnik": phase1["zeigarnik"],
        "findings": all_findings,
    }
