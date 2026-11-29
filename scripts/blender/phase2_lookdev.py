"""Phase 2: Stylized Lookdev (Principled BSDF SSS, Eyes, Clumped Mesh Hair, Basic Outfit)."""

from __future__ import annotations

import sys
from pathlib import Path

import bmesh  # type: ignore
import bpy  # type: ignore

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


def _build_stylized_skin_material(name: str, skin_tone: list[float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = tuple(skin_tone)
    bsdf.inputs["Subsurface Weight"].default_value = 0.15
    bsdf.subsurface_method = "RANDOM_WALK"
    bsdf.inputs["Specular IOR Level"].default_value = 0.42

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.38, 0.38, 0.38, 1.0)
    ramp.color_ramp.elements[1].color = (0.52, 0.52, 0.52, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    return mat


def _build_simple_principled(name: str, color: list[float], roughness: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = tuple(color)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def _create_eyes(name: str, height_m: float, eye_color: list[float], coll: bpy.types.Collection) -> bpy.types.Object:
    scale = height_m / 1.72
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()
    for side in (-1.0, 1.0):
        ret = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.024 * scale)
        bmesh.ops.translate(bm, vec=(side * 0.045 * scale, -0.115 * scale, 1.58 * scale), verts=ret["verts"])
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    link_object_to_collection(obj, coll)
    obj.data.materials.append(_build_simple_principled(f"{name}_Cornea_Mat", eye_color, 0.08))
    return obj


def _create_clumped_hair(name: str, height_m: float, hair_color: list[float], coll: bpy.types.Collection) -> bpy.types.Object:
    scale = height_m / 1.72
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()
    cap = bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=0.145 * scale)
    bmesh.ops.scale(bm, vec=(1.02, 1.04, 0.72), verts=cap["verts"])
    bmesh.ops.translate(bm, vec=(0.0, 0.01 * scale, 1.63 * scale), verts=cap["verts"])
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    link_object_to_collection(obj, coll)
    obj.data.materials.append(_build_simple_principled(f"{name}_Mat", hair_color, 0.45))
    return obj


def _create_cloth(name: str, height_m: float, outfit_color: list[float], coll: bpy.types.Collection) -> bpy.types.Object:
    scale = height_m / 1.72
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.37 * scale, 0.23 * scale, 0.58 * scale), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.0, 0.0, 1.12 * scale), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    link_object_to_collection(obj, coll)
    obj.data.materials.append(_build_simple_principled(f"{name}_Mat", outfit_color, 0.68))
    return obj


def main() -> None:
    args = parse_blender_args()
    cfg = load_config(args.config)
    preset = get_preset(cfg, args.char_name)
    paths = resolve_paths(args.project_root, cfg, args.char_name)

    bpy.ops.wm.open_mainfile(filepath=str(paths["v01_base"]))
    char_coll = ensure_collection(f"CH_{args.char_name}")
    height_m = float(preset.get("height_m", 1.72))

    body_obj = bpy.data.objects[f"CH_{args.char_name}_Body"]
    rig_obj = bpy.data.objects[f"CH_{args.char_name}_Rig"]

    skin_mat = _build_stylized_skin_material(f"MAT_{args.char_name}_Skin", preset.get("skin_tone", [0.76, 0.56, 0.44, 1.0]))
    body_obj.data.materials.clear()
    body_obj.data.materials.append(skin_mat)

    eyes_obj = _create_eyes(f"CH_{args.char_name}_Eyes", height_m, preset.get("eye_color", [0.16, 0.10, 0.06, 1.0]), char_coll)
    hair_obj = _create_clumped_hair(f"CH_{args.char_name}_Hair", height_m, preset.get("hair_color", [0.06, 0.04, 0.03, 1.0]), char_coll)
    cloth_obj = _create_cloth(f"CH_{args.char_name}_Cloth", height_m, preset.get("outfit_color", [0.14, 0.22, 0.34, 1.0]), char_coll)

    # Parent eyes & hair to head bone; parent cloth to rig with auto weights
    for head_child in (eyes_obj, hair_obj):
        head_child.parent = rig_obj
        head_child.parent_type = "BONE"
        head_child.parent_bone = "head"

    bpy.ops.object.select_all(action="DESELECT")
    cloth_obj.select_set(True)
    rig_obj.select_set(True)
    bpy.context.view_layer.objects.active = rig_obj
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")

    bpy.ops.wm.save_as_mainfile(filepath=str(paths["v02_lookdev"]))

    tex_cfg = cfg.get("textures", {})
    write_report(
        args.report_json,
        {
            "phase": 2,
            "ok": paths["v02_lookdev"].exists(),
            "char_name": args.char_name,
            "hair_mode": preset.get("hair_mode", "mesh_clumped"),
            "max_texture_px": int(tex_cfg.get("max_main_px", 2048)),
            "max_secondary_texture_px": int(tex_cfg.get("max_secondary_px", 1024)),
            "objects": [body_obj.name, rig_obj.name, eyes_obj.name, hair_obj.name, cloth_obj.name],
            "output_blend": str(paths["v02_lookdev"]),
        },
    )


if __name__ == "__main__":
    main()
