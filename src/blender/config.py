"""Configuration loader and naming/path helpers for the 3D Character Film pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class HardwarePolicy:
    gpu_name: str = "GTX 1650"
    vram_gb: int = 4
    single_gpu_job_lock: bool = True
    lock_filename: str = "blender_gpu.lock"


@dataclass(frozen=True)
class RenderConfig:
    engine: str = "BLENDER_EEVEE_NEXT"
    allowed_engines: tuple[str, ...] = ("BLENDER_EEVEE_NEXT", "CYCLES")
    cycles_device: str = "CUDA"
    cycles_fallback_device: str = "CPU"
    forbid_optix: bool = True
    resolution_x: int = 1920
    resolution_y: int = 1080
    fps: int = 24
    turntable_frames: int = 120
    use_animated_seed: bool = False
    seed: int = 42
    eevee_samples: int = 32
    cycles_samples: int = 64


@dataclass(frozen=True)
class TextureBudget:
    max_main_px: int = 2048
    max_secondary_px: int = 1024


@dataclass(frozen=True)
class CharacterPreset:
    name: str
    gender: str = "male"
    height_m: float = 1.72
    style: str = "stylized"
    skin_tone: List[float] = field(default_factory=lambda: [0.76, 0.56, 0.44, 1.0])
    hair_color: List[float] = field(default_factory=lambda: [0.06, 0.04, 0.03, 1.0])
    outfit_color: List[float] = field(default_factory=lambda: [0.14, 0.22, 0.34, 1.0])
    eye_color: List[float] = field(default_factory=lambda: [0.16, 0.10, 0.06, 1.0])
    hair_mode: str = "mesh_clumped"


@dataclass
class Blender3DConfig:
    schema_version: str
    style_branch: str
    offline_only: bool
    zero_cost: bool
    forbidden_tools: List[str]
    hardware: HardwarePolicy
    render: RenderConfig
    textures: TextureBudget
    paths: Dict[str, str]
    presets: Dict[str, CharacterPreset]
    raw: Dict[str, Any] = field(default_factory=dict)

    def get_preset(self, name_or_key: Optional[str] = None) -> CharacterPreset:
        if not name_or_key:
            return self.presets.get("default_hero") or next(iter(self.presets.values()))
        if name_or_key in self.presets:
            return self.presets[name_or_key]
        for preset in self.presets.values():
            if preset.name.lower() == name_or_key.lower():
                return preset
        return CharacterPreset(name=sanitize_char_name(name_or_key))


def sanitize_char_name(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in name.strip())
    return cleaned or "Hero"


def expected_object_names(char_name: str) -> Dict[str, str]:
    safe = sanitize_char_name(char_name)
    return {
        "rig": f"CH_{safe}_Rig",
        "body": f"CH_{safe}_Body",
        "cloth": f"CH_{safe}_Cloth",
        "hair": f"CH_{safe}_Hair",
        "eyes": f"CH_{safe}_Eyes",
    }


def character_paths(
    cfg: Blender3DConfig,
    project_root: Path,
    char_name: str,
) -> Dict[str, Path]:
    safe = sanitize_char_name(char_name)
    slug = safe.lower()
    root = project_root / cfg.paths.get("characters_root", "3D_Characters")
    char_dir = root / cfg.paths.get("characters_dir", "characters") / slug
    renders_dir = root / cfg.paths.get("renders_dir", "renders") / slug
    return {
        "root": root,
        "references": root / cfg.paths.get("references_dir", "_references"),
        "hdri": root / cfg.paths.get("hdri_dir", "_hdri"),
        "props": root / cfg.paths.get("props_dir", "assets_props"),
        "renders": renders_dir,
        "char_dir": char_dir,
        "textures": char_dir / "textures",
        "v01_base": char_dir / f"{slug}_v01_base.blend",
        "v02_lookdev": char_dir / f"{slug}_v02_lookdev.blend",
        "v03_rigged": char_dir / f"{slug}_v03_rigged.blend",
        "final_blend": char_dir / f"{slug}_FINAL.blend",
        "override_test": char_dir / f"{slug}_override_test.blend",
    }


def load_blender_3d_config(config_path: Optional[Path] = None) -> Blender3DConfig:
    path = config_path or (Path(__file__).resolve().parents[2] / "config" / "blender_3d.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    hw_raw = data.get("hardware", {})
    ren_raw = data.get("render", {})
    tex_raw = data.get("textures", {})
    presets_raw = data.get("presets", {})

    presets: Dict[str, CharacterPreset] = {}
    for key, p in presets_raw.items():
        presets[key] = CharacterPreset(
            name=p["name"],
            gender=p.get("gender", "male"),
            height_m=float(p.get("height_m", 1.72)),
            style=p.get("style", "stylized"),
            skin_tone=list(p.get("skin_tone", [0.76, 0.56, 0.44, 1.0])),
            hair_color=list(p.get("hair_color", [0.06, 0.04, 0.03, 1.0])),
            outfit_color=list(p.get("outfit_color", [0.14, 0.22, 0.34, 1.0])),
            eye_color=list(p.get("eye_color", [0.16, 0.10, 0.06, 1.0])),
            hair_mode=p.get("hair_mode", "mesh_clumped"),
        )

    return Blender3DConfig(
        schema_version=data.get("schema_version", "1.0.0"),
        style_branch=data.get("style_branch", "B_STYLIZED"),
        offline_only=bool(data.get("offline_only", True)),
        zero_cost=bool(data.get("zero_cost", True)),
        forbidden_tools=list(data.get("forbidden_tools", [])),
        hardware=HardwarePolicy(
            gpu_name=hw_raw.get("gpu_name", "GTX 1650"),
            vram_gb=int(hw_raw.get("vram_gb", 4)),
            single_gpu_job_lock=bool(hw_raw.get("single_gpu_job_lock", True)),
            lock_filename=hw_raw.get("lock_filename", "blender_gpu.lock"),
        ),
        render=RenderConfig(
            engine=ren_raw.get("engine", "BLENDER_EEVEE_NEXT"),
            allowed_engines=tuple(ren_raw.get("allowed_engines", ["BLENDER_EEVEE_NEXT", "CYCLES"])),
            cycles_device=ren_raw.get("cycles_device", "CUDA"),
            cycles_fallback_device=ren_raw.get("cycles_fallback_device", "CPU"),
            forbid_optix=bool(ren_raw.get("forbid_optix", True)),
            resolution_x=int(ren_raw.get("resolution_x", 1920)),
            resolution_y=int(ren_raw.get("resolution_y", 1080)),
            fps=int(ren_raw.get("fps", 24)),
            turntable_frames=int(ren_raw.get("turntable_frames", 120)),
            use_animated_seed=bool(ren_raw.get("use_animated_seed", False)),
            seed=int(ren_raw.get("seed", 42)),
            eevee_samples=int(ren_raw.get("eevee_samples", 32)),
            cycles_samples=int(ren_raw.get("cycles_samples", 64)),
        ),
        textures=TextureBudget(
            max_main_px=int(tex_raw.get("max_main_px", 2048)),
            max_secondary_px=int(tex_raw.get("max_secondary_px", 1024)),
        ),
        paths=dict(data.get("paths", {})),
        presets=presets,
        raw=data,
    )
