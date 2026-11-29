"""Policy and asset validators for the 3D Character Film pipeline (Gate 2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from src.blender.config import expected_object_names, sanitize_char_name

_FORBIDDEN_CLOUD_TOKENS = ("hunyuan3d", "rodin", "meshy", "hyper3d")
_ALLOWED_ENGINES = {"BLENDER_EEVEE_NEXT", "CYCLES"}


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    severity: str = "error"


@dataclass
class ValidationResult:
    ok: bool
    issues: List[ValidationIssue] = field(default_factory=list)

    def add_error(self, code: str, message: str) -> None:
        self.issues.append(ValidationIssue(code=code, message=message, severity="error"))
        self.ok = False


def validate_config(cfg_dict: Dict[str, Any]) -> ValidationResult:
    """Validate 3D pipeline configuration against GTX 1650 4 GB & 0 VND Gate 2 rules."""
    result = ValidationResult(ok=True)

    if cfg_dict.get("style_branch") != "B_STYLIZED":
        result.add_error("STYLE_BRANCH_INVALID", "Style branch must be B_STYLIZED (Direction B).")

    if not cfg_dict.get("offline_only", False) or not cfg_dict.get("zero_cost", False):
        result.add_error("OFFLINE_POLICY_VIOLATION", "Pipeline must enforce offline_only=true and zero_cost=true.")

    enabled_tools = [str(t).lower() for t in cfg_dict.get("enabled_tools", [])]
    for tool in enabled_tools:
        if any(tok in tool for tok in _FORBIDDEN_CLOUD_TOKENS):
            result.add_error("FORBIDDEN_TOOL", f"Forbidden AI/cloud tool enabled: {tool}")

    render = cfg_dict.get("render", {})
    engine = str(render.get("engine", ""))
    if engine not in _ALLOWED_ENGINES:
        result.add_error("RENDER_ENGINE_INVALID", f"Render engine '{engine}' must be BLENDER_EEVEE_NEXT or CYCLES.")

    for key in ("cycles_device", "cycles_fallback_device", "device"):
        val = str(render.get(key, "")).upper()
        if "OPTIX" in val:
            result.add_error("OPTIX_FORBIDDEN", f"OptiX is forbidden on GTX 1650 4 GB VRAM (found in {key}).")

    if render.get("use_animated_seed", True) is not False:
        result.add_error("NON_DETERMINISTIC_SEED", "render.use_animated_seed must be false for deterministic output.")

    textures = cfg_dict.get("textures", {})
    if int(textures.get("max_main_px", 9999)) > 2048:
        result.add_error("TEXTURE_BUDGET_MAIN", "Main character texture budget must be <= 2048px.")
    if int(textures.get("max_secondary_px", 9999)) > 1024:
        result.add_error("TEXTURE_BUDGET_SECONDARY", "Secondary (eyes/teeth/props) texture budget must be <= 1024px.")

    hardware = cfg_dict.get("hardware", {})
    if hardware.get("single_gpu_job_lock") is not True:
        result.add_error("GPU_LOCK_REQUIRED", "hardware.single_gpu_job_lock must be true to prevent 4 GB VRAM OOM.")

    return result


def validate_directory_layout(characters_root: Path, char_name: str) -> ValidationResult:
    """Verify the 3D_Characters/ directory layout exists for a character."""
    result = ValidationResult(ok=True)
    slug = sanitize_char_name(char_name).lower()
    required = [
        characters_root / "_references",
        characters_root / "_hdri",
        characters_root / "assets_props",
        characters_root / "characters" / slug / "textures",
        characters_root / "renders",
    ]
    for path in required:
        if not path.exists() or not path.is_dir():
            result.add_error("MISSING_DIR", f"Required directory missing: {path}")
    return result


def validate_final_package(
    report: Dict[str, Any],
    char_name: str,
    expected_frames: int,
) -> ValidationResult:
    """Validate Phase 4 FINAL .blend package metadata, naming, studio cleanup, and duration."""
    result = ValidationResult(ok=True)
    names = expected_object_names(char_name)
    objects = set(report.get("objects", []))
    collections = set(report.get("collections", []))

    for key in ("rig", "body", "cloth"):
        expected = names[key]
        if expected not in objects:
            result.add_error("NAMING_MISSING", f"Missing required object '{expected}' in FINAL blend.")

    if "_Lookdev_Studio" in objects or "_Lookdev_Studio" in collections or not report.get("studio_cleaned", False):
        result.add_error("STUDIO_LEFTOVER", "_Lookdev_Studio must be completely removed before saving FINAL.blend.")

    final_blend = str(report.get("final_blend", ""))
    expected_suffix = f"{sanitize_char_name(char_name).lower()}_FINAL.blend"
    if not final_blend.endswith(expected_suffix):
        result.add_error("FINAL_FILENAME", f"Final blend path '{final_blend}' must end with '{expected_suffix}'.")

    if int(report.get("max_texture_px", 0)) > 2048:
        result.add_error("FINAL_TEXTURE_MAIN", "FINAL package exceeds 2048px main texture budget.")
    if int(report.get("max_secondary_texture_px", 0)) > 1024:
        result.add_error("FINAL_TEXTURE_SEC", "FINAL package exceeds 1024px secondary texture budget.")

    if report.get("use_animated_seed", True) is not False:
        result.add_error("FINAL_SEED", "use_animated_seed must be false in FINAL package.")

    actual_frames = int(report.get("frame_count", -1))
    if abs(actual_frames - expected_frames) > 1:
        result.add_error(
            "DURATION_MISMATCH",
            f"Frame count {actual_frames} differs from expected {expected_frames} by more than ±1 frame.",
        )

    if not report.get("asset_marked", False):
        result.add_error("ASSET_NOT_MARKED", "Character collection/rig must be marked as Asset Library item.")
    if not report.get("link_override_ok", False):
        result.add_error("LINK_OVERRIDE_FAILED", "Link + Library Override smoke test did not succeed.")

    return result
