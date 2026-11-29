"""Headless Blender runner with ScratchManager NVMe offload, GPU lock, and CUDA->CPU fallback."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.blender.config import (
    Blender3DConfig,
    character_paths,
    load_blender_3d_config,
    sanitize_char_name,
)
from src.blender.validator import validate_config
from src.core.atomic_io import atomic_write_json
from src.core.scratch_manager import ScratchManager

DEFAULT_BLENDER_PATHS = (
    Path(r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"),
    Path(r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe"),
)

_PHASE_SCRIPTS = {
    0: "phase0_env_check.py",
    1: "phase1_base_character.py",
    2: "phase2_lookdev.py",
    3: "phase3_rig_acting.py",
    4: "phase4_studio_package.py",
}

_GPU_OOM_MARKERS = ("CUDA_ERROR_OUT_OF_MEMORY", "out of memory in cuMem", "CUDA error", "illegal address")


def find_blender_executable(explicit_bin: Optional[str] = None) -> Optional[Path]:
    """Locate blender.exe from explicit path, PATH, or standard Blender Foundation install."""
    if explicit_bin:
        p = Path(explicit_bin)
        return p if p.exists() else None
    from_path = shutil.which("blender")
    if from_path:
        return Path(from_path)
    for candidate in DEFAULT_BLENDER_PATHS:
        if candidate.exists():
            return candidate
    return None


class GpuJobLock:
    """Sequential file lock preventing concurrent Blender GPU jobs on 4 GB VRAM."""

    def __init__(self, lock_path: Path, timeout_sec: float = 300.0, poll_sec: float = 0.2):
        self.lock_path = lock_path
        self.timeout_sec = timeout_sec
        self.poll_sec = poll_sec
        self._fd: Optional[int] = None

    def __enter__(self) -> "GpuJobLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout_sec
        while True:
            try:
                self._fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
                os.write(self._fd, str(os.getpid()).encode("ascii"))
                return self
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for GPU job lock: {self.lock_path}")
                time.sleep(self.poll_sec)

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
        try:
            self.lock_path.unlink(missing_ok=True)
        except OSError:
            pass


class BlenderRunner:
    """Orchestrates headless Blender 4.2 Phase 0..4 execution with NVMe scratch offload."""

    def __init__(
        self,
        project_root: Optional[Path] = None,
        config: Optional[Blender3DConfig] = None,
        blender_bin: Optional[str] = None,
        scratch_manager: Optional[ScratchManager] = None,
    ):
        self.project_root = (project_root or Path(__file__).resolve().parents[2]).resolve()
        self.config = config or load_blender_3d_config()
        self.blender_bin = find_blender_executable(blender_bin)
        self.scratch = scratch_manager or ScratchManager(project_root=self.project_root)
        self.blender_scratch = self.scratch.scratch_root / "blender"
        self.blender_scratch.mkdir(parents=True, exist_ok=True)

    def _scripts_dir(self) -> Path:
        return self.project_root / "scripts" / "blender"

    def build_command(
        self,
        phase: int,
        char_name: str,
        report_path: Path,
        engine: Optional[str] = None,
        cycles_device: Optional[str] = None,
        skip_render: bool = False,
        preview_frames: Optional[int] = None,
    ) -> List[str]:
        if phase not in _PHASE_SCRIPTS:
            raise ValueError(f"Unsupported phase: {phase}")
        script = self._scripts_dir() / _PHASE_SCRIPTS[phase]
        exe = str(self.blender_bin) if self.blender_bin else "blender"
        cmd = [
            exe,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
            "--",
            "--project-root",
            str(self.project_root),
            "--char-name",
            sanitize_char_name(char_name),
            "--config",
            str(self.project_root / "config" / "blender_3d.json"),
            "--scratch-dir",
            str(self.blender_scratch),
            "--report-json",
            str(report_path),
            "--engine",
            engine or self.config.render.engine,
            "--cycles-device",
            cycles_device or self.config.render.cycles_device,
        ]
        if skip_render:
            cmd.append("--skip-render")
        if preview_frames is not None:
            cmd.extend(["--preview-frames", str(preview_frames)])
        return cmd

    def _subprocess_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        tmp_dir = str(self.blender_scratch / "tmp")
        Path(tmp_dir).mkdir(parents=True, exist_ok=True)
        env["TMP"] = tmp_dir
        env["TEMP"] = tmp_dir
        env["TMPDIR"] = tmp_dir
        return env

    def _run_subprocess(self, cmd: List[str], timeout_sec: int = 600) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self._subprocess_env(),
            timeout=timeout_sec,
        )

    def run_phase(
        self,
        phase: int,
        char_name: str = "Minh",
        engine: Optional[str] = None,
        skip_render: bool = False,
        preview_frames: Optional[int] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        validation = validate_config(self.config.raw)
        if not validation.ok:
            raise ValueError(f"Invalid 3D config: {[i.message for i in validation.issues]}")

        slug = sanitize_char_name(char_name).lower()
        report_path = self.blender_scratch / "reports" / f"{slug}_phase{phase}.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        active_engine = engine or self.config.render.engine
        active_device = self.config.render.cycles_device

        cmd = self.build_command(
            phase=phase,
            char_name=char_name,
            report_path=report_path,
            engine=active_engine,
            cycles_device=active_device,
            skip_render=skip_render,
            preview_frames=preview_frames,
        )

        if dry_run:
            payload = {
                "phase": phase,
                "char_name": sanitize_char_name(char_name),
                "dry_run": True,
                "command": cmd,
                "scratch_dir": str(self.blender_scratch),
                "using_nvme_offload": self.scratch.using_nvme_offload,
                "engine": active_engine,
                "ok": True,
            }
            atomic_write_json(report_path, payload, create_backup=False)
            return payload

        if self.blender_bin is None:
            raise FileNotFoundError("Blender executable not found. Pass --blender-bin or install Blender 4.2.")

        lock_path = self.blender_scratch / self.config.hardware.lock_filename
        with GpuJobLock(lock_path):
            proc = self._run_subprocess(cmd)
            combined = f"{proc.stdout}\n{proc.stderr}"
            used_fallback = False

            if (
                proc.returncode != 0
                and active_engine == "CYCLES"
                and active_device == "CUDA"
                and any(marker.lower() in combined.lower() for marker in _GPU_OOM_MARKERS)
            ):
                used_fallback = True
                active_device = self.config.render.cycles_fallback_device
                cmd = self.build_command(
                    phase=phase,
                    char_name=char_name,
                    report_path=report_path,
                    engine=active_engine,
                    cycles_device=active_device,
                    skip_render=skip_render,
                    preview_frames=preview_frames,
                )
                proc = self._run_subprocess(cmd)
                combined = f"{proc.stdout}\n{proc.stderr}"

        if proc.returncode != 0:
            raise RuntimeError(
                f"Blender phase {phase} failed (rc={proc.returncode}).\n"
                f"STDERR tail:\n{proc.stderr[-1500:]}\nSTDOUT tail:\n{proc.stdout[-1500:]}"
            )

        data: Dict[str, Any] = {}
        if report_path.exists():
            with open(report_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        data["cycles_cpu_fallback_used"] = used_fallback
        data["scratch_dir"] = str(self.blender_scratch)
        data["using_nvme_offload"] = self.scratch.using_nvme_offload

        if phase == 4:
            self._promote_phase4_outputs(char_name=char_name, report=data)

        atomic_write_json(report_path, data, create_backup=False)
        return data

    def _promote_phase4_outputs(self, char_name: str, report: Dict[str, Any]) -> None:
        paths = character_paths(self.config, self.project_root, char_name)
        scratch_final = report.get("scratch_final_blend")
        if scratch_final and Path(scratch_final).exists():
            self.scratch.promote_to_output(scratch_final, paths["final_blend"], remove_src=True)
            report["final_blend"] = str(paths["final_blend"])

        promoted_renders: List[str] = []
        for src in report.get("scratch_renders", []):
            src_p = Path(src)
            if src_p.exists():
                dst = paths["renders"] / src_p.name
                self.scratch.promote_to_output(src_p, dst, remove_src=True)
                promoted_renders.append(str(dst))
        if promoted_renders:
            report["renders"] = promoted_renders

    def run_all(
        self,
        char_name: str = "Minh",
        engine: Optional[str] = None,
        skip_render: bool = False,
        preview_frames: Optional[int] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        for phase in range(5):
            results[f"phase{phase}"] = self.run_phase(
                phase=phase,
                char_name=char_name,
                engine=engine,
                skip_render=skip_render,
                preview_frames=preview_frames,
                dry_run=dry_run,
            )
        summary_path = self.blender_scratch / "reports" / f"{sanitize_char_name(char_name).lower()}_summary.json"
        summary = {"char_name": sanitize_char_name(char_name), "ok": True, "phases": results}
        atomic_write_json(summary_path, summary, create_backup=False)
        return summary
