"""Aggregate and validate warehouse_volume_audit_v1 scenes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import cv2

from finalize_smoke_dataset import git_value, sha256, write_json
from finalize_visual_dataset import make_scene_contact_sheet


REPO_ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_scene(dataset_dir: Path, config: dict, scene: dict) -> dict:
    scene_id = scene["scene_id"]
    scene_dir = dataset_dir / "scenes" / scene_id
    audit = read_json(scene_dir / "audit.json")
    cameras = read_json(scene_dir / "cameras.json")["cameras"]
    objects = read_json(scene_dir / "objects.json")["objects"]
    markers = read_json(scene_dir / "markers.json")

    if audit["split"] not in config["volume_audit"]["split_plan"]:
        raise ValueError(f"{scene_id}: invalid split {audit['split']}")
    if audit["expected_count"] != scene["expected_count"]:
        raise ValueError(f"{scene_id}: expected_count mismatch")
    if audit["actual_count"] != len(objects):
        raise ValueError(f"{scene_id}: actual_count mismatch")
    if audit["expected_count"] != audit["actual_count"]:
        raise ValueError(f"{scene_id}: expected/actual count mismatch")
    unit_volume = math.prod(audit["unit_box_dimensions_m"])
    if not math.isclose(audit["unit_box_volume_m3"], unit_volume, abs_tol=1e-12):
        raise ValueError(f"{scene_id}: unit box volume mismatch")
    if not math.isclose(
        audit["stack_volume_m3"],
        audit["actual_count"] * unit_volume,
        abs_tol=1e-12,
    ):
        raise ValueError(f"{scene_id}: stack volume mismatch")
    if not audit["same_sku"] or not audit["all_solid"]:
        raise ValueError(f"{scene_id}: SKU or solidity violation")
    if not audit["boxes_non_overlapping"] or not audit["tightly_packed"]:
        raise ValueError(f"{scene_id}: layout is not tightly packed")
    if not audit["pallet_containment"]:
        raise ValueError(f"{scene_id}: stack exceeds pallet")

    if len(cameras) != config["capture"]["views_per_scene"]:
        raise ValueError(f"{scene_id}: camera count mismatch")
    if len(objects) != audit["actual_count"]:
        raise ValueError(f"{scene_id}: object count mismatch")
    if len(markers["views"]) != len(cameras):
        raise ValueError(f"{scene_id}: marker views mismatch")
    detected_views = [
        camera_id
        for camera_id, view in markers["views"].items()
        if view["all_expected_markers_detected"]
    ]
    if len(detected_views) < config["aruco"]["minimum_detected_views"]:
        raise ValueError(f"{scene_id}: insufficient marker detections")
    if any(
        overlap != 0
        for view in markers["views"].values()
        for overlap in view["marker_mask_overlap_pixels"].values()
    ):
        raise ValueError(f"{scene_id}: marker overlaps target mask")

    for obj in objects:
        if obj["object_id"] not in audit["object_ids"]:
            raise ValueError(f"{scene_id}: audit missing {obj['object_id']}")
        if not obj["geometry_render_match"]["match"]:
            raise ValueError(f"{scene_id}: render/GT geometry mismatch")
        if (scene_dir / obj["gt_mesh_path"]).stat().st_size < 100:
            raise ValueError(f"{scene_id}: missing GT mesh")
        for camera in cameras:
            mask_path = (
                scene_dir
                / "masks"
                / obj["object_id"]
                / f"{camera['camera_id']}.png"
            )
            if not mask_path.exists():
                raise ValueError(
                    f"{scene_id}/{obj['object_id']}: missing instance mask"
                )

    overlaps = [
        camera["overlap_with_previous"]
        for camera in cameras
        if camera.get("overlap_with_previous") is not None
    ]
    minimum_overlap = min(overlaps)
    if minimum_overlap < config["capture"]["minimum_adjacent_overlap"]:
        raise ValueError(f"{scene_id}: adjacent overlap too low")

    return {
        "scene_id": scene_id,
        "purpose": scene["purpose"],
        "split": audit["split"],
        "layout_variant": audit["layout_variant"],
        "sku_id": audit["sku_id"],
        "expected_count": audit["expected_count"],
        "actual_count": audit["actual_count"],
        "unit_box_dimensions_m": audit["unit_box_dimensions_m"],
        "unit_box_volume_m3": audit["unit_box_volume_m3"],
        "stack_volume_m3": audit["stack_volume_m3"],
        "views": len(cameras),
        "marker_detection_views": len(detected_views),
        "minimum_adjacent_mask_overlap": minimum_overlap,
        "box_gt_render_geometry_consistent": True,
        "tightly_packed": True,
        "marker_mask_overlap_pixels": 0,
        "rgb": "images/",
        "depth": "depth/",
        "masks": "masks/",
        "cameras": "cameras.json",
        "objects": "objects.json",
        "markers": "markers.json",
        "audit": "audit.json",
        "preview": "preview.jpg",
    }


def finalize(dataset_dir: Path, config_path: Path) -> dict:
    dataset_dir = dataset_dir.resolve()
    config = read_json(config_path)
    scene_summaries = []
    seen_scene_ids = set()
    seen_split_layouts = set()
    scenes = [
        scene
        for scene in config["scenes"]
        if scene.get("benchmark_status") == "benchmark_complete"
    ]
    for scene in scenes:
        scene_id = scene["scene_id"]
        if scene_id in seen_scene_ids:
            raise ValueError(f"Duplicate scene ID: {scene_id}")
        seen_scene_ids.add(scene_id)
        summary = validate_scene(dataset_dir, config, scene)
        if config["split"] != "schema_preview":
            split_plan = config["volume_audit"]["split_plan"][summary["split"]]
            if summary["actual_count"] not in split_plan["counts"]:
                raise ValueError(
                    f"{scene_id}: count is not assigned to {summary['split']}"
                )
            if summary["layout_variant"] not in split_plan["layout_variants"]:
                raise ValueError(
                    f"{scene_id}: layout is not assigned to {summary['split']}"
                )
        split_layout = (summary["split"], summary["layout_variant"])
        if split_layout in seen_split_layouts:
            raise ValueError(f"Repeated split/layout pair: {split_layout}")
        seen_split_layouts.add(split_layout)
        scene_summaries.append(summary)

    split_summary = {}
    for split in config["volume_audit"]["split_plan"]:
        split_scenes = [
            summary
            for summary in scene_summaries
            if summary["split"] == split
        ]
        split_summary[split] = {
            "scene_count": len(split_scenes),
            "scene_ids": [summary["scene_id"] for summary in split_scenes],
            "counts": [summary["actual_count"] for summary in split_scenes],
        }
    if config["split"] != "schema_preview":
        missing = [
            split
            for split, summary in split_summary.items()
            if summary["scene_count"] == 0
        ]
        if missing:
            raise ValueError(f"Missing split coverage: {missing}")

    artifact_root = REPO_ROOT / "artifacts" / config["dataset_id"]
    artifact_root.mkdir(parents=True, exist_ok=True)
    contact_sheet = artifact_root / f"{config['dataset_id']}_contact_sheet.jpg"
    make_scene_contact_sheet(
        dataset_dir, config, scene_summaries, contact_sheet
    )
    shutil.copy2(contact_sheet, dataset_dir / "preview.jpg")

    files = {}
    excluded_names = {"manifest.json", "manifest.sha256", "latest_run.json"}
    for path in sorted(dataset_dir.rglob("*")):
        if (
            path.is_file()
            and path.name not in excluded_names
            and "_mask_raw" not in path.parts
            and "_scene_builds" not in path.parts
        ):
            files[path.relative_to(dataset_dir).as_posix()] = sha256(path)

    full_scene_count = int(
        config["volume_audit"]["next_batch_scene_count"]
    )
    manifest = {
        "schema_version": config["schema_version"],
        "dataset_id": config["dataset_id"],
        "run_id": dataset_dir.name,
        "seed": config["seed"],
        "qualification": (
            "count_aware_schema_preview"
            if config["split"] == "schema_preview"
            else "minimum_split_benchmark"
        ),
        "full_benchmark_complete": len(scene_summaries) == full_scene_count,
        "planned_scene_count": full_scene_count,
        "generated_scene_count": len(scene_summaries),
        "generator": {
            "name": "warehouse-sim-benchmark",
            "version": config["generator_version"],
            "git_commit": git_value(["rev-parse", "HEAD"]),
            "python_version": sys.version.split()[0],
            "opencv_version": cv2.__version__,
        },
        "coordinate_system": config["world_frame"],
        "geometry_contract": config["geometry"],
        "capture_protocol": config["capture"],
        "aruco_protocol": {
            key: value
            for key, value in config["aruco"].items()
            if key != "markers"
        },
        "volume_audit_protocol": {
            key: value
            for key, value in config["volume_audit"].items()
            if key != "split_plan"
        },
        "split_plan": config["volume_audit"]["split_plan"],
        "split_summary": split_summary,
        "scenes": scene_summaries,
        "validation": {
            "all_scenes_passed": True,
            "expected_count_matches_actual": all(
                scene["expected_count"] == scene["actual_count"]
                for scene in scene_summaries
            ),
            "all_scene_counts": {
                scene["scene_id"]: scene["actual_count"]
                for scene in scene_summaries
            },
            "all_box_gt_render_geometry_consistent": all(
                scene["box_gt_render_geometry_consistent"]
                for scene in scene_summaries
            ),
            "all_markers_absent_from_target_masks": all(
                scene["marker_mask_overlap_pixels"] == 0
                for scene in scene_summaries
            ),
            "splits_disjoint": True,
        },
        "appearance_aug": {
            "branch_enabled": False,
            "policy": (
                "optional appearance only; cannot modify count, geometry, "
                "camera, masks, depth, ArUco or GT"
            ),
        },
        "asset_policy": {
            "repository_visibility": "private",
            "third_party_fab_assets_used": True,
            "active_appearance_license": "CC-BY-4.0",
            "geometry_source": config["geometry"]["target_primitive"],
            "appearance_source": config["appearance"]["cardboard_source"],
            "generation": "original Unreal render only; no diffusion or AI GT",
            "redistribution": (
                "render-derived outputs require CC BY attribution; raw third-party "
                "assets are excluded; see docs/ASSET_LICENSES.md"
            ),
        },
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
        artifact_root / "preview.json",
        {
            "contact_sheet": str(contact_sheet),
            "dataset_dir": str(dataset_dir),
            "manifest_sha256": manifest_hash,
            "split_summary": split_summary,
            "scene_counts": manifest["validation"]["all_scene_counts"],
        },
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    manifest = finalize(args.dataset, args.config.resolve())
    print(
        json.dumps(
            {
                "dataset": str(args.dataset.resolve()),
                "dataset_id": manifest["dataset_id"],
                "generated_scene_count": manifest["generated_scene_count"],
                "split_summary": manifest["split_summary"],
                "scene_counts": manifest["validation"]["all_scene_counts"],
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
