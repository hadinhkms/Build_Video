"""Offline-safe environment & toolchain diagnostic tool (python run_pipeline.py doctor)."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from src.export.capcut_locator import locate_capcut_draft_dir

CheckStatus = Literal["PASS", "WARN", "FAIL"]


class DoctorCheck(BaseModel):
    name: str
    status: CheckStatus
    required: bool = True
    detail: str


class DoctorReport(BaseModel):
    checks: List[DoctorCheck] = Field(default_factory=list)
    ok: bool = True
    exit_code: int = 0
    warnings: int = 0
    failures: int = 0


def _run_version_cmd(cmd: List[str]) -> Optional[str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            line = (res.stdout or res.stderr).strip().splitlines()[0] if (res.stdout or res.stderr).strip() else "ok"
            return line
    except Exception:
        return None
    return None


def _check_ffmpeg() -> List[DoctorCheck]:
    checks: List[DoctorCheck] = []
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if ffmpeg_bin:
        ver = _run_version_cmd([ffmpeg_bin, "-version"]) or "available"
        checks.append(DoctorCheck(name="ffmpeg", status="PASS", required=True, detail=ver))
        try:
            enc = subprocess.run([ffmpeg_bin, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=5)
            has_nvenc = "h264_nvenc" in (enc.stdout or "")
            checks.append(
                DoctorCheck(
                    name="h264_nvenc",
                    status="PASS" if has_nvenc else "WARN",
                    required=False,
                    detail="Hardware NVENC sẵn sàng" if has_nvenc else "Không có h264_nvenc (fallback libx264 CPU)",
                )
            )
        except Exception as exc:
            checks.append(DoctorCheck(name="h264_nvenc", status="WARN", required=False, detail=str(exc)))
    else:
        checks.append(DoctorCheck(name="ffmpeg", status="FAIL", required=True, detail="Không tìm thấy ffmpeg trong PATH"))

    if ffprobe_bin:
        checks.append(DoctorCheck(name="ffprobe", status="PASS", required=True, detail=ffprobe_bin))
    else:
        checks.append(DoctorCheck(name="ffprobe", status="FAIL", required=True, detail="Không tìm thấy ffprobe trong PATH"))
    return checks


def _check_python_packages() -> List[DoctorCheck]:
    checks: List[DoctorCheck] = []
    py_ok = sys.version_info >= (3, 10)
    checks.append(
        DoctorCheck(
            name="python",
            status="PASS" if py_ok else "FAIL",
            required=True,
            detail=f"Python {sys.version.split()[0]}",
        )
    )
    for mod, req in (("pydantic", True), ("PIL", True), ("edge_tts", False), ("rembg", False)):
        try:
            importlib.import_module(mod)
            checks.append(DoctorCheck(name=f"pkg:{mod}", status="PASS", required=req, detail="Đã cài đặt"))
        except Exception:
            checks.append(
                DoctorCheck(
                    name=f"pkg:{mod}",
                    status="FAIL" if req else "WARN",
                    required=req,
                    detail="Chưa cài đặt",
                )
            )
    return checks


def _check_disk_space(project_root: Path) -> List[DoctorCheck]:
    checks: List[DoctorCheck] = []
    targets = [("disk:project", project_root)]
    if sys.platform == "win32":
        for drive in ("C:\\", "D:\\"):
            if Path(drive).exists():
                targets.append((f"disk:{drive[0]}", Path(drive)))
    seen_anchors = set()
    for label, path in targets:
        anchor = str(path.resolve().anchor or path.resolve())
        if anchor in seen_anchors and label != "disk:project":
            continue
        seen_anchors.add(anchor)
        try:
            usage = shutil.disk_usage(path)
            free_gb = usage.free / (1024 ** 3)
            status: CheckStatus = "PASS" if free_gb >= 5.0 else "WARN"
            checks.append(DoctorCheck(name=label, status=status, required=False, detail=f"Trống {free_gb:.1f} GB ({anchor})"))
        except Exception as exc:
            checks.append(DoctorCheck(name=label, status="WARN", required=False, detail=str(exc)))
    return checks


def run_doctor(project_root: Optional[Path] = None) -> DoctorReport:
    """Chạy chẩn đoán toolchain local (offline-safe, exit_code=0 nếu core local hợp lệ)."""
    root = Path(project_root) if project_root else Path.cwd()
    checks: List[DoctorCheck] = []
    checks.extend(_check_python_packages())
    checks.extend(_check_ffmpeg())

    node_bin = shutil.which("node")
    remotion_pkg = root / "remotion" / "package.json"
    if node_bin and remotion_pkg.exists():
        node_ver = _run_version_cmd([node_bin, "--version"]) or "available"
        has_nm = (root / "remotion" / "node_modules").exists()
        checks.append(
            DoctorCheck(
                name="node_remotion",
                status="PASS" if has_nm else "WARN",
                required=False,
                detail=f"Node {node_ver}, node_modules={'OK' if has_nm else 'chưa npm install'}",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                name="node_remotion",
                status="WARN",
                required=False,
                detail="Thiếu Node.js hoặc remotion/package.json (vẫn dùng được CapCut/FFmpeg)",
            )
        )

    settings_path = root / "config" / "settings.json"
    if settings_path.exists():
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                json.load(f)
            checks.append(DoctorCheck(name="settings.json", status="PASS", required=True, detail=str(settings_path)))
        except Exception as exc:
            checks.append(DoctorCheck(name="settings.json", status="FAIL", required=True, detail=f"JSON lỗi: {exc}"))
    else:
        checks.append(DoctorCheck(name="settings.json", status="FAIL", required=True, detail="Thiếu config/settings.json"))

    loc = locate_capcut_draft_dir(chapter_id="doctor_probe", project_root=root)
    checks.append(
        DoctorCheck(
            name="capcut_draft_path",
            status="PASS" if not loc.is_fallback else "WARN",
            required=False,
            detail=f"{loc.source}: {loc.draft_root}",
        )
    )

    checks.extend(_check_disk_space(root))

    vbee_ready = bool(os.environ.get("VBEE_TOKEN") or os.environ.get("VBEE_API_KEY"))
    checks.append(
        DoctorCheck(
            name="optional_vbee",
            status="PASS" if vbee_ready else "WARN",
            required=False,
            detail="Đã cấu hình token" if vbee_ready else "Chưa cấu hình (offline 0đ dùng Edge/local)",
        )
    )

    failures = sum(1 for c in checks if c.status == "FAIL" and c.required)
    warnings = sum(1 for c in checks if c.status == "WARN")
    ok = failures == 0
    return DoctorReport(
        checks=checks,
        ok=ok,
        exit_code=0 if ok else 1,
        warnings=warnings,
        failures=failures,
    )


def format_doctor_report(report: DoctorReport) -> str:
    icons = {"PASS": "[OK]", "WARN": "[WARN]", "FAIL": "[FAIL]"}
    lines = ["=" * 60, "CineStory Doctor — Chẩn đoán môi trường local (Offline-safe)", "=" * 60]
    for chk in report.checks:
        lines.append(f"  {icons[chk.status]:<6} {chk.name:<20} {chk.detail}")
    lines.append("-" * 60)
    lines.append(f"Tổng kết: {'READY' if report.ok else 'BLOCKED'} (failures={report.failures}, warnings={report.warnings})")
    return "\n".join(lines)
