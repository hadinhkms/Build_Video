"""Pure-Python Unicode-safe YouTube Title & Thumbnail text linter."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

VI_STOPWORDS: Set[str] = {
    "của", "và", "là", "trong", "một", "những", "các", "cho", "với", "này",
    "đó", "bị", "được", "để", "từ", "khi", "đã", "sẽ", "không", "có",
    "như", "về", "ở", "ra", "vào", "lên", "xuống", "người", "cái", "nào",
    "lại", "thì", "mà", "nên", "hay", "hoặc", "nhưng", "vì", "do", "tại",
    "the", "a", "an", "and", "or", "of", "in", "on", "to", "for", "is",
}


def tokenize_vi(text: str, remove_stopwords: bool = False) -> List[str]:
    """Tách từ Unicode NFC-safe hỗ trợ đầy đủ tiếng Việt có dấu."""
    normalized = unicodedata.normalize("NFC", text or "").lower()
    tokens = re.findall(r"[^\W_]+", normalized, flags=re.UNICODE)
    if remove_stopwords:
        return [t for t in tokens if t not in VI_STOPWORDS]
    return tokens


def load_max_text_words(config_dir: Optional[Path] = None, default: int = 5) -> int:
    """Đọc thumbnail_guidelines.max_text_words từ config/youtube_template.json."""
    if config_dir is None:
        config_dir = Path(__file__).resolve().parent.parent.parent / "config"
    template_path = Path(config_dir) / "youtube_template.json"
    if template_path.exists():
        try:
            data = json.loads(template_path.read_text(encoding="utf-8"))
            val = int(data.get("thumbnail_guidelines", {}).get("max_text_words", default))
            return max(1, val)
        except Exception:
            pass
    return default


def lint_youtube_packaging(
    title: str,
    thumbnail_text: str,
    max_text_words: Optional[int] = None,
    overlap_threshold: float = 0.50,
    config_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Kiểm tra cặp Title + Thumbnail text theo chuẩn YouTube CTR:
    - Title > 40 (mobile), > 60 (desktop), > 100 (hard limit)
    - Thumbnail text > max_text_words (mặc định 5 từ)
    - Trùng lặp từ giữa Title và Thumbnail > 50%
    """
    norm_title = unicodedata.normalize("NFC", (title or "").strip())
    norm_thumb = unicodedata.normalize("NFC", (thumbnail_text or "").strip())
    limit_words = max_text_words if max_text_words is not None else load_max_text_words(config_dir)

    warnings: List[Dict[str, str]] = []
    penalty = 0

    title_len = len(norm_title)
    if title_len == 0:
        warnings.append({
            "code": "title_empty",
            "severity": "error",
            "message": "Tiêu đề đang trống.",
        })
        penalty += 40
    elif title_len > 100:
        warnings.append({
            "code": "title_exceeds_100",
            "severity": "error",
            "message": f"Tiêu đề dài {title_len} ký tự, vượt giới hạn tối đa 100 ký tự của YouTube.",
        })
        penalty += 35
    elif title_len > 60:
        warnings.append({
            "code": "title_exceeds_60_desktop",
            "severity": "warning",
            "message": f"Tiêu đề dài {title_len} ký tự (> 60), có thể bị cắt trên giao diện Desktop.",
        })
        penalty += 15
    elif title_len > 40:
        warnings.append({
            "code": "title_exceeds_40_mobile",
            "severity": "advisory",
            "message": f"Tiêu đề dài {title_len} ký tự (> 40), cần đặt từ khóa chính ở đầu cho Mobile.",
        })
        penalty += 5

    thumb_all_words = tokenize_vi(norm_thumb, remove_stopwords=False)
    thumb_word_count = len(thumb_all_words)
    if thumb_word_count > limit_words:
        warnings.append({
            "code": "thumbnail_too_many_words",
            "severity": "warning",
            "message": (
                f"Chữ trên Thumbnail có {thumb_word_count} từ, vượt ngưỡng "
                f"max_text_words={limit_words} từ."
            ),
        })
        penalty += 20

    title_tokens = set(tokenize_vi(norm_title, remove_stopwords=True))
    thumb_tokens = set(tokenize_vi(norm_thumb, remove_stopwords=True))
    overlapping = sorted(title_tokens & thumb_tokens)
    overlap_ratio = (len(overlapping) / float(len(thumb_tokens))) if thumb_tokens else 0.0

    if thumb_tokens and overlap_ratio > overlap_threshold:
        warnings.append({
            "code": "title_thumbnail_overlap",
            "severity": "warning",
            "message": (
                f"Chữ Thumbnail trùng {overlap_ratio * 100:.0f}% từ khóa với Title "
                f"(> {overlap_threshold * 100:.0f}%): {', '.join(overlapping)}."
            ),
        })
        penalty += 25

    score = max(0, 100 - penalty)
    return {
        "ok": len(warnings) == 0,
        "score": score,
        "warnings": warnings,
        "metrics": {
            "title_length": title_len,
            "thumbnail_word_count": thumb_word_count,
            "max_text_words": limit_words,
            "word_overlap_ratio": round(overlap_ratio, 3),
            "overlapping_words": overlapping,
        },
    }
