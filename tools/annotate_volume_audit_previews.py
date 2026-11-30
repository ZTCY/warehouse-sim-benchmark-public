"""Add per-instance wireframes and exploded layout diagrams to preview bundles."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from finalize_smoke_dataset import object_corners, project_corners, rotation_xyz_deg


REPO_ROOT = Path(__file__).resolve().parents[1]
COMPLETE_RUN = (
    REPO_ROOT
    / "datasets"
    / "warehouse_volume_audit_v1"
    / "min_split_run_d"
)
EDGE_PAIRS = (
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


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def font(size: int):
    path = Path(r"C:\Windows\Fonts\arial.ttf")
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def normalized(vector):
    vector = np.asarray(vector, dtype=np.float64)
    return vector / np.linalg.norm(vector)


def make_cameras(scene: dict, capture: dict, board: dict):
    corners = [
        corner
        for obj in scene["objects"]
        for corner in object_corners(obj)
    ]
    corners.extend(
        object_corners(
            {
                "dimensions_m": board["dimensions_m"],
                "rotation_deg_xyz": board["rotation_deg_xyz"],
                "position_m": board["center_m"],
            }
        )
    )
    points = np.asarray(corners, dtype=np.float64)
    minimum = points.min(axis=0)
    maximum = points.max(axis=0)
    center = (minimum + maximum) * 0.5
    radius = max(np.linalg.norm(point - center) for point in points)
    width = int(capture["width"])
    height = int(capture["height"])
    horizontal_fov = math.radians(capture["horizontal_fov_deg"])
    vertical_fov = 2.0 * math.atan(
        math.tan(horizontal_fov * 0.5) * height / width
    )
    distance = (
        radius
        / math.sin(min(horizontal_fov, vertical_fov) * 0.5)
        * capture["closeup_margin"]
    )
    arc_extent = math.radians(capture["arc_extent_deg"])
    elevation = math.radians(capture["elevation_deg"])
    fx = width * 0.5 / math.tan(horizontal_fov * 0.5)
    fy = height * 0.5 / math.tan(vertical_fov * 0.5)
    intrinsic = np.array(
        [[fx, 0.0, width * 0.5], [0.0, fy, height * 0.5], [0.0, 0.0, 1.0]]
    )
    cameras = []
    for index in range(int(capture["views_per_scene"])):
        fraction = index / (int(capture["views_per_scene"]) - 1)
        azimuth = -arc_extent + arc_extent * fraction
        horizontal_distance = distance * math.cos(elevation)
        position = center + np.array(
            [
                horizontal_distance * math.sin(azimuth),
                -horizontal_distance * math.cos(azimuth),
                distance * math.sin(elevation),
            ]
        )
        forward = normalized(center - position)
        right = normalized(np.cross(forward, [0.0, 0.0, 1.0]))
        down = np.cross(forward, right)
        rotation = np.stack([right, down, forward])
        translation = -rotation @ position
        world_to_camera = np.eye(4)
        world_to_camera[:3, :3] = rotation
        world_to_camera[:3, 3] = translation
        cameras.append(
            {
                "camera_id": f"cam_{index:03d}",
                "intrinsics": intrinsic.tolist(),
                "extrinsics_world_to_camera": world_to_camera.tolist(),
            }
        )
    return cameras


def load_photographic(scene: dict, bundle: Path):
    if scene["benchmark_status"] == "benchmark_complete":
        source = COMPLETE_RUN / "scenes" / scene["scene_id"] / "images"
        origin = "full_benchmark_artifact"
    else:
        source = bundle / "renders" / scene["scene_id"]
        origin = "unreal_preview_only"
    images = []
    for camera_id in ("cam_002", "cam_005"):
        path = source / f"{camera_id}.png"
        if not path.exists():
            raise FileNotFoundError(path)
        with Image.open(path) as source_image:
            images.append((camera_id, source_image.convert("RGB")))
    return images, origin


def draw_box_edges(image: Image.Image, camera: dict, objects: list[dict]):
    canvas = image.convert("RGBA")
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for index, obj in enumerate(objects):
        pixels = project_corners(object_corners(obj), camera)
        color = (
            (40, 255, 110, 185)
            if index % 2 == 0
            else (255, 215, 40, 195)
        )
        for start, end in EDGE_PAIRS:
            draw.line(
                [
                    tuple(float(value) for value in pixels[start]),
                    tuple(float(value) for value in pixels[end]),
                ],
                fill=color,
                width=1 if index % 2 == 0 else 2,
            )
    canvas.alpha_composite(overlay)
    return canvas.convert("RGB")


def annotated_scene_sheet(
    scene: dict,
    cameras: list[dict],
    views,
    status: str,
):
    width, height = 640, 480
    header, footer = 58, 48
    canvas = Image.new("RGB", (width * 2, height + header + footer), (20, 22, 24))
    for index, (camera_id, image) in enumerate(views):
        camera = cameras[2] if index == 0 else cameras[5]
        annotated = draw_box_edges(image, camera, scene["objects"])
        canvas.paste(annotated, (index * width, header))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle(
            (index * width + 8, header + 8, index * width + 92, header + 34),
            fill=(20, 22, 24),
        )
        draw.text(
            (index * width + 13, header + 10),
            camera_id,
            font=font(18),
            fill=(245, 245, 242),
        )
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, canvas.width, header), fill=(18, 20, 22))
    draw.text(
        (14, 8),
        scene["scene_id"],
        font=font(22),
        fill=(245, 245, 242),
    )
    draw.text(
        (14, 32),
        (
            f"{scene['split'].upper()}  |  COUNT {scene['expected_count']}  |  "
            f"{scene['layout_variant']}  |  {status}"
        ),
        font=font(18),
        fill=(190, 210, 220),
    )
    draw.rectangle(
        (0, canvas.height - footer, canvas.width, canvas.height),
        fill=(18, 20, 22),
    )
    draw.text(
        (14, canvas.height - footer + 13),
        (
            "GREEN / YELLOW LINES = INDIVIDUAL BOX INSTANCES "
            "(12 projected edges per configured box)"
        ),
        font=font(17),
        fill=(245, 245, 242),
    )
    return canvas


def diagram_camera(points):
    center = np.asarray(points).mean(axis=0)
    eye = center + np.array([3.2, -4.2, 3.0])
    forward = normalized(center - eye)
    right = normalized(np.cross(forward, [0.0, 0.0, 1.0]))
    down = np.cross(forward, right)
    rotation = np.stack([right, down, forward])
    translation = -rotation @ eye
    return {
        "intrinsics": [[900.0, 0.0, 800.0], [0.0, 900.0, 600.0], [0.0, 0.0, 1.0]],
        "extrinsics_world_to_camera": np.vstack(
            [np.column_stack([rotation, translation]), [0.0, 0.0, 0.0, 1.0]]
        ).tolist(),
    }


def iso_cube_pixels(obj: dict, center_xy, scale):
    local_corners = object_corners(
        {
            "dimensions_m": obj["dimensions_m"],
            "rotation_deg_xyz": obj["rotation_deg_xyz"],
            "position_m": [0.0, 0.0, 0.0],
        }
    )
    pixels = []
    for x, y, z in local_corners:
        pixels.append(
            (
                center_xy[0] + (x - y) * scale * 0.866,
                center_xy[1] + (x + y) * scale * 0.5 - z * scale,
            )
        )
    return pixels


def draw_iso_box(draw, obj, index, center_xy, scale):
    pixels = iso_cube_pixels(obj, center_xy, scale)
    fill = (
        (112, 218, 151, 210)
        if index % 2 == 0
        else (242, 207, 112, 210)
    )
    edge = (
        (14, 103, 48, 255)
        if index % 2 == 0
        else (145, 95, 8, 255)
    )
    faces = (
        ((0, 1, 3, 2), -1.0),
        ((4, 6, 7, 5), 1.0),
        ((0, 4, 5, 1), -0.5),
        ((2, 3, 7, 6), 0.5),
        ((0, 2, 6, 4), -0.5),
        ((1, 5, 7, 3), 0.5),
    )
    for face, _depth in sorted(faces, key=lambda item: item[1]):
        draw.polygon([pixels[item] for item in face], fill=fill)
    for start, end in EDGE_PAIRS:
        draw.line([pixels[start], pixels[end]], fill=edge, width=2)
    center = tuple(np.mean(np.asarray(pixels), axis=0))
    draw.ellipse(
        (center[0] - 10, center[1] - 9, center[0] + 10, center[1] + 9),
        fill=(248, 248, 243, 235),
        outline=edge,
        width=1,
    )
    text = str(index + 1)
    box = draw.textbbox((0, 0), text, font=font(12))
    draw.text(
        (center[0] - (box[2] - box[0]) * 0.5, center[1] - 7),
        text,
        font=font(12),
        fill=(20, 22, 24, 255),
    )


def make_layout_diagram(scene: dict):
    width, height = 800, 600
    objects = scene["objects"]
    layer_keys = sorted(
        {round(float(obj["position_m"][2]), 6) for obj in objects},
        reverse=True,
    )
    layer_groups = {
        z: [
            (index, obj)
            for index, obj in enumerate(objects)
            if round(float(obj["position_m"][2]), 6) == z
        ]
        for z in layer_keys
    }
    panel_columns = 3
    panel_rows = math.ceil(len(layer_keys) / panel_columns)
    margin = 16
    content_top = 92
    content_bottom = height - 48
    content_width = width - margin * 2
    content_height = content_bottom - content_top
    panel_width = (content_width - (panel_columns - 1) * margin) / panel_columns
    panel_height = (
        content_height - (panel_rows - 1) * margin
    ) / panel_rows
    max_dimension = max(max(obj["dimensions_m"]) for obj in objects)
    scale = min(58.0 / max_dimension, panel_height / 5.5)

    canvas = Image.new("RGB", (width, height), (244, 245, 241))
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for layer_index, layer_key in enumerate(layer_keys):
        panel_col = layer_index % panel_columns
        panel_row = layer_index // panel_columns
        panel_x = margin + panel_col * (panel_width + margin)
        panel_y = content_top + panel_row * (panel_height + margin)
        draw.rounded_rectangle(
            (
                panel_x,
                panel_y,
                panel_x + panel_width,
                panel_y + panel_height,
            ),
            radius=8,
            fill=(255, 255, 252, 235),
            outline=(180, 185, 181, 255),
            width=1,
        )
        draw.text(
            (panel_x + 10, panel_y + 8),
            f"LAYER {len(layer_keys) - layer_index}",
            font=font(15),
            fill=(40, 45, 46, 255),
        )
        layer_objects = layer_groups[layer_key]
        x_values = sorted(
            {round(float(obj["position_m"][0]), 6) for _, obj in layer_objects}
        )
        y_values = sorted(
            {round(float(obj["position_m"][1]), 6) for _, obj in layer_objects}
        )
        for index, obj in layer_objects:
            column = x_values.index(round(float(obj["position_m"][0]), 6))
            row = y_values.index(round(float(obj["position_m"][1]), 6))
            spacing_x = max(
                obj["dimensions_m"][0], obj["dimensions_m"][1]
            ) * scale * 1.5
            spacing_y = max(
                obj["dimensions_m"][1], obj["dimensions_m"][2]
            ) * scale * 1.4
            center_x = (
                panel_x
                + panel_width * 0.5
                + (column - (len(x_values) - 1) * 0.5) * spacing_x
            )
            center_y = (
                panel_y
                + 54
                + (row - (len(y_values) - 1) * 0.5) * spacing_y
            )
            draw_iso_box(
                draw,
                obj,
                index,
                (center_x, center_y),
                scale,
            )
    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, width, 82), fill=(20, 22, 24))
    draw.text(
        (18, 12),
        f"{scene['expected_count']} BOXES | {scene['layout_variant']}",
        font=font(30),
        fill=(245, 245, 242),
    )
    draw.text(
        (18, 50),
        f"{scene['split'].upper()} | exploded isometric view",
        font=font(19),
        fill=(185, 200, 210),
    )
    draw.rectangle((0, height - 42, width, height), fill=(20, 22, 24))
    draw.text(
        (18, height - 33),
        "NON-METRIC LAYOUT DIAGRAM - exploded positions are for visibility only",
        font=font(18),
        fill=(245, 245, 242),
    )
    return canvas


def overview_tile(scene: dict, annotated: Image.Image):
    tile_width, image_height, band_height = 480, 360, 92
    tile = Image.new(
        "RGB", (tile_width, image_height + band_height), (20, 22, 24)
    )
    single_view = annotated.crop((0, 58, 640, 538))
    tile.paste(
        single_view.resize((tile_width, image_height), Image.Resampling.LANCZOS),
        (0, 0),
    )
    draw = ImageDraw.Draw(tile)
    draw.text(
        (12, image_height + 8),
        f"{scene['expected_count']}  {scene['layout_variant'].upper()}",
        font=font(26),
        fill=(245, 245, 242),
    )
    draw.text(
        (12, image_height + 43),
        f"{scene['split'].upper()} | {scene['scene_id']}",
        font=font(17),
        fill=(182, 202, 212),
    )
    return tile


def make_grid(tiles, columns):
    gap = 12
    tile_width, tile_height = tiles[0].size
    rows = (len(tiles) + columns - 1) // columns
    canvas = Image.new(
        "RGB",
        (
            columns * tile_width + (columns + 1) * gap,
            rows * tile_height + (rows + 1) * gap,
        ),
        (208, 210, 206),
    )
    for index, tile in enumerate(tiles):
        row, column = divmod(index, columns)
        canvas.paste(
            tile,
            (
                gap + column * (tile_width + gap),
                gap + row * (tile_height + gap),
            ),
        )
    return canvas


def annotate_bundle(bundle: Path, config_path: Path):
    config = read_json(config_path)
    manifest_path = bundle / "preview_manifest.json"
    manifest = read_json(manifest_path)
    manifest_by_id = {
        item["scene_id"]: item for item in manifest["scenes"]
    }
    diagrams = {}
    annotated_by_scene = {}
    tiles = []
    split_tiles = {split: [] for split in config["volume_audit"]["split_plan"]}

    cameras_by_scene = {}
    for scene in config["scenes"]:
        cameras = make_cameras(scene, config["capture"], config["aruco"]["board"])
        cameras_by_scene[scene["scene_id"]] = cameras

    for scene in config["scenes"]:
        scene_id = scene["scene_id"]
        photographic, origin = load_photographic(scene, bundle)
        status = (
            "benchmark_complete"
            if scene["benchmark_status"] == "benchmark_complete"
            else "preview_only"
        )
        annotated = annotated_scene_sheet(
            scene, cameras_by_scene[scene_id], photographic, status
        )
        preview_dir = bundle / "previews" / scene_id
        preview_dir.mkdir(parents=True, exist_ok=True)
        annotated_path = preview_dir / "annotated_preview.jpg"
        annotated.save(annotated_path, quality=94, subsampling=0)

        diagram = make_layout_diagram(scene)
        diagram_path = preview_dir / "layout_diagram.png"
        diagram.save(diagram_path, format="PNG", compress_level=9)
        diagrams[scene_id] = diagram
        annotated_by_scene[scene_id] = annotated

        tile = overview_tile(scene, annotated)
        tiles.append(tile)
        split_tiles[scene["split"]].append(tile)

        entry = manifest_by_id[scene_id]
        entry["photographic_preview"] = entry["preview_path"]
        entry["annotated_preview"] = str(annotated_path)
        entry["layout_diagram"] = str(diagram_path)
        entry["photographic_source"] = origin
        entry["annotation_legend"] = (
            "green/yellow lines = individual configured box instances"
        )

    overview = make_grid(tiles, 4)
    footer = 50
    final = Image.new("RGB", (overview.width, overview.height + footer), (20, 22, 24))
    final.paste(overview, (0, 0))
    draw = ImageDraw.Draw(final)
    draw.text(
        (16, overview.height + 12),
        (
            "warehouse_volume_audit_v1 | 20/20 annotated previews | "
            "green/yellow = individual boxes | 3 complete + 17 TBD"
        ),
        font=font(20),
        fill=(245, 245, 242),
    )
    overview_path = bundle / "warehouse_volume_audit_v1_annotated_overview.jpg"
    final.save(overview_path, quality=93, subsampling=0)

    annotated_sheets = {}
    sheet_dir = bundle / "contact_sheets_annotated"
    sheet_dir.mkdir(parents=True, exist_ok=True)
    for split, split_tile_list in split_tiles.items():
        sheet = make_grid(split_tile_list, 2)
        path = sheet_dir / f"{split}.jpg"
        sheet.save(path, quality=93, subsampling=0)
        annotated_sheets[split] = str(path)

    diagram_tiles = []
    for scene in config["scenes"]:
        diagram = diagrams[scene["scene_id"]].resize(
            (400, 300), Image.Resampling.LANCZOS
        )
        diagram_tiles.append(diagram)
    diagram_grid = make_grid(diagram_tiles, 4)
    diagram_overview_path = bundle / "warehouse_volume_audit_v1_layout_diagrams_overview.jpg"
    diagram_grid.save(diagram_overview_path, quality=93, subsampling=0)

    manifest["overview_contact_sheet_annotated"] = str(overview_path)
    manifest["split_contact_sheets_annotated"] = annotated_sheets
    manifest["layout_diagrams_overview"] = str(diagram_overview_path)
    manifest["annotation_policy"] = (
        "photographic previews remain unchanged; annotated previews overlay "
        "all configured box instances; layout diagrams are non-metric and exploded"
    )
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (bundle / "preview_manifest.sha256").write_text(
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
    bundle = args.bundle.resolve()
    manifest = annotate_bundle(bundle, args.config.resolve())
    print(
        json.dumps(
            {
                "preview_manifest": str(bundle / "preview_manifest.json"),
                "annotated_overview": manifest[
                    "overview_contact_sheet_annotated"
                ],
                "diagram_overview": manifest["layout_diagrams_overview"],
                "annotated_scenes": len(manifest["scenes"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
