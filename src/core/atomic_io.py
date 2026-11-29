"""Atomic file I/O with same-volume temp files, fsync, and .bak recovery."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Union

PathLike = Union[str, Path]


def backup_path_for(path: PathLike) -> Path:
    """Return the sibling .bak path for a target file."""
    target = Path(path)
    return target.with_name(f"{target.name}.bak")


def _is_valid_json_file(path: Path) -> bool:
    if not path.exists() or not path.is_file():
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            json.load(f)
        return True
    except Exception:
        return False


def _create_backup(target: Path, require_valid_json: bool = False) -> None:
    if not target.exists():
        return
    if require_valid_json and not _is_valid_json_file(target):
        return
    bak_path = backup_path_for(target)
    bak_tmp = target.with_name(f"{bak_path.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}")
    try:
        shutil.copy2(target, bak_tmp)
        os.replace(bak_tmp, bak_path)
    except Exception:
        if bak_tmp.exists():
            bak_tmp.unlink(missing_ok=True)
        raise


def atomic_write_text(
    path: PathLike,
    content: str,
    create_backup: bool = True,
    encoding: str = "utf-8",
) -> Path:
    """Write text atomically using a same-directory temp file, fsync, and os.replace."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}")
    try:
        with open(tmp_path, "w", encoding=encoding, newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if create_backup and target.exists():
            _create_backup(target, require_valid_json=False)
        os.replace(tmp_path, target)
        return target
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(
    path: PathLike,
    data: Any,
    create_backup: bool = True,
    indent: int = 2,
    ensure_ascii: bool = False,
) -> Path:
    """Serialize data to JSON and write atomically with optional valid-JSON .bak backup."""
    payload = json.dumps(data, indent=indent, ensure_ascii=ensure_ascii) + "\n"
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}")
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        if create_backup and target.exists():
            _create_backup(target, require_valid_json=True)
        os.replace(tmp_path, target)
        return target
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def read_json_with_backup(path: PathLike) -> Any:
    """Read JSON from path, falling back to <path>.bak if primary is missing or corrupted."""
    target = Path(path)
    bak_path = backup_path_for(target)
    primary_err: Exception | None = None

    if target.exists():
        try:
            with open(target, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            primary_err = exc

    if bak_path.exists():
        with open(bak_path, "r", encoding="utf-8") as f:
            return json.load(f)

    if primary_err is not None:
        raise primary_err
    raise FileNotFoundError(f"Neither {target} nor {bak_path} exists")
