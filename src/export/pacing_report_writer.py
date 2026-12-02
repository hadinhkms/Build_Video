"""Atomic sidecar writer for output/<chapterId>/pacing_report.json & PacingSummary."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.core.atomic_io import atomic_write_json
from src.core.contracts import PacingSummary
from src.core.pacing_linter import lint_behavioral_pacing
from src.story.behavioral_pacing_analyzer import (
    DEFAULT_RULES_REL_PATH,
    load_behavioral_pacing_rules,
)


def captions_by_shot_from_scenes(scenes: Sequence[Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Trích xuất bản đồ captions theo shot_id từ danh sách Scene đã build."""
    result: Dict[str, List[Dict[str, Any]]] = {}
    for scene in scenes or []:
        shot_id = scene.get("id") if isinstance(scene, dict) else getattr(scene, "id", None)
        if not shot_id:
            continue
        raw_caps = scene.get("captions", []) if isinstance(scene, dict) else (getattr(scene, "captions", []) or [])
        caps: List[Dict[str, Any]] = []
        for cap in raw_caps:
            if isinstance(cap, dict):
                caps.append({"text": cap.get("text", ""), "start": cap.get("start", 0.0), "end": cap.get("end", 0.0)})
            else:
                caps.append({"text": cap.text, "start": cap.start, "end": cap.end})
        result[str(shot_id)] = caps
    return result


def build_pacing_summary(report: Dict[str, Any]) -> PacingSummary:
    """Dựng PacingSummary tất định (0 timestamp, 0 UUID, 0 absolute path) khớp D4."""
    summary = report.get("summary", {})
    return PacingSummary(
        peak_end_ok=bool(summary.get("peak_end_ok", False)),
        zeigarnik_gaps=max(0, int(summary.get("zeigarnik_gaps", 0))),
        attention_stagnation_count=max(0, int(summary.get("attention_stagnation_count", 0))),
        subtitle_overload_count=max(0, int(summary.get("subtitle_overload_count", 0))),
        warning_count=max(0, int(summary.get("warning_count", 0))),
    )


def write_pacing_report(
    storyboard: Any,
    output_dir: Path,
    captions_by_shot: Optional[Dict[str, Any]] = None,
    fps: int = 24,
    rules_path: Optional[Path] = None,
    include_summary: Optional[bool] = None,
) -> Tuple[Path, Dict[str, Any], Optional[PacingSummary]]:
    """Chạy lint_behavioral_pacing(), ghi nguyên tử pacing_report.json và trả về PacingSummary tùy chọn."""
    rules, rules_warning = load_behavioral_pacing_rules(rules_path)
    if rules_warning:
        missing_hint = str(rules_path) if rules_path is not None else DEFAULT_RULES_REL_PATH.as_posix()
        print(
            f"[WARN] [pacing] {rules_warning} (kiểm tra đường dẫn: {missing_hint})",
            file=sys.stderr,
        )

    report = lint_behavioral_pacing(
        storyboard=storyboard,
        captions_by_shot=captions_by_shot,
        fps=fps,
        rules_path=rules_path,
    )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "pacing_report.json"
    atomic_write_json(report_path, report, create_backup=False)

    attach_summary = (
        bool(include_summary)
        if include_summary is not None
        else bool(rules.get("reporting", {}).get("include_pacing_summary_in_render_props", True))
    )
    summary = build_pacing_summary(report) if attach_summary else None
    return report_path, report, summary


def export_pacing_artifacts(
    storyboard: Any,
    scenes: Sequence[Any],
    output_dir: Path,
    fps: int,
    project_root: Path,
    include_summary: Optional[bool] = None,
) -> Optional[PacingSummary]:
    """Hàm điều phối gọn cho RemotionPropsExporter (giữ wiring <= 10 dòng)."""
    rules_path = Path(project_root) / DEFAULT_RULES_REL_PATH
    captions_by_shot = captions_by_shot_from_scenes(scenes)
    _, _, summary = write_pacing_report(
        storyboard=storyboard,
        output_dir=output_dir,
        captions_by_shot=captions_by_shot,
        fps=fps,
        rules_path=rules_path,
        include_summary=include_summary,
    )
    return summary
