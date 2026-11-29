"""Phase 4: _Lookdev_Studio Turntable & 85mm render, studio cleanup, Asset Mark, FINAL.blend & Override test."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy  # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    configure_render_engine,
    ensure_collection,
    link_object_to_collection,
    load_config,
    parse_blender_args,
    resolve_paths,
    write_report,
)


def _setup_procedural_studio_world(scene: bpy.types.Scene) -> None:
    world = scene.world or bpy.data.worlds.new("Procedural_Studio_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.14, 0.15, 0.18, 1.0)
        bg.inputs["Strength"].default_value = 0.9


def _build_lookdev_studio(studio_coll: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    # Cyclorama floor
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0, 0, 0))
    cyc = bpy.context.active_object
    cyc.name = "Studio_Cyclorama"
    link_object_to_collection(cyc, studio_coll)

    # 3-Point Lighting
    lights = [
        ("Studio_Key_Light", "AREA", (2.2, -2.2, 2.6), 240.0, 1.5),
        ("Studio_Fill_Light", "AREA", (-2.4, -1.8, 1.8), 90.0, 2.2),
        ("Studio_Rim_Light", "AREA", (0.0, 2.6, 2.4), 180.0, 1.2),
    ]
    for lname, ltype, loc, energy, size in lights:
        ldata = bpy.data.lights.new(name=lname, type=ltype)
        ldata.energy = energy
        ldata.size = size
        lobj = bpy.data.objects.new(name=lname, object_data=ldata)
        lobj.location = loc
        link_object_to_collection(lobj, studio_coll)

    # Turntable Camera + 85mm Close-up Camera
    cam_tt_data = bpy.data.cameras.new("Cam_Turntable")
    cam_tt_data.lens = 50.0
    cam_tt = bpy.data.objects.new("Cam_Turntable", cam_tt_data)
    cam_tt.location = (0.0, -3.6, 1.1)
    cam_tt.rotation_euler = (math.radians(84), 0.0, 0.0)
    link_object_to_collection(cam_tt, studio_coll)

    cam_cu_data = bpy.data.cameras.new("Cam_Closeup_85mm")
    cam_cu_data.lens = 85.0
    cam_cu = bpy.data.objects.new("Cam_Closeup_85mm", cam_cu_data)
    cam_cu.location = (0.0, -1.35, 1.56)
    cam_cu.rotation_euler = (math.radians(90), 0.0, 0.0)
    link_object_to_collection(cam_cu, studio_coll)

    return cam_tt, cam_cu


def _cleanup_lookdev_studio() -> None:
    studio_coll = bpy.data.collections.get("_Lookdev_Studio")
    if studio_coll:
        for obj in list(studio_coll.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(studio_coll)
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)


def _run_link_override_test(final_blend: Path, override_blend: Path, char_coll_name: str) -> bool:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(final_blend), link=True) as (data_from, data_to):
        data_to.collections = [c for c in data_from.collections if c == char_coll_name]

    linked_coll = bpy.data.collections.get(char_coll_name)
    if linked_coll is None:
        return False

    inst = bpy.data.objects.new(f"{char_coll_name}_Instance", None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = linked_coll
    bpy.context.scene.collection.objects.link(inst)

    override_coll = linked_coll.override_hierarchy_create(
        bpy.context.scene, bpy.context.view_layer, do_fully_editable=True
    )
    ok = override_coll is not None
    bpy.ops.wm.save_as_mainfile(filepath=str(override_blend))
    return ok and override_blend.exists()


def main() -> None:
    args = parse_blender_args()
    cfg = load_config(args.config)
    paths = resolve_paths(args.project_root, cfg, args.char_name)
    scratch_renders = Path(args.scratch_dir) / "renders" / args.char_name.lower()
    scratch_renders.mkdir(parents=True, exist_ok=True)
    scratch_final = Path(args.scratch_dir) / f"{args.char_name.lower()}_FINAL.blend"
    scratch_override = Path(args.scratch_dir) / f"{args.char_name.lower()}_override_test.blend"

    bpy.ops.wm.open_mainfile(filepath=str(paths["v03_rigged"]))
    scene = bpy.context.scene
    configure_render_engine(scene, cfg, args.engine, args.cycles_device)
    _setup_procedural_studio_world(scene)

    expected_frames = int(cfg.get("render", {}).get("turntable_frames", 120))
    scene.frame_start = 1
    scene.frame_end = expected_frames

    studio_coll = ensure_collection("_Lookdev_Studio")
    cam_tt, cam_cu = _build_lookdev_studio(studio_coll)

    rendered_files: list[str] = []
    if not args.skip_render:
        scene.render.image_settings.file_format = "PNG"
        scene.camera = cam_tt
        count = args.preview_frames if args.preview_frames and args.preview_frames > 0 else 4
        step = max(1, expected_frames // count)
        for idx in range(count):
            frame_num = 1 + idx * step
            scene.frame_set(min(expected_frames, frame_num))
            out_img = scratch_renders / f"turntable_f{frame_num:04d}.png"
            scene.render.filepath = str(out_img)
            bpy.ops.render.render(write_still=True)
            rendered_files.append(str(out_img))

        scene.camera = cam_cu
        scene.frame_set(1)
        closeup_img = scratch_renders / "closeup_85mm.png"
        scene.render.filepath = str(closeup_img)
        bpy.ops.render.render(write_still=True)
        rendered_files.append(str(closeup_img))

    # Remove _Lookdev_Studio and purge orphans before packaging FINAL.blend
    _cleanup_lookdev_studio()

    char_coll_name = f"CH_{args.char_name}"
    char_coll = bpy.data.collections.get(char_coll_name)
    rig_obj = bpy.data.objects.get(f"CH_{args.char_name}_Rig")
    asset_marked = False
    if char_coll is not None:
        char_coll.asset_mark()
        asset_marked = True
    if rig_obj is not None:
        rig_obj.asset_mark()
        asset_marked = True

    remaining_objects = sorted(obj.name for obj in bpy.data.objects)
    remaining_collections = sorted(col.name for col in bpy.data.collections)
    actual_frames = int(scene.frame_end - scene.frame_start + 1)
    studio_cleaned = "_Lookdev_Studio" not in remaining_collections and not any(
        n.startswith("Studio_") or n.startswith("Cam_") for n in remaining_objects
    )

    bpy.ops.wm.save_as_mainfile(filepath=str(scratch_final))
    link_override_ok = _run_link_override_test(scratch_final, scratch_override, char_coll_name)

    tex_cfg = cfg.get("textures", {})
    write_report(
        args.report_json,
        {
            "phase": 4,
            "ok": studio_cleaned and asset_marked and link_override_ok and scratch_final.exists(),
            "char_name": args.char_name,
            "engine": args.engine,
            "cycles_device": args.cycles_device,
            "use_animated_seed": False,
            "frame_count": actual_frames,
            "expected_frames": expected_frames,
            "studio_cleaned": studio_cleaned,
            "asset_marked": asset_marked,
            "link_override_ok": link_override_ok,
            "max_texture_px": int(tex_cfg.get("max_main_px", 2048)),
            "max_secondary_texture_px": int(tex_cfg.get("max_secondary_px", 1024)),
            "objects": remaining_objects,
            "collections": remaining_collections,
            "scratch_final_blend": str(scratch_final),
            "final_blend": str(paths["final_blend"]),
            "scratch_renders": rendered_files,
        },
    )


if __name__ == "__main__":
    main()
