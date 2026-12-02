"""Deterministic Peak-End Rule & Zeigarnik Open Loops analyzer (0-LLM, stdlib)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import unicodedata

DEFAULT_RULES_REL_PATH = Path("config") / "behavioral_pacing_rules.json"
_EMO_TAG_RE = re.compile(r"\[EMO:\s*([^\]]+)\]", flags=re.IGNORECASE)

DEFAULT_RULES: Dict[str, Any] = {
    "peak_end": {
        "peak_window_start_ratio": 0.60, "peak_window_end_ratio": 0.90,
        "min_peak_intensity": 3.0, "ending_tail_shots": 2, "min_ending_resonance": 2.0,
        "act_intensity_weights": {"HOOK": 2.0, "SETUP": 0.5, "RISING": 1.5, "CLIMAX": 3.5, "CLIFFHANGER": 3.0},
        "intense_camera_motions": ["rapid_zoom_in", "zoom_in"],
        "intense_shot_types": ["closeup", "extreme_closeup"],
        "emotional_keywords": ["kinh hoàng", "bất ngờ", "bí mật", "sự thật", "phản bội", "máu", "chết", "run rẩy"],
    },
    "zeigarnik": {
        "long_video_threshold_sec": 60.0, "hook_window_end_ratio": 0.15,
        "mid_window_start_ratio": 0.35, "mid_window_end_ratio": 0.70, "max_unresolved_loops_bait": 4,
        "open_loop_keywords": ["tại sao", "vì sao", "bí mật", "ai đã", "điều gì", "ẩn giấu", "manh mối", "liệu"],
        "resolution_keywords": ["hóa ra", "cuối cùng", "sự thật là", "đã rõ", "lời giải", "thú nhận", "chính là"],
    },
    "attention_reset": {"max_stagnant_sec": 15.0},
    "cognitive_load": {
        "max_subtitle_cps": 18.0, "max_words_per_cluster": 7,
        "split_min_duration_sec": 2.5, "hyper_cut_tolerance_sec": 0.2, "hyper_cut_consecutive_shots": 4,
    },
    "reporting": {"include_pacing_summary_in_render_props": True},
}


@dataclass(frozen=True)
class PacingFinding:
    code: str
    severity: str
    start_frame: int
    end_frame: int
    message: str

    def to_dict(self, fps: int = 24) -> Dict[str, Any]:
        sfps = float(fps if fps > 0 else 24)
        return {
            "code": self.code, "severity": self.severity,
            "start_frame": int(self.start_frame), "end_frame": int(self.end_frame),
            "start_sec": round(self.start_frame / sfps, 2), "end_sec": round(self.end_frame / sfps, 2),
            "message": self.message,
        }


def _norm(text: Any) -> str:
    return unicodedata.normalize("NFC", str(text or "")).strip()


def _enum_str(val: Any, default: str) -> str:
    return (str(val.value if hasattr(val, "value") else val).strip() or default) if val is not None else default


def _get_field(obj: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        val = obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
        if val is not None:
            return val
    return default


def load_behavioral_pacing_rules(rules_path: Optional[Path] = None) -> Tuple[Dict[str, Any], Optional[str]]:
    """Tải ngưỡng từ config/behavioral_pacing_rules.json (fail-safe kèm chẩn đoán)."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    target = Path(rules_path) if rules_path is not None else (repo_root / DEFAULT_RULES_REL_PATH)
    try:
        label = target.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        label = DEFAULT_RULES_REL_PATH.as_posix()
    if not target.exists():
        return DEFAULT_RULES, f"Thiếu file cấu hình {label} — dùng ngưỡng mặc định."
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return DEFAULT_RULES, f"File cấu hình {label} không hợp lệ (không phải JSON object)."
        merged = {k: ({**v, **loaded.get(k, {})} if isinstance(v, dict) else loaded.get(k, v)) for k, v in DEFAULT_RULES.items()}
        return merged, None
    except Exception as exc:
        return DEFAULT_RULES, f"Lỗi đọc cấu hình {label}: {exc.__class__.__name__}."


def extract_normalized_shots(storyboard: Any) -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách shot từ Storyboard object hoặc storyboard.json dict."""
    raw_shots = _get_field(storyboard, "shots", default=[]) or []
    result, cursor = [], 0
    for idx, shot in enumerate(raw_shots):
        frames = max(0, int(_get_field(shot, "duration_frames", "durationInFrames", default=0) or 0))
        sfx_raw = _get_field(shot, "sfx_cue", "sfx", default="")
        sfx_cue = ",".join(str(x) for x in sfx_raw if x) if isinstance(sfx_raw, list) else str(sfx_raw or "").strip()
        result.append({
            "shot_id": _enum_str(_get_field(shot, "shot_id", "id", default=f"shot_{idx:02d}"), f"shot_{idx:02d}"),
            "kind": _enum_str(_get_field(shot, "kind", default="story"), "story").lower(),
            "act": _enum_str(_get_field(shot, "narrative_act", "act", default="SETUP"), "SETUP").upper(),
            "shot_type": _enum_str(_get_field(shot, "shot_type", "shot_size", default="medium"), "medium").lower(),
            "camera_motion": _enum_str(_get_field(shot, "camera_motion", default="static"), "static").lower(),
            "sfx_cue": sfx_cue,
            "environment_id": _enum_str(_get_field(shot, "environment_id", default=""), ""),
            "character_id": _enum_str(_get_field(shot, "on_screen_character_id", "character_id", default=""), ""),
            "raw_text": _norm(_get_field(shot, "raw_text", "voice_text", "voiceover", default="")),
            "duration_frames": frames, "start_frame": cursor, "end_frame": cursor + frames,
        })
        cursor += frames
    return result


def _shot_intensity(shot: Dict[str, Any], cfg: Dict[str, Any]) -> float:
    score = float(cfg.get("act_intensity_weights", {}).get(shot["act"], 0.5))
    tl = shot["raw_text"].lower()
    score += 1.5 if _EMO_TAG_RE.search(shot["raw_text"]) else 0.0
    score += 1.0 if shot["sfx_cue"] else 0.0
    score += 0.75 if ("..." in tl or "…" in tl or "!" in tl) else 0.0
    if shot["camera_motion"] in cfg.get("intense_camera_motions", []) or shot["shot_type"] in cfg.get("intense_shot_types", []):
        score += 0.5
    score += 1.0 if any(kw.lower() in tl for kw in cfg.get("emotional_keywords", [])) else 0.0
    return round(score, 3)


def analyze_storyboard_pacing(
    storyboard: Any, fps: int = 24, rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Phân tích Peak-End Rule, Zeigarnik Open Loops và Ethical Pacing Guard trên lưới frame."""
    safe_fps = int(fps) if int(fps) > 0 else 24
    cfg = rules if rules is not None else load_behavioral_pacing_rules()[0]
    pe_cfg, z_cfg = cfg["peak_end"], cfg["zeigarnik"]
    all_shots = extract_normalized_shots(storyboard)
    total_frames = all_shots[-1]["end_frame"] if all_shots else 0
    story_shots = [s for s in all_shots if s["kind"] == "story" and s["duration_frames"] > 0]
    story_frames = sum(s["duration_frames"] for s in story_shots)
    story_sec = round(story_frames / float(safe_fps), 4)
    if not story_shots or story_frames <= 0:
        return {
            "fps": safe_fps, "total_frames": total_frames, "total_duration_sec": round(total_frames / float(safe_fps), 4),
            "story_frames": 0, "story_duration_sec": 0.0,
            "peak_end": {"ok": False, "has_peak": False, "has_ending_resonance": False, "peak_shot_id": None, "peak_frame": 0, "peak_ratio": 0.0, "peak_intensity": 0.0},
            "zeigarnik": {"long_video": False, "open_loops_count": 0, "resolved_loops_count": 0, "hook_loop_ok": True, "mid_loop_ok": True, "gap_count": 0},
            "findings": [],
        }

    findings: List[PacingFinding] = []
    rel_cursor, scored = 0, []
    for s in story_shots:
        scored.append((s, _shot_intensity(s, pe_cfg), rel_cursor / float(story_frames), (rel_cursor + s["duration_frames"]) / float(story_frames)))
        rel_cursor += s["duration_frames"]

    p0, p1 = float(pe_cfg["peak_window_start_ratio"]), float(pe_cfg["peak_window_end_ratio"])
    in_peak = [x for x in scored if x[3] >= p0 and x[2] <= p1]
    best = max(in_peak or scored, key=lambda x: x[1])
    has_peak = bool(in_peak and best[1] >= float(pe_cfg["min_peak_intensity"]))
    f0_base = story_shots[0]["start_frame"]
    if not has_peak:
        findings.append(PacingFinding("MISSING_EMOTIONAL_PEAK", "WARN", f0_base + int(round(story_frames * p0)), f0_base + int(round(story_frames * p1)), f"Thiếu đỉnh cảm xúc rõ rệt trong vùng {int(p0*100)}%–{int(p1*100)}% timeline."))

    tail_items = scored[-max(1, int(pe_cfg.get("ending_tail_shots", 2))):]
    has_ending = any(sc >= float(pe_cfg["min_ending_resonance"]) or sh["act"] in {"CLIMAX", "CLIFFHANGER"} for sh, sc, _, _ in tail_items)
    if not has_ending:
        findings.append(PacingFinding("ABRUPT_ENDING", "WARN", story_shots[-1]["start_frame"], story_shots[-1]["end_frame"], "Cảnh kết chương phẳng/cắt cụt, thiếu độ cộng hưởng Peak-End trước end_screen."))

    open_kws = [k.lower() for k in z_cfg.get("open_loop_keywords", [])]
    res_kws = [k.lower() for k in z_cfg.get("resolution_keywords", [])]
    open_items = [x for x in scored if "?" in x[0]["raw_text"] or any(k in x[0]["raw_text"].lower() for k in open_kws)]
    resolved_items = [x for x in scored if any(k in x[0]["raw_text"].lower() for k in res_kws)]

    is_long = story_sec > float(z_cfg["long_video_threshold_sec"])
    h_end, m0, m1 = float(z_cfg["hook_window_end_ratio"]), float(z_cfg["mid_window_start_ratio"]), float(z_cfg["mid_window_end_ratio"])
    hook_ok = (not is_long) or any(r0 <= h_end for _, _, r0, _ in open_items)
    mid_ok = (not is_long) or any(r1 >= m0 and r0 <= m1 for _, _, r0, r1 in open_items)
    gap_count = 0
    if not hook_ok:
        gap_count += 1
        findings.append(PacingFinding("HOOK_ZEIGARNIK_GAP", "WARN", f0_base, f0_base + int(round(story_frames * h_end)), f"Video > {int(z_cfg['long_video_threshold_sec'])}s thiếu câu hỏi treo trong 0–{int(h_end*100)}% đầu."))
    if not mid_ok:
        gap_count += 1
        mf0, mf1 = f0_base + int(round(story_frames * m0)), f0_base + int(round(story_frames * m1))
        findings.append(PacingFinding("MID_VIDEO_ZEIGARNIK_GAP", "WARN", mf0, mf1, f"Thiếu vòng lặp Zeigarnik giữa video tại {round(mf0/safe_fps,1)}s–{round(mf1/safe_fps,1)}s (frame {mf0}–{mf1})."))
    if len(open_items) >= int(z_cfg["max_unresolved_loops_bait"]) and not resolved_items:
        findings.append(PacingFinding("FALSE_CLIFFHANGER_BAIT", "WARN", f0_base, story_shots[-1]["end_frame"], f"Mở {len(open_items)} câu hỏi treo nhưng không giải tỏa mạch nào (nguy cơ bait)."))

    return {
        "fps": safe_fps, "total_frames": total_frames, "total_duration_sec": round(total_frames / float(safe_fps), 4),
        "story_frames": story_frames, "story_duration_sec": story_sec,
        "peak_end": {"ok": has_peak and has_ending, "has_peak": has_peak, "has_ending_resonance": has_ending, "peak_shot_id": best[0]["shot_id"], "peak_frame": best[0]["start_frame"], "peak_ratio": round((best[2] + best[3]) / 2.0, 4), "peak_intensity": best[1]},
        "zeigarnik": {"long_video": is_long, "open_loops_count": len(open_items), "resolved_loops_count": len(resolved_items), "hook_loop_ok": hook_ok, "mid_loop_ok": mid_ok, "gap_count": gap_count},
        "findings": [f.to_dict(safe_fps) for f in findings],
    }
