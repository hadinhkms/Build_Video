"""Shared utilities for headless Blender Phase 0..4 scripts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import bpy  # type: ignore


def parse_blender_args(argv: List[str] | None = None) -> argparse.Namespace:
    raw = sys.argv if argv is None else argv
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    else:
        raw = []

    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--char-name", default="Minh")
    parser.add_argument("--config", required=True)
    parser.add_argument("--scratch-dir", required=True)
    parser.add_argument("--report-json", required=True)
    parser.add_argument("--engine", default="BLENDER_EEVEE_NEXT")
    parser.add_argument("--cycles-device", default="CUDA")
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--preview-frames", type=int, default=None)
    return parser.parse_args(raw)


def load_config(config_path: str) -> Dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_preset(cfg: Dict[str, Any], char_name: str) -> Dict[str, Any]:
    presets = cfg.get("presets", {})
    for preset in presets.values():
        if preset.get("name", "").lower() == char_name.lower():
            return preset
    if "default_hero" in presets:
        p = dict(presets["default_hero"])
        p["name"] = char_name
        return p
    return {
        "name": char_name,
        "gender": "male",
        "height_m": 1.72,
        "style": "stylized",
        "skin_tone": [0.76, 0.56, 0.44, 1.0],
        "hair_color": [0.06, 0.04, 0.03, 1.0],
        "outfit_color": [0.14, 0.22, 0.34, 1.0],
        "eye_color": [0.16, 0.10, 0.06, 1.0],
        "hair_mode": "mesh_clumped",
    }


def resolve_paths(project_root: str, cfg: Dict[str, Any], char_name: str) -> Dict[str, Path]:
    root_p = Path(project_root) / cfg.get("paths", {}).get("characters_root", "3D_Characters")
    slug = char_name.lower()
    char_dir = root_p / cfg.get("paths", {}).get("characters_dir", "characters") / slug
    renders_dir = root_p / cfg.get("paths", {}).get("renders_dir", "renders") / slug
    return {
        "root": root_p,
        "references": root_p / cfg.get("paths", {}).get("references_dir", "_references"),
        "hdri": root_p / cfg.get("paths", {}).get("hdri_dir", "_hdri"),
        "props": root_p / cfg.get("paths", {}).get("props_dir", "assets_props"),
        "renders": renders_dir,
        "char_dir": char_dir,
        "textures": char_dir / "textures",
        "v01_base": char_dir / f"{slug}_v01_base.blend",
        "v02_lookdev": char_dir / f"{slug}_v02_lookdev.blend",
        "v03_rigged": char_dir / f"{slug}_v03_rigged.blend",
        "final_blend": char_dir / f"{slug}_FINAL.blend",
        "override_test": char_dir / f"{slug}_override_test.blend",
    }


def write_report(report_path: str, payload: Dict[str, Any]) -> None:
    p = Path(report_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def configure_render_engine(scene: Any, cfg: Dict[str, Any], engine: str, cycles_device: str) -> None:
    ren_cfg = cfg.get("render", {})
    if engine == "CYCLES" and "OPTIX" in cycles_device.upper():
        raise ValueError("OptiX is forbidden on GTX 1650 4 GB VRAM.")

    scene.render.engine = engine
    scene.render.resolution_x = int(ren_cfg.get("resolution_x", 1920))
    scene.render.resolution_y = int(ren_cfg.get("resolution_y", 1080))
    scene.render.resolution_percentage = 100
    scene.render.fps = int(ren_cfg.get("fps", 24))

    if engine == "BLENDER_EEVEE_NEXT":
        scene.eevee.taa_render_samples = int(ren_cfg.get("eevee_samples", 32))
    elif engine == "CYCLES":
        scene.cycles.samples = int(ren_cfg.get("cycles_samples", 64))
        scene.cycles.use_animated_seed = False
        scene.cycles.seed = int(ren_cfg.get("seed", 42))
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.refresh_devices()
        if cycles_device.upper() == "CUDA":
            prefs.compute_device_type = "CUDA"
            scene.cycles.device = "GPU"
        else:
            prefs.compute_device_type = "NONE"
            scene.cycles.device = "CPU"


def ensure_collection(name: str, parent: Any = None) -> Any:
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    coll = bpy.data.collections.new(name)
    target_parent = parent or bpy.context.scene.collection
    target_parent.children.link(coll)
    return coll


def link_object_to_collection(obj: Any, coll: Any) -> None:
    for existing in list(obj.users_collection):
        existing.objects.unlink(obj)
    coll.objects.link(obj)
