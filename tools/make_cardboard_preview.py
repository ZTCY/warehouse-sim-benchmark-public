"""Render and publish the two-box cardboard before/after preview."""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from run_smoke_dataset import (
    DEFAULT_ENGINE_ROOT,
    editor_is_running,
    launch_editor,
    load_remote_execution,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
PREVIEW_SCRIPT = REPO_ROOT / "tools" / "unreal" / "render_cardboard_preview.py"
OUTPUT_ROOT = REPO_ROOT / "artifacts" / "cardboard_visual_preview"
DATASET_ROOT = REPO_ROOT / "datasets" / "controlled_solid_smoke"


def image_grid(images, title):
    canvas = Image.new("RGB", (960, 720), (210, 211, 208))
    draw = ImageDraw.Draw(canvas)
    positions = ((0, 0), (480, 0), (0, 360), (480, 360))
    for image, position in zip(images, positions):
        canvas.paste(image.convert("RGB").resize((480, 360), Image.Resampling.LANCZOS), position)
    draw.rectangle((12, 678, 950, 708), fill=(24, 26, 28))
    draw.text((20, 686), title, fill=(245, 245, 242))
    return canvas


def compose_preview(source_run: Path):
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    before_path = OUTPUT_ROOT / "before_two_box_assembly.jpg"
    shutil.copy2(
        source_run / "scenes" / "two_box_assembly" / "preview.jpg",
        before_path,
    )
    camera_ids = ("cam_000", "cam_002", "cam_004", "cam_006")
    after_images = [
        Image.open(OUTPUT_ROOT / "renders" / f"{camera_id}.png")
        for camera_id in camera_ids
    ]
    after_grid = image_grid(after_images, "After - cardboard warehouse visual")
    after_path = OUTPUT_ROOT / "after_cardboard_two_box_assembly.jpg"
    after_grid.save(after_path, quality=94)

    before = Image.open(before_path).convert("RGB")
    comparison = Image.new("RGB", (1920, 720), (24, 26, 28))
    comparison.paste(before, (0, 0))
    comparison.paste(after_grid, (960, 0))
    comparison_path = OUTPUT_ROOT / "two_box_assembly_before_after.jpg"
    comparison.save(comparison_path, quality=94)

    report = {
        "preview": str(comparison_path),
        "before": str(before_path),
        "after": str(after_path),
        "source_run": str(source_run),
        "camera_ids": list(camera_ids),
        "camera_pose_source": str(
            source_run / "scenes" / "two_box_assembly" / "cameras.json"
        ),
        "object_gt_source": str(
            source_run / "scenes" / "two_box_assembly" / "objects.json"
        ),
        "cardboard_asset": (
            "/Game/Fab/Set_of_Cardboard_Boxes/set_of_cardboard_boxes/"
            "Materials/Cardboard_Box_Mat.Cardboard_Box_Mat"
        ),
        "shelf_asset": (
            "/Game/Fab/Warehouse_Shelving_Unit/scene/StaticMeshes/scene.scene"
        ),
        "pallet_asset": (
            "/Game/Fab/Pallet_wooden_02v1/wooden_pallet2v1_fbx/"
            "StaticMeshes/wooden_pallet2v1_fbx.wooden_pallet2v1_fbx"
        ),
        "floor_asset": (
            "/Game/Fab/Abandoned_Room_Interior/scene/Materials/Floor.Floor"
        ),
        "wall_asset": (
            "/Game/Fab/Abandoned_Room_Interior/scene/Materials/"
            "WallPaint01.WallPaint01"
        ),
        "camera_and_gt_unchanged": True,
        "instance_mask_source_unchanged": str(
            source_run / "scenes" / "two_box_assembly" / "masks"
        ),
    }
    with (OUTPUT_ROOT / "preview.json").open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return report


def main() -> int:
    latest = json.loads((DATASET_ROOT / "latest_run.json").read_text(encoding="utf-8"))
    source_run = DATASET_ROOT / latest["run_dir"]
    remote_module = load_remote_execution(DEFAULT_ENGINE_ROOT)
    remote = remote_module.RemoteExecution()
    remote.start()
    try:
        nodes = remote.remote_nodes
        if not nodes and not editor_is_running():
            launch_editor(DEFAULT_ENGINE_ROOT)
        deadline = time.monotonic() + 1200
        while time.monotonic() < deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(1.0)
        if not nodes:
            raise TimeoutError("Unreal Editor Python remote node did not appear")
        node = nodes[0]
        remote.open_command_connection(node["node_id"])

        script = str(PREVIEW_SCRIPT).replace("\\", "/")
        output = str(OUTPUT_ROOT).replace("\\", "/")
        command = (
            "import os,runpy,sys;"
            f"sys.argv=[{script!r},{output!r}];"
            f"runpy.run_path({script!r},run_name='__main__')"
        )
        result = remote.run_command(
            command,
            unattended=True,
            exec_mode=remote_module.MODE_EXEC_STATEMENT,
            raise_on_failure=False,
        )
        if not result.get("success", False):
            raise RuntimeError(f"Preview failed: {result}")
        status_path = OUTPUT_ROOT / "_run_status.json"
        status = None
        while time.monotonic() < deadline:
            if status_path.exists():
                status = json.loads(status_path.read_text(encoding="utf-8"))
                if status.get("state") in ("complete", "error"):
                    break
            time.sleep(0.5)
        if not status or status.get("state") != "complete":
            raise RuntimeError(f"Preview did not complete: {status}")
    finally:
        remote.stop()
    report = compose_preview(source_run)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
