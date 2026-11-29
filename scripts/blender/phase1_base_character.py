"""Phase 1: Create stylized base character (1 unit = 1m), Rigify/clean armature, and Pose Mode test."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import addon_utils  # type: ignore
import bmesh  # type: ignore
import bpy  # type: ignore
import mathutils  # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    ensure_collection,
    get_preset,
    link_object_to_collection,
    load_config,
    parse_blender_args,
    resolve_paths,
    write_report,
)


def _create_stylized_body_mesh(name: str, height_m: float) -> bpy.types.Object:
    """Build a clean stylized humanoid base mesh at 1 unit = 1m."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()

    scale = height_m / 1.72

    # Torso
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.34 * scale, 0.20 * scale, 0.56 * scale), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, 0.0, 1.12 * scale), verts=bm.verts)

    # Head (stylized slightly larger proportion)
    head_ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=12, radius=0.135 * scale)
    bmesh.ops.translate(bm, vec=(0.0, 0.0, 1.56 * scale), verts=head_ret["verts"])

    # Limbs (arms & legs)
    for side in (-1.0, 1.0):
        arm = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.045 * scale, radius2=0.055 * scale, depth=0.56 * scale
        )
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=mathutils.Matrix.Rotation(math.radians(90), 3, "Y"), verts=arm["verts"])
        bmesh.ops.translate(bm, vec=(side * 0.45 * scale, 0.0, 1.32 * scale), verts=arm["verts"])

        leg = bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.055 * scale, radius2=0.075 * scale, depth=0.82 * scale
        )
        bmesh.ops.translate(bm, vec=(side * 0.11 * scale, 0.0, 0.41 * scale), verts=leg["verts"])

    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _create_humanoid_rig(rig_name: str, height_m: float) -> bpy.types.Object:
    """Create a clean humanoid armature (Rigify-compatible bone hierarchy)."""
    scale = height_m / 1.72
    arm_data = bpy.data.armatures.new(f"{rig_name}_Data")
    rig_obj = bpy.data.objects.new(rig_name, arm_data)
    bpy.context.scene.collection.objects.link(rig_obj)
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.mode_set(mode="EDIT")

    bones_spec = [
        ("root", None, (0, 0, 0), (0, 0, 0.20 * scale)),
        ("spine", "root", (0, 0, 0.84 * scale), (0, 0, 1.12 * scale)),
        ("chest", "spine", (0, 0, 1.12 * scale), (0, 0, 1.38 * scale)),
        ("neck", "chest", (0, 0, 1.38 * scale), (0, 0, 1.46 * scale)),
        ("head", "neck", (0, 0, 1.46 * scale), (0, 0, 1.68 * scale)),
        ("upper_arm.L", "chest", (0.18 * scale, 0, 1.32 * scale), (0.45 * scale, 0, 1.32 * scale)),
        ("forearm.L", "upper_arm.L", (0.45 * scale, 0, 1.32 * scale), (0.72 * scale, 0, 1.32 * scale)),
        ("upper_arm.R", "chest", (-0.18 * scale, 0, 1.32 * scale), (-0.45 * scale, 0, 1.32 * scale)),
        ("forearm.R", "upper_arm.R", (-0.45 * scale, 0, 1.32 * scale), (-0.72 * scale, 0, 1.32 * scale)),
        ("thigh.L", "root", (0.11 * scale, 0, 0.82 * scale), (0.11 * scale, 0, 0.42 * scale)),
        ("shin.L", "thigh.L", (0.11 * scale, 0, 0.42 * scale), (0.11 * scale, 0, 0.02 * scale)),
        ("thigh.R", "root", (-0.11 * scale, 0, 0.82 * scale), (-0.11 * scale, 0, 0.42 * scale)),
        ("shin.R", "thigh.R", (-0.11 * scale, 0, 0.42 * scale), (-0.11 * scale, 0, 0.02 * scale)),
    ]

    eb = arm_data.edit_bones
    created = {}
    for bname, parent_name, head_pt, tail_pt in bones_spec:
        bone = eb.new(bname)
        bone.head = head_pt
        bone.tail = tail_pt
        if parent_name and parent_name in created:
            bone.parent = created[parent_name]
        created[bname] = bone

    bpy.ops.object.mode_set(mode="OBJECT")
    return rig_obj


def main() -> None:
    args = parse_blender_args()
    cfg = load_config(args.config)
    preset = get_preset(cfg, args.char_name)
    paths = resolve_paths(args.project_root, cfg, args.char_name)
    paths["char_dir"].mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.preferences.addon_enable(module="rigify")
    except Exception:
        pass

    mpfb_available = any("mpfb" in m.__name__.lower() for m in addon_utils.modules())
    char_coll = ensure_collection(f"CH_{args.char_name}")

    body_name = f"CH_{args.char_name}_Body"
    rig_name = f"CH_{args.char_name}_Rig"
    height_m = float(preset.get("height_m", 1.72))

    body_obj = _create_stylized_body_mesh(body_name, height_m)
    rig_obj = _create_humanoid_rig(rig_name, height_m)

    link_object_to_collection(body_obj, char_coll)
    link_object_to_collection(rig_obj, char_coll)

    # Parent body to rig with automatic weights
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    rig_obj.select_set(True)
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")

    # Apply transforms on body
    bpy.ops.object.select_all(action="DESELECT")
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Pose Mode smoke test
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.mode_set(mode="POSE")
    pose_bone = rig_obj.pose.bones.get("spine")
    pose_test_ok = pose_bone is not None
    if pose_bone is not None:
        pose_bone.rotation_euler = (0.15, 0.0, 0.0)
        bpy.context.view_layer.update()
        pose_bone.rotation_euler = (0.0, 0.0, 0.0)
    bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.wm.save_as_mainfile(filepath=str(paths["v01_base"]))

    write_report(
        args.report_json,
        {
            "phase": 1,
            "ok": pose_test_ok and paths["v01_base"].exists(),
            "char_name": args.char_name,
            "style_branch": "B_STYLIZED",
            "mpfb2_detected": mpfb_available,
            "height_m": height_m,
            "pose_mode_smoke_ok": pose_test_ok,
            "objects": [body_name, rig_name],
            "output_blend": str(paths["v01_base"]),
        },
    )


if __name__ == "__main__":
    main()
