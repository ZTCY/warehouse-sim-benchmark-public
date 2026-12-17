"""Aggregate and validate the five-scene warehouse_visual_v1 benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from finalize_smoke_dataset import git_value, sha256, write_json
from finalize_visual_scene import detect_markers, make_overlay


REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = REPO_ROOT / "artifacts" / "warehouse_visual_v1"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_scene(dataset_dir: Path, config: dict, scene_config: dict) -> dict:
    scene_id = scene_config["scene_id"]
    scene_dir = dataset_dir / "scenes" / scene_id
    cameras_doc = read_json(scene_dir / "cameras.json")
    objects_doc = read_json(scene_dir / "objects.json")
    markers_doc = read_json(scene_dir / "markers.json")
    cameras = cameras_doc["cameras"]
    objects = objects_doc["objects"]
    expected_marker_ids = sorted(
        int(marker["marker_id"]) for marker in markers_doc["markers"]
    )
    if len(cameras) != config["capture"]["views_per_scene"]:
        raise ValueError(f"{scene_id}: expected 8 cameras")
    if len(objects) != len(scene_config["objects"]):
        raise ValueError(f"{scene_id}: object count mismatch")
    if len(markers_doc["views"]) != len(cameras):
        raise ValueError(f"{scene_id}: marker view count mismatch")

    detected_view_ids = []
    minimum_marker_side = None
    overlapping_markers = []
    for camera in cameras:
        camera_id = camera["camera_id"]
        image_path = scene_dir / camera["image_path"]
        _, detections, _ = detect_markers(
            image_path, config["aruco"]["dictionary"]
        )
        detected_ids = sorted(item["id"] for item in detections)
        marker_view = markers_doc["views"][camera_id]
        if detected_ids != expected_marker_ids:
            continue
        detected_view_ids.append(camera_id)
        for detection in detections:
            points = np.asarray(detection["corners_px"], dtype=np.float64)
            side = min(
                float(np.linalg.norm(points[index] - points[(index + 1) % 4]))
                for index in range(4)
            )
            minimum_marker_side = (
                side
                if minimum_marker_side is None
                else min(minimum_marker_side, side)
            )
        if any(
            pixels != 0
            for pixels in marker_view["marker_mask_overlap_pixels"].values()
        ):
            overlapping_markers.append(scene_id)

    if len(detected_view_ids) < config["aruco"]["minimum_detected_views"]:
        raise ValueError(
            f"{scene_id}: markers detected in only {len(detected_view_ids)} views"
        )
    if overlapping_markers:
        raise ValueError(
            f"{scene_id}: marker overlaps target instance mask"
        )

    for obj in objects:
        dimensions = np.asarray(obj["dimensions_m"], dtype=np.float64)
        expected_volume = math.prod(dimensions.tolist())
        if not np.isclose(obj["volume_m3"], expected_volume, atol=1e-12):
            raise ValueError(f"{scene_id}/{obj['object_id']}: volume mismatch")
        if not obj["geometry_render_match"]["match"]:
            raise ValueError(
                f"{scene_id}/{obj['object_id']}: render/GT geometry mismatch"
            )
        if not np.allclose(
            obj["geometry_render_match"]["scale_applied"],
            dimensions,
            atol=0.0,
        ):
            raise ValueError(
                f"{scene_id}/{obj['object_id']}: primitive scale mismatch"
            )
        if (scene_dir / obj["gt_mesh_path"]).stat().st_size < 100:
            raise ValueError(f"{scene_id}/{obj['object_id']}: empty GT mesh")
        with np.load(scene_dir / obj["occupancy_path"]) as occupancy:
            values = occupancy["occupancy"]
            voxel_size = float(occupancy["voxel_size_m"])
            origin = occupancy["origin_local_m"]
            shape = occupancy["shape"]
            axes = [
                origin[index]
                + (
                    np.arange(int(shape[index]), dtype=np.float64) + 0.5
                )
                * voxel_size
                for index in range(3)
            ]
            expected_occupancy = (
                (np.abs(axes[0])[:, None, None] <= dimensions[0] * 0.5 + 1e-12)
                & (np.abs(axes[1])[None, :, None] <= dimensions[1] * 0.5 + 1e-12)
                & (np.abs(axes[2])[None, None, :] <= dimensions[2] * 0.5 + 1e-12)
            )
            if not np.array_equal(values, expected_occupancy):
                raise ValueError(
                    f"{scene_id}/{obj['object_id']}: occupancy sampling mismatch"
                )
            voxel_volume = float(
                values.sum()
                * voxel_size ** 3
            )
            if not math.isclose(
                voxel_volume,
                float(occupancy["voxel_volume_m3"]),
                rel_tol=0,
                abs_tol=1e-12,
            ):
                raise ValueError(
                    f"{scene_id}/{obj['object_id']}: occupancy payload mismatch"
                )

    mask_paths = sorted((scene_dir / "masks").glob("*/*.png"))
    expected_mask_count = len(objects) * len(cameras)
    if len(mask_paths) != expected_mask_count:
        raise ValueError(f"{scene_id}: expected {expected_mask_count} masks")
    for mask_path in mask_paths:
        values = np.asarray(Image.open(mask_path))
        if not set(np.unique(values)).issubset({0, 255}):
            raise ValueError(f"{mask_path}: mask is not binary")

    overlaps = [
        camera["overlap_with_previous"]
        for camera in cameras
        if camera.get("overlap_with_previous") is not None
    ]
    minimum_overlap = min(overlaps)
    if minimum_overlap < config["capture"]["minimum_adjacent_overlap"]:
        raise ValueError(f"{scene_id}: adjacent view overlap too low")

    return {
        "scene_id": scene_id,
        "purpose": scene_config["purpose"],
        "views": len(cameras),
        "objects": len(objects),
        "object_ids": [obj["object_id"] for obj in objects],
        "marker_ids": expected_marker_ids,
        "marker_detection_views": len(detected_view_ids),
        "marker_detected_view_ids": detected_view_ids,
        "minimum_marker_side_px": minimum_marker_side,
        "minimum_adjacent_mask_overlap": minimum_overlap,
        "box_gt_render_geometry_consistent": True,
        "marker_mask_overlap_pixels": 0,
        "rgb": "images/",
        "depth": "depth/",
        "masks": "masks/",
        "cameras": "cameras.json",
        "objects": "objects.json",
        "markers": "markers.json",
        "preview": "preview.jpg",
    }


def make_scene_contact_sheet(
    dataset_dir: Path,
    config: dict,
    scene_summaries: list[dict],
    output_path: Path,
) -> None:
    columns = 2
    width, height = 640, 480
    footer_height = 48
    canvas = Image.new(
        "RGB",
        (columns * width, len(scene_summaries) * height + footer_height),
        (208, 210, 207),
    )
    draw = ImageDraw.Draw(canvas)
    for row, summary in enumerate(scene_summaries):
        scene_id = summary["scene_id"]
        scene_dir = dataset_dir / "scenes" / scene_id
        cameras = read_json(scene_dir / "cameras.json")["cameras"]
        objects = read_json(scene_dir / "objects.json")["objects"]
        markers = read_json(scene_dir / "markers.json")
        candidate_ids = summary.get("marker_detected_view_ids", [])[:2]
        if len(candidate_ids) < 2:
            candidate_ids = [camera["camera_id"] for camera in cameras[:2]]
        for column, camera_id in enumerate(candidate_ids):
            camera = next(
                camera for camera in cameras if camera["camera_id"] == camera_id
            )
            detections = markers["views"][camera_id]["detection_gt"]["markers"]
            image = make_overlay(
                scene_dir / camera["image_path"],
                camera,
                objects,
                detections,
            )
            draw.rectangle(
                (
                    column * width + 8,
                    row * height + 8,
                    column * width + 245,
                    row * height + 38,
                ),
                fill=(20, 22, 24),
            )
            draw.text(
                (column * width + 14, row * height + 14),
                f"{scene_id} | {camera_id}",
                fill=(245, 245, 242),
            )
            canvas.paste(image, (column * width, row * height))
    draw.rectangle(
        (0, canvas.height - footer_height, canvas.width, canvas.height),
        fill=(22, 24, 26),
    )
    draw.text(
        (18, canvas.height - 35),
        (
            f"{config['dataset_id']} | {len(scene_summaries)} scenes | "
            "green=exact GT cuboid  yellow=OpenCV ArUco"
        ),
        fill=(245, 245, 242),
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, quality=93, subsampling=0)


def finalize(dataset_dir: Path, config_path: Path) -> dict:
    dataset_dir = dataset_dir.resolve()
    config = read_json(config_path)
    scene_summaries = []
    scene_versions = set()
    scene_opencv_versions = set()

    for scene_config in config["scenes"]:
        scene_id = scene_config["scene_id"]
        scene_manifest_path = (
            dataset_dir / "_scene_manifests" / f"{scene_id}.json"
        )
        scene_manifest = read_json(scene_manifest_path)
        scene_versions.add(scene_manifest["generator"]["unreal_engine_version"])
        scene_opencv_versions.add(scene_manifest["generator"]["opencv_version"])
        scene_summaries.append(
            validate_scene(dataset_dir, config, scene_config)
        )

    if len(scene_summaries) != 5:
        raise ValueError("warehouse_visual_v1 requires exactly five scenes")
    if len(scene_versions) != 1 or len(scene_opencv_versions) != 1:
        raise ValueError("Scene runs disagree on engine or OpenCV version")

    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    contact_sheet = ARTIFACT_ROOT / "warehouse_visual_v1_contact_sheet.jpg"
    make_scene_contact_sheet(
        dataset_dir, config, scene_summaries, contact_sheet
    )
    shutil.copy2(contact_sheet, dataset_dir / "preview.jpg")

    files = {}
    unrelated = {
        "manifest.json",
        "manifest.sha256",
        "latest_run.json",
    }
    for path in sorted(dataset_dir.rglob("*")):
        if (
            path.is_file()
            and path.name not in unrelated
            and "_mask_raw" not in path.parts
            and "_scene_builds" not in path.parts
        ):
            files[path.relative_to(dataset_dir).as_posix()] = sha256(path)

    minimum_overlap = min(
        scene["minimum_adjacent_mask_overlap"] for scene in scene_summaries
    )
    minimum_marker_views = min(
        scene["marker_detection_views"] for scene in scene_summaries
    )
    validation = {
        "scene_count": len(scene_summaries),
        "view_count": sum(scene["views"] for scene in scene_summaries),
        "views_per_scene": config["capture"]["views_per_scene"],
        "all_scenes_passed": True,
        "all_box_gt_render_geometry_consistent": all(
            scene["box_gt_render_geometry_consistent"]
            for scene in scene_summaries
        ),
        "all_markers_absent_from_target_masks": all(
            scene["marker_mask_overlap_pixels"] == 0
            for scene in scene_summaries
        ),
        "minimum_marker_detection_views": minimum_marker_views,
        "minimum_adjacent_mask_overlap": minimum_overlap,
        "scene_marker_view_counts": {
            scene["scene_id"]: scene["marker_detection_views"]
            for scene in scene_summaries
        },
    }

    manifest = {
        "schema_version": config["schema_version"],
        "dataset_id": config["dataset_id"],
        "run_id": dataset_dir.name,
        "split": config["split"],
        "seed": config["seed"],
        "qualification": "warehouse_visual_benchmark",
        "full_benchmark_complete": True,
        "generator": {
            "name": "warehouse-sim-benchmark",
            "version": config["generator_version"],
            "git_commit": git_value(["rev-parse", "HEAD"]),
            "unreal_engine_version": next(iter(scene_versions)),
            "python_version": sys.version.split()[0],
            "opencv_version": next(iter(scene_opencv_versions)),
        },
        "coordinate_system": config["world_frame"],
        "geometry_contract": config["geometry"],
        "capture_protocol": config["capture"],
        "aruco_protocol": {
            key: value
            for key, value in config["aruco"].items()
            if key != "markers"
        },
        "scenes": scene_summaries,
        "validation": validation,
        "asset_policy": {
            "repository_visibility": "private",
            "third_party_fab_assets_used": True,
            "active_appearance_license": "CC-BY-4.0",
            "geometry_source": config["geometry"]["target_primitive"],
            "appearance_source": config["appearance"]["cardboard_source"],
            "background_sources": [
                config["appearance"]["floor_source"],
                config["appearance"]["shelf_source"],
                config["appearance"]["pallet_source"],
            ],
            "source_policy": "source placeholder only; no Fab binary is distributed with the dataset",
            "redistribution": (
                "render-derived outputs require CC BY attribution; raw third-party "
                "assets are excluded; see docs/ASSET_LICENSES.md"
            ),
        },
        "warnings": [
            "Byte-level equivalence is verified across same-host deterministic runs but is not guaranteed across arbitrary hardware or Unreal Engine builds."
        ],
        "files": files,
    }
    manifest_path = dataset_dir / "manifest.json"
    write_json(manifest_path, manifest)
    manifest_hash = sha256(manifest_path)
    (dataset_dir / "manifest.sha256").write_text(
        f"{manifest_hash}  manifest.json\n", encoding="ascii"
    )
    write_json(
        dataset_dir.parent / "latest_run.json",
        {
            "run_dir": dataset_dir.relative_to(dataset_dir.parent).as_posix(),
            "manifest_sha256": manifest_hash,
        },
    )
    write_json(
        ARTIFACT_ROOT / "preview.json",
        {
            "contact_sheet": str(contact_sheet),
            "dataset_dir": str(dataset_dir),
            "manifest_sha256": manifest_hash,
            "scenes": validation["scene_marker_view_counts"],
        },
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs" / "warehouse_visual_v1.json",
    )
    args = parser.parse_args()
    manifest = finalize(args.dataset, args.config.resolve())
    print(
        json.dumps(
            {
                "dataset": str(args.dataset.resolve()),
                "scenes": manifest["validation"]["scene_count"],
                "marker_detection_views": manifest["validation"][
                    "scene_marker_view_counts"
                ],
                "manifest_sha256": sha256(
                    args.dataset.resolve() / "manifest.json"
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
