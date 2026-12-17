"""Render lightweight two-view previews for TBD volume-audit scenes."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import traceback

import unreal


SCRIPT_PATH = os.path.abspath(__file__)
TOOLS_UNREAL_DIR = os.path.dirname(SCRIPT_PATH)
REPO_ROOT = os.path.abspath(os.path.join(TOOLS_UNREAL_DIR, "..", ".."))
CONFIG_PATH = os.environ.get(
    "WAREHOUSE_VOLUME_CONFIG",
    os.path.join(REPO_ROOT, "configs", "warehouse_volume_audit_v1.json"),
)
MARKER_ASSET_DIR = os.environ.get("WAREHOUSE_ARUCO_ASSET_DIR", "")
OUTPUT_ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "")
STATUS_PATH = os.path.join(OUTPUT_ROOT, "_preview_run_status.json")


def load_exporter():
    path = os.path.join(TOOLS_UNREAL_DIR, "export_visual_scene.py")
    spec = importlib.util.spec_from_file_location("warehouse_visual_exporter", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def write_json(path: str, value: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def write_status(state: str, **details: object) -> None:
    write_json(STATUS_PATH, {"state": state, **details})


def destroy_actors(actors):
    for actor in reversed(actors):
        if actor and unreal.SystemLibrary.is_valid(actor):
            unreal.EditorLevelLibrary.destroy_actor(actor)


def run() -> None:
    if not OUTPUT_ROOT:
        raise RuntimeError("Missing preview output directory")
    if not MARKER_ASSET_DIR:
        raise RuntimeError("WAREHOUSE_ARUCO_ASSET_DIR is required")
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    write_status("starting")
    exporter = load_exporter()

    with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    capture_config = config["capture"]
    width = capture_config["width"]
    height = capture_config["height"]
    scenes = [
        scene
        for scene in config["scenes"]
        if scene.get("benchmark_status") == "preview_only_tbd"
    ]
    if len(scenes) != 17:
        raise ValueError(f"Expected 17 preview-only scenes, found {len(scenes)}")

    level_subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not level_subsystem.new_level(
        f"/Temp/WarehouseVolumePreview_{os.getpid()}"
    ):
        raise RuntimeError("Could not create transient preview level")
    world = unreal.EditorLevelLibrary.get_editor_world()
    exporter.configure_engine(world)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    created_assets = []
    marker_materials = {}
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
    for marker in config["aruco"]["markers"]:
        marker_id = marker["marker_id"]
        material, assets = exporter.import_marker_material(
            asset_tools,
            texture_paths[marker_id],
            marker_id,
            "VolumeOverview",
        )
        marker_materials[marker_id] = material
        created_assets.extend(assets)

    color_target = unreal.RenderingLibrary.create_render_target2d(
        world,
        width,
        height,
        unreal.TextureRenderTargetFormat.RTF_RGBA8,
        unreal.LinearColor(0.08, 0.08, 0.08, 1.0),
    )
    capture_actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SceneCapture2D,
        unreal.Vector(),
        unreal.Rotator(),
    )
    capture_actor.set_actor_label("VOLUME_PREVIEW_CAPTURE")
    exporter.configure_capture(
        capture_actor,
        color_target,
        unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR,
        width,
        height,
        capture_config["horizontal_fov_deg"],
    )

    state = {
        "scene_index": 0,
        "view_index": 0,
        "stage": "build",
        "frame_waits": 0,
        "scene_state": None,
        "callback": None,
    }
    view_indices = (2, 5)

    def clear_scene():
        if state["scene_state"] is None:
            return
        destroy_actors(state["scene_state"]["object_actors"])
        destroy_actors(state["scene_state"]["visual_actors"])
        state["scene_state"] = None

    def finish():
        clear_scene()
        destroy_actors([capture_actor])
        for asset in reversed(created_assets):
            try:
                unreal.EditorAssetLibrary.delete_asset(asset.get_path_name())
            except Exception:
                pass
        write_status(
            "complete",
            scenes=len(scenes),
            output_root=OUTPUT_ROOT,
            engine_version=unreal.SystemLibrary.get_engine_version(),
        )
        if state["callback"] is not None:
            unreal.unregister_slate_post_tick_callback(state["callback"])
        unreal.SystemLibrary.quit_editor()

    def tick(_delta_seconds):
        try:
            state["frame_waits"] -= 1
            if state["frame_waits"] > 0:
                return
            if state["scene_index"] >= len(scenes):
                finish()
                return
            scene = scenes[state["scene_index"]]
            scene_id = scene["scene_id"]
            if state["stage"] == "build":
                clear_scene()
                state["scene_state"] = exporter.build_scene(
                    config,
                    scene,
                    world,
                    marker_materials=marker_materials,
                )
                camera = state["scene_state"]["cameras"][
                    view_indices[state["view_index"]]
                ]
                exporter.set_capture_pose(capture_actor, camera)
                capture_actor.capture_component2d.capture_scene()
                state["stage"] = (
                    "recapture" if state["scene_index"] == 0 else "capture"
                )
                state["frame_waits"] = 60 if state["scene_index"] == 0 else 8
                return
            if state["stage"] == "recapture":
                capture_actor.capture_component2d.capture_scene()
                state["stage"] = "capture"
                state["frame_waits"] = 12
                return
            if state["stage"] == "capture":
                camera = state["scene_state"]["cameras"][
                    view_indices[state["view_index"]]
                ]
                scene_dir = os.path.join(OUTPUT_ROOT, "renders", scene_id)
                os.makedirs(scene_dir, exist_ok=True)
                unreal.RenderingLibrary.export_render_target(
                    world,
                    color_target,
                    scene_dir + os.sep,
                    f"{camera['camera_id']}.png",
                )
                state["view_index"] += 1
                if state["view_index"] < len(view_indices):
                    camera = state["scene_state"]["cameras"][
                        view_indices[state["view_index"]]
                    ]
                    exporter.set_capture_pose(capture_actor, camera)
                    capture_actor.capture_component2d.capture_scene()
                    state["frame_waits"] = 5
                else:
                    state["scene_index"] += 1
                    state["view_index"] = 0
                    state["stage"] = "build"
                    state["frame_waits"] = 3
                return
        except Exception as error:
            write_status(
                "error",
                error=repr(error),
                traceback=traceback.format_exc(),
                scene_index=state["scene_index"],
                view_index=state["view_index"],
            )
            unreal.log_error(f"Volume audit preview failed: {error}")
            if state["callback"] is not None:
                unreal.unregister_slate_post_tick_callback(state["callback"])
            unreal.SystemLibrary.quit_editor()

    state["callback"] = unreal.register_slate_post_tick_callback(tick)
    write_status("running", scenes=len(scenes))


if __name__ == "__main__":
    try:
        run()
    except Exception as error:
        if OUTPUT_ROOT:
            write_status("error", error=repr(error), traceback=traceback.format_exc())
        unreal.log_error(f"Volume audit preview failed to start: {error}")
        unreal.SystemLibrary.quit_editor()
        raise
