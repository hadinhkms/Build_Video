"""CLI entry point for the 3D Character Film pipeline (Phase 0..4, Blender 4.2 LTS)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.blender.config import load_blender_3d_config  # noqa: E402
from src.blender.runner import BlenderRunner  # noqa: E402
from src.blender.validator import validate_final_package  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CineStory 3D Character Film Pipeline (Phase 0..4)")
    parser.add_argument("--char-name", default="Minh", help="Character name (e.g. Minh, Lan)")
    parser.add_argument("--phase", default="all", choices=["0", "1", "2", "3", "4", "all"])
    parser.add_argument("--engine", default=None, choices=["BLENDER_EEVEE_NEXT", "CYCLES"])
    parser.add_argument("--blender-bin", default=None, help="Explicit path to blender.exe")
    parser.add_argument("--project-root", default=str(PROJECT_ROOT), help="Workspace project root")
    parser.add_argument("--dry-run", action="store_true", help="Validate config and print planned commands")
    parser.add_argument("--skip-render", action="store_true", help="Skip image rendering in Phase 4")
    parser.add_argument("--preview-frames", type=int, default=None, help="Render N preview turntable frames")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = Path(args.project_root).resolve()
    cfg = load_blender_3d_config(root / "config" / "blender_3d.json")
    runner = BlenderRunner(project_root=root, config=cfg, blender_bin=args.blender_bin)

    if args.phase == "all":
        result = runner.run_all(
            char_name=args.char_name,
            engine=args.engine,
            skip_render=args.skip_render,
            preview_frames=args.preview_frames,
            dry_run=args.dry_run,
        )
        if not args.dry_run:
            p4 = result["phases"]["phase4"]
            val = validate_final_package(p4, args.char_name, cfg.render.turntable_frames)
            result["final_validation"] = {
                "ok": val.ok,
                "issues": [{"code": i.code, "message": i.message} for i in val.issues],
            }
            if not val.ok:
                print(json.dumps(result, indent=2, ensure_ascii=False))
                return 1
    else:
        result = runner.run_phase(
            phase=int(args.phase),
            char_name=args.char_name,
            engine=args.engine,
            skip_render=args.skip_render,
            preview_frames=args.preview_frames,
            dry_run=args.dry_run,
        )

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
