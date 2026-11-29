"""Offline 0đ Vietnamese Hook Scorer using Weakest-Link (0.6*mean + 0.4*min)."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

FILLER_PHRASES_VI: List[str] = [
    "thực sự", "thật sự", "kiểu như", "hôm nay", "video này", "siêu phẩm",
    "cực kỳ", "không thể tin", "rất hay", "nói chung là", "các bạn ơi",
    "xin chào", "chào mừng", "một cách", "vô cùng", "rất là",
    "bây giờ chúng ta", "câu chuyện hôm nay", "có lẽ là", "hình như",
]

URGENCY_STAKES_WORDS: List[str] = [
    "trước khi", "biến mất", "sập", "chết", "máu", "nguy hiểm", "mất",
    "trả giá", "sống sót", "tuyệt đối", "kịp", "hạn chót", "nổ", "vỡ",
    "đêm nay", "tử thần", "sụp đổ", "cảnh báo", "khóa", "bình minh",
]

CONFLICT_DISCOVERY_WORDS: List[str] = [
    "nhận ra", "phát hiện", "phản bội", "chống lại", "tìm thấy",
    "lật mặt", "kẻ đứng sau", "bộ mặt thật", "thú nhận", "bất ngờ",
]

CURIOSITY_WORDS: List[str] = [
    "tại sao", "vì sao", "bí mật", "sự thật", "không ngờ", "hóa ra",
    "điều gì", "ai đã", "ẩn giấu", "chưa từng", "không ai biết", "manh mối",
]

CONCRETE_DETAIL_WORDS: List[str] = [
    "giây", "phút", "giờ", "đêm", "ngày", "năm", "phòng", "tầng", "cửa",
    "chìa khóa", "bức thư", "nhật ký", "đồng hồ", "bản di chúc", "mật mã",
]


def load_hooks_config(hooks_config_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Tải danh sách 21 công thức hook từ config/hooks_vi.json."""
    if hooks_config_path is None:
        hooks_config_path = Path(__file__).resolve().parent.parent.parent / "config" / "hooks_vi.json"
    path = Path(hooks_config_path)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            hooks = data.get("hooks", [])
            if isinstance(hooks, list):
                return hooks
        except Exception:
            pass
    return []


def match_hook_formulas(text: str, hooks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Khớp câu hook với bộ công thức hooks_vi.json (NFC-safe)."""
    norm = unicodedata.normalize("NFC", text or "").lower()
    matches: List[Dict[str, Any]] = []
    for h in hooks:
        kw_hits = [kw for kw in h.get("keywords", []) if kw.lower() in norm]
        pat = h.get("pattern")
        pat_hit = bool(pat and re.search(pat, norm, flags=re.IGNORECASE | re.UNICODE))
        if kw_hits or pat_hit:
            matches.append({
                "id": h.get("id"),
                "name": h.get("name"),
                "category": h.get("category"),
                "weight": float(h.get("weight", 1.0)),
                "matched_keywords": kw_hits,
            })
    return matches


def score_hook(
    hook_text: str,
    hooks_config_path: Optional[Path] = None,
    tension_score: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Chấm điểm câu [HOOK] theo 5 trục (0..100) và công thức Weakest-Link:
    score = round(0.6 * mean(axes) + 0.4 * min(axes))
    """
    norm = unicodedata.normalize("NFC", (hook_text or "").strip())
    if not norm:
        return {
            "score": 0,
            "grade": "D",
            "axes": {
                "specificity": 0,
                "curiosity_gap": 0,
                "stake_urgency": 0,
                "directness": 0,
                "anti_filler": 0,
            },
            "matched_formulas": [],
            "filler_hits": [],
            "suggestions": ["Câu mở đầu [HOOK] đang trống."],
        }

    lower = norm.lower()
    words = re.findall(r"[^\W_]+", norm, flags=re.UNICODE)
    word_count = len(words)

    hooks = load_hooks_config(hooks_config_path)
    matched = match_hook_formulas(norm, hooks)

    # 1. Specificity
    spec = 30
    if re.search(r"\d+", norm):
        spec += 30
    inner_caps = [w for w in words[1:] if len(w) >= 2 and w[0].isupper() and not w.isupper()]
    if inner_caps:
        spec += 20
    if any(w in lower for w in CONCRETE_DETAIL_WORDS):
        spec += 20
    spec = min(100, spec)

    # 2. Curiosity Gap
    curiosity = 30
    if "?" in norm or any(cw in lower for cw in CURIOSITY_WORDS):
        curiosity += 30
    if len(matched) >= 1:
        curiosity += 25
    if len(matched) >= 2:
        curiosity += 15
    curiosity = min(100, curiosity)

    # 3. Stake / Urgency
    stake = 25
    if tension_score is not None:
        stake = max(stake, min(70, int(float(tension_score) * 18)))
    if any(sw in lower for sw in URGENCY_STAKES_WORDS):
        stake += 35
    if any(cd in lower for cd in CONFLICT_DISCOVERY_WORDS):
        stake += 25
    if len(matched) >= 1 and any(m.get("category") in {"urgency", "stakes", "survival", "twist", "action"} for m in matched):
        stake += 15
    stake = min(100, stake)

    # 4. Directness
    if word_count <= 3:
        directness = 35
    elif word_count <= 7:
        directness = 65
    elif word_count <= 28:
        directness = 95
    elif word_count <= 40:
        directness = 75
    else:
        directness = max(30, 75 - (word_count - 40) * 2)

    # 5. Anti-filler
    filler_hits = [fp for fp in FILLER_PHRASES_VI if fp in lower]
    anti_filler = max(0, 100 - len(filler_hits) * 25)
    if filler_hits and not re.search(r"\d+", norm) and len(matched) == 0:
        anti_filler = max(0, anti_filler - 10)

    axes = {
        "specificity": spec,
        "curiosity_gap": curiosity,
        "stake_urgency": stake,
        "directness": directness,
        "anti_filler": anti_filler,
    }

    mean_val = sum(axes.values()) / float(len(axes))
    min_val = min(axes.values())
    overall = int(round(0.6 * mean_val + 0.4 * min_val))

    if overall >= 80:
        grade = "A"
    elif overall >= 65:
        grade = "B"
    elif overall >= 45:
        grade = "C"
    else:
        grade = "D"

    suggestions: List[str] = []
    if filler_hits:
        suggestions.append(f"Loại bỏ từ đệm/mơ hồ: {', '.join(filler_hits)}.")
    if spec < 60:
        suggestions.append("Thêm con số cụ thể, tên nhân vật hoặc chi tiết vật chứng để tăng độ sắc nét.")
    if stake < 60:
        suggestions.append("Tăng áp lực thời gian hoặc xung đột sinh tử ngay trong câu mở đầu.")
    if curiosity < 60:
        suggestions.append("Tạo khoảng trống thông tin hoặc câu hỏi nghịch lý để giữ chân 30s đầu.")

    return {
        "score": overall,
        "grade": grade,
        "axes": axes,
        "matched_formulas": matched[:5],
        "filler_hits": filler_hits,
        "suggestions": suggestions,
    }
