"""YouTube Shorts (9:16) metadata & EDL candidate extractor (0đ offline, no re-encode)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.atomic_io import atomic_write_json
from src.story.hook_scorer import load_hooks_config, score_hook

PRIORITY_ACTS = {"CLIMAX", "CLIFFHANGER"}


def _scenes_from_props(props_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    fps = float(props_data.get("fps") or 24)
    cur = 0.0
    out: List[Dict[str, Any]] = []
    for sc in props_data.get("scenes", []):
        dur_frames = float(sc.get("durationInFrames", sc.get("duration_in_frames", 0)))
        dur_sec = dur_frames / fps if fps > 0 else 0.0
        kind = str(sc.get("kind", "story")).lower()
        act = str(sc.get("act", "SETUP")).upper()
        text = str(sc.get("rawText", sc.get("raw_text", ""))).strip()
        if kind == "story" and dur_sec > 0:
            out.append({
                "id": str(sc.get("id", f"scene_{len(out)}")),
                "act": act,
                "text": text,
                "start_sec": cur,
                "end_sec": cur + dur_sec,
                "duration_sec": dur_sec,
            })
        cur += dur_sec
    return out


def _scenes_from_storyboard(sb: Any) -> List[Dict[str, Any]]:
    cur = 0.0
    out: List[Dict[str, Any]] = []
    for sh in getattr(sb, "shots", []):
        dur_sec = float(getattr(sh, "duration", 0.0) or 0.0)
        kind = str(getattr(getattr(sh, "kind", "story"), "value", getattr(sh, "kind", "story"))).lower()
        act_obj = getattr(sh, "narrative_act", "SETUP")
        act = str(getattr(act_obj, "value", act_obj)).upper()
        text = str(getattr(sh, "raw_text", "") or "").strip()
        if kind == "story" and dur_sec > 0:
            out.append({
                "id": str(getattr(sh, "shot_id", f"shot_{len(out)}")),
                "act": act,
                "text": text,
                "start_sec": cur,
                "end_sec": cur + dur_sec,
                "duration_sec": dur_sec,
            })
        cur += dur_sec
    return out


def _build_window_candidate(
    window: List[Dict[str, Any]],
    chapter_title: str,
    hooks_cfg: List[Dict[str, Any]],
    hooks_config_path: Optional[Path],
) -> Dict[str, Any]:
    start_sec = round(window[0]["start_sec"], 3)
    end_sec = round(window[-1]["end_sec"], 3)
    dur_sec = round(end_sec - start_sec, 3)
    texts = [w["text"] for w in window if w["text"]]
    excerpt = " ".join(texts).strip()
    first_line = texts[0] if texts else chapter_title
    hook_res = score_hook(first_line, hooks_config_path=hooks_config_path)
    formula = hook_res["matched_formulas"][0] if hook_res["matched_formulas"] else (
        {"id": hooks_cfg[0]["id"], "name": hooks_cfg[0]["name"]} if hooks_cfg else None
    )
    acts = []
    for w in window:
        if w["act"] not in acts:
            acts.append(w["act"])
    primary_act = "CLIMAX" if "CLIMAX" in acts else ("CLIFFHANGER" if "CLIFFHANGER" in acts else acts[-1])
    short_caption = (first_line[:90] + "...") if len(first_line) > 90 else first_line
    return {
        "start_sec": start_sec,
        "end_sec": end_sec,
        "duration_sec": dur_sec,
        "act": primary_act,
        "acts": acts,
        "scene_ids": [w["id"] for w in window],
        "hook_score": hook_res["score"],
        "suggested_title": f"{chapter_title} #Shorts"[:60],
        "caption": short_caption,
        "transcript_excerpt": excerpt,
        "suggested_hook_formula": formula,
    }


def extract_shorts_candidates(
    props_data: Optional[Dict[str, Any]] = None,
    props_path: Optional[Path] = None,
    storyboard: Optional[Any] = None,
    output_path: Optional[Path] = None,
    hooks_config_path: Optional[Path] = None,
    min_sec: float = 20.0,
    max_sec: float = 58.0,
) -> Dict[str, Any]:
    """
    Trích xuất danh sách ứng viên YouTube Shorts (20s..58s) ưu tiên CLIMAX/CLIFFHANGER.
    Chỉ xuất metadata/EDL (KHÔNG re-encode video/AAC).
    """
    if props_data is None and props_path is not None and Path(props_path).exists():
        props_data = json.loads(Path(props_path).read_text(encoding="utf-8"))

    if props_data is not None:
        chapter_id = str(props_data.get("chapterId", props_data.get("chapter_id", "chapter")))
        chapter_title = str(props_data.get("title", chapter_id))
        scenes = _scenes_from_props(props_data)
    elif storyboard is not None:
        chapter_id = str(getattr(storyboard, "chapter_id", "chapter"))
        chapter_title = str(getattr(storyboard, "title", chapter_id))
        scenes = _scenes_from_storyboard(storyboard)
    else:
        return {
            "chapter_id": "unknown",
            "total_duration_sec": 0.0,
            "candidates": [],
            "reason": "Không có dữ liệu render_props.json hoặc storyboard.json.",
        }

    total_dur = round(sum(s["duration_sec"] for s in scenes), 3)
    if total_dur < min_sec or not scenes:
        result = {
            "chapter_id": chapter_id,
            "total_duration_sec": total_dur,
            "candidates": [],
            "reason": f"Video quá ngắn ({total_dur:.1f}s < {min_sec:.0f}s) để trích xuất YouTube Shorts.",
        }
        if output_path is not None:
            atomic_write_json(output_path, result, create_backup=True, indent=2, ensure_ascii=False)
        return result

    hooks_cfg = load_hooks_config(hooks_config_path)
    candidates: List[Dict[str, Any]] = []
    seen_ranges = set()

    # Tìm các vùng ưu tiên CLIMAX / CLIFFHANGER và mở rộng hợp lý vào [20s, 58s]
    priority_indices = [i for i, s in enumerate(scenes) if s["act"] in PRIORITY_ACTS]
    anchor_indices = priority_indices if priority_indices else [len(scenes) // 2]

    for anchor in anchor_indices:
        left, right = anchor, anchor
        dur = scenes[anchor]["duration_sec"]
        # Mở rộng sang phải trong cùng cụm priority trước, rồi mở rộng sang trái
        while dur < min_sec and (left > 0 or right < len(scenes) - 1):
            if right + 1 < len(scenes) and scenes[right + 1]["act"] in PRIORITY_ACTS and dur + scenes[right + 1]["duration_sec"] <= max_sec:
                right += 1
                dur += scenes[right]["duration_sec"]
            elif left > 0 and dur + scenes[left - 1]["duration_sec"] <= max_sec:
                left -= 1
                dur += scenes[left]["duration_sec"]
            elif right + 1 < len(scenes) and dur + scenes[right + 1]["duration_sec"] <= max_sec:
                right += 1
                dur += scenes[right]["duration_sec"]
            else:
                break
        # Mở rộng thêm trong cụm priority nếu vẫn còn dư địa <= max_sec
        while right + 1 < len(scenes) and scenes[right + 1]["act"] in PRIORITY_ACTS and dur + scenes[right + 1]["duration_sec"] <= max_sec:
            right += 1
            dur += scenes[right]["duration_sec"]

        if min_sec <= dur <= max_sec:
            key = (left, right)
            if key not in seen_ranges:
                seen_ranges.add(key)
                candidates.append(_build_window_candidate(scenes[left:right + 1], chapter_title, hooks_cfg, hooks_config_path))

    candidates.sort(key=lambda c: (0 if c["act"] in PRIORITY_ACTS else 1, -c["hook_score"]))
    result = {
        "chapter_id": chapter_id,
        "total_duration_sec": total_dur,
        "candidates": candidates[:5],
        "reason": "" if candidates else f"Không tìm thấy phân đoạn liên tiếp nằm trong khoảng {min_sec:.0f}s–{max_sec:.0f}s.",
    }
    if output_path is not None:
        atomic_write_json(output_path, result, create_backup=True, indent=2, ensure_ascii=False)
    return result
