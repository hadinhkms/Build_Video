"""Deterministic Timeline Linter & safe auto-fix for CineStory RenderProps."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

from src.core.contracts import Caption, RenderProps, Scene, Word

LintSeverity = Literal["ERROR", "WARNING"]


class LintIssue(BaseModel):
    severity: LintSeverity
    code: str
    shot_id: Optional[str] = None
    detail: str


class LintReport(BaseModel):
    issues: List[LintIssue] = Field(default_factory=list)
    errors_count: int = 0
    warnings_count: int = 0
    ok: bool = True


def _resolve_asset(src: Optional[str], roots: Sequence[Path]) -> Optional[Path]:
    if not src:
        return None
    p = Path(src)
    if p.is_absolute():
        return p if p.exists() else None
    for root in roots:
        cand = root / src
        if cand.exists():
            return cand
    return None


def _iter_scene_assets(scene: Scene) -> Iterable[Tuple[str, str]]:
    v = scene.visual
    for field_name, val in (
        ("visual.image_src", v.image_src),
        ("visual.background_src", v.background_src),
        ("visual.character_src", v.character_src),
        ("visual.clip_src", v.clip_src),
    ):
        if val:
            yield field_name, val
    if scene.audio and scene.audio.src:
        yield "audio.src", scene.audio.src
    for idx, sfx in enumerate(scene.sfx):
        if sfx.src:
            yield f"sfx[{idx}].src", sfx.src


def _gap_has_fill(
    props: RenderProps,
    scene: Scene,
    gap_start: float,
    gap_end: float,
) -> bool:
    if props.bgm and props.bgm.volume > 0:
        bgm_end = props.bgm.cut_at_sec if props.bgm.cut_at_sec is not None else float("inf")
        if gap_start < bgm_end:
            return True
    for amb in props.ambience:
        if amb.volume > 0 and amb.start_sec < gap_end and amb.end_sec > gap_start:
            return True
    for sfx in scene.sfx:
        if sfx.volume > 0:
            return True
    return False


def _check_subtitles(scene: Scene, scene_dur: float, issues: List[LintIssue]) -> None:
    tol = 1e-3
    for label, items in (("caption", scene.captions), ("word", scene.words)):
        prev_start = -1.0
        prev_end = -1.0
        for idx, item in enumerate(items):
            if item.start < -tol or item.end > scene_dur + tol or item.start > item.end + tol:
                issues.append(
                    LintIssue(
                        severity="ERROR",
                        code="SUBTITLE_OUT_OF_BOUNDS",
                        shot_id=scene.id,
                        detail=(
                            f"{label}[{idx}] ({item.start:.3f}s..{item.end:.3f}s) "
                            f"vượt biên shot [0, {scene_dur:.3f}s]"
                        ),
                    )
                )
            if idx > 0 and (item.start < prev_start - tol or item.start < prev_end - tol):
                issues.append(
                    LintIssue(
                        severity="ERROR",
                        code="SUBTITLE_NON_MONOTONIC",
                        shot_id=scene.id,
                        detail=(
                            f"{label}[{idx}] start={item.start:.3f}s không đơn điệu "
                            f"so với trước ({prev_start:.3f}s..{prev_end:.3f}s)"
                        ),
                    )
                )
            prev_start = item.start
            prev_end = item.end


def lint_render_props(
    props: RenderProps,
    asset_roots: Optional[Sequence[Path]] = None,
    check_assets: bool = True,
    max_gap_sec: float = 1.5,
) -> LintReport:
    """Kiểm tra toàn vẹn timeline RenderProps (gap, voice overlap, subtitle, missing assets)."""
    roots = list(asset_roots) if asset_roots is not None else [Path.cwd(), Path.cwd() / "remotion" / "public"]
    issues: List[LintIssue] = []

    cursor_sec = 0.0
    prev_voice_end = 0.0
    prev_voice_shot: Optional[str] = None
    frame_tol = 1.0 / props.fps

    for scene in props.scenes:
        scene_dur = scene.duration_in_frames / float(props.fps)
        scene_start = cursor_sec
        scene_end = cursor_sec + scene_dur

        # 1. Voice overlap & silent gap checks
        if scene.audio and scene.audio.duration_sec > 0:
            voice_start = scene_start
            voice_end = voice_start + scene.audio.duration_sec
            if prev_voice_end > voice_start + frame_tol:
                issues.append(
                    LintIssue(
                        severity="ERROR",
                        code="VOICE_OVERLAP",
                        shot_id=scene.id,
                        detail=(
                            f"Thoại shot '{prev_voice_shot}' kết thúc lúc {prev_voice_end:.3f}s "
                            f"chồng lấn sang '{scene.id}' bắt đầu lúc {voice_start:.3f}s"
                        ),
                    )
                )
            gap = voice_start - prev_voice_end
            if prev_voice_shot is not None and gap > max_gap_sec and not _gap_has_fill(props, scene, prev_voice_end, voice_start):
                issues.append(
                    LintIssue(
                        severity="WARNING",
                        code="AUDIO_GAP_NO_FILL",
                        shot_id=scene.id,
                        detail=f"Khoảng lặng {gap:.2f}s (> {max_gap_sec:.1f}s) thiếu BGM/Foley",
                    )
                )
            prev_voice_end = voice_end
            prev_voice_shot = scene.id
        else:
            if scene_dur > max_gap_sec and not _gap_has_fill(props, scene, scene_start, scene_end):
                issues.append(
                    LintIssue(
                        severity="WARNING",
                        code="AUDIO_GAP_NO_FILL",
                        shot_id=scene.id,
                        detail=f"Shot không thoại dài {scene_dur:.2f}s (> {max_gap_sec:.1f}s) thiếu BGM/Foley",
                    )
                )

        # 2. Subtitle / word bounds & monotonicity
        _check_subtitles(scene, scene_dur, issues)

        # 3. Missing asset check
        if check_assets:
            for field_name, src in _iter_scene_assets(scene):
                if _resolve_asset(src, roots) is None:
                    issues.append(
                        LintIssue(
                            severity="ERROR",
                            code="MISSING_ASSET",
                            shot_id=scene.id,
                            detail=f"Không tìm thấy asset {field_name}: '{src}'",
                        )
                    )

        cursor_sec = scene_end

    if check_assets:
        for idx, amb in enumerate(props.ambience):
            if _resolve_asset(amb.src, roots) is None:
                issues.append(
                    LintIssue(
                        severity="ERROR",
                        code="MISSING_ASSET",
                        shot_id=None,
                        detail=f"Không tìm thấy asset ambience[{idx}].src: '{amb.src}'",
                    )
                )
        if props.bgm and _resolve_asset(props.bgm.src, roots) is None:
            issues.append(
                LintIssue(
                    severity="ERROR",
                    code="MISSING_ASSET",
                    shot_id=None,
                    detail=f"Không tìm thấy asset bgm.src: '{props.bgm.src}'",
                )
            )

    errors_count = sum(1 for i in issues if i.severity == "ERROR")
    warnings_count = sum(1 for i in issues if i.severity == "WARNING")
    return LintReport(
        issues=issues,
        errors_count=errors_count,
        warnings_count=warnings_count,
        ok=errors_count == 0,
    )


def _fix_timed_items(items: Sequence[Caption] | Sequence[Word], scene_dur: float, is_caption: bool) -> List:
    sorted_items = sorted(items, key=lambda x: (x.start, x.end))
    seen = set()
    fixed = []
    last_end = 0.0
    for item in sorted_items:
        start = min(max(0.0, float(item.start)), scene_dur)
        end = min(max(start, float(item.end)), scene_dur)
        if start < last_end:
            start = min(last_end, scene_dur)
            end = max(start, end)
        key = (item.text, round(start, 6), round(end, 6))
        if key in seen:
            continue
        seen.add(key)
        last_end = end
        if is_caption:
            fixed.append(Caption(text=item.text, start=start, end=end, highlight=list(item.highlight)))
        else:
            fixed.append(Word(text=item.text, start=start, end=end))
    return fixed


def autofix_render_props(props: RenderProps) -> Tuple[RenderProps, List[str]]:
    """Tự động sửa an toàn (deterministic) các lỗi subtitle/word vượt biên hoặc sai thứ tự."""
    fixed_props = props.model_copy(deep=True)
    fixes: List[str] = []

    for scene in fixed_props.scenes:
        scene_dur = scene.duration_in_frames / float(fixed_props.fps)
        new_captions = _fix_timed_items(scene.captions, scene_dur, is_caption=True)
        if new_captions != scene.captions:
            scene.captions = new_captions
            fixes.append(f"{scene.id}: chuẩn hóa captions trong [0, {scene_dur:.3f}s]")

        new_words = _fix_timed_items(scene.words, scene_dur, is_caption=False)
        if new_words != scene.words:
            scene.words = new_words
            fixes.append(f"{scene.id}: chuẩn hóa words trong [0, {scene_dur:.3f}s]")

    return fixed_props, fixes
