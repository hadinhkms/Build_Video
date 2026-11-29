"""Auto-discovery for CapCut Desktop / JianYing draft folders with safe local fallback."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel


class CapCutLocation(BaseModel):
    draft_root: Path
    project_dir: Path
    source: Literal["explicit", "env", "capcut", "jianying", "fallback"]
    is_fallback: bool


def locate_capcut_draft_dir(
    chapter_id: str,
    project_root: Optional[Path] = None,
    localappdata: Optional[str] = None,
    fallback_dir: Optional[Path] = None,
    explicit_dir: Optional[Path] = None,
) -> CapCutLocation:
    """Locate CapCut/JianYing draft folder on Windows, falling back to output/<chapterId>/capcut_draft/."""
    root = Path(project_root) if project_root else Path.cwd()

    if explicit_dir is not None:
        exp = Path(explicit_dir)
        return CapCutLocation(
            draft_root=exp,
            project_dir=exp / chapter_id,
            source="explicit",
            is_fallback=False,
        )

    env_dir = os.environ.get("CAPCUT_DRAFT_DIR", "").strip()
    if env_dir:
        env_path = Path(env_dir)
        return CapCutLocation(
            draft_root=env_path,
            project_dir=env_path / chapter_id,
            source="env",
            is_fallback=False,
        )

    appdata = localappdata if localappdata is not None else os.environ.get("LOCALAPPDATA", "")
    if appdata:
        candidates = [
            ("capcut", Path(appdata) / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"),
            ("jianying", Path(appdata) / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"),
        ]
        for source_name, cand in candidates:
            if cand.exists() and cand.is_dir():
                return CapCutLocation(
                    draft_root=cand,
                    project_dir=cand / chapter_id,
                    source=source_name,  # type: ignore[arg-type]
                    is_fallback=False,
                )

    fb = Path(fallback_dir) if fallback_dir is not None else (root / "output" / chapter_id / "capcut_draft")
    return CapCutLocation(
        draft_root=fb,
        project_dir=fb,
        source="fallback",
        is_fallback=True,
    )
