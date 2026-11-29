"""Phase 0: Verify Blender 4.2+, Rigify, MPFB2, MCP addon, devices, and initialize 3D_Characters/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import addon_utils  # type: ignore
import bpy  # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import load_config, parse_blender_args, resolve_paths, write_report  # noqa: E402


def main() -> None:
    args = parse_blender_args()
    cfg = load_config(args.config)
    paths = resolve_paths(args.project_root, cfg, args.char_name)

    for key in ("root", "references", "hdri", "props", "renders", "char_dir", "textures"):
        paths[key].mkdir(parents=True, exist_ok=True)

    # Create offline procedural reference/world placeholders if empty
    ref_manifest = paths["references"] / f"{args.char_name.lower()}_concept_spec.json"
    if not ref_manifest.exists():
        with open(ref_manifest, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "char_name": args.char_name,
                    "style_branch": "B_STYLIZED",
                    "views": ["front", "side", "three_quarter"],
                    "offline_placeholder": True,
                },
                f,
                indent=2,
            )

    hdri_spec = paths["hdri"] / "procedural_studio_world.json"
    if not hdri_spec.exists():
        with open(hdri_spec, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "type": "procedural_studio_world",
                    "key_temp_k": 5600,
                    "fill_temp_k": 6500,
                    "offline_only": True,
                },
                f,
                indent=2,
            )

    modules = {m.__name__ for m in addon_utils.modules()}
    rigify_available = "rigify" in modules
    mpfb_available = any("mpfb" in m.lower() for m in modules)

    mcp_addon_path = Path(args.project_root) / "3D_Characters" / "_addons" / "blender_mcp_addon.py"

    cycles_prefs = bpy.context.preferences.addons["cycles"].preferences
    cycles_prefs.refresh_devices()
    devices = [{"type": d.type, "name": d.name} for d in cycles_prefs.devices if d.type in ("CUDA", "CPU")]

    bpy.context.scene.render.engine = "BLENDER_EEVEE_NEXT"

    report = {
        "phase": 0,
        "ok": bpy.app.version >= (4, 2, 0),
        "blender_version": list(bpy.app.version),
        "rigify_available": rigify_available,
        "mpfb2_available": mpfb_available,
        "mcp_addon_present": mcp_addon_path.exists(),
        "eevee_next_supported": bpy.context.scene.render.engine == "BLENDER_EEVEE_NEXT",
        "cycles_devices": devices,
        "optix_excluded": True,
        "directories_initialized": [str(paths[k]) for k in ("references", "hdri", "props", "char_dir", "textures", "renders")],
    }
    write_report(args.report_json, report)


if __name__ == "__main__":
    main()
