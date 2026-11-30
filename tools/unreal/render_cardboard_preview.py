"""Render one visual-only two-box warehouse preview in Unreal Editor."""

from __future__ import annotations

import json
import math
import os
import sys
import traceback

import unreal


SCRIPT_PATH = os.path.abspath(__file__)
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(SCRIPT_PATH), "..", ".."))
DATASET_ROOT = os.path.join(REPO_ROOT, "datasets", "controlled_solid_smoke")
OUTPUT_ROOT = os.path.abspath(
    sys.argv[1]
    if len(sys.argv) > 1
    else os.path.join(REPO_ROOT, "artifacts", "cardboard_visual_preview")
)
STATUS_PATH = os.path.join(OUTPUT_ROOT, "_run_status.json")

CARDBOARD_MATERIAL = (
    "/Game/Fab/Set_of_Cardboard_Boxes/set_of_cardboard_boxes/"
    "Materials/Cardboard_Box_Mat.Cardboard_Box_Mat"
)
CARDBOARD_MESH = (
    "/Game/Fab/Cardboard_Package_Box/cardboard_box_fbx.cardboard_box_fbx"
)
WAREHOUSE_SHELF = (
    "/Game/Fab/Warehouse_Shelving_Unit/scene/StaticMeshes/scene.scene"
)
PALLET = (
    "/Game/Fab/Pallet_wooden_02v1/wooden_pallet2v1_fbx/"
    "StaticMeshes/wooden_pallet2v1_fbx.wooden_pallet2v1_fbx"
)
FLOOR_MATERIAL = (
    "/Game/Fab/Abandoned_Room_Interior/scene/Materials/Floor.Floor"
)
WALL_MATERIAL = (
    "/Game/Fab/Abandoned_Room_Interior/scene/Materials/WallPaint01.WallPaint01"
)


def write_json(path: str, value: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_status(state: str, **details: object) -> None:
    write_json(STATUS_PATH, {"state": state, **details})


def canonical_to_ue(vector: list[float]) -> list[float]:
    return [vector[0], -vector[1], vector[2]]


def canonical_position_to_ue(position_m: list[float]) -> list[float]:
    return [value * 100.0 for value in canonical_to_ue(position_m)]


def mat_mul(a, b):
    return [
        [sum(a[row][index] * b[index][column] for index in range(3)) for column in range(3)]
        for row in range(3)
    ]


def transpose(matrix):
    return [[matrix[column][row] for column in range(3)] for row in range(3)]


def rotation_xyz_deg(angles):
    roll, pitch, yaw = [math.radians(value) for value in angles]
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def canonical_rotation_to_ue_quat(rotation):
    change = [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]]
    m = mat_mul(mat_mul(change, rotation), transpose(change))
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * scale
        x = (m[2][1] - m[1][2]) / scale
        y = (m[0][2] - m[2][0]) / scale
        z = (m[1][0] - m[0][1]) / scale
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        scale = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0
        w = (m[2][1] - m[1][2]) / scale
        x = 0.25 * scale
        y = (m[0][1] + m[1][0]) / scale
        z = (m[0][2] + m[2][0]) / scale
    elif m[1][1] > m[2][2]:
        scale = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0
        w = (m[0][2] - m[2][0]) / scale
        x = (m[0][1] + m[1][0]) / scale
        y = 0.25 * scale
        z = (m[1][2] + m[2][1]) / scale
    else:
        scale = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0
        w = (m[1][0] - m[0][1]) / scale
        x = (m[0][2] + m[2][0]) / scale
        y = (m[1][2] + m[2][1]) / scale
        z = 0.25 * scale
    return unreal.Quat(x, y, z, w)


def spawn_mesh(
    mesh_path: str,
    location_m: list[float],
    scale: list[float],
    rotation: unreal.Quat,
    material=None,
    label="",
):
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(*canonical_position_to_ue(location_m)),
        unreal.MathLibrary.quat_rotator(rotation),
    )
    actor.set_actor_label(label)
    actor.set_actor_scale3d(unreal.Vector(*scale))
    component = actor.static_mesh_component
    component.set_static_mesh(unreal.load_asset(mesh_path))
    if material is not None:
        component.set_material(0, material)
    return actor


def main() -> None:
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    write_status("starting")
    latest_path = os.path.join(DATASET_ROOT, "latest_run.json")
    with open(latest_path, "r", encoding="utf-8") as handle:
        latest = json.load(handle)
    source_run = os.path.join(DATASET_ROOT, latest["run_dir"])
    scene_dir = os.path.join(source_run, "scenes", "two_box_assembly")
    with open(os.path.join(scene_dir, "cameras.json"), "r", encoding="utf-8") as handle:
        cameras = json.load(handle)
    with open(os.path.join(scene_dir, "objects.json"), "r", encoding="utf-8") as handle:
        objects = json.load(handle)

    level_subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not level_subsystem.new_level(f"/Temp/WarehouseVisual_{os.getpid()}"):
        raise RuntimeError("Could not create transient visual-preview level")
    world = unreal.EditorLevelLibrary.get_editor_world()
    for command in (
        "r.AntiAliasingMethod 2",
        "r.DefaultFeature.AutoExposure 1",
        "r.MotionBlurQuality 0",
        "r.ScreenPercentage 100",
    ):
        unreal.SystemLibrary.execute_console_command(world, command)

    cube = "/Engine/BasicShapes/Cube.Cube"
    cardboard = unreal.load_asset(CARDBOARD_MATERIAL)
    cardboard_mesh = unreal.load_asset(CARDBOARD_MESH)
    floor_material = unreal.load_asset(FLOOR_MATERIAL)
    wall_material = unreal.load_asset(WALL_MATERIAL)
    if cardboard is None or cardboard_mesh is None:
        raise RuntimeError("Cardboard package mesh/material failed to load")
    if floor_material is None:
        floor_material = unreal.load_asset(
            "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"
        )
    if wall_material is None:
        wall_material = floor_material

    identity = unreal.Quat(0.0, 0.0, 0.0, 1.0)
    spawn_mesh(cube, [0.0, 0.0, -0.05], [8.0, 8.0, 0.10], identity, floor_material, "VISUAL_FLOOR")
    spawn_mesh(cube, [0.0, 3.0, 1.5], [8.0, 0.10, 3.0], identity, wall_material, "VISUAL_BACK_WALL")
    spawn_mesh(cube, [3.0, 0.0, 1.5], [0.10, 6.0, 3.0], identity, wall_material, "VISUAL_RIGHT_WALL")
    spawn_mesh(cube, [-3.0, 0.0, 1.5], [0.10, 6.0, 3.0], identity, wall_material, "VISUAL_LEFT_WALL")
    spawn_mesh(cube, [0.0, -3.0, 1.5], [8.0, 0.10, 3.0], identity, wall_material, "VISUAL_FRONT_WALL")

    for obj in objects["objects"]:
        bounds = cardboard_mesh.get_bounding_box()
        asset_size_cm = [
            bounds.max.x - bounds.min.x,
            bounds.max.y - bounds.min.y,
            bounds.max.z - bounds.min.z,
        ]
        scale = [
            obj["dimensions_m"][index] * 100.0 / asset_size_cm[index]
            for index in range(3)
        ]
        quat = canonical_rotation_to_ue_quat(
            rotation_xyz_deg(obj["rotation_deg_xyz"])
        )
        local_center = unreal.Vector(
            (bounds.min.x + bounds.max.x) * 0.5 * scale[0],
            (bounds.min.y + bounds.max.y) * 0.5 * scale[1],
            (bounds.min.z + bounds.max.z) * 0.5 * scale[2],
        )
        rotated_offset = unreal.MathLibrary.quat_rotate_vector(quat, local_center)
        requested_center = unreal.Vector(
            *canonical_position_to_ue(obj["position_m"])
        )
        location = requested_center - rotated_offset
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.StaticMeshActor,
            location,
            unreal.MathLibrary.quat_rotator(quat),
        )
        actor.set_actor_label(obj["object_id"])
        actor.set_actor_scale3d(unreal.Vector(*scale))
        component = actor.static_mesh_component
        component.set_static_mesh(cardboard_mesh)
        component.set_material(0, cardboard)

    shelf_mesh = unreal.load_asset(WAREHOUSE_SHELF)
    pallet_mesh = unreal.load_asset(PALLET)
    if shelf_mesh:
        for x, y, yaw in ((-2.1, 2.45, 0.0), (2.25, 2.45, 0.0)):
            actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(*canonical_position_to_ue([x, y, 0.0])),
                unreal.Rotator(0.0, 0.0, yaw),
            )
            actor.static_mesh_component.set_static_mesh(shelf_mesh)
            actor.set_actor_scale3d(unreal.Vector(0.015, 0.015, 0.015))
            actor.set_actor_label("VISUAL_SHELF")
    if pallet_mesh:
        for x, y, yaw in ((-1.7, 1.95, 15.0), (1.75, 1.95, -10.0)):
            actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(*canonical_position_to_ue([x, y, 0.05])),
                unreal.Rotator(0.0, 0.0, yaw),
            )
            actor.static_mesh_component.set_static_mesh(pallet_mesh)
            actor.set_actor_scale3d(unreal.Vector(1.0, 1.0, 1.0))
            actor.set_actor_label("VISUAL_PALLET")

    sun = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.DirectionalLight,
        unreal.Vector(0.0, 0.0, 350.0),
        unreal.Rotator(0.0, -48.0, 35.0),
    )
    sun.light_component.set_intensity(3.5)
    sun.set_actor_label("VISUAL_KEY_LIGHT")
    fill = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.DirectionalLight,
        unreal.Vector(0.0, 0.0, 250.0),
        unreal.Rotator(0.0, -25.0, -135.0),
    )
    fill.light_component.set_intensity(0.8)
    fill.set_actor_label("VISUAL_FILL_LIGHT")
    sky = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkyLight,
        unreal.Vector(0.0, 0.0, 300.0),
        unreal.Rotator(0.0, 0.0, 0.0),
    )
    sky.light_component.set_intensity(0.25)
    sky.set_actor_label("VISUAL_SKY_LIGHT")
    sky.light_component.set_real_time_capture(True)
    sky.light_component.recapture_sky()

    for index, location in enumerate(
        ((-1.8, -1.4, 2.35), (1.8, -1.4, 2.35), (0.0, 1.7, 2.35))
    ):
        point = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.PointLight,
            unreal.Vector(*canonical_position_to_ue(location)),
            unreal.Rotator(0.0, 0.0, 0.0),
        )
        point.light_component.set_intensity(120.0)
        point.light_component.set_attenuation_radius(900.0)
        point.light_component.set_cast_shadows(False)
        point.set_actor_label(f"VISUAL_FILL_{index}")

    target_dir = os.path.join(OUTPUT_ROOT, "renders")
    os.makedirs(target_dir, exist_ok=True)
    selected = [cameras["cameras"][index] for index in (0, 2, 4, 6)]
    captures = []
    for camera in selected:
        location = canonical_position_to_ue(camera["position_m"])
        target = canonical_position_to_ue(camera["target_m"])
        rotation = unreal.MathLibrary.find_look_at_rotation(
            unreal.Vector(*location), unreal.Vector(*target)
        )
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.SceneCapture2D,
            unreal.Vector(*location),
            rotation,
        )
        actor.set_actor_label(f"VISUAL_CAPTURE_{camera['camera_id']}")
        capture = actor.capture_component2d
        capture.texture_target = unreal.RenderingLibrary.create_render_target2d(
            world,
            cameras["resolution"][0],
            cameras["resolution"][1],
            unreal.TextureRenderTargetFormat.RTF_RGBA8,
            unreal.LinearColor(0.08, 0.08, 0.08, 1.0),
        )
        capture.capture_source = unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR
        capture.fov_angle = cameras["capture_protocol"]["horizontal_fov_deg"]
        capture.capture_scene()
        captures.append((actor, camera["camera_id"]))

    write_status(
        "rendering",
        source_run=str(source_run),
        material=CARDBOARD_MATERIAL,
        shelves=WAREHOUSE_SHELF,
        pallets=PALLET,
        cameras=[camera["camera_id"] for camera in selected],
    )

    frame = 0
    callback = None

    def finish(delta_seconds):
        nonlocal frame
        frame += 1
        if frame < 45:
            return
        unreal.unregister_slate_post_tick_callback(callback)
        for actor, camera_id in captures:
            unreal.RenderingLibrary.export_render_target(
                world,
                actor.capture_component2d.texture_target,
                target_dir + os.sep,
                f"{camera_id}.png",
            )
        write_status("complete", frames=frame, renders=target_dir)
        unreal.SystemLibrary.quit_editor()

    callback = unreal.register_slate_post_tick_callback(finish)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        write_status("error", error=repr(error), traceback=traceback.format_exc())
        unreal.log_error(f"Cardboard preview failed: {error}")
        unreal.SystemLibrary.quit_editor()
        raise
