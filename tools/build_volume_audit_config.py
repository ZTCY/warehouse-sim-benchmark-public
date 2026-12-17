"""Build the deterministic warehouse_volume_audit_v1 split configuration."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def rotated_xy(x, y, yaw_deg):
    yaw = math.radians(yaw_deg)
    return [
        x * math.cos(yaw) - y * math.sin(yaw),
        x * math.sin(yaw) + y * math.cos(yaw),
    ]


def grid_boxes(
    count,
    dimensions,
    columns,
    rows,
    layers,
    pallet_top_z,
    yaw_deg,
):
    if columns * rows * layers != count:
        raise ValueError("Grid dimensions do not produce requested count")
    box_ids = []
    for layer in range(layers):
        z = pallet_top_z + dimensions[2] * 0.5 + layer * dimensions[2]
        for row in range(rows):
            y = (row - (rows - 1) * 0.5) * dimensions[1]
            for column in range(columns):
                x = (column - (columns - 1) * 0.5) * dimensions[0]
                x_world, y_world = rotated_xy(x, y, yaw_deg)
                index = len(box_ids)
                box_ids.append(
                    {
                        "object_id": f"box_{index:03d}",
                        "class": "cuboid",
                        "sku_id": None,
                        "dimensions_m": dimensions,
                        "position_m": [x_world, y_world, z],
                        "rotation_deg_xyz": [0.0, 0.0, yaw_deg],
                    }
                )
    return box_ids


def scene(
    scene_id,
    split,
    layout_variant,
    sku_id,
    dimensions,
    count,
    columns,
    rows,
    layers,
    pallet_dimensions,
    yaw_deg=0.0,
    purpose="",
):
    pallet_height = 0.14
    objects = grid_boxes(
        count,
        dimensions,
        columns,
        rows,
        layers,
        pallet_height,
        yaw_deg,
    )
    for obj in objects:
        obj["sku_id"] = sku_id
    return {
        "scene_id": scene_id,
        "purpose": purpose,
        "split": split,
        "layout_variant": layout_variant,
        "sku_id": sku_id,
        "expected_count": count,
        "unit_box_dimensions_m": dimensions,
        "pallet": {
            "pallet_id": f"pallet_{scene_id}",
            "center_m": [0.0, 0.0, pallet_height * 0.5],
            "dimensions_m": pallet_dimensions,
            "rotation_deg_xyz": [0.0, 0.0, yaw_deg],
        },
        "objects": objects,
    }


def build(config_path: Path) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["split"] = "benchmark"
    config["generator_version"] = "0.2.0"
    config["capture"]["anti_aliasing"] = (
        "disabled for deterministic RGB; masks are point-sampled binary"
    )
    config["capture"]["exposure"] = "fixed manual exposure; auto-exposure disabled"
    config["volume_audit"]["minimum_split_coverage"] = True
    config["volume_audit"]["actual_count_source"] = (
        "target_instance_actor_count; fully occluded instances retain all-zero masks"
    )
    config["aruco"]["board"]["center_m"] = [1.05, -0.55, 0.9]
    config["aruco"]["board"]["rotation_deg_xyz"] = [90.0, 0.0, -25.0]
    config["aruco"]["board"]["dimensions_m"] = [1.0, 0.7, 0.02]
    layout_parameters = {
        "brick_grid": {
            "sku": "cardboard_box_standard_a",
            "dimensions": [0.4, 0.3, 0.25],
            "pallet": [1.3, 0.9, 0.14],
            "yaw": 0.0,
        },
        "tall_stack": {
            "sku": "cardboard_box_tall_a",
            "dimensions": [0.4, 0.3, 0.4],
            "pallet": [1.3, 0.9, 0.14],
            "yaw": 0.0,
        },
        "long_aspect": {
            "sku": "cardboard_box_long_a",
            "dimensions": [0.45, 0.28, 0.3],
            "pallet": [1.5, 1.0, 0.14],
            "yaw": 0.0,
        },
        "tilted_neat": {
            "sku": "cardboard_box_long_a",
            "dimensions": [0.45, 0.28, 0.3],
            "pallet": [1.5, 1.0, 0.14],
            "yaw": 5.0,
        },
    }
    completed_scene_ids = {
        "tune_count_018_brick_grid",
        "validation_count_024_tall_stack",
        "held_out_count_036_tilted_neat",
    }
    scenes = []
    for split, split_config in config["volume_audit"]["split_plan"].items():
        for count in split_config["counts"]:
            if count % 6:
                raise ValueError(f"Count {count} is not divisible by 6")
            layers = count // 6
            for layout in split_config["layout_variants"]:
                parameters = layout_parameters[layout]
                scene_id = f"{split}_count_{count:03d}_{layout}"
                pallet_dimensions = parameters["pallet"]
                if scene_id == "held_out_count_036_tilted_neat":
                    pallet_dimensions = [1.4, 1.0, 0.14]
                scene_config = scene(
                    scene_id,
                    split,
                    layout,
                    parameters["sku"],
                    parameters["dimensions"],
                    count,
                    3,
                    2,
                    layers,
                    pallet_dimensions,
                    yaw_deg=parameters["yaw"],
                    purpose=(
                        f"{count} identical solid boxes in a tightly packed "
                        f"{layout} pallet layout"
                    ),
                )
                scene_config["benchmark_status"] = (
                    "benchmark_complete"
                    if scene_id in completed_scene_ids
                    else "preview_only_tbd"
                )
                scenes.append(scene_config)
    if len(scenes) != 20:
        raise ValueError(f"Expected 20 scenes, generated {len(scenes)}")
    if completed_scene_ids != {
        scene["scene_id"]
        for scene in scenes
        if scene["benchmark_status"] == "benchmark_complete"
    }:
        raise ValueError("Completed scene coverage changed")
    config["scenes"] = scenes
    config["completed_scene_ids"] = sorted(completed_scene_ids)
    config["full_benchmark_complete"] = False
    config["benchmark_note"] = (
        "17 scenes are layout previews only and are TBD for full "
        "RGB/depth/mask/GT export; they are excluded from the accuracy denominator."
    )
    return config


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json",
    )
    args = parser.parse_args()
    config = build(args.config.resolve())
    args.config.write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            [
                {
                    "scene_id": scene["scene_id"],
                    "split": scene["split"],
                    "count": scene["expected_count"],
                    "layout": scene["layout_variant"],
                }
                for scene in config["scenes"]
            ],
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
