"""Compose layout previews and 20-scene coverage sheets."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from finalize_visual_scene import detect_markers


REPO_ROOT = Path(__file__).resolve().parents[1]
COMPLETE_RUN = (
    REPO_ROOT
    / "datasets"
    / "warehouse_volume_audit_v1"
    / "min_split_run_d"
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_scene_views(scene, bundle_root: Path):
    scene_id = scene["scene_id"]
    if scene["benchmark_status"] == "benchmark_complete":
        source_dir = COMPLETE_RUN / "scenes" / scene_id / "images"
        source = "full_benchmark_artifact"
    else:
        source_dir = bundle_root / "renders" / scene_id
        source = "unreal_preview_only"
    views = []
    for camera_id in ("cam_002", "cam_005"):
        path = source_dir / f"{camera_id}.png"
        if not path.exists():
            raise FileNotFoundError(path)
        views.append((camera_id, Image.open(path).convert("RGB")))
    return views, source


def scene_preview(scene, views, status_label: str):
    width, height = 640, 480
    header = 42
    canvas = Image.new("RGB", (width * 2, height + header), (24, 26, 28))
    for index, (camera_id, image) in enumerate(views):
        canvas.paste(image.resize((width, height), Image.Resampling.LANCZOS), (index * width, header))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle(
            (index * width + 8, header + 8, index * width + 126, header + 34),
            fill=(18, 20, 22),
        )
        draw.text(
            (index * width + 14, header + 14),
            camera_id,
            fill=(245, 245, 242),
        )
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, canvas.width, header), fill=(18, 20, 22))
    draw.text(
        (12, 8),
        (
            f"{scene['scene_id']} | {scene['split']} | "
            f"count={scene['expected_count']} | {scene['layout_variant']} | "
            f"{status_label}"
        ),
        fill=(245, 245, 242),
    )
    return canvas


def make_grid(images, columns, tile_size, gaps=8):
    tile_width, tile_height = tile_size
    rows = (len(images) + columns - 1) // columns
    canvas = Image.new(
        "RGB",
        (
            columns * tile_width + (columns + 1) * gaps,
            rows * tile_height + (rows + 1) * gaps,
        ),
        (206, 208, 204),
    )
    for index, image in enumerate(images):
        row, column = divmod(index, columns)
        x = gaps + column * (tile_width + gaps)
        y = gaps + row * (tile_height + gaps)
        canvas.paste(
            image.resize(tile_size, Image.Resampling.LANCZOS),
            (x, y),
        )
    return canvas


def make_bundle(bundle_root: Path, config_path: Path):
    config = read_json(config_path)
    scene_entries = []
    scene_images = {}
    split_images = {split: [] for split in config["volume_audit"]["split_plan"]}

    for scene in config["scenes"]:
        scene_id = scene["scene_id"]
        views, source = load_scene_views(scene, bundle_root)
        status = (
            "benchmark_complete"
            if scene["benchmark_status"] == "benchmark_complete"
            else "preview_only"
        )
        image = scene_preview(scene, views, status)
        preview_dir = bundle_root / "previews" / scene_id
        preview_dir.mkdir(parents=True, exist_ok=True)
        preview_path = preview_dir / "preview.jpg"
        image.save(preview_path, quality=93, subsampling=0)
        second_path = preview_dir / "second_view.jpg"
        views[1][1].save(second_path, quality=94)
        _, detections, _ = detect_markers(
            bundle_root / "previews" / scene_id / "second_view.jpg",
            config["aruco"]["dictionary"],
        )
        scene_entries.append(
            {
                "scene_id": scene_id,
                "split": scene["split"],
                "expected_count": scene["expected_count"],
                "layout_variant": scene["layout_variant"],
                "preview_path": str(preview_path),
                "second_view_path": str(second_path),
                "source": source,
                "status": status,
                "full_benchmark_eligible": status == "benchmark_complete",
                "preview_marker_ids": sorted(item["id"] for item in detections),
            }
        )
        scene_images[scene_id] = image
        split_images[scene["split"]].append(image)

    split_sheets = {}
    for split, images in split_images.items():
        columns = 2
        sheet = make_grid(images, columns, (640, 260))
        path = bundle_root / "contact_sheets" / f"{split}.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(path, quality=93, subsampling=0)
        split_sheets[split] = str(path)

    ordered = [scene_images[scene["scene_id"]] for scene in config["scenes"]]
    overview = make_grid(ordered, 4, (400, 162))
    footer = 46
    final_overview = Image.new(
        "RGB", (overview.width, overview.height + footer), (24, 26, 28)
    )
    final_overview.paste(overview, (0, 0))
    draw = ImageDraw.Draw(final_overview)
    draw.text(
        (12, overview.height + 12),
        (
            "warehouse_volume_audit_v1 | 20/20 layout coverage | "
            "3 benchmark_complete + 17 preview_only TBD"
        ),
        fill=(245, 245, 242),
    )
    overview_path = bundle_root / "warehouse_volume_audit_v1_20_scene_overview.jpg"
    final_overview.save(overview_path, quality=93, subsampling=0)

    manifest = {
        "dataset_id": config["dataset_id"],
        "preview_bundle_version": "1.0",
        "seed": config["seed"],
        "config_path": str(config_path),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "coverage": {"generated_scenes": 20, "planned_scenes": 20},
        "counts": {
            "benchmark_complete": sum(
                entry["status"] == "benchmark_complete"
                for entry in scene_entries
            ),
            "preview_only": sum(
                entry["status"] == "preview_only"
                for entry in scene_entries
            ),
        },
        "full_benchmark_complete": False,
        "accuracy_denominator_scene_ids": [
            entry["scene_id"]
            for entry in scene_entries
            if entry["full_benchmark_eligible"]
        ],
        "tbd_scene_ids": [
            entry["scene_id"]
            for entry in scene_entries
            if not entry["full_benchmark_eligible"]
        ],
        "split_contact_sheets": split_sheets,
        "overview_contact_sheet": str(overview_path),
        "scenes": scene_entries,
        "policy": (
            "preview_only scenes are layout previews and may not be included "
            "in full_benchmark_complete or accuracy denominators"
        ),
    }
    manifest_path = bundle_root / "preview_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (bundle_root / "preview_manifest.sha256").write_text(
        f"{hashlib.sha256(manifest_path.read_bytes()).hexdigest()}  preview_manifest.json\n",
        encoding="ascii",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json",
    )
    args = parser.parse_args()
    manifest = make_bundle(args.bundle.resolve(), args.config.resolve())
    print(
        json.dumps(
            {
                "preview_manifest": str(
                    args.bundle.resolve() / "preview_manifest.json"
                ),
                "overview": manifest["overview_contact_sheet"],
                "split_contact_sheets": manifest["split_contact_sheets"],
                "counts": manifest["counts"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
