"""Export one warehouse_visual_v1 scene from Unreal Editor.

Target geometry is always an engine Cube primitive scaled exactly to the
configured metric dimensions. Cardboard is appearance only. ArUco markers are
independent scene actors and are excluded from the target mask pass.
"""

from __future__ import annotations

import array
import json
import math
import os
import sys
import traceback

import unreal


SCRIPT_PATH = os.path.abspath(__file__)
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(SCRIPT_PATH), "..", ".."))
CONFIG_PATH = os.environ.get(
    "WAREHOUSE_VISUAL_CONFIG",
    os.path.join(REPO_ROOT, "configs", "warehouse_visual_v1.json"),
)
MARKER_ASSET_DIR = os.environ.get("WAREHOUSE_ARUCO_ASSET_DIR", "")
SCENE_INDEX = int(os.environ.get("WAREHOUSE_VISUAL_SCENE_INDEX", "0"))
OUTPUT_ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "")
STATUS_PATH = os.path.join(OUTPUT_ROOT, "_run_status.json")

CUBE_MESH = "/Engine/BasicShapes/Cube.Cube"
PLANE_MESH = "/Engine/BasicShapes/Plane.Plane"
BASIC_MATERIAL = "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"
MASK_LEVELS = (0.08, 0.38, 0.68, 0.98)
MASK_PALETTE = [
    [red, green, blue]
    for red in MASK_LEVELS
    for green in MASK_LEVELS
    for blue in MASK_LEVELS
]


def write_json(path: str, value: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_status(state: str, **details: object) -> None:
    write_json(STATUS_PATH, {"state": state, **details})


def add(left, right):
    return [left[index] + right[index] for index in range(3)]


def sub(left, right):
    return [left[index] - right[index] for index in range(3)]


def mul(vector, scalar):
    return [value * scalar for value in vector]


def dot(left, right):
    return sum(left[index] * right[index] for index in range(3))


def cross(left, right):
    return [
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    ]


def normalize(vector):
    length = math.sqrt(dot(vector, vector))
    if length <= 1e-12:
        raise ValueError("Cannot normalize a zero vector")
    return mul(vector, 1.0 / length)


def mat_mul(a, b):
    return [
        [
            sum(a[row][index] * b[index][column] for index in range(3))
            for column in range(3)
        ]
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


def canonical_to_ue(vector):
    return [vector[0], -vector[1], vector[2]]


def canonical_position_to_ue(position_m):
    return [value * 100.0 for value in canonical_to_ue(position_m)]


def ue_to_canonical(vector):
    return [vector[0], -vector[1], vector[2]]


def canonical_rotation_to_ue_quat(rotation):
    change = [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]]
    matrix = mat_mul(mat_mul(change, rotation), transpose(change))
    trace = matrix[0][0] + matrix[1][1] + matrix[2][2]
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * scale
        x = (matrix[2][1] - matrix[1][2]) / scale
        y = (matrix[0][2] - matrix[2][0]) / scale
        z = (matrix[1][0] - matrix[0][1]) / scale
    elif matrix[0][0] > matrix[1][1] and matrix[0][0] > matrix[2][2]:
        scale = math.sqrt(1.0 + matrix[0][0] - matrix[1][1] - matrix[2][2]) * 2.0
        w = (matrix[2][1] - matrix[1][2]) / scale
        x = 0.25 * scale
        y = (matrix[0][1] + matrix[1][0]) / scale
        z = (matrix[0][2] + matrix[2][0]) / scale
    elif matrix[1][1] > matrix[2][2]:
        scale = math.sqrt(1.0 + matrix[1][1] - matrix[0][0] - matrix[2][2]) * 2.0
        w = (matrix[0][2] - matrix[2][0]) / scale
        x = (matrix[0][1] + matrix[1][0]) / scale
        y = 0.25 * scale
        z = (matrix[1][2] + matrix[2][1]) / scale
    else:
        scale = math.sqrt(1.0 + matrix[2][2] - matrix[0][0] - matrix[1][1]) * 2.0
        w = (matrix[1][0] - matrix[0][1]) / scale
        x = (matrix[0][2] + matrix[2][0]) / scale
        y = (matrix[1][2] + matrix[2][1]) / scale
        z = 0.25 * scale
    return unreal.Quat(x, y, z, w)


def object_corners_world(obj):
    rotation = rotation_xyz_deg(obj["rotation_deg_xyz"])
    half = [value * 0.5 for value in obj["dimensions_m"]]
    center = obj["position_m"]
    corners = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                local = [sx * half[0], sy * half[1], sz * half[2]]
                corners.append(
                    add(
                        [
                            sum(rotation[row][column] * local[column] for column in range(3))
                            for row in range(3)
                        ],
                        center,
                    )
                )
    return corners


def look_at_extrinsics(position, target):
    forward = normalize(sub(target, position))
    right = normalize(cross(forward, [0.0, 0.0, 1.0]))
    down = cross(forward, right)
    rotation = [right, down, forward]
    translation = [-dot(row, position) for row in rotation]
    return [
        [*rotation[0], translation[0]],
        [*rotation[1], translation[1]],
        [*rotation[2], translation[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def make_cameras(scene, capture, aruco_board):
    corners = [
        corner for obj in scene["objects"] for corner in object_corners_world(obj)
    ]
    corners.extend(
        object_corners_world(
            {
                "dimensions_m": aruco_board["dimensions_m"],
                "rotation_deg_xyz": aruco_board["rotation_deg_xyz"],
                "position_m": aruco_board["center_m"],
            }
        )
    )
    minimum = [min(corner[index] for corner in corners) for index in range(3)]
    maximum = [max(corner[index] for corner in corners) for index in range(3)]
    center = [(minimum[index] + maximum[index]) * 0.5 for index in range(3)]
    radius = max(math.dist(corner, center) for corner in corners)

    width = capture["width"]
    height = capture["height"]
    horizontal_fov = math.radians(capture["horizontal_fov_deg"])
    vertical_fov = 2.0 * math.atan(math.tan(horizontal_fov * 0.5) * height / width)
    limiting_fov = min(horizontal_fov, vertical_fov)
    distance = radius / math.sin(limiting_fov * 0.5) * capture["closeup_margin"]
    arc_extent = math.radians(capture["arc_extent_deg"])
    elevation = math.radians(capture["elevation_deg"])
    fx = width * 0.5 / math.tan(horizontal_fov * 0.5)
    fy = height * 0.5 / math.tan(vertical_fov * 0.5)
    intrinsic = [
        [fx, 0.0, width * 0.5],
        [0.0, fy, height * 0.5],
        [0.0, 0.0, 1.0],
    ]

    cameras = []
    for index in range(capture["views_per_scene"]):
        fraction = index / (capture["views_per_scene"] - 1)
        azimuth = -arc_extent + arc_extent * fraction
        horizontal_distance = distance * math.cos(elevation)
        position = [
            center[0] + horizontal_distance * math.sin(azimuth),
            center[1] - horizontal_distance * math.cos(azimuth),
            center[2] + distance * math.sin(elevation),
        ]
        cameras.append(
            {
                "camera_id": f"cam_{index:03d}",
                "position_m": position,
                "target_m": center,
                "azimuth_deg": math.degrees(azimuth),
                "elevation_deg": math.degrees(elevation),
                "distance_m": distance,
                "intrinsics": intrinsic,
                "extrinsics_world_to_camera": look_at_extrinsics(position, center),
            }
        )
    return cameras, {
        "center_m": center,
        "bounds_min_m": minimum,
        "bounds_max_m": maximum,
        "bounding_radius_m": radius,
        "vertical_fov_deg": math.degrees(vertical_fov),
    }


def create_unlit_color_material(asset_tools, name, color):
    material = asset_tools.create_asset(
        name,
        "/Game/BenchmarkGenerated/VisualPreview",
        unreal.Material,
        unreal.MaterialFactoryNew(),
    )
    if material is None:
        raise RuntimeError(f"Could not create transient material {name}")
    material.set_editor_property(
        "shading_model", unreal.MaterialShadingModel.MSM_UNLIT
    )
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
        raise RuntimeError(f"Could not connect emissive color for {name}")
    unreal.MaterialEditingLibrary.recompile_material(material)
    return material


def import_marker_material(asset_tools, texture_path, marker_id, token):
    texture_name = f"T_ArUco_{marker_id:03d}_{token}"
    destination_path = "/Game/BenchmarkGenerated/VisualPreview"
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", texture_path)
    task.set_editor_property("destination_path", destination_path)
    task.set_editor_property("destination_name", texture_name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", False)
    asset_tools.import_asset_tasks([task])
    imported_paths = task.get_editor_property("imported_object_paths")
    if not imported_paths:
        raise RuntimeError(f"Could not import ArUco texture {texture_path}")
    texture = unreal.load_asset(imported_paths[0])
    if texture is None:
        raise RuntimeError(f"Could not load imported ArUco texture {texture_path}")
    texture.set_editor_property("srgb", False)
    texture.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
    texture.set_editor_property(
        "compression_settings",
        unreal.TextureCompressionSettings.TC_EDITOR_ICON,
    )
    texture.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)

    material_name = f"M_ArUco_{marker_id:03d}_{token}"
    material = asset_tools.create_asset(
        material_name,
        destination_path,
        unreal.Material,
        unreal.MaterialFactoryNew(),
    )
    if material is None:
        raise RuntimeError(f"Could not create {material_name}")
    material.set_editor_property(
        "shading_model", unreal.MaterialShadingModel.MSM_UNLIT
    )
    sample = unreal.MaterialEditingLibrary.create_material_expression(
        material,
        unreal.MaterialExpressionTextureSample,
        -380,
        0,
    )
    sample.set_editor_property("texture", texture)
    if not unreal.MaterialEditingLibrary.connect_material_property(
        sample,
        "RGB",
        unreal.MaterialProperty.MP_EMISSIVE_COLOR,
    ):
        raise RuntimeError(f"Could not connect marker texture for {material_name}")
    unreal.MaterialEditingLibrary.recompile_material(material)
    return material, [texture, material]


def spawn_mesh_actor(mesh, material, location_m, quat, scale, label, hidden=False):
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(*canonical_position_to_ue(location_m)),
        unreal.MathLibrary.quat_rotator(quat),
    )
    actor.set_actor_label(label)
    actor.set_actor_scale3d(unreal.Vector(*scale))
    component = actor.static_mesh_component
    component.set_static_mesh(mesh)
    if material is not None:
        component.set_material(0, material)
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    actor.set_actor_hidden_in_game(hidden)
    return actor


def configure_capture(actor, target, source, width, height, fov):
    component = actor.capture_component2d
    component.texture_target = target
    component.capture_source = source
    component.fov_angle = fov
    component.primitive_render_mode = (
        unreal.SceneCapturePrimitiveRenderMode.PRM_RENDER_SCENE_PRIMITIVES
    )
    component.max_view_distance_override = 10000.0
    component.capture_every_frame = False
    component.capture_on_movement = False
    component.capture_scene()


def set_capture_pose(actor, camera):
    location = unreal.Vector(*canonical_position_to_ue(camera["position_m"]))
    target = unreal.Vector(*canonical_position_to_ue(camera["target_m"]))
    rotation = unreal.MathLibrary.find_look_at_rotation(location, target)
    actor.set_actor_location(location, False, True)
    actor.set_actor_rotation(rotation, False)
    component = actor.capture_component2d
    component.set_world_location(location, False, True)
    component.set_world_rotation(rotation, False, False)
    return rotation


def actual_camera_metadata(camera, actor):
    actor_rotation = actor.get_actor_rotation()
    ue_location = actor.get_actor_location()
    forward = actor_rotation.get_forward_vector()
    right = actor_rotation.get_right_vector()
    up = actor_rotation.get_up_vector()
    forward_canonical = ue_to_canonical([forward.x, forward.y, forward.z])
    right_canonical = ue_to_canonical([right.x, right.y, right.z])
    up_canonical = ue_to_canonical([up.x, up.y, up.z])
    position = ue_to_canonical(
        [ue_location.x * 0.01, ue_location.y * 0.01, ue_location.z * 0.01]
    )
    opencv_rotation = [right_canonical, mul(up_canonical, -1.0), forward_canonical]
    translation = [-dot(row, position) for row in opencv_rotation]
    return {
        **camera,
        "ue_actor_location_cm": [ue_location.x, ue_location.y, ue_location.z],
        "ue_actor_rotation_deg": [
            actor_rotation.pitch,
            actor_rotation.yaw,
            actor_rotation.roll,
        ],
        "ue_forward_canonical": forward_canonical,
        "ue_right_canonical": right_canonical,
        "ue_up_canonical": up_canonical,
        "extrinsics_world_to_camera": [
            [*opencv_rotation[0], translation[0]],
            [*opencv_rotation[1], translation[1]],
            [*opencv_rotation[2], translation[2]],
            [0.0, 0.0, 0.0, 1.0],
        ],
    }


def write_float32(path, values, width, height):
    if values is None or len(values) != width * height:
        raise RuntimeError(f"Unexpected mask readback size for {path}")
    samples = array.array("f")
    for value in values:
        samples.extend((value.r, value.g, value.b))
    with open(path, "wb") as handle:
        samples.tofile(handle)


def configure_engine(world):
    for command in (
        "r.CustomDepth 3",
        "r.AntiAliasingMethod 0",
        "r.PostProcessAAQuality 0",
        "r.TemporalAA.Upsampling 0",
        "r.DefaultFeature.AutoExposure 0",
        "r.EyeAdaptationQuality 0",
        "r.MotionBlurQuality 0",
        "r.BloomQuality 0",
        "r.LensFlareQuality 0",
        "r.DepthOfFieldQuality 0",
        "r.DynamicGlobalIlluminationMethod 0",
        "r.ReflectionMethod 0",
        "r.RayTracing 0",
        "r.RayTracing.Shadows 0",
        "r.Shadow.Virtual.Enable 0",
        "r.SSR.Quality 0",
        "r.MaxAnisotropy 1",
        "r.TextureStreaming 0",
        "r.Streaming.FullyLoadUsedTextures 1",
        "r.Streaming.FlushStreaming 1",
        "r.ScreenPercentage 100",
    ):
        unreal.SystemLibrary.execute_console_command(world, command)


def build_scene(config, scene, world, marker_materials=None):
    appearance = config["appearance"]
    capture = config["capture"]
    cube = unreal.load_asset(CUBE_MESH)
    plane = unreal.load_asset(PLANE_MESH)
    cardboard = unreal.load_asset(appearance["cardboard_material"])
    floor_material = unreal.load_asset(appearance["floor_material"])
    wall_material = unreal.load_asset(appearance["wall_material"])
    shelf_mesh = unreal.load_asset(appearance["shelf_mesh"])
    pallet_mesh = unreal.load_asset(appearance["pallet_mesh"])
    basic_material = unreal.load_asset(BASIC_MATERIAL)
    if cube is None or plane is None or cardboard is None:
        raise RuntimeError("Required Cube, Plane or Cardboard_Box_Mat failed to load")
    if floor_material is None:
        floor_material = basic_material
    if wall_material is None:
        wall_material = floor_material
    if basic_material is None:
        basic_material = floor_material

    identity = unreal.Quat(0.0, 0.0, 0.0, 1.0)
    visual_actors = []
    visual_actors.append(
        spawn_mesh_actor(
            cube,
            floor_material,
            [0.0, 0.2, -0.05],
            identity,
            [8.0, 8.0, 0.1],
            "VISUAL_FLOOR",
        )
    )
    for args in (
        ([0.0, 1.72, 1.5], [8.0, 0.1, 3.0], "VISUAL_BACK_WALL"),
        ([3.0, -0.2, 1.5], [0.1, 5.5, 3.0], "VISUAL_RIGHT_WALL"),
        ([-3.0, -0.2, 1.5], [0.1, 5.5, 3.0], "VISUAL_LEFT_WALL"),
    ):
        visual_actors.append(
            spawn_mesh_actor(
                cube,
                wall_material,
                args[0],
                identity,
                args[1],
                args[2],
            )
        )

    if shelf_mesh is not None:
        for x, y, yaw in ((-1.8, 1.5, 0.0), (1.75, 1.5, 0.0)):
            actor = spawn_mesh_actor(
                shelf_mesh,
                None,
                [x, y, 0.0],
                canonical_rotation_to_ue_quat(rotation_xyz_deg([0.0, 0.0, yaw])),
                [0.015, 0.015, 0.015],
                f"VISUAL_SHELF_{x:+.1f}",
            )
            visual_actors.append(actor)
    if pallet_mesh is not None:
        for x, y, yaw in ((-1.35, 0.78, 15.0), (1.45, 0.72, -10.0)):
            actor = spawn_mesh_actor(
                pallet_mesh,
                None,
                [x, y, 0.05],
                canonical_rotation_to_ue_quat(rotation_xyz_deg([0.0, 0.0, yaw])),
                [1.0, 1.0, 1.0],
                f"VISUAL_PALLET_{x:+.1f}",
            )
            visual_actors.append(actor)

    if scene.get("pallet"):
        pallet = scene["pallet"]
        visual_actors.append(
            spawn_mesh_actor(
                cube,
                floor_material,
                pallet["center_m"],
                canonical_rotation_to_ue_quat(
                    rotation_xyz_deg(pallet["rotation_deg_xyz"])
                ),
                pallet["dimensions_m"],
                pallet["pallet_id"],
            )
        )

    aruco = config["aruco"]
    board = aruco["board"]
    board_rotation = rotation_xyz_deg(board["rotation_deg_xyz"])
    board_quat = canonical_rotation_to_ue_quat(board_rotation)
    board_center = board["center_m"]
    visual_actors.append(
        spawn_mesh_actor(
            cube,
            basic_material,
            board_center,
            board_quat,
            board["dimensions_m"],
            board["board_id"],
        )
    )
    # Support keeps the marker board visibly rigid and floor-mounted.
    support_rotation = identity
    visual_actors.append(
        spawn_mesh_actor(
            cube,
            floor_material,
            [board_center[0], board_center[1] + 0.12, 0.42],
            support_rotation,
            [0.06, 0.06, 0.84],
            "VISUAL_ARUCO_BOARD_SUPPORT",
        )
    )
    visual_actors.append(
        spawn_mesh_actor(
            cube,
            floor_material,
            [board_center[0], board_center[1], 0.025],
            support_rotation,
            [0.46, 0.34, 0.05],
            "VISUAL_ARUCO_BOARD_FOOT",
        )
    )

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    token = os.path.basename(OUTPUT_ROOT).replace("-", "_")[-20:]
    created_assets = []
    marker_actors = []
    texture_paths = {}
    if MARKER_ASSET_DIR:
        with open(
            os.path.join(MARKER_ASSET_DIR, "markers_spec.json"),
            "r",
            encoding="utf-8",
        ) as handle:
            marker_spec = json.load(handle)
        texture_paths = {
            marker["marker_id"]: os.path.join(
                MARKER_ASSET_DIR, marker["texture_path"]
            )
            for marker in marker_spec["markers"]
        }
    if marker_materials is None:
        marker_materials = {}
    for marker in aruco["markers"]:
        marker_id = marker["marker_id"]
        if marker_id in marker_materials:
            material = marker_materials[marker_id]
        else:
            if marker_id not in texture_paths:
                raise RuntimeError(f"Missing texture for ArUco marker {marker_id}")
            material, assets = import_marker_material(
                asset_tools, texture_paths[marker_id], marker_id, token
            )
            created_assets.extend(assets)
        local_center = marker["board_center_m"]
        world_center = add(
            [
                sum(
                    board_rotation[row][column] * local_center[column]
                    for column in range(3)
                )
                for row in range(3)
            ],
            board_center,
        )
        actor = spawn_mesh_actor(
            plane,
            material,
            world_center,
            board_quat,
            [aruco["marker_side_m"], aruco["marker_side_m"], 1.0],
            f"ARUCO_MARKER_{marker_id:03d}",
        )
        marker_actors.append(actor)
        visual_actors.append(actor)

    for location in ((-1.6, -1.2, 2.35), (1.6, -1.2, 2.35), (0.0, 1.0, 2.35)):
        point = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.PointLight,
            unreal.Vector(*canonical_position_to_ue(location)),
            unreal.Rotator(0.0, 0.0, 0.0),
        )
        point.light_component.set_intensity(110.0)
        point.light_component.set_attenuation_radius(900.0)
        point.light_component.set_cast_shadows(False)
        point.set_actor_label("VISUAL_SOFT_FILL")
        visual_actors.append(point)

    sun = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.DirectionalLight,
        unreal.Vector(0.0, 0.0, 350.0),
        unreal.Rotator(0.0, -48.0, 35.0),
    )
    sun.light_component.set_intensity(3.2)
    sun.set_actor_label("VISUAL_KEY_LIGHT")
    visual_actors.append(sun)
    fill = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.DirectionalLight,
        unreal.Vector(0.0, 0.0, 250.0),
        unreal.Rotator(0.0, -25.0, -135.0),
    )
    fill.light_component.set_intensity(0.75)
    fill.set_actor_label("VISUAL_FILL_LIGHT")
    visual_actors.append(fill)
    sky = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkyLight,
        unreal.Vector(0.0, 0.0, 300.0),
        unreal.Rotator(0.0, 0.0, 0.0),
    )
    sky.light_component.set_intensity(0.25)
    sky.light_component.set_real_time_capture(True)
    sky.light_component.recapture_sky()
    sky.set_actor_label("VISUAL_SKY_LIGHT")
    visual_actors.append(sky)

    object_actors = []
    for obj in scene["objects"]:
        actor = spawn_mesh_actor(
            cube,
            cardboard,
            obj["position_m"],
            canonical_rotation_to_ue_quat(
                rotation_xyz_deg(obj["rotation_deg_xyz"])
            ),
            obj["dimensions_m"],
            obj["object_id"],
        )
        object_actors.append(actor)

    cameras, geometry = make_cameras(scene, capture, config["aruco"]["board"])
    return {
        "cube": cube,
        "cardboard": cardboard,
        "object_actors": object_actors,
        "visual_actors": visual_actors,
        "marker_actors": marker_actors,
        "marker_materials": marker_materials,
        "marker_spec": marker_spec,
        "created_assets": created_assets,
        "cameras": cameras,
        "geometry": geometry,
        "world": world,
    }


def run():
    if not OUTPUT_ROOT:
        raise RuntimeError("Missing output directory argument")
    if not MARKER_ASSET_DIR:
        raise RuntimeError("WAREHOUSE_ARUCO_ASSET_DIR is required")
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    write_status("starting")
    with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    if SCENE_INDEX < 0 or SCENE_INDEX >= len(config["scenes"]):
        raise IndexError(
            f"WAREHOUSE_VISUAL_SCENE_INDEX={SCENE_INDEX} is outside config"
        )
    scene = config["scenes"][SCENE_INDEX]
    capture = config["capture"]
    width = capture["width"]
    height = capture["height"]

    level_subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not level_subsystem.new_level(f"/Temp/WarehouseVisualV1_{os.getpid()}"):
        raise RuntimeError("Could not create transient warehouse visual level")
    world = unreal.EditorLevelLibrary.get_editor_world()
    configure_engine(world)
    scene_state = build_scene(config, scene, world)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    mask_materials = []
    for index, color in enumerate(MASK_PALETTE[: len(scene["objects"])]):
        mask_material = create_unlit_color_material(
            asset_tools,
            f"M_VisualMask_{index}_{os.getpid()}",
            color,
        )
        mask_materials.append(mask_material)
        scene_state["created_assets"].append(mask_material)

    render_library = unreal.RenderingLibrary
    color_target = render_library.create_render_target2d(
        world,
        width,
        height,
        unreal.TextureRenderTargetFormat.RTF_RGBA8,
        unreal.LinearColor(0.08, 0.08, 0.08, 1.0),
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

    capture_actors = {}
    for name, target, source in (
        (
            "color",
            color_target,
            unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR,
        ),
        ("depth", depth_target, unreal.SceneCaptureSource.SCS_SCENE_DEPTH),
        (
            "mask",
            mask_target,
            unreal.SceneCaptureSource.SCS_SCENE_COLOR_HDR,
        ),
    ):
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.SceneCapture2D,
            unreal.Vector(),
            unreal.Rotator(),
        )
        actor.set_actor_label(f"VISUAL_CAPTURE_{name.upper()}")
        configure_capture(
            actor,
            target,
            source,
            width,
            height,
            capture["horizontal_fov_deg"],
        )
        capture_actors[name] = actor

    output_scene_dir = os.path.join(OUTPUT_ROOT, "scenes", scene["scene_id"])
    image_dir = os.path.join(output_scene_dir, "images")
    depth_dir = os.path.join(output_scene_dir, "depth")
    mask_dir = os.path.join(output_scene_dir, "_mask_raw")
    for directory in (image_dir, depth_dir, mask_dir):
        os.makedirs(directory, exist_ok=True)

    state = {
        "view_index": 0,
        "phase": "rgb_wait",
        "frame_waits": 16,
        "warmup_done": False,
        "warmup_captures": 0,
        "cameras_exported": [],
        "callback": None,
        "completed": False,
    }

    def apply_marker_mask_pass():
        for actor in scene_state["visual_actors"]:
            actor.set_actor_hidden_in_game(True)
        for actor, material in zip(
            scene_state["object_actors"], mask_materials
        ):
            actor.static_mesh_component.set_material(0, material)
            actor.set_actor_hidden_in_game(False)

    def restore_visual_pass():
        for actor in scene_state["visual_actors"]:
            actor.set_actor_hidden_in_game(False)
        for actor in scene_state["object_actors"]:
            actor.static_mesh_component.set_material(0, scene_state["cardboard"])
            actor.set_actor_hidden_in_game(False)

    def begin_view():
        camera = scene_state["cameras"][state["view_index"]]
        for name, actor in capture_actors.items():
            set_capture_pose(actor, camera)
        restore_visual_pass()
        capture_actors["color"].capture_component2d.capture_scene()
        capture_actors["depth"].capture_component2d.capture_scene()
        if not state["warmup_done"]:
            state["phase"] = "warmup_wait"
            state["frame_waits"] = 30
        else:
            state["phase"] = "rgb_wait"
            state["frame_waits"] = 8

    def finish():
        metadata_cameras = state["cameras_exported"]
        objects = []
        for stencil_value, obj in enumerate(scene["objects"], start=1):
            objects.append(
                {
                    **obj,
                    "instance_id": stencil_value,
                    "source_asset": config["geometry"]["target_primitive"],
                    "render_geometry_asset": config["geometry"]["target_primitive"],
                    "appearance_material": config["appearance"][
                        "cardboard_material"
                    ],
                    "appearance_source": config["appearance"]["cardboard_source"],
                    "source_license": (
                        "engine primitive geometry; private Fab material source "
                        "not redistributed"
                    ),
                    "hollow": False,
                    "occupancy": "solid cuboid",
                    "dimensions_unit": "m",
                    "volume_m3": math.prod(obj["dimensions_m"]),
                    "volume_method": "exact cuboid product",
                    "gt_mesh_path": f"meshes/{obj['object_id']}.obj",
                    "occupancy_path": f"occupancy/{obj['object_id']}.npz",
                }
            )
        write_json(
            os.path.join(OUTPUT_ROOT, "_unreal_scene.json"),
            {
                "scenes": [
                    {
                        **scene,
                        "objects": objects,
                        "geometry": scene_state["geometry"],
                        "cameras": metadata_cameras,
                        "mask_palette": MASK_PALETTE[: len(scene["objects"])],
                        "aruco": scene_state["marker_spec"],
                        "visual_assets": config["appearance"],
                        "geometry_contract": config["geometry"],
                        "scene_root_ue": world.get_path_name(),
                    }
                ]
            },
        )
        write_status(
            "unreal_export_complete",
            engine_version=unreal.SystemLibrary.get_engine_version(),
            views=len(metadata_cameras),
            scene_id=scene["scene_id"],
            scene_index=SCENE_INDEX,
            detected_texture_assets=[
                asset.get_path_name() for asset in scene_state["created_assets"]
            ],
        )
        for asset in reversed(scene_state["created_assets"]):
            try:
                unreal.EditorAssetLibrary.delete_asset(asset.get_path_name())
            except Exception:
                pass
        state["completed"] = True
        unreal.unregister_slate_post_tick_callback(state["callback"])
        unreal.SystemLibrary.quit_editor()

    def tick(_delta_seconds):
        try:
            state["frame_waits"] -= 1
            if state["frame_waits"] > 0:
                return
            camera = scene_state["cameras"][state["view_index"]]
            camera_name = camera["camera_id"]
            if state["phase"] == "warmup_wait":
                capture_actors["color"].capture_component2d.capture_scene()
                capture_actors["depth"].capture_component2d.capture_scene()
                state["warmup_captures"] += 1
                if state["warmup_captures"] < 3:
                    state["frame_waits"] = 15
                else:
                    state["warmup_done"] = True
                    state["phase"] = "rgb_wait"
                    state["frame_waits"] = 10
                return
            if state["phase"] == "rgb_wait":
                render_library.export_render_target(
                    world, color_target, image_dir + os.sep, f"{camera_name}.png"
                )
                render_library.export_render_target(
                    world, depth_target, depth_dir + os.sep, f"{camera_name}.exr"
                )
                apply_marker_mask_pass()
                capture_actors["mask"].capture_component2d.capture_scene()
                state["phase"] = "mask_wait"
                state["frame_waits"] = 5
                return
            if state["phase"] == "mask_wait":
                mask_values = render_library.read_render_target_raw(
                    world, mask_target
                )
                write_float32(
                    os.path.join(mask_dir, f"{camera_name}.bin"),
                    mask_values,
                    width,
                    height,
                )
                metadata = actual_camera_metadata(
                    camera, capture_actors["color"]
                )
                metadata["image_path"] = f"images/{camera_name}.png"
                metadata["depth_path"] = f"depth/{camera_name}.exr"
                metadata["mask_raw_path"] = f"_mask_raw/{camera_name}.bin"
                state["cameras_exported"].append(metadata)
                restore_visual_pass()
                state["phase"] = "restore_wait"
                state["frame_waits"] = 3
                return
            if state["phase"] == "restore_wait":
                state["view_index"] += 1
                if state["view_index"] < len(scene_state["cameras"]):
                    begin_view()
                else:
                    finish()
        except Exception as error:
            write_status(
                "error",
                error=repr(error),
                traceback=traceback.format_exc(),
                view_index=state["view_index"],
                phase=state["phase"],
            )
            unreal.log_error(f"Warehouse visual v1 export failed: {error}")
            if state["callback"] is not None:
                unreal.unregister_slate_post_tick_callback(state["callback"])
            unreal.SystemLibrary.quit_editor()

    state["callback"] = unreal.register_slate_post_tick_callback(tick)
    begin_view()
    write_status(
        "running",
        engine_version=unreal.SystemLibrary.get_engine_version(),
        output_root=OUTPUT_ROOT,
        scene_id=scene["scene_id"],
        scene_index=SCENE_INDEX,
    )


if __name__ == "__main__":
    try:
        run()
    except Exception as error:
        if OUTPUT_ROOT:
            write_status("error", error=repr(error), traceback=traceback.format_exc())
        unreal.log_error(f"Warehouse visual v1 failed to start: {error}")
        unreal.SystemLibrary.quit_editor()
        raise
