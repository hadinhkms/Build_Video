"""Hermetic and real Blender 4.2 LTS integration tests for Wave 3 3D Character Film pipeline."""

from __future__ import annotations

import copy
import dataclasses
import shutil
import subprocess
from pathlib import Path

import pytest

from src.blender.config import character_paths, expected_object_names, load_blender_3d_config
from src.blender.runner import BlenderRunner, GpuJobLock, find_blender_executable
from src.blender.validator import (
    validate_config,
    validate_directory_layout,
    validate_final_package,
)
from src.core.hardware_profile import detect_hardware_profile
from src.core.scratch_manager import ScratchManager

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_default_config_passes_gate2_validator() -> None:
    cfg = load_blender_3d_config(REPO_ROOT / "config" / "blender_3d.json")
    res = validate_config(cfg.raw)
    assert res.ok, f"Unexpected issues: {res.issues}"
    assert cfg.style_branch == "B_STYLIZED"
    assert cfg.render.engine == "BLENDER_EEVEE_NEXT"
    assert cfg.render.use_animated_seed is False
    assert cfg.textures.max_main_px <= 2048
    assert cfg.textures.max_secondary_px <= 1024


def test_validator_rejects_optix_hunyuan_and_budget_violations() -> None:
    base = load_blender_3d_config(REPO_ROOT / "config" / "blender_3d.json").raw

    bad = copy.deepcopy(base)
    bad["style_branch"] = "A_PHOTOREAL"
    bad["enabled_tools"] = ["Hunyuan3D-2", "rodin", "meshy"]
    bad["render"]["engine"] = "CYCLES"
    bad["render"]["cycles_device"] = "OPTIX"
    bad["render"]["use_animated_seed"] = True
    bad["textures"]["max_main_px"] = 4096
    bad["textures"]["max_secondary_px"] = 2048
    bad["hardware"]["single_gpu_job_lock"] = False

    res = validate_config(bad)
    codes = {i.code for i in res.issues}
    assert not res.ok
    assert {
        "STYLE_BRANCH_INVALID",
        "FORBIDDEN_TOOL",
        "OPTIX_FORBIDDEN",
        "NON_DETERMINISTIC_SEED",
        "TEXTURE_BUDGET_MAIN",
        "TEXTURE_BUDGET_SECONDARY",
        "GPU_LOCK_REQUIRED",
    }.issubset(codes)


def test_directory_layout_and_final_package_validator(tmp_path: Path) -> None:
    cfg = load_blender_3d_config(REPO_ROOT / "config" / "blender_3d.json")
    paths = character_paths(cfg, tmp_path, "Minh")
    for key in ("references", "hdri", "props", "textures", "renders"):
        paths[key].mkdir(parents=True, exist_ok=True)

    assert validate_directory_layout(paths["root"], "Minh").ok

    names = expected_object_names("Minh")
    good_report = {
        "objects": [names["rig"], names["body"], names["cloth"]],
        "collections": ["CH_Minh"],
        "studio_cleaned": True,
        "final_blend": str(paths["final_blend"]),
        "max_texture_px": 2048,
        "max_secondary_texture_px": 1024,
        "use_animated_seed": False,
        "frame_count": 120,
        "asset_marked": True,
        "link_override_ok": True,
    }
    assert validate_final_package(good_report, "Minh", expected_frames=120).ok
    # ±1 frame tolerance
    good_plus1 = dict(good_report, frame_count=121)
    assert validate_final_package(good_plus1, "Minh", expected_frames=120).ok

    bad_report = dict(
        good_report,
        collections=["CH_Minh", "_Lookdev_Studio"],
        studio_cleaned=False,
        frame_count=125,
    )
    bad_res = validate_final_package(bad_report, "Minh", expected_frames=120)
    bad_codes = {i.code for i in bad_res.issues}
    assert not bad_res.ok
    assert "STUDIO_LEFTOVER" in bad_codes
    assert "DURATION_MISMATCH" in bad_codes


def test_gpu_job_lock_prevents_concurrent_access(tmp_path: Path) -> None:
    lock_file = tmp_path / "blender_gpu.lock"
    with GpuJobLock(lock_file, timeout_sec=0.5, poll_sec=0.05):
        assert lock_file.exists()
        with pytest.raises(TimeoutError):
            with GpuJobLock(lock_file, timeout_sec=0.15, poll_sec=0.05):
                pass
    assert not lock_file.exists()


def test_scratch_manager_nvme_offload_and_dry_run(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    nvme = tmp_path / "localappdata"
    (ws / "config").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "config" / "blender_3d.json", ws / "config" / "blender_3d.json")

    hw = dataclasses.replace(
        detect_hardware_profile(ws),
        workspace_disk_type="USB",
        localappdata_disk_type="NVMe",
        localappdata_free_gb=100.0,
        localappdata_path=str(nvme),
    )
    scratch = ScratchManager(project_root=ws, hardware_profile=hw, localappdata_override=nvme)
    runner = BlenderRunner(project_root=ws, scratch_manager=scratch)
    assert scratch.using_nvme_offload is True
    assert str(nvme / "CineStory" / "scratch" / "blender") == str(runner.blender_scratch)

    summary = runner.run_all(char_name="Minh", dry_run=True)
    assert summary["ok"] is True
    assert len(summary["phases"]) == 5
    assert summary["phases"]["phase4"]["dry_run"] is True


def test_cycles_cuda_to_cpu_fallback_on_gpu_oom(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    (ws / "config").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "config" / "blender_3d.json", ws / "config" / "blender_3d.json")

    fake_blender = tmp_path / "blender.exe"
    fake_blender.write_text("stub", encoding="utf-8")

    scratch = ScratchManager(project_root=ws, scratch_dir_setting=str(tmp_path / "scratch"))
    runner = BlenderRunner(project_root=ws, blender_bin=str(fake_blender), scratch_manager=scratch)

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], timeout_sec: int = 600) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if len(calls) == 1:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="CUDA_ERROR_OUT_OF_MEMORY")
        return subprocess.CompletedProcess(cmd, 0, stdout="OK", stderr="")

    monkeypatch.setattr(runner, "_run_subprocess", fake_run)
    res = runner.run_phase(phase=0, char_name="Minh", engine="CYCLES")
    assert res["cycles_cpu_fallback_used"] is True
    assert len(calls) == 2
    assert "--cycles-device" in calls[1]
    idx = calls[1].index("--cycles-device")
    assert calls[1][idx + 1] == "CPU"


def test_blender_42_headless_phase0_to_phase4_integration(tmp_path: Path) -> None:
    blender_exe = find_blender_executable()
    if blender_exe is None:
        pytest.skip("Blender 4.2+ not installed on this machine")

    ws = tmp_path / "ws"
    (ws / "config").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "config" / "blender_3d.json", ws / "config" / "blender_3d.json")
    shutil.copytree(REPO_ROOT / "scripts" / "blender", ws / "scripts" / "blender")
    (ws / "3D_Characters" / "_addons").mkdir(parents=True)
    shutil.copy2(
        REPO_ROOT / "3D_Characters" / "_addons" / "blender_mcp_addon.py",
        ws / "3D_Characters" / "_addons" / "blender_mcp_addon.py",
    )

    scratch = ScratchManager(project_root=ws, scratch_dir_setting=str(tmp_path / "nvme_scratch"))
    cfg = load_blender_3d_config(ws / "config" / "blender_3d.json")
    runner = BlenderRunner(project_root=ws, config=cfg, blender_bin=str(blender_exe), scratch_manager=scratch)

    summary = runner.run_all(char_name="Minh", preview_frames=2, dry_run=False)
    assert summary["ok"] is True

    paths = character_paths(cfg, ws, "Minh")
    assert validate_directory_layout(paths["root"], "Minh").ok
    assert paths["v01_base"].exists()
    assert paths["v02_lookdev"].exists()
    assert paths["v03_rigged"].exists()
    assert paths["final_blend"].exists()

    p4 = summary["phases"]["phase4"]
    val = validate_final_package(p4, "Minh", expected_frames=cfg.render.turntable_frames)
    assert val.ok, f"Final validation failed: {val.issues}"
    assert len(p4.get("renders", [])) == 3  # 2 preview turntable frames + 1 85mm close-up
    for r in p4["renders"]:
        assert Path(r).exists()
