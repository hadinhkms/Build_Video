"""Offline YouTube Audience Retention CSV + SRT analyzer (0đ, stdlib only)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _parse_srt_time(ts: str) -> float:
    m = re.match(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", ts.strip())
    if not m:
        raise ValueError(f"Mốc thời gian SRT không hợp lệ: {ts}")
    h, mn, s, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
    return h * 3600.0 + mn * 60.0 + s + ms / 1000.0


def parse_srt(srt_path: Path) -> List[Dict[str, Any]]:
    """Đọc file .srt thành danh sách cue {start, end, text}."""
    raw = srt_path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\r?\n\r?\n+", raw.strip())
    cues: List[Dict[str, Any]] = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        time_line = lines[1] if "-->" in lines[1] else (lines[0] if "-->" in lines[0] else None)
        if not time_line:
            continue
        parts = time_line.split("-->")
        if len(parts) != 2:
            continue
        start = _parse_srt_time(parts[0])
        end = _parse_srt_time(parts[1])
        text_idx = 2 if "-->" in lines[1] else 1
        text = " ".join(lines[text_idx:]).strip()
        cues.append({"start": start, "end": end, "text": text})
    return cues


def _find_subtitle_at(cues: List[Dict[str, Any]], time_sec: float, tolerance: float = 2.0) -> str:
    if not cues:
        return ""
    exact = [c["text"] for c in cues if c["start"] <= time_sec <= c["end"]]
    if exact:
        return " ".join(exact)
    nearby = [c["text"] for c in cues if (c["start"] - tolerance) <= time_sec <= (c["end"] + tolerance)]
    return " ".join(nearby[:2])


def _parse_number(val: str) -> float:
    cleaned = val.strip().replace("%", "").replace(",", ".")
    if ":" in cleaned:
        parts = [float(p) for p in cleaned.split(":")]
        if len(parts) == 2:
            return parts[0] * 60.0 + parts[1]
        if len(parts) == 3:
            return parts[0] * 3600.0 + parts[1] * 60.0 + parts[2]
    return float(cleaned)


def _detect_columns(headers: List[str]) -> Tuple[int, int, bool]:
    """Trả về (pos_idx, ret_idx, is_percent_pos)."""
    pos_idx = -1
    ret_idx = -1
    is_percent = True
    for i, h in enumerate(headers):
        hl = h.strip().lower()
        if pos_idx == -1 and any(k in hl for k in ["position", "timestamp", "time", "second", "vị trí", "thời gian", "giây"]):
            pos_idx = i
            if any(k in hl for k in ["second", "timestamp", "giây", "time"]) and "%" not in hl:
                is_percent = False
        elif ret_idx == -1 and any(k in hl for k in ["retention", "giữ chân", "audience"]):
            ret_idx = i
    if pos_idx == -1 or ret_idx == -1:
        raise ValueError(
            f"CSV thiếu cột bắt buộc (position/time và retention). Các cột hiện có: {headers}"
        )
    return pos_idx, ret_idx, is_percent


def analyze_retention_data(
    csv_path: Path,
    srt_path: Optional[Path] = None,
    cliff_threshold: float = 4.0,
) -> Dict[str, Any]:
    """Phân tích CSV Audience Retention và ánh xạ câu thoại từ SRT."""
    if not csv_path.exists() or not csv_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file CSV: {csv_path}")
    raw_text = csv_path.read_text(encoding="utf-8-sig").strip()
    if not raw_text:
        raise ValueError("File CSV retention đang rỗng.")

    rows = list(csv.reader(raw_text.splitlines()))
    if len(rows) < 3:
        raise ValueError("CSV phải có dòng tiêu đề và ít nhất 2 dòng dữ liệu retention.")

    headers = rows[0]
    pos_idx, ret_idx, is_percent = _detect_columns(headers)

    points: List[Tuple[float, float]] = []
    for row in rows[1:]:
        if not row or len(row) <= max(pos_idx, ret_idx):
            continue
        try:
            pos = _parse_number(row[pos_idx])
            ret = _parse_number(row[ret_idx])
            points.append((pos, ret))
        except ValueError as exc:
            raise ValueError(f"Dữ liệu số không hợp lệ trong CSV: {row}") from exc

    if len(points) < 2:
        raise ValueError("Không đủ điểm dữ liệu số hợp lệ để phân tích retention.")

    cues: List[Dict[str, Any]] = []
    total_srt_sec = 0.0
    if srt_path is not None:
        if not srt_path.exists():
            raise FileNotFoundError(f"Không tìm thấy file SRT: {srt_path}")
        cues = parse_srt(srt_path)
        if cues:
            total_srt_sec = max(c["end"] for c in cues)

    def _to_sec(pos: float) -> float:
        if not is_percent:
            return round(pos, 2)
        if total_srt_sec > 0:
            return round((pos / 100.0) * total_srt_sec, 2)
        return round(pos, 2)

    # 1. Hook Leak (độ tụt trong 30s đầu hoặc 10% đầu)
    start_ret = points[0][1]
    hook_limit = 10.0 if is_percent else 30.0
    hook_points = [p for p in points if p[0] <= hook_limit]
    hook_end_ret = hook_points[-1][1] if hook_points else points[1][1]
    hook_leak_pct = round(max(0.0, start_ret - hook_end_ret), 2)

    # 2. Cliffs (điểm rơi >= cliff_threshold)
    cliffs: List[Dict[str, Any]] = []
    for i in range(1, len(points)):
        prev_pos, prev_ret = points[i - 1]
        curr_pos, curr_ret = points[i]
        drop = round(prev_ret - curr_ret, 2)
        if drop >= cliff_threshold:
            t_sec = _to_sec(curr_pos)
            cliffs.append({
                "time_sec": t_sec,
                "position": curr_pos,
                "drop_pct": drop,
                "retention_pct": round(curr_ret, 2),
                "subtitle_text": _find_subtitle_at(cues, t_sec),
            })
    cliffs.sort(key=lambda c: c["drop_pct"], reverse=True)
    cliffs = cliffs[:10]

    # 3. Slide rate (tốc độ tụt trung bình ở 20%..80% giữa video)
    max_pos = max(p[0] for p in points) or 100.0
    mid_points = [
        p for p in points
        if (0.20 * max_pos) <= p[0] <= (0.80 * max_pos)
    ]
    if len(mid_points) >= 2:
        mid_drops = [max(0.0, mid_points[i - 1][1] - mid_points[i][1]) for i in range(1, len(mid_points))]
        slide_rate = round(sum(mid_drops) / float(len(mid_drops)), 2)
    else:
        slide_rate = 0.0

    recs: List[str] = []
    if hook_leak_pct >= 20.0:
        recs.append(f"Hook Leak cao ({hook_leak_pct}%): cần viết lại 30s đầu gọn hơn, bỏ lời chào/filler.")
    if cliffs:
        top = cliffs[0]
        recs.append(f"Điểm rơi lớn nhất -{top['drop_pct']}% tại {top['time_sec']}s: kiểm tra nhịp dựng/thoại '{top['subtitle_text'][:50]}'.")
    if slide_rate >= 2.5:
        recs.append(f"Slide rate giữa video {slide_rate}%/bước: tăng biến đổi góc máy/SFX mỗi 8–12s.")
    if not recs:
        recs.append("Retention ổn định, không phát hiện điểm rơi bất thường.")

    return {
        "hook_leak_pct": hook_leak_pct,
        "cliffs": cliffs,
        "slide_rate": slide_rate,
        "position_unit": "percent" if is_percent else "seconds",
        "total_points": len(points),
        "recommendations": recs,
    }


def main(argv: Optional[List[str]] = None) -> int:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Phân tích YouTube Audience Retention CSV kết hợp video.srt")
    parser.add_argument("--csv", required=True, help="Đường dẫn file CSV Audience Retention từ YouTube Studio")
    parser.add_argument("--srt", default=None, help="Đường dẫn file video.srt để ánh xạ câu thoại tại điểm rơi")
    parser.add_argument("--json", action="store_true", help="Xuất kết quả JSON ra stdout")
    parser.add_argument("--output", default=None, help="Đường dẫn lưu báo cáo JSON")
    args = parser.parse_args(argv)

    try:
        report = analyze_retention_data(
            csv_path=Path(args.csv),
            srt_path=Path(args.srt) if args.srt else None,
        )
    except Exception as exc:
        print(f"[Lỗi analyze_retention] {exc}", file=sys.stderr)
        return 1

    payload = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(payload + "\n", encoding="utf-8")

    if args.json:
        print(payload)
    else:
        print(f"Hook Leak: {report['hook_leak_pct']}% | Slide Rate: {report['slide_rate']}% | Cliffs: {len(report['cliffs'])}")
        for c in report["cliffs"][:5]:
            print(f"  - {c['time_sec']}s (-{c['drop_pct']}%): {c['subtitle_text']}")
        for r in report["recommendations"]:
            print(f"  * {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
