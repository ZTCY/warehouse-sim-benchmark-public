"""Generate the controlled solid-box smoke benchmark from Unreal Editor.

This file is executed inside Unreal's Python environment, normally through the
local Python Remote Execution channel. It creates a transient benchmark level,
renders calibrated RGB/depth/instance-stencil passes, and writes the Unreal-side
metadata consumed by ``tools/finalize_smoke_dataset.py``.
"""

from __future__ import annotations

import array
import json
import math
import os
import sys
import traceback
import uuid

import unreal


SCRIPT_PATH = os.path.abspath(__file__)
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(SCRIPT_PATH), "..", ".."))
CONFIG_PATH = os.path.join(REPO_ROOT, "configs", "smoke_scenes.json")
OUTPUT_ROOT = os.path.abspath(
    sys.argv[1]
    if len(sys.argv) > 1
    else os.environ.get("WAREHOUSE_DATASET_OUTPUT", "")
)
STATUS_PATH = os.path.join(OUTPUT_ROOT, "_run_status.json")

MASK_PALETTE = [
    [0.95, 0.08, 0.05],
    [0.06, 0.45, 0.95],
    [0.08, 0.90, 0.22],
    [0.95, 0.78, 0.04],
    [0.82, 0.08, 0.88],
    [0.04, 0.90, 0.86],
    [0.96, 0.38, 0.04],
    [0.42, 0.16, 0.92],
    [0.56, 0.92, 0.04],
    [0.90, 0.10, 0.48],
    [0.18, 0.72, 0.54],
    [0.62, 0.40, 0.12],
    [0.32, 0.32, 0.98],
    [0.98, 0.58, 0.68],
    [0.20, 0.30, 0.12],
    [0.68, 0.68, 0.04],
]
ENVIRONMENT_COLOR = [0.025, 0.025, 0.025]


def write_json(path: str, value: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_status(state: str, **details: object) -> None:
    write_json(STATUS_PATH, {"state": state, **details})


def mat_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [
        [sum(a[row][index] * b[index][column] for index in range(3)) for column in range(3)]
        for row in range(3)
    ]


def mat_vec(matrix: list[list[float]], vector: list[float]) -> list[float]:
    return [sum(matrix[row][index] * vector[index] for index in range(3)) for row in range(3)]


def transpose(matrix: list[list[float]]) -> list[list[float]]:
    return [[matrix[column][row] for column in range(3)] for row in range(3)]


def add(left: list[float], right: list[float]) -> list[float]:
    return [left[index] + right[index] for index in range(3)]


def sub(left: list[float], right: list[float]) -> list[float]:
    return [left[index] - right[index] for index in range(3)]


def mul(vector: list[float], scalar: float) -> list[float]:
    return [value * scalar for value in vector]


def dot(left: list[float], right: list[float]) -> float:
    return sum(left[index] * right[index] for index in range(3))


def cross(left: list[float], right: list[float]) -> list[float]:
    return [
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    ]


def normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(dot(vector, vector))
    if length <= 1e-12:
        raise ValueError("Cannot normalize a zero vector")
    return mul(vector, 1.0 / length)


def rotation_xyz_deg(angles: list[float]) -> list[list[float]]:
    """Return Rz(yaw) * Ry(pitch) * Rx(roll) in the benchmark frame."""
    roll, pitch, yaw = [math.radians(value) for value in angles]
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def canonical_to_ue(vector: list[float]) -> list[float]:
    return [vector[0], -vector[1], vector[2]]


def canonical_position_to_ue(position_m: list[float]) -> list[float]:
    return [value * 100.0 for value in canonical_to_ue(position_m)]


def ue_to_canonical(vector: list[float]) -> list[float]:
    return [vector[0], -vector[1], vector[2]]


def canonical_rotation_to_ue_quat(rotation: list[list[float]]) -> unreal.Quat:
    # Proper left-handed UE -> right-handed canonical handedness conversion.
    change = [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]]
    ue_rotation = mat_mul(mat_mul(change, rotation), transpose(change))
    m = ue_rotation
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


def object_corners_world(obj: dict, transform_only: bool = False) -> list[list[float]]:
    dimensions = obj["dimensions_m"]
    half = [value * 0.5 for value in dimensions]
    rotation = rotation_xyz_deg(obj["rotation_deg_xyz"])
    center = obj["position_m"]
    corners = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                local = [sx * half[0], sy * half[1], sz * half[2]]
                corners.append(add(mat_vec(rotation, local), center))
    return corners


def look_at_extrinsics(position: list[float], target: list[float]) -> list[list[float]]:
    forward = normalize(sub(target, position))
    right = normalize(cross(forward, [0.0, 0.0, 1.0]))
    down = cross(forward, right)
    rotation = [right, down, forward]
    translation = [-dot(row, position) for row in rotation]
    return [
        [rotation[0][0], rotation[0][1], rotation[0][2], translation[0]],
        [rotation[1][0], rotation[1][1], rotation[1][2], translation[1]],
        [rotation[2][0], rotation[2][1], rotation[2][2], translation[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def make_cameras(scene: dict, capture_config: dict) -> tuple[list[dict], dict]:
    corners = [corner for obj in scene["objects"] for corner in object_corners_world(obj)]
    minimum = [min(corner[index] for corner in corners) for index in range(3)]
    maximum = [max(corner[index] for corner in corners) for index in range(3)]
    center = [(minimum[index] + maximum[index]) * 0.5 for index in range(3)]
    radius = max(math.dist(corner, center) for corner in corners)

    width = capture_config["width"]
    height = capture_config["height"]
    horizontal_fov = math.radians(capture_config["horizontal_fov_deg"])
    vertical_fov = 2.0 * math.atan(math.tan(horizontal_fov * 0.5) * height / width)
    limiting_fov = min(horizontal_fov, vertical_fov)
    distance = (
        radius
        / math.sin(limiting_fov * 0.5)
        * capture_config["closeup_margin"]
    )
    arc_extent = math.radians(capture_config["arc_extent_deg"])
    elevation = math.radians(capture_config["elevation_deg"])
    view_count = capture_config["views_per_scene"]
    fx = width * 0.5 / math.tan(horizontal_fov * 0.5)
    fy = height * 0.5 / math.tan(vertical_fov * 0.5)
    intrinsic = [
        [fx, 0.0, width * 0.5],
        [0.0, fy, height * 0.5],
        [0.0, 0.0, 1.0],
    ]
    cameras = []
    for index in range(view_count):
        fraction = index / (view_count - 1)
        # Keep the arc in the front quadrant and avoid crossing the yaw +/-180
        # discontinuity that SceneCapture exhibits across discrete actor spawns.
        azimuth = -arc_extent + arc_extent * fraction
        horizontal_distance = distance * math.cos(elevation)
        position = [
            center[0] + horizontal_distance * math.sin(azimuth),
            center[1] - horizontal_distance * math.cos(azimuth),
            center[2] + distance * math.sin(elevation),
        ]
        extrinsic = look_at_extrinsics(position, center)
        cameras.append(
            {
                "camera_id": f"cam_{index:03d}",
                "position_m": position,
                "target_m": center,
                "azimuth_deg": math.degrees(azimuth),
                "elevation_deg": math.degrees(elevation),
                "distance_m": distance,
                "intrinsics": intrinsic,
                "extrinsics_world_to_camera": extrinsic,
            }
        )
    return cameras, {
        "center_m": center,
        "bounds_min_m": minimum,
        "bounds_max_m": maximum,
        "bounding_radius_m": radius,
        "vertical_fov_deg": math.degrees(vertical_fov),
    }


def configure_engine(world: unreal.World) -> None:
    commands = (
        "r.CustomDepth 3",
        "r.AntiAliasingMethod 0",
        "r.TemporalAA.Upsampling 0",
        "r.DefaultFeature.AutoExposure 0",
        "r.EyeAdaptationQuality 0",
        "r.MotionBlurQuality 0",
        "r.BloomQuality 0",
        "r.LensFlareQuality 0",
        "r.DepthOfFieldQuality 0",
        "r.Tonemapper.Quality 0",
        "r.ScreenPercentage 100",
    )
    for command in commands:
        unreal.SystemLibrary.execute_console_command(world, command)


def create_unlit_color_material(
    run_id: str,
    suffix: str,
    color: list[float],
) -> unreal.Material:
    asset_name = f"M_SmokeMask_{suffix}_{run_id}"
    material = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        asset_name,
        "/Game/BenchmarkGenerated",
        unreal.Material,
        unreal.MaterialFactoryNew(),
    )
    if material is None:
        raise RuntimeError(f"Could not create transient material {asset_name}")
    material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    expression = unreal.MaterialEditingLibrary.create_material_expression(
        material,
        unreal.MaterialExpressionConstant3Vector,
        -320,
        0,
    )
    expression.set_editor_property(
        "constant", unreal.LinearColor(color[0], color[1], color[2], 1.0)
    )
    if not unreal.MaterialEditingLibrary.connect_material_property(
        expression,
        "",
        unreal.MaterialProperty.MP_EMISSIVE_COLOR,
    ):
        raise RuntimeError(f"Could not connect emissive color for {asset_name}")
    unreal.MaterialEditingLibrary.recompile_material(material)
    return material


def spawn_mesh_actor(
    mesh: unreal.StaticMesh,
    material: unreal.MaterialInterface,
    location: list[float],
    rotation_quat: unreal.Quat,
    scale: list[float],
    label: str,
) -> unreal.StaticMeshActor:
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(*canonical_position_to_ue(location)),
        unreal.MathLibrary.quat_rotator(rotation_quat),
    )
    actor.set_actor_label(label)
    actor.set_actor_scale3d(unreal.Vector(*scale))
    component = actor.static_mesh_component
    component.set_static_mesh(mesh)
    component.set_material(0, material)
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    return actor


def destroy_actors(actors: list[unreal.Actor]) -> None:
    for actor in reversed(actors):
        if actor and unreal.SystemLibrary.is_valid(actor):
            unreal.EditorLevelLibrary.destroy_actor(actor)


def configure_capture(
    actor: unreal.SceneCapture2D,
    target: unreal.TextureRenderTarget2D,
    source: unreal.SceneCaptureSource,
    width: int,
    height: int,
    fov: float,
) -> None:
    component = actor.capture_component2d
    component.texture_target = target
    component.capture_source = source
    component.fov_angle = fov
    component.primitive_render_mode = (
        unreal.SceneCapturePrimitiveRenderMode.PRM_RENDER_SCENE_PRIMITIVES
    )
    component.max_view_distance_override = 10000.0
    component.capture_scene()


def write_float32(
    path: str,
    values: list[unreal.LinearColor],
    width: int,
    height: int,
    channels: int,
) -> None:
    if values is None or len(values) != width * height:
        raise RuntimeError(f"Unexpected render-target readback size for {path}")
    samples = array.array("f")
    if channels == 1:
        samples.extend(value.r for value in values)
    elif channels == 3:
        for value in values:
            samples.extend((value.r, value.g, value.b))
    else:
        raise ValueError(f"Unsupported channel count: {channels}")
    with open(path, "wb") as handle:
        samples.tofile(handle)


def run() -> None:
    if not OUTPUT_ROOT:
        raise RuntimeError("Missing output directory argument")
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    write_status("starting", engine_version=unreal.SystemLibrary.get_engine_version())

    with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    capture_config = config["capture"]
    width = capture_config["width"]
    height = capture_config["height"]

    run_id = os.path.basename(OUTPUT_ROOT) or uuid.uuid4().hex[:12]
    level_subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    temporary_level = f"/Temp/WarehouseSmoke_{run_id}_{os.getpid()}"
    if not level_subsystem.new_level(temporary_level):
        raise RuntimeError(f"Could not create transient level: {temporary_level}")
    world = unreal.EditorLevelLibrary.get_editor_world()
    configure_engine(world)

    cube_mesh = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
    if cube_mesh is None:
        raise RuntimeError("Required engine primitive assets are unavailable")

    environment_material = create_unlit_color_material(
        run_id, "environment", ENVIRONMENT_COLOR
    )
    max_objects = max(len(scene["objects"]) for scene in config["scenes"])
    mask_materials = [
        create_unlit_color_material(run_id, f"id_{index + 1}", color)
        for index, color in enumerate(MASK_PALETTE[:max_objects])
    ]
    render_library = unreal.RenderingLibrary
    color_target = render_library.create_render_target2d(
        world,
        width,
        height,
        unreal.TextureRenderTargetFormat.RTF_RGBA8,
        unreal.LinearColor(0.0, 0.0, 0.0, 1.0),
    )
    depth_target = render_library.create_render_target2d(
        world,
        width,
        height,
        unreal.TextureRenderTargetFormat.RTF_RGBA16F,
        unreal.LinearColor(0.0, 0.0, 0.0, 0.0),
    )
    mask_target = render_library.create_render_target2d(
        world,
        width,
        height,
        unreal.TextureRenderTargetFormat.RTF_RGBA16F,
        unreal.LinearColor(0.0, 0.0, 0.0, 1.0),
    )

    state = {
        "config": config,
        "scene_index": 0,
        "view_index": 0,
        "frame_waits": 0,
        "current_scene": None,
        "scene_metadata": [],
        "object_actors": [],
        "environment_actors": [],
        "cube_mesh": cube_mesh,
        "floor_mesh": cube_mesh,
        "environment_material": environment_material,
        "mask_materials": mask_materials,
        "captures": [],
        "color_target": color_target,
        "depth_target": depth_target,
        "mask_target": mask_target,
        "world": world,
        "callback": None,
        "created_materials": [environment_material, *mask_materials],
    }

    def setup_scene() -> None:
        scene = config["scenes"][state["scene_index"]]
        state["current_scene"] = scene
        state["view_index"] = 0
        state["frame_waits"] = 0
        destroy_actors(state["object_actors"])
        destroy_actors(state["environment_actors"])
        destroy_actors(state["captures"])
        state["object_actors"] = []
        state["environment_actors"] = []
        state["captures"] = []

        floor = spawn_mesh_actor(
            cube_mesh,
            environment_material,
            [0.0, 0.0, -0.05],
            unreal.Quat(0.0, 0.0, 0.0, 1.0),
            [8.0, 8.0, 0.1],
            "BENCH_STAGE_FLOOR",
        )
        state["environment_actors"].append(floor)

        for object_index, obj in enumerate(scene["objects"]):
            actor = spawn_mesh_actor(
                cube_mesh,
                mask_materials[object_index],
                obj["position_m"],
                canonical_rotation_to_ue_quat(rotation_xyz_deg(obj["rotation_deg_xyz"])),
                obj["dimensions_m"],
                obj["object_id"],
            )
            state["object_actors"].append(actor)

        cameras, geometry = make_cameras(scene, capture_config)
        state["scene_metadata"].append(
            {
                **scene,
                "split": config["split"],
                "geometry": geometry,
                "cameras": cameras,
                "scene_root_ue": temporary_level,
                "mask_palette": MASK_PALETTE[: len(scene["objects"])],
                "environment_linear_rgb": ENVIRONMENT_COLOR,
            }
        )
        start_view()

    def set_camera(camera: dict) -> None:
        location_ue = canonical_position_to_ue(camera["position_m"])
        target_ue = canonical_position_to_ue(camera["target_m"])
        rotation = unreal.MathLibrary.find_look_at_rotation(
            unreal.Vector(*location_ue),
            unreal.Vector(*target_ue),
        )
        destroy_actors(state["captures"])
        state["captures"] = []
        for source, target in (
            (unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR, color_target),
            (unreal.SceneCaptureSource.SCS_SCENE_DEPTH, depth_target),
            (unreal.SceneCaptureSource.SCS_SCENE_COLOR_HDR, mask_target),
        ):
            capture_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.SceneCapture2D,
                unreal.Vector(*location_ue),
                rotation,
            )
            capture_actor.set_actor_location(unreal.Vector(*location_ue), False, True)
            capture_actor.set_actor_rotation(rotation, False)
            capture_component = capture_actor.capture_component2d
            capture_component.set_world_location(
                unreal.Vector(*location_ue), False, True
            )
            capture_component.set_world_rotation(rotation, False, False)
            capture_actor.set_actor_label(
                f"BENCH_CAPTURE_{state['view_index']}_{len(state['captures'])}"
            )
            configure_capture(
                capture_actor,
                target,
                source,
                width,
                height,
                capture_config["horizontal_fov_deg"],
            )
            state["captures"].append(capture_actor)

    def start_view() -> None:
        scene = state["current_scene"]
        camera = state["scene_metadata"][-1]["cameras"][state["view_index"]]
        set_camera(camera)
        state["frame_waits"] = 15 if state["view_index"] == 0 else 5

    def export_view() -> None:
        scene = state["current_scene"]
        metadata = state["scene_metadata"][-1]
        camera = metadata["cameras"][state["view_index"]]
        scene_dir = os.path.join(OUTPUT_ROOT, "scenes", scene["scene_id"])
        image_dir = os.path.join(scene_dir, "images")
        depth_dir = os.path.join(scene_dir, "depth")
        mask_dir = os.path.join(scene_dir, "_mask_raw")
        for directory in (image_dir, depth_dir, mask_dir):
            os.makedirs(directory, exist_ok=True)
        camera_name = camera["camera_id"]
        render_library.export_render_target(
            world, color_target, image_dir + os.sep, f"{camera_name}.png"
        )
        render_library.export_render_target(
            world, depth_target, depth_dir + os.sep, f"{camera_name}.exr"
        )
        mask_values = render_library.read_render_target_raw(world, mask_target)
        write_float32(
            os.path.join(mask_dir, f"{camera_name}.bin"),
            mask_values,
            width,
            height,
            3,
        )

        actor_rotation = state["captures"][0].get_actor_rotation()
        component_rotation = state["captures"][0].capture_component2d.get_world_rotation()
        ue_location = state["captures"][0].get_actor_location()
        camera["ue_actor_location_cm"] = [ue_location.x, ue_location.y, ue_location.z]
        camera["ue_actor_rotation_deg"] = [
            actor_rotation.pitch,
            actor_rotation.yaw,
            actor_rotation.roll,
        ]
        camera["ue_component_rotation_deg"] = [
            component_rotation.pitch,
            component_rotation.yaw,
            component_rotation.roll,
        ]
        forward = actor_rotation.get_forward_vector()
        right = actor_rotation.get_right_vector()
        up = actor_rotation.get_up_vector()
        forward_canonical = ue_to_canonical([forward.x, forward.y, forward.z])
        right_canonical = ue_to_canonical([right.x, right.y, right.z])
        up_canonical = ue_to_canonical([up.x, up.y, up.z])
        camera["ue_forward_canonical"] = forward_canonical
        camera["ue_right_canonical"] = right_canonical
        camera["ue_up_canonical"] = up_canonical
        camera_position = ue_to_canonical(
            [ue_location.x * 0.01, ue_location.y * 0.01, ue_location.z * 0.01]
        )
        opencv_rotation = [right_canonical, mul(up_canonical, -1.0), forward_canonical]
        opencv_translation = [
            -dot(row, camera_position) for row in opencv_rotation
        ]
        camera["extrinsics_world_to_camera"] = [
            [opencv_rotation[0][0], opencv_rotation[0][1], opencv_rotation[0][2], opencv_translation[0]],
            [opencv_rotation[1][0], opencv_rotation[1][1], opencv_rotation[1][2], opencv_translation[1]],
            [opencv_rotation[2][0], opencv_rotation[2][1], opencv_rotation[2][2], opencv_translation[2]],
            [0.0, 0.0, 0.0, 1.0],
        ]
        camera["image_path"] = f"images/{camera_name}.png"
        camera["depth_path"] = f"depth/{camera_name}.exr"
        camera["mask_raw_path"] = f"_mask_raw/{camera_name}.bin"

    def finish() -> None:
        final_metadata = []
        for metadata in state["scene_metadata"]:
            objects = []
            for stencil_value, obj in enumerate(metadata["objects"], start=1):
                objects.append(
                    {
                        **obj,
                        "instance_id": stencil_value,
                        "source_asset": "source-placeholder:UE5.7/Engine/BasicShapes/Cube",
                        "source_license": "private/internal engine primitive; no Fab asset",
                        "hollow": False,
                        "occupancy": "solid cuboid",
                        "dimensions_unit": "m",
                        "volume_m3": math.prod(obj["dimensions_m"]),
                        "volume_method": "exact cuboid product",
                        "gt_mesh_path": f"meshes/{obj['object_id']}.obj",
                        "occupancy_path": f"occupancy/{obj['object_id']}.npz",
                    }
                )
            metadata["objects"] = objects
            final_metadata.append(metadata)
        write_json(os.path.join(OUTPUT_ROOT, "_unreal_scenes.json"), final_metadata)
        write_status(
            "unreal_export_complete",
            engine_version=unreal.SystemLibrary.get_engine_version(),
            scenes=len(final_metadata),
        )
        for material in state["created_materials"]:
            try:
                unreal.EditorAssetLibrary.delete_asset(material.get_path_name())
            except Exception:
                pass
        destroy_actors(state["captures"])
        unreal.unregister_slate_post_tick_callback(state["callback"])
        unreal.SystemLibrary.quit_editor()

    def tick(delta_seconds: float) -> None:
        try:
            state["frame_waits"] -= 1
            if state["frame_waits"] > 0:
                return
            export_view()
            state["view_index"] += 1
            if state["view_index"] < capture_config["views_per_scene"]:
                start_view()
                return
            state["scene_index"] += 1
            if state["scene_index"] < len(config["scenes"]):
                setup_scene()
                return
            finish()
        except Exception as error:
            write_status(
                "error",
                error=repr(error),
                traceback=traceback.format_exc(),
                scene_index=state["scene_index"],
                view_index=state["view_index"],
            )
            unreal.log_error(f"Warehouse smoke export failed: {error}")
            if state["callback"] is not None:
                unreal.unregister_slate_post_tick_callback(state["callback"])
            unreal.SystemLibrary.quit_editor()

    state["callback"] = unreal.register_slate_post_tick_callback(tick)
    setup_scene()
    write_status(
        "running",
        engine_version=unreal.SystemLibrary.get_engine_version(),
        output_root=OUTPUT_ROOT,
    )


if __name__ == "__main__":
    try:
        run()
    except Exception as error:
        if OUTPUT_ROOT:
            write_status("error", error=repr(error), traceback=traceback.format_exc())
        unreal.log_error(f"Warehouse smoke export setup failed: {error}")
        unreal.SystemLibrary.quit_editor()
        raise
