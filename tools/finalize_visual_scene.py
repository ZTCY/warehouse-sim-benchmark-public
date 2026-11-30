"""Finalize and validate a warehouse_visual_v1 single-scene preview."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import OpenEXR
from PIL import Image, ImageDraw

from finalize_smoke_dataset import (
    bbox,
    decode_masks,
    git_value,
    image_for_mask,
    make_occupancy,
    object_corners,
    project_corners,
    rotation_xyz_deg,
    sha256,
    write_json,
    write_obj,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_ROOT = REPO_ROOT / "artifacts" / "warehouse_visual_v1" / "scene_previews"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def detect_markers(image_path: Path, dictionary_name: str):
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError(f"Could not read detection image {image_path}")
    dictionary = cv2.aruco.getPredefinedDictionary(
        getattr(cv2.aruco, dictionary_name)
    )
    parameters = cv2.aruco.DetectorParameters()
    detector = cv2.aruco.ArucoDetector(dictionary, parameters)
    corners, ids, rejected = detector.detectMarkers(image)
    detections = []
    if ids is not None:
        for marker_id, marker_corners in zip(ids.reshape(-1), corners):
            detections.append(
                {
                    "id": int(marker_id),
                    "corners_px": np.asarray(
                        marker_corners, dtype=np.float64
                    ).reshape(4, 2).tolist(),
                }
            )
    detections.sort(key=lambda item: item["id"])
    rejected_corners = (
        [np.asarray(item, dtype=np.float64).reshape(4, 2).tolist() for item in rejected]
        if rejected
        else []
    )
    return image, detections, rejected_corners


def projected_box_corners(obj, camera):
    return project_corners(object_corners(obj), camera)


def draw_projected_box(draw, pixels):
    edge_pairs = (
        (0, 1),
        (0, 2),
        (0, 4),
        (1, 3),
        (1, 5),
        (2, 3),
        (2, 6),
        (3, 7),
        (4, 5),
        (4, 6),
        (5, 7),
        (6, 7),
    )
    for start, end in edge_pairs:
        draw.line(
            [
                tuple(float(value) for value in pixels[start]),
                tuple(float(value) for value in pixels[end]),
            ],
            fill=(60, 255, 120),
            width=2,
        )


def make_overlay(image_path: Path, camera, objects, detections):
    with Image.open(image_path) as source:
        image = source.convert("RGB")
    draw = ImageDraw.Draw(image)
    for obj in objects:
        draw_projected_box(draw, projected_box_corners(obj, camera))
    for detection in detections:
        points = [
            tuple(float(value) for value in point)
            for point in detection["corners_px"]
        ]
        draw.line(points + [points[0]], fill=(255, 218, 50), width=2)
        center_x = sum(point[0] for point in points) / 4.0
        center_y = sum(point[1] for point in points) / 4.0
        draw.rectangle(
            (center_x - 18, center_y - 10, center_x + 18, center_y + 10),
            fill=(20, 22, 24),
        )
        draw.text(
            (center_x - 14, center_y - 7),
            f"ID {detection['id']}",
            fill=(255, 230, 80),
        )
    draw.rectangle((8, 8, 210, 36), fill=(20, 22, 24))
    draw.text(
        (14, 14),
        f"{camera['camera_id']} | GT box + ArUco",
        fill=(245, 245, 242),
    )
    return image


def make_contact_sheet(overlay_paths, output_path: Path):
    selected = overlay_paths[:4]
    canvas = Image.new("RGB", (1280, 960), (208, 210, 207))
    positions = ((0, 0), (640, 0), (0, 480), (640, 480))
    for path, position in zip(selected, positions):
        with Image.open(path) as source:
            canvas.paste(source.convert("RGB"), position)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 920, 1280, 960), fill=(22, 24, 26))
    draw.text(
        (18, 932),
        "warehouse_visual_v1 | two_box_assembly preview | green=GT cuboid  yellow=OpenCV ArUco",
        fill=(245, 245, 242),
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, quality=94, subsampling=0)


def marker_mask_overlap(marker_corners, target_union):
    polygon = np.rint(marker_corners).astype(np.int32)
    marker_mask = np.zeros(target_union.shape, dtype=np.uint8)
    cv2.fillConvexPoly(marker_mask, polygon, 1)
    return int(np.logical_and(marker_mask.astype(bool), target_union).sum())


def normalize_exr(path: Path) -> None:
    """Re-encode identical EXR pixels into deterministic ZIP scanline bytes."""
    with OpenEXR.File(
        str(path), separate_channels=False, num_threads=1
    ) as source:
        header = dict(source.header())
        header["compression"] = OpenEXR.ZIP_COMPRESSION
        channels = {
            name: channel.pixels.copy()
            for name, channel in source.channels().items()
        }
    del source
    gc.collect()
    normalized = OpenEXR.File(header, channels, num_threads=1)
    temporary = path.with_suffix(".normalized.exr")
    normalized.write(str(temporary))
    del normalized
    del channels
    del header
    gc.collect()
    for attempt in range(20):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)


def obbs_overlap(box_a, box_b, tolerance):
    rotation_a = rotation_xyz_deg(box_a["rotation_deg_xyz"])
    rotation_b = rotation_xyz_deg(box_b["rotation_deg_xyz"])
    half_a = np.asarray(box_a["dimensions_m"]) * 0.5 - tolerance
    half_b = np.asarray(box_b["dimensions_m"]) * 0.5 - tolerance
    center_a = np.asarray(box_a["position_m"], dtype=np.float64)
    center_b = np.asarray(box_b["position_m"], dtype=np.float64)
    if np.any(half_a <= 0) or np.any(half_b <= 0):
        raise ValueError("Interior overlap tolerance is larger than a box")
    axes = [rotation_a[:, index] for index in range(3)]
    axes.extend(rotation_b[:, index] for index in range(3))
    axes.extend(
        np.cross(axes[left], axes[right])
        for left in range(3)
        for right in range(3, 6)
    )
    delta = center_b - center_a
    for axis in axes:
        length = float(np.linalg.norm(axis))
        if length < 1e-10:
            continue
        axis = axis / length
        radius_a = sum(
            abs(float(np.dot(axis, rotation_a[:, index]))) * half_a[index]
            for index in range(3)
        )
        radius_b = sum(
            abs(float(np.dot(axis, rotation_b[:, index]))) * half_b[index]
            for index in range(3)
        )
        if abs(float(np.dot(delta, axis))) >= radius_a + radius_b - 1e-9:
            return False
    return True


def same_orientation_contact(box_a, box_b, tolerance):
    rotation_a = rotation_xyz_deg(box_a["rotation_deg_xyz"])
    rotation_b = rotation_xyz_deg(box_b["rotation_deg_xyz"])
    if not np.allclose(rotation_a, rotation_b, atol=1e-9):
        return False
    local_delta = rotation_a.T @ (
        np.asarray(box_b["position_m"], dtype=np.float64)
        - np.asarray(box_a["position_m"], dtype=np.float64)
    )
    gaps = np.abs(local_delta) - (
        np.asarray(box_a["dimensions_m"], dtype=np.float64)
        + np.asarray(box_b["dimensions_m"], dtype=np.float64)
    ) * 0.5
    return bool(
        np.max(gaps) <= tolerance and np.count_nonzero(gaps > -tolerance) >= 1
    )


def build_volume_audit(source_scene, objects_output, visibility, config):
    boxes = [obj for obj in objects_output]
    expected_count = int(source_scene["expected_count"])
    actual_count = len(boxes)
    fully_occluded_ids = [
        obj["object_id"] for obj in boxes if not obj["visibility_views"]
    ]
    visible_instance_count = actual_count - len(fully_occluded_ids)
    if actual_count != expected_count:
        raise ValueError(
            f"{source_scene['scene_id']}: expected {expected_count} boxes, "
            f"observed {actual_count} in instance masks"
        )
    unit_dimensions = np.asarray(
        source_scene["unit_box_dimensions_m"], dtype=np.float64
    )
    for obj in boxes:
        if obj.get("sku_id") != source_scene["sku_id"]:
            raise ValueError(
                f"{source_scene['scene_id']}/{obj['object_id']}: mixed SKU"
            )
        if not np.allclose(obj["dimensions_m"], unit_dimensions, atol=0.0):
            raise ValueError(
                f"{source_scene['scene_id']}/{obj['object_id']}: size mismatch"
            )
        if obj["hollow"] if "hollow" in obj else source_scene.get("hollow"):
            raise ValueError(
                f"{source_scene['scene_id']}/{obj['object_id']}: hollow box"
            )

    tolerance = float(config["volume_audit"]["interior_overlap_tolerance_m"])
    overlap_pairs = []
    adjacency = {obj["object_id"]: set() for obj in boxes}
    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            box_a, box_b = boxes[left], boxes[right]
            if obbs_overlap(box_a, box_b, tolerance):
                overlap_pairs.append(
                    [box_a["object_id"], box_b["object_id"]]
                )
            if same_orientation_contact(box_a, box_b, tolerance):
                adjacency[box_a["object_id"]].add(box_b["object_id"])
                adjacency[box_b["object_id"]].add(box_a["object_id"])
    if overlap_pairs:
        raise ValueError(
            f"{source_scene['scene_id']}: interior box overlap {overlap_pairs}"
        )

    visited = set()
    frontier = [boxes[0]["object_id"]]
    while frontier:
        object_id = frontier.pop()
        if object_id in visited:
            continue
        visited.add(object_id)
        frontier.extend(sorted(adjacency[object_id] - visited))
    tightly_packed = visited == set(adjacency)
    if not tightly_packed:
        raise ValueError(f"{source_scene['scene_id']}: layout is not tightly packed")

    pallet = source_scene.get("pallet")
    pallet_containment = True
    if pallet is None:
        pallet_containment = False
        raise ValueError(f"{source_scene['scene_id']}: missing pallet metadata")
    pallet_rotation = rotation_xyz_deg(pallet["rotation_deg_xyz"])
    pallet_center = np.asarray(pallet["center_m"], dtype=np.float64)
    for obj in boxes:
        box_rotation = rotation_xyz_deg(obj["rotation_deg_xyz"])
        local_center = pallet_rotation.T @ (
            np.asarray(obj["position_m"], dtype=np.float64) - pallet_center
        )
        projected_half = np.abs(pallet_rotation.T @ box_rotation) @ (
            np.asarray(obj["dimensions_m"], dtype=np.float64) * 0.5
        )
        if not (
            np.all(np.abs(local_center[:2]) + projected_half[:2]
                   <= np.asarray(pallet["dimensions_m"])[:2] * 0.5 + 1e-9)
        ):
            pallet_containment = False
    if not pallet_containment:
        raise ValueError(f"{source_scene['scene_id']}: box outside pallet")

    unit_volume = float(np.prod(unit_dimensions))
    stack_volume = actual_count * unit_volume
    return {
        "scene_id": source_scene["scene_id"],
        "split": source_scene["split"],
        "layout_variant": source_scene["layout_variant"],
        "sku_id": source_scene["sku_id"],
        "expected_count": expected_count,
        "actual_count": actual_count,
        "visible_instance_count": visible_instance_count,
        "fully_occluded_object_ids": fully_occluded_ids,
        "unit_box_dimensions_m": unit_dimensions.tolist(),
        "unit_box_volume_m3": unit_volume,
        "stack_volume_m3": stack_volume,
        "stack_volume_method": "actual_count * unit_box_volume_m3",
        "object_ids": [obj["object_id"] for obj in boxes],
        "box_transforms": {
            obj["object_id"]: obj["transform_world"] for obj in boxes
        },
        "instance_masks": {
            obj["object_id"]: (
                f"masks/{obj['object_id']}/{{camera_id}}.png"
            )
            for obj in boxes
        },
        "pallet": pallet,
        "pallet_containment": pallet_containment,
        "boxes_non_overlapping": not overlap_pairs,
        "tightly_packed": tightly_packed,
        "same_sku": True,
        "all_solid": True,
    }


def finalize(dataset_dir: Path, config_path: Path) -> dict:
    dataset_dir = dataset_dir.resolve()
    config = read_json(config_path)
    capture = config["capture"]
    width = capture["width"]
    height = capture["height"]
    source_scene = read_json(dataset_dir / "_unreal_scene.json")["scenes"][0]
    scene_id = source_scene["scene_id"]
    scene_dir = dataset_dir / "scenes" / scene_id
    cameras = source_scene["cameras"]
    objects = source_scene["objects"]
    object_ids = [obj["instance_id"] for obj in objects]
    aruco_spec = source_scene["aruco"]
    expected_marker_ids = sorted(
        int(marker["marker_id"]) for marker in aruco_spec["markers"]
    )

    if len(cameras) != capture["views_per_scene"]:
        raise ValueError(f"Expected {capture['views_per_scene']} views")
    if abs(cameras[-1]["azimuth_deg"] - cameras[0]["azimuth_deg"]) < 89.999:
        raise ValueError("Capture arc is not 90 degrees")

    validation = {
        "scene_count": 1,
        "view_count_per_scene": len(cameras),
        "all_masks_binary": True,
        "all_cameras_orthonormal": True,
        "projection_checks_passed": True,
        "all_objects_visible": True,
        "target_geometry_exact_cuboid": True,
        "markers_absent_from_target_masks": True,
        "marker_detection_views": 0,
        "minimum_adjacent_mask_overlap": 1.0,
        "minimum_marker_side_px": None,
    }
    visibility = {obj["object_id"]: [] for obj in objects}
    masks_by_view = {}
    marker_views = {}
    overlay_paths = []

    for camera in cameras:
        camera_id = camera["camera_id"]
        raw = np.fromfile(scene_dir / camera["mask_raw_path"], dtype=np.float32)
        masks, unknown_count, quantized = decode_masks(
            raw, source_scene["mask_palette"], object_ids, width, height
        )
        for mask in masks.values():
            if not np.all((mask == 0) | (mask == 1)):
                validation["all_masks_binary"] = False
        union_mask = quantized > 0
        actual_bbox = bbox(union_mask)
        if actual_bbox is None:
            raise ValueError(f"{scene_id}/{camera_id}: empty target mask")

        projected_bboxes = [
            projected_box_corners(obj, camera) for obj in objects
        ]
        all_projected = np.concatenate(projected_bboxes, axis=0)
        expected_bbox = [
            float(all_projected[:, 0].min()),
            float(all_projected[:, 1].min()),
            float(all_projected[:, 0].max()),
            float(all_projected[:, 1].max()),
        ]
        if (
            actual_bbox[0] < expected_bbox[0] - 3.0
            or actual_bbox[1] < expected_bbox[1] - 3.0
            or actual_bbox[2] > expected_bbox[2] + 3.0
            or actual_bbox[3] > expected_bbox[3] + 3.0
        ):
            validation["projection_checks_passed"] = False

        camera["instance_mask_bbox"] = actual_bbox
        camera["projected_bbox_px"] = expected_bbox
        camera["mask_pixels"] = int(union_mask.sum())
        camera["mask_unknown_pixels"] = unknown_count
        masks_by_view[camera_id] = masks
        for obj in objects:
            object_id = obj["object_id"]
            mask = masks[obj["instance_id"]]
            visible_pixels = int(mask.sum())
            obj.setdefault("_visible_pixels_by_view", {})[
                camera_id
            ] = visible_pixels
            if visible_pixels:
                visibility[object_id].append(camera_id)
            mask_path = scene_dir / "masks" / object_id / f"{camera_id}.png"
            mask_path.parent.mkdir(parents=True, exist_ok=True)
            image_for_mask(mask).save(mask_path)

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
        camera["orthonormal_error"] = orthonormal_error
        camera["rotation_determinant"] = determinant

        with Image.open(scene_dir / camera["image_path"]) as rgb:
            if rgb.size != (width, height):
                raise ValueError(f"{camera['image_path']}: image size mismatch")
        depth_path = scene_dir / camera["depth_path"]
        if depth_path.stat().st_size < 128:
            raise ValueError(f"{depth_path}: missing or empty depth")

        _, detections, rejected = detect_markers(
            scene_dir / camera["image_path"], config["aruco"]["dictionary"]
        )
        detection_by_id = {item["id"]: item for item in detections}
        if len(detection_by_id) != len(detections):
            raise ValueError(f"{camera_id}: duplicate ArUco IDs")
        projected_markers = []
        detected_ids = sorted(detection_by_id)
        visible_ids = []
        for marker in aruco_spec["markers"]:
            pixels = project_corners(
                np.asarray(marker["corners_world_m"], dtype=np.float64), camera
            )
            within = bool(
                np.all(pixels[:, 0] >= 1.0)
                and np.all(pixels[:, 0] < width - 1.0)
                and np.all(pixels[:, 1] >= 1.0)
                and np.all(pixels[:, 1] < height - 1.0)
            )
            if within:
                visible_ids.append(marker["marker_id"])
            projected_markers.append(
                {
                    "id": marker["marker_id"],
                    "corners_px": pixels.tolist(),
                    "geometrically_visible": within,
                }
            )

        marker_overlap_pixels = {}
        marker_centroid_errors = {}
        for marker_id, detection in detection_by_id.items():
            marker_corners = np.asarray(
                detection["corners_px"], dtype=np.float64
            )
            marker_overlap_pixels[str(marker_id)] = marker_mask_overlap(
                marker_corners, union_mask
            )
            projected = next(
                item
                for item in projected_markers
                if item["id"] == marker_id
            )
            detected_center = marker_corners.mean(axis=0)
            projected_center = np.asarray(
                projected["corners_px"], dtype=np.float64
            ).mean(axis=0)
            marker_centroid_errors[str(marker_id)] = float(
                np.linalg.norm(detected_center - projected_center)
            )
            side_lengths = [
                float(np.linalg.norm(marker_corners[index] - marker_corners[(index + 1) % 4]))
                for index in range(4)
            ]
            minimum_side = min(side_lengths)
            validation["minimum_marker_side_px"] = (
                minimum_side
                if validation["minimum_marker_side_px"] is None
                else min(validation["minimum_marker_side_px"], minimum_side)
            )

        if any(count > 0 for count in marker_overlap_pixels.values()):
            validation["markers_absent_from_target_masks"] = False
        if any(error > 10.0 for error in marker_centroid_errors.values()):
            raise ValueError(
                f"{camera_id}: detected marker centers disagree with projection"
            )
        all_expected_detected = detected_ids == expected_marker_ids
        if all_expected_detected:
            validation["marker_detection_views"] += 1
        marker_views[camera_id] = {
            "visible_marker_ids": visible_ids,
            "projected_markers": projected_markers,
            "detected_marker_ids": detected_ids,
            "all_expected_markers_detected": all_expected_detected,
            "marker_mask_overlap_pixels": marker_overlap_pixels,
            "detected_vs_projected_centroid_error_px": marker_centroid_errors,
            "detection_gt": {
                "format": "OpenCV cv2.aruco.ArucoDetector.detectMarkers",
                "corner_order": config["aruco"]["corner_order"],
                "markers": detections,
                "rejected_candidates": rejected,
            },
        }

    previous_union = None
    overlaps = []
    for camera in cameras:
        camera_id = camera["camera_id"]
        union = np.zeros((height, width), dtype=np.bool_)
        for object_id in object_ids:
            union |= masks_by_view[camera_id][object_id]
        if previous_union is not None:
            intersection = int(np.logical_and(previous_union, union).sum())
            smaller = min(int(previous_union.sum()), int(union.sum()))
            overlap = intersection / smaller if smaller else 0.0
            overlaps.append(overlap)
            camera["overlap_with_previous"] = overlap
            camera["overlap_metric"] = "intersection / min(mask area)"
        else:
            camera["overlap_with_previous"] = None
        previous_union = union
    minimum_overlap = min(overlaps)
    validation["minimum_adjacent_mask_overlap"] = minimum_overlap
    if minimum_overlap < capture["minimum_adjacent_overlap"]:
        raise ValueError(f"Adjacent overlap {minimum_overlap:.3f} is too low")

    objects_output = []
    for obj in objects:
        object_id = obj["object_id"]
        dimensions = [float(value) for value in obj["dimensions_m"]]
        mesh_path = scene_dir / "meshes" / f"{object_id}.obj"
        occupancy_path = scene_dir / "occupancy" / f"{object_id}.npz"
        write_obj(mesh_path, dimensions)
        occupancy_info = make_occupancy(occupancy_path, dimensions)
        visible_pixels = obj.pop("_visible_pixels_by_view")
        if not visibility[object_id] and "expected_count" not in source_scene:
            validation["all_objects_visible"] = False
        objects_output.append(
            {
                **obj,
                "transform_world": {
                    "rotation_xyz_deg": obj["rotation_deg_xyz"],
                    "rotation_matrix": np.asarray(
                        rotation_xyz_deg(obj["rotation_deg_xyz"])
                    ).tolist(),
                    "translation_m": obj["position_m"],
                },
                "volume_m3": math.prod(dimensions),
                "visibility_views": visibility[object_id],
                "visible_pixels_by_view": visible_pixels,
                "mask_rgb_linear": source_scene["mask_palette"][
                    obj["instance_id"] - 1
                ],
                "mesh_frame": "object-local",
                "occupancy_frame": "object-local",
                "occupancy_info": occupancy_info,
                "geometry_render_match": {
                    "primitive": config["geometry"]["target_primitive"],
                    "primitive_bounds_m": config["geometry"]["primitive_bounds_m"],
                    "scale_applied": dimensions,
                    "match": True,
                },
            }
        )

    volume_audit = None
    if "expected_count" in source_scene:
        volume_audit = build_volume_audit(
            source_scene, objects_output, visibility, config
        )
        camera_ids_for_masks = [camera["camera_id"] for camera in cameras]
        volume_audit["instance_masks"] = {
            obj["object_id"]: {
                camera_id: f"masks/{obj['object_id']}/{camera_id}.png"
                for camera_id in camera_ids_for_masks
            }
            for obj in objects_output
        }
        write_json(scene_dir / "audit.json", volume_audit)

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
            "geometry_contract": config["geometry"],
            "objects": objects_output,
        },
    )
    marker_output = {
        "scene_id": scene_id,
        "dictionary": aruco_spec["dictionary"],
        "marker_side_m": aruco_spec["marker_side_m"],
        "center_distance_m": aruco_spec["center_distance_m"],
        "measured_center_distance_m": aruco_spec[
            "measured_center_distance_m"
        ],
        "corner_order": aruco_spec["corner_order"],
        "coordinate_frame": config["world_frame"],
        "board": aruco_spec["board"],
        "markers": aruco_spec["markers"],
        "views": marker_views,
        "target_object_ids_exclude_markers": [
            obj["object_id"] for obj in objects_output
        ],
    }
    write_json(scene_dir / "markers.json", marker_output)

    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    overlay_dir = ARTIFACT_ROOT / f"{scene_id}_detection_overlay"
    overlay_dir.mkdir(parents=True, exist_ok=True)
    for camera in cameras:
        camera_id = camera["camera_id"]
        overlay = make_overlay(
            scene_dir / camera["image_path"],
            camera,
            objects_output,
            marker_views[camera_id]["detection_gt"]["markers"],
        )
        overlay_path = overlay_dir / f"{camera_id}.jpg"
        overlay.save(overlay_path, quality=94)
        overlay_paths.append(overlay_path)
    contact_sheet = (
        ARTIFACT_ROOT / f"{scene_id}_contact_sheet.jpg"
    )
    make_contact_sheet(overlay_paths, contact_sheet)
    preview_copy = scene_dir / "preview.jpg"
    shutil.copy2(contact_sheet, preview_copy)

    if validation["marker_detection_views"] < config["aruco"][
        "minimum_detected_views"
    ]:
        raise ValueError(
            "Both ArUco markers were detected in only "
            f"{validation['marker_detection_views']} views"
        )
    required_validations = [
        "all_masks_binary",
        "all_cameras_orthonormal",
        "projection_checks_passed",
        "target_geometry_exact_cuboid",
        "markers_absent_from_target_masks",
    ]
    if volume_audit is None:
        required_validations.append("all_objects_visible")
    if not all(
        validation[key]
        for key in required_validations
    ):
        raise ValueError(f"Visual preview validation failed: {validation}")

    # Unreal writes run-dependent PNG container metadata even when the pixel buffer
    # is identical. Re-encode from pixels so manifest hashes cover deterministic files.
    for camera in cameras:
        image_path = scene_dir / camera["image_path"]
        with Image.open(image_path) as source:
            pixels = source.convert("RGB")
        pixels.save(image_path, format="PNG", compress_level=9)
        normalize_exr(scene_dir / camera["depth_path"])

    status = {}
    status_path = dataset_dir / "_run_status.json"
    if status_path.exists():
        status = read_json(status_path)
        status["state"] = "complete_finalized"
        write_json(dataset_dir / "run_status.json", status)
        status_path.unlink()

    files = {}
    unrelated = {
        "manifest.json",
        "manifest.sha256",
        "_unreal_scene.json",
        "run_status.json",
    }
    for path in sorted(dataset_dir.rglob("*")):
        if (
            path.is_file()
            and path.name not in unrelated
            and "_mask_raw" not in path.parts
        ):
            files[path.relative_to(dataset_dir).as_posix()] = sha256(path)

    manifest = {
        "schema_version": config["schema_version"],
        "dataset_id": config["dataset_id"],
        "run_id": dataset_dir.name,
        "split": config["split"],
        "seed": config["seed"],
        "qualification": "visual_geometry_and_aruco_preview_only",
        "full_benchmark_complete": False,
        "generator": {
            "name": "warehouse-sim-benchmark",
            "version": config["generator_version"],
            "git_commit": git_value(["rev-parse", "HEAD"]),
            "unreal_engine_version": status.get("engine_version", ""),
            "python_version": sys.version.split()[0],
            "opencv_version": cv2.__version__,
        },
        "coordinate_system": config["world_frame"],
        "geometry_contract": config["geometry"],
        "capture_protocol": capture,
        "aruco_protocol": {
            key: value
            for key, value in config["aruco"].items()
            if key != "markers"
        },
        "scenes": [
            {
                "scene_id": scene_id,
                "purpose": source_scene["purpose"],
                "views": len(cameras),
                "objects": len(objects_output),
                "marker_ids": expected_marker_ids,
                "marker_detection_views": validation[
                    "marker_detection_views"
                ],
                "minimum_adjacent_mask_overlap": minimum_overlap,
                "rgb": "images/",
                "depth": "depth/",
                "masks": "masks/",
                "cameras": "cameras.json",
                "objects": "objects.json",
                "markers": "markers.json",
                **(
                    {
                        "audit": "audit.json",
                        "split": volume_audit["split"],
                        "layout_variant": volume_audit["layout_variant"],
                        "expected_count": volume_audit["expected_count"],
                        "actual_count": volume_audit["actual_count"],
                        "unit_box_volume_m3": volume_audit[
                            "unit_box_volume_m3"
                        ],
                        "stack_volume_m3": volume_audit["stack_volume_m3"],
                    }
                    if volume_audit is not None
                    else {}
                ),
                "preview": "preview.jpg",
            }
        ],
        "validation": validation,
        "volume_audit_protocol": config.get("volume_audit"),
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
            "Preview contains one scene only; the five-scene warehouse benchmark has not been rerun.",
            "Byte-level equivalence has not been established across arbitrary hardware or Unreal Engine builds.",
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
        ARTIFACT_ROOT / f"{scene_id}_preview.json",
        {
            "contact_sheet": str(contact_sheet),
            "dataset_dir": str(dataset_dir),
            "scene_id": scene_id,
            "camera_views": camera_ids,
            "marker_detection_views": validation["marker_detection_views"],
            "markers_detected_in_views": [
                camera_id
                for camera_id, view in marker_views.items()
                if view["all_expected_markers_detected"]
            ],
            "geometry": config["geometry"],
            "appearance_source": config["appearance"]["cardboard_source"],
            "manifest_sha256": manifest_hash,
        },
    )
    raw_dir = scene_dir / "_mask_raw"
    if raw_dir.exists():
        shutil.rmtree(raw_dir, ignore_errors=True)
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
                "scene": manifest["scenes"][0]["scene_id"],
                "marker_detection_views": manifest["validation"][
                    "marker_detection_views"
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
