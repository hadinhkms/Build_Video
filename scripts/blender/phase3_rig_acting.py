"""Phase 3: Preserve Volume, Mask Modifier anti-clipping, 120f ROM animation, Pose & Viseme keys."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy  # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import load_config, parse_blender_args, resolve_paths, write_report  # noqa: E402

POSE_AND_VISEME_KEYS = (
    "Neutral",
    "Happy",
    "Sad",
    "Angry",
    "Surprised",
    "Thinking",
    "A",
    "E",
    "I",
    "O",
    "U",
    "MBP",
)


def main() -> None:
    args = parse_blender_args()
    cfg = load_config(args.config)
    paths = resolve_paths(args.project_root, cfg, args.char_name)

    bpy.ops.wm.open_mainfile(filepath=str(paths["v02_lookdev"]))
    scene = bpy.context.scene
    total_frames = int(cfg.get("render", {}).get("turntable_frames", 120))
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = int(cfg.get("render", {}).get("fps", 24))

    rig_obj = bpy.data.objects[f"CH_{args.char_name}_Rig"]
    body_obj = bpy.data.objects[f"CH_{args.char_name}_Body"]
    cloth_obj = bpy.data.objects[f"CH_{args.char_name}_Cloth"]

    # 1. Enable Preserve Volume on all Armature modifiers
    preserve_volume_count = 0
    for obj in (body_obj, cloth_obj):
        for mod in obj.modifiers:
            if mod.type == "ARMATURE":
                mod.use_deform_preserve_volume = True
                preserve_volume_count += 1

    # 2. Add Mask Modifier on body under cloth to prevent clipping
    vg_under = body_obj.vertex_groups.get("under_cloth") or body_obj.vertex_groups.new(name="under_cloth")
    torso_verts = [v.index for v in body_obj.data.vertices if 0.85 <= v.co.z <= 1.38 and abs(v.co.x) <= 0.19]
    if torso_verts:
        vg_under.add(torso_verts, 1.0, "REPLACE")
    mask_mod = body_obj.modifiers.get("Mask_UnderCloth") or body_obj.modifiers.new(name="Mask_UnderCloth", type="MASK")
    mask_mod.vertex_group = vg_under.name
    mask_mod.invert_vertex_group = True

    # 3. Facial Expression & Viseme Shape Keys
    if body_obj.data.shape_keys is None:
        body_obj.shape_key_add(name="Basis", from_mix=False)
    for key_name in POSE_AND_VISEME_KEYS:
        if key_name not in body_obj.data.shape_keys.key_blocks:
            sk = body_obj.shape_key_add(name=key_name, from_mix=False)
            sk.value = 0.0

    # 4. 120-frame ROM / Calisthenics keyframes + timeline markers
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.mode_set(mode="POSE")
    keyframes = [
        (1, "spine", (0.0, 0.0, 0.0)),
        (30, "spine", (0.18, 0.0, 0.12)),
        (60, "spine", (-0.12, 0.0, -0.12)),
        (90, "upper_arm.L", (0.0, math.radians(45), 0.0)),
        (120, "spine", (0.0, 0.0, 0.0)),
    ]
    for frame, bone_name, euler in keyframes:
        pb = rig_obj.pose.bones.get(bone_name)
        if pb:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = euler
            pb.keyframe_insert(data_path="rotation_euler", frame=frame)
    bpy.ops.object.mode_set(mode="OBJECT")

    for idx, marker_name in enumerate(POSE_AND_VISEME_KEYS):
        frame_pos = 1 + idx * max(1, total_frames // len(POSE_AND_VISEME_KEYS))
        scene.timeline_markers.new(name=marker_name, frame=min(total_frames, frame_pos))

    bpy.ops.wm.save_as_mainfile(filepath=str(paths["v03_rigged"]))

    write_report(
        args.report_json,
        {
            "phase": 3,
            "ok": paths["v03_rigged"].exists(),
            "char_name": args.char_name,
            "frame_count": total_frames,
            "preserve_volume_modifiers": preserve_volume_count,
            "mask_modifier_present": "Mask_UnderCloth" in body_obj.modifiers,
            "shape_keys": [kb.name for kb in body_obj.data.shape_keys.key_blocks],
            "output_blend": str(paths["v03_rigged"]),
        },
    )


if __name__ == "__main__":
    main()
