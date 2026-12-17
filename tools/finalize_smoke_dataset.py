"""Finalize and validate the controlled solid-box Unreal smoke dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rotation_xyz_deg(angles):
    roll, pitch, yaw = np.deg2rad(angles)
    cr, sr = math.cos(float(roll)), math.sin(float(roll))
    cp, sp = math.cos(float(pitch)), math.sin(float(pitch))
    cy, sy = math.cos(float(yaw)), math.sin(float(yaw))
    return np.array(
        [
            [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr],
        ],
        dtype=np.float64,
    )


def object_corners(obj):
    half = np.asarray(obj["dimensions_m"], dtype=np.float64) * 0.5
    rotation = rotation_xyz_deg(obj["rotation_deg_xyz"])
    center = np.asarray(obj["position_m"], dtype=np.float64)
    signs = np.array(
        [
            [sx, sy, sz]
            for sx in (-1.0, 1.0)
            for sy in (-1.0, 1.0)
            for sz in (-1.0, 1.0)
        ]
    )
    return (signs * half) @ rotation.T + center


def project_corners(corners, camera):
    intrinsic = np.asarray(camera["intrinsics"], dtype=np.float64)
    world_to_camera = np.asarray(
        camera["extrinsics_world_to_camera"], dtype=np.float64
    )
    homogeneous = np.concatenate(
        [corners, np.ones((corners.shape[0], 1), dtype=np.float64)], axis=1
    )
    camera_points = (world_to_camera @ homogeneous.T).T[:, :3]
    if np.any(camera_points[:, 2] <= 1e-6):
        raise ValueError("GT cuboid has points behind the camera")
    normalized = camera_points[:, :2] / camera_points[:, 2:3]
    pixels = np.concatenate(
        [
            normalized,
            np.ones((normalized.shape[0], 1), dtype=np.float64),
        ],
        axis=1,
    )
    return (intrinsic @ pixels.T).T[:, :2]


def bbox(mask):
    rows, columns = np.nonzero(mask)
    if rows.size == 0:
        return None
    return [
        int(columns.min()),
        int(rows.min()),
        int(columns.max()),
        int(rows.max()),
    ]


def image_for_mask(mask):
    return Image.fromarray((mask.astype(np.uint8) * 255), mode="L")


def write_obj(path: Path, dimensions):
    hx, hy, hz = [float(value) * 0.5 for value in dimensions]
    vertices = [
        [-hx, -hy, -hz],
        [-hx, -hy, hz],
        [-hx, hy, -hz],
        [-hx, hy, hz],
        [hx, -hy, -hz],
        [hx, -hy, hz],
        [hx, hy, -hz],
        [hx, hy, hz],
    ]
    faces = [
        [1, 3, 4, 2],
        [5, 6, 8, 7],
        [1, 2, 6, 5],
        [3, 7, 8, 4],
        [1, 5, 7, 3],
        [2, 4, 8, 6],
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write("# Units: metres. Local frame; apply objects.json transform.\n")
        handle.write("# Vertices: -x,-y,-z -> +x,+y,+z\n")
        for vertex in vertices:
            handle.write("v " + " ".join(f"{value:.9f}" for value in vertex) + "\n")
        for face in faces:
            handle.write("f " + " ".join(str(index) for index in face) + "\n")


def make_occupancy(path: Path, dimensions, voxel_size=0.02):
    shape = tuple(max(1, int(math.ceil(value / voxel_size))) for value in dimensions)
    origin = -np.asarray(dimensions, dtype=np.float64) * 0.5
    axes = [
        origin[index]
        + (np.arange(shape[index], dtype=np.float64) + 0.5) * voxel_size
        for index in range(3)
    ]
    occupancy = (
        (np.abs(axes[0])[:, None, None] <= dimensions[0] * 0.5 + 1e-12)
        & (np.abs(axes[1])[None, :, None] <= dimensions[1] * 0.5 + 1e-12)
        & (np.abs(axes[2])[None, None, :] <= dimensions[2] * 0.5 + 1e-12)
    )
    exact_volume = float(math.prod(dimensions))
    voxel_volume = float(occupancy.sum() * voxel_size**3)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        occupancy=occupancy,
        voxel_size_m=np.float64(voxel_size),
        origin_local_m=origin,
        shape=np.asarray(shape, dtype=np.int32),
        axis_order=np.asarray(["x", "y", "z"]),
        sample_position=np.asarray("voxel-center"),
        exact_volume_m3=np.float64(exact_volume),
        voxel_volume_m3=np.float64(voxel_volume),
    )
    return {
        "path": str(path.relative_to(path.parents[1]).as_posix()),
        "shape": list(shape),
        "voxel_size_m": voxel_size,
        "origin_local_m": origin.tolist(),
        "voxel_count": int(occupancy.sum()),
        "voxel_volume_m3": voxel_volume,
        "exact_volume_m3": exact_volume,
        "volume_error_m3": voxel_volume - exact_volume,
        "sample_position": "voxel-center",
    }


def make_preview(scene_dir: Path, camera_ids):
    selected = [camera_ids[index] for index in (0, 2, 4, 6)]
    thumbnails = []
    for camera_id in selected:
        image = Image.open(scene_dir / "images" / f"{camera_id}.png").convert("RGB")
        image.thumbnail((480, 360))
        thumbnails.append(image.copy())
    canvas = Image.new("RGB", (960, 720), (28, 30, 34))
    positions = [(0, 0), (480, 0), (0, 360), (480, 360)]
    for image, position in zip(thumbnails, positions):
        canvas.paste(image, position)
    draw = ImageDraw.Draw(canvas)
    for index, camera_id in enumerate(selected):
        x, y = positions[index]
        draw.rectangle((x + 8, y + 8, x + 130, y + 36), fill=(0, 0, 0))
        draw.text((x + 14, y + 14), camera_id, fill=(255, 255, 255))
    canvas.save(scene_dir / "preview.jpg", quality=92)


def decode_masks(raw_values, palette, object_ids, width, height):
    if raw_values.size != width * height * 3:
        raise ValueError(
            f"Mask readback has {raw_values.size} floats, "
            f"expected {width * height * 3}"
        )
    rgb = raw_values.reshape(height, width, 3)
    colors = np.asarray(palette, dtype=np.float32)
    distance_sq = np.sum(
        (rgb[:, :, np.newaxis, :] - colors[np.newaxis, np.newaxis, :, :]) ** 2,
        axis=-1,
    )
    nearest_index = np.argmin(distance_sq, axis=-1)
    nearest_distance = np.sqrt(np.min(distance_sq, axis=-1))
    inside = nearest_distance <= 0.08
    masks = {
        object_id: inside & (nearest_index == palette_index)
        for palette_index, object_id in enumerate(object_ids)
    }
    instance_ids = np.where(inside, nearest_index + 1, 0).astype(np.int16)
    unknown = nearest_distance > 0.08
    return masks, int(unknown.sum()), instance_ids


def git_value(args):
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def finalize(dataset_dir: Path, config_path: Path) -> dict:
    dataset_dir = dataset_dir.resolve()
    config = read_json(config_path)
    scene_sources = read_json(dataset_dir / "_unreal_scenes.json")
    capture = config["capture"]
    width = capture["width"]
    height = capture["height"]
    all_hashes = {}
    validation = {
        "scene_count": 0,
        "view_count_per_scene": 0,
        "minimum_adjacent_mask_overlap": 1.0,
        "all_masks_binary": True,
        "all_cameras_orthonormal": True,
        "projection_checks_passed": True,
        "all_objects_visible": True,
    }
    scene_summaries = []

    for source in scene_sources:
        scene_id = source["scene_id"]
        scene_dir = dataset_dir / "scenes" / scene_id
        cameras = source["cameras"]
        if len(cameras) != capture["views_per_scene"]:
            raise ValueError(f"{scene_id}: expected 8 views, got {len(cameras)}")
        if abs(cameras[-1]["azimuth_deg"] - cameras[0]["azimuth_deg"]) < 89.999:
            raise ValueError(f"{scene_id}: capture arc is not 90 degrees")

        object_ids = [obj["instance_id"] for obj in source["objects"]]
        visibility = {obj["object_id"]: [] for obj in source["objects"]}
        masks_by_view = {}
        for camera in cameras:
            camera_id = camera["camera_id"]
            raw = np.fromfile(
                scene_dir / camera["mask_raw_path"], dtype=np.float32
            )
            masks, unknown_count, quantized = decode_masks(
                raw, source["mask_palette"], object_ids, width, height
            )
            union_mask = quantized > 0
            projected_bboxes = []
            for obj in source["objects"]:
                pixels = project_corners(object_corners(obj), camera)
                projected_bboxes.append(
                    [
                        float(pixels[:, 0].min()),
                        float(pixels[:, 1].min()),
                        float(pixels[:, 0].max()),
                        float(pixels[:, 1].max()),
                    ]
                )

            expected_bbox = [
                min(item[0] for item in projected_bboxes),
                min(item[1] for item in projected_bboxes),
                max(item[2] for item in projected_bboxes),
                max(item[3] for item in projected_bboxes),
            ]
            actual_bbox = bbox(union_mask)
            if actual_bbox is None:
                raise ValueError(f"{scene_id}/{camera_id}: empty instance mask")
            if (
                actual_bbox[0] < expected_bbox[0] - 3.0
                or actual_bbox[1] < expected_bbox[1] - 3.0
                or actual_bbox[2] > expected_bbox[2] + 3.0
                or actual_bbox[3] > expected_bbox[3] + 3.0
            ):
                validation["projection_checks_passed"] = False

            masks_by_view[camera_id] = masks
            camera["instance_mask_bbox"] = actual_bbox
            camera["projected_bbox_px"] = expected_bbox
            camera["mask_pixels"] = int(union_mask.sum())
            camera["mask_unknown_pixels"] = unknown_count
            for obj in source["objects"]:
                object_id = obj["object_id"]
                mask = masks[obj["instance_id"]]
                visible_pixels = int(mask.sum())
                obj.setdefault("_visible_pixels_by_view", {})[camera_id] = visible_pixels
                if visible_pixels > 0:
                    visibility[object_id].append(camera_id)
                mask_path = (
                    scene_dir / "masks" / object_id / f"{camera_id}.png"
                )
                mask_path.parent.mkdir(parents=True, exist_ok=True)
                image_for_mask(mask).save(mask_path)

            intrinsic = np.asarray(camera["intrinsics"], dtype=np.float64)
            world_to_camera = np.asarray(
                camera["extrinsics_world_to_camera"], dtype=np.float64
            )
            rotation = world_to_camera[:3, :3]
            orthonormal_error = float(
                np.max(np.abs(rotation.T @ rotation - np.eye(3)))
            )
            determinant = float(np.linalg.det(rotation))
            if orthonormal_error > 1e-5 or abs(determinant - 1.0) > 1e-5:
                validation["all_cameras_orthonormal"] = False
            camera_to_world = np.eye(4, dtype=np.float64)
            camera_to_world[:3, :3] = rotation.T
            camera_to_world[:3, 3] = -rotation.T @ world_to_camera[:3, 3]
            camera["extrinsics_camera_to_world"] = camera_to_world.tolist()
            camera["intrinsics"] = intrinsic.tolist()
            camera["orthonormal_error"] = orthonormal_error
            camera["rotation_determinant"] = determinant

            rgb_path = scene_dir / camera["image_path"]
            depth_path = scene_dir / camera["depth_path"]
            with Image.open(rgb_path) as rgb:
                if rgb.size != (width, height):
                    raise ValueError(f"{rgb_path}: RGB size mismatch")
            if depth_path.stat().st_size < 128:
                raise ValueError(f"{depth_path}: depth EXR is missing or empty")

        overlaps = []
        previous_union = None
        for camera in cameras:
            camera_id = camera["camera_id"]
            union = np.zeros((height, width), dtype=np.bool_)
            for object_id in object_ids:
                union |= masks_by_view[camera_id][object_id]
            if previous_union is not None:
                intersection = int(np.logical_and(previous_union, union).sum())
                union_count = int(np.logical_or(previous_union, union).sum())
                smaller_count = min(
                    int(previous_union.sum()),
                    int(union.sum()),
                )
                overlap = intersection / smaller_count if smaller_count else 0.0
                iou = intersection / union_count if union_count else 0.0
                overlaps.append(overlap)
                camera["overlap_with_previous"] = overlap
                camera["iou_with_previous"] = iou
                camera["overlap_metric"] = "intersection / min(mask area)"
            else:
                camera["overlap_with_previous"] = None
                camera["iou_with_previous"] = None
            previous_union = union
        minimum_overlap = min(overlaps) if overlaps else 0.0
        validation["minimum_adjacent_mask_overlap"] = min(
            validation["minimum_adjacent_mask_overlap"], minimum_overlap
        )
        if minimum_overlap < capture["minimum_adjacent_overlap"]:
            raise ValueError(
                f"{scene_id}: adjacent view overlap {minimum_overlap:.3f} < "
                f"{capture['minimum_adjacent_overlap']:.3f}"
            )

        objects_output = []
        for object_index, obj in enumerate(source["objects"]):
            object_id = obj["object_id"]
            dimensions = [float(value) for value in obj["dimensions_m"]]
            volume = math.prod(dimensions)
            mesh_path = scene_dir / "meshes" / f"{object_id}.obj"
            occupancy_path = scene_dir / "occupancy" / f"{object_id}.npz"
            write_obj(mesh_path, dimensions)
            occupancy_info = make_occupancy(occupancy_path, dimensions)
            visible_pixels = obj.pop("_visible_pixels_by_view")
            if not visibility[object_id]:
                validation["all_objects_visible"] = False
            objects_output.append(
                {
                    **obj,
                    "transform_world": {
                        "rotation_xyz_deg": obj["rotation_deg_xyz"],
                        "rotation_matrix": rotation_xyz_deg(
                            obj["rotation_deg_xyz"]
                        ).tolist(),
                        "translation_m": obj["position_m"],
                    },
                    "volume_m3": volume,
                    "visibility_views": visibility[object_id],
                    "visible_pixels_by_view": visible_pixels,
                    "mask_rgb_linear": source["mask_palette"][object_index],
                    "mesh_frame": "object-local",
                    "occupancy_frame": "object-local",
                    "occupancy_info": occupancy_info,
                }
            )

        camera_ids = [camera["camera_id"] for camera in cameras]
        write_json(
            scene_dir / "cameras.json",
            {
                "scene_id": scene_id,
                "resolution": [width, height],
                "intrinsics_convention": "OpenCV pinhole pixel coordinates",
                "extrinsics_convention": (
                    "4x4 world-to-camera; camera-to-world also provided; metres"
                ),
                "camera_axis_convention": capture["camera_convention"],
                "world_frame": config["world_frame"],
                "capture_protocol": capture,
                "cameras": cameras,
            },
        )
        write_json(
            scene_dir / "objects.json",
            {
                "scene_id": scene_id,
                "units": "metre",
                "world_frame": config["world_frame"],
                "objects": objects_output,
            },
        )
        make_preview(scene_dir, camera_ids)
        scene_summaries.append(
            {
                "scene_id": scene_id,
                "purpose": source["purpose"],
                "views": len(cameras),
                "objects": len(objects_output),
                "minimum_adjacent_mask_overlap": minimum_overlap,
                "rgb": "images/",
                "depth": "depth/",
                "cameras": "cameras.json",
                "objects": "objects.json",
                "preview": "preview.jpg",
            }
        )

    validation["scene_count"] = len(scene_summaries)
    validation["view_count_per_scene"] = capture["views_per_scene"]
    if not all(
        validation[key]
        for key in (
            "all_masks_binary",
            "all_cameras_orthonormal",
            "projection_checks_passed",
            "all_objects_visible",
        )
    ):
        raise ValueError(f"Dataset validation failed: {validation}")

    for scene_source in scene_sources:
        raw_dir = dataset_dir / "scenes" / scene_source["scene_id"] / "_mask_raw"
        if raw_dir.exists():
            shutil.rmtree(raw_dir)

    status = {}
    status_source = dataset_dir / "_run_status.json"
    if status_source.exists():
        status = read_json(status_source)
        status["state"] = "complete_finalized"
        write_json(dataset_dir / "run_status.json", status)
        status_source.unlink()

    unrelated = {
        "manifest.json",
        "manifest.sha256",
        "published_latest.json",
    }
    for path in sorted(dataset_dir.rglob("*")):
        if path.is_file() and path.name not in unrelated:
            all_hashes[path.relative_to(dataset_dir).as_posix()] = sha256(path)

    manifest = {
        "schema_version": config["schema_version"],
        "dataset_id": config["dataset_id"],
        "run_id": dataset_dir.name,
        "split": config["split"],
        "seed": config["seed"],
        "generator": {
            "name": "warehouse-sim-benchmark",
            "version": config["generator_version"],
            "git_commit": git_value(["rev-parse", "HEAD"]),
            "unreal_engine_version": status.get("engine_version", ""),
            "python_version": sys.version.split()[0],
            "plugins": {
                "PythonScriptPlugin": "5.7.4",
                "EditorScriptingUtilities": "5.7.4",
            },
        },
        "coordinate_system": config["world_frame"],
        "capture_protocol": {
            **capture,
            "rig": "nominally fixed intrinsics; close-up camera distance is fit per scene",
            "anti_aliasing": "disabled for RGB; instance masks are point-sampled binary",
            "gamma": "RGB is UE final-color LDR (sRGB); depth is linear UE world units in EXR.R",
        },
        "scene_config": {
            "path": config_path.relative_to(REPO_ROOT).as_posix(),
            "sha256": sha256(config_path),
        },
        "scenes": scene_summaries,
        "validation": validation,
        "asset_policy": {
            "repository_visibility": "private",
            "third_party_fab_assets_used": False,
            "target_asset_source": "source-placeholder:UE5.7/Engine/BasicShapes/Cube",
            "redistribution": "not approved; generated dataset is local/private",
        },
        "warnings": [],
        "files": all_hashes,
    }
    manifest_path = dataset_dir / "manifest.json"
    write_json(manifest_path, manifest)
    manifest_hash = sha256(manifest_path)
    (dataset_dir / "manifest.sha256").write_text(
        f"{manifest_hash}  manifest.json\n", encoding="ascii"
    )
    latest = dataset_dir.parent / "latest_run.json"
    write_json(
        latest,
        {
            "run_dir": dataset_dir.relative_to(dataset_dir.parent).as_posix(),
            "manifest_sha256": manifest_hash,
        },
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs" / "smoke_scenes.json",
    )
    args = parser.parse_args()
    try:
        manifest = finalize(args.dataset, args.config)
    except Exception as error:
        write_json(
            args.dataset / "_run_status.json",
            {"state": "finalize_error", "error": repr(error)},
        )
        raise
    print(
        json.dumps(
            {
                "dataset": str(args.dataset.resolve()),
                "scenes": manifest["validation"]["scene_count"],
                "views_per_scene": manifest["validation"]["view_count_per_scene"],
                "minimum_adjacent_mask_overlap": manifest["validation"][
                    "minimum_adjacent_mask_overlap"
                ],
                "manifest_sha256": sha256(args.dataset / "manifest.json"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
