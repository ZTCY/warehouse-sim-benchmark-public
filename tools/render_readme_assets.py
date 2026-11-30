"""Render deterministic README branding and the 20-scene layout gallery."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json"
DEFAULT_OUTPUT = REPO_ROOT / "assets"
SUPERSAMPLE = 2

INK = (7, 16, 21)
INK_2 = (12, 27, 34)
PANEL = (18, 37, 44)
PAPER = (246, 247, 241)
PAPER_2 = (232, 237, 230)
MUTED = (148, 166, 172)
WHITE = (246, 249, 244)
GREEN = (107, 214, 157)
GREEN_DARK = (24, 94, 61)
AMBER = (238, 178, 91)
AMBER_DARK = (119, 74, 17)
CYAN = (109, 199, 214)
BOX_TOP = (226, 174, 108)
BOX_LEFT = (173, 116, 69)
BOX_RIGHT = (197, 141, 82)
BOX_EDGE = (83, 58, 34)
PALLET_TOP = (151, 111, 72)
PALLET_SIDE = (96, 68, 45)

FONT_CANDIDATES = {
    "regular": (
        r"C:\Windows\Fonts\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ),
    "semibold": (
        r"C:\Windows\Fonts\seguisb.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
    "bold": (
        r"C:\Windows\Fonts\segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
    "mono": (
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
    ),
}

BADGES = (
    ("unreal", "UNREAL", "5.7.4", "#3A9FC4"),
    ("python", "PYTHON", "3.10+", "#4B8BBE"),
    ("git-lfs", "ASSETS", "GIT LFS", "#C56B3D"),
    ("matrix", "MATRIX", "3 / 20 COMPLETE", "#2E8B62"),
    ("scope", "SCOPE", "SOLID BOX", "#6B5A43"),
)

SELECTED_RENDERS = (
    {
        "scene_id": "tune_count_018_brick_grid",
        "count": 18,
        "layout_variant": "brick_grid",
        "split": "tune",
        "status": "benchmark_complete",
        "camera": "cam_002",
        "filename": "ue-18-brick-grid-cam002.png",
    },
    {
        "scene_id": "validation_count_024_tall_stack",
        "count": 24,
        "layout_variant": "tall_stack",
        "split": "validation",
        "status": "benchmark_complete",
        "camera": "cam_005",
        "filename": "ue-24-tall-stack-cam005.png",
    },
    {
        "scene_id": "held_out_count_036_tilted_neat",
        "count": 36,
        "layout_variant": "tilted_neat",
        "split": "held_out",
        "status": "benchmark_complete",
        "camera": "cam_005",
        "filename": "ue-36-tilted-neat-cam005.png",
    },
)

SELECTED_HIGHLIGHTS = (
    {
        "scene_id": "tune_count_018_brick_grid",
        "source_view": "second_view",
        "filename": "ue-18-brick-grid-second-view.jpg",
    },
    {
        "scene_id": "validation_count_024_tall_stack",
        "source_view": "second_view",
        "filename": "ue-24-tall-stack-second-view.jpg",
    },
    {
        "scene_id": "tune_count_018_long_aspect",
        "source_view": "second_view",
        "filename": "ue-18-long-aspect-second-view.jpg",
    },
    {
        "scene_id": "held_out_count_036_tilted_neat",
        "source_view": "second_view",
        "filename": "ue-36-tilted-neat-second-view.jpg",
    },
)

EVIDENCE_SCENE_ID = "tune_count_018_brick_grid"
EVIDENCE_CAMERA = "cam_004"
OUTPUT_EVIDENCE_SOURCES = (
    {
        "role": "rgb",
        "label": "RGB CAPTURE",
        "filename": "ue-18-brick-grid-cam004-rgb.png",
    },
    {
        "role": "instance_masks",
        "label": "PER-OBJECT MASKS",
        "filename": "ue-18-brick-grid-cam004-instance-masks.png",
    },
    {
        "role": "linear_depth",
        "label": "LINEAR DEPTH",
        "filename": "ue-18-brick-grid-cam004-linear-depth.png",
    },
)


@lru_cache(maxsize=256)
def font(size: int, family: str = "regular") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES[family]:
        path = Path(candidate)
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


class Canvas:
    """Small logical-coordinate canvas with deterministic supersampling."""

    def __init__(self, width: int, height: int, background=INK):
        self.width = width
        self.height = height
        self.image = Image.new(
            "RGB",
            (width * SUPERSAMPLE, height * SUPERSAMPLE),
            background,
        )
        self.draw = ImageDraw.Draw(self.image)

    def _xy(self, point):
        return tuple(
            int(round(float(value) * SUPERSAMPLE)) for value in point
        )

    def _box(self, bounds):
        return tuple(
            int(round(float(value) * SUPERSAMPLE)) for value in bounds
        )

    def line(self, points: Iterable, fill, width: int = 1):
        scaled = [self._xy(point) for point in points]
        self.draw.line(
            scaled,
            fill=fill,
            width=max(1, int(round(width * SUPERSAMPLE))),
            joint="curve",
        )

    def polygon(self, points, fill, outline=None, width: int = 1):
        scaled = [self._xy(point) for point in points]
        self.draw.polygon(
            scaled,
            fill=fill,
            outline=outline,
            width=max(1, int(round(width * SUPERSAMPLE))),
        )

    def ellipse(self, bounds, fill, outline=None, width: int = 1):
        self.draw.ellipse(
            self._box(bounds),
            fill=fill,
            outline=outline,
            width=max(1, int(round(width * SUPERSAMPLE))),
        )

    def rounded_rectangle(self, bounds, radius, fill, outline=None, width: int = 1):
        self.draw.rounded_rectangle(
            self._box(bounds),
            radius=int(round(radius * SUPERSAMPLE)),
            fill=fill,
            outline=outline,
            width=max(1, int(round(width * SUPERSAMPLE))),
        )

    def text(
        self,
        position,
        value,
        size,
        fill,
        family: str = "regular",
        anchor=None,
    ):
        self.draw.text(
            self._xy(position),
            str(value),
            font=font(int(round(size * SUPERSAMPLE)), family),
            fill=fill,
            anchor=anchor,
        )

    def text_width(self, value: str, size: int, family: str = "regular") -> float:
        return (
            self.draw.textlength(
                str(value),
                font=font(int(round(size * SUPERSAMPLE)), family),
            )
            / SUPERSAMPLE
        )

    def paste(self, image: Image.Image, position) -> None:
        scaled = image.resize(
            (image.width * SUPERSAMPLE, image.height * SUPERSAMPLE),
            Image.Resampling.LANCZOS,
        )
        self.image.paste(scaled, self._xy(position))

    def finish(self) -> Image.Image:
        return self.image.resize(
            (self.width, self.height),
            Image.Resampling.LANCZOS,
        )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_text_sha256(path: Path) -> str:
    """Hash source text identically on Windows and Unix checkouts."""

    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()


def display_layout(value: str) -> str:
    return value.replace("_", " ").upper()


def display_split(value: str) -> str:
    return value.replace("_", "-").upper()


def status_label(scene: dict) -> tuple[str, tuple[int, int, int], tuple[int, int, int]]:
    if scene["benchmark_status"] == "benchmark_complete":
        return "BENCHMARK COMPLETE", GREEN, GREEN_DARK
    return "PREVIEW / TBD", AMBER, AMBER_DARK


def truncate(canvas: Canvas, text: str, size: int, max_width: float) -> str:
    if canvas.text_width(text, size, "mono") <= max_width:
        return text
    suffix = "..."
    while text and canvas.text_width(text + suffix, size, "mono") > max_width:
        text = text[:-1]
    return text + suffix


def add_gradient(canvas: Canvas, start, end) -> None:
    height = canvas.height * SUPERSAMPLE
    width = canvas.width * SUPERSAMPLE
    for y in range(height):
        fraction = y / max(1, height - 1)
        color = tuple(
            int(round(a + (b - a) * fraction))
            for a, b in zip(start, end)
        )
        canvas.draw.line(((0, y), (width, y)), fill=color)


def add_grid(canvas: Canvas, spacing: int = 48) -> None:
    for x in range(0, canvas.width + 1, spacing):
        canvas.line(((x, 0), (x, canvas.height)), (20, 52, 60), 1)
    for y in range(0, canvas.height + 1, spacing):
        canvas.line(((0, y), (canvas.width, y)), (20, 52, 60), 1)


def rotation_matrix_xyz_deg(angles: Sequence[float]) -> tuple[tuple[float, ...], ...]:
    roll, pitch, yaw = (math.radians(float(value)) for value in angles)
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    return (
        (cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr),
        (sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr),
        (-sp, cp * sr, cp * cr),
    )


def transform_point(point, rotation, center):
    return tuple(
        sum(rotation[row][column] * point[column] for column in range(3))
        + center[row]
        for row in range(3)
    )


def box_corners(dimensions, position, rotation_deg) -> list[tuple[float, float, float]]:
    rotation = rotation_matrix_xyz_deg(rotation_deg)
    half = tuple(float(value) * 0.5 for value in dimensions)
    corners = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                local = (sx * half[0], sy * half[1], sz * half[2])
                corners.append(transform_point(local, rotation, position))
    return corners


def project_raw(point):
    x, y, z = point
    return (x - y, (x + y) * 0.5 - z * 0.92)


def fit_projection(
    points: Sequence[tuple[float, float]],
    rect: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = rect
    min_x = min(point[0] for point in points)
    max_x = max(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_y = max(point[1] for point in points)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    scale = min((x1 - x0) * 0.86 / span_x, (y1 - y0) * 0.86 / span_y)
    center_x = (x0 + x1) * 0.5
    center_y = (y0 + y1) * 0.5
    return (
        center_x - (min_x + max_x) * 0.5 * scale,
        center_y - (min_y + max_y) * 0.5 * scale,
        scale,
        scale,
    )


def project(point, transform):
    raw = project_raw(point)
    return (
        transform[0] + raw[0] * transform[2],
        transform[1] + raw[1] * transform[3],
    )


def draw_pallet(
    canvas: Canvas,
    scene: dict,
    transform,
) -> None:
    pallet = scene.get("pallet")
    if not isinstance(pallet, dict):
        return
    corners = box_corners(
        pallet["dimensions_m"],
        pallet["center_m"],
        pallet.get("rotation_deg_xyz", [0.0, 0.0, 0.0]),
    )
    pixels = [project(point, transform) for point in corners]
    canvas.polygon(
        [pixels[index] for index in (2, 3, 7, 6)],
        PALLET_SIDE,
        BOX_EDGE,
        1,
    )
    canvas.polygon(
        [pixels[index] for index in (4, 5, 7, 6)],
        PALLET_SIDE,
        BOX_EDGE,
        1,
    )
    canvas.polygon(
        [pixels[index] for index in (1, 3, 7, 5)],
        PALLET_TOP,
        BOX_EDGE,
        1,
    )


def draw_scene(
    canvas: Canvas,
    scene: dict,
    rect: tuple[float, float, float, float],
    *,
    background=None,
    diagram_label: str = "LAYER-SEPARATED / NON-METRIC",
    diagram_label_size: int = 10,
) -> None:
    if background:
        canvas.rounded_rectangle(rect, 12, background)
    objects = scene["objects"]
    unit = objects[0]["dimensions_m"]
    minimum_center = tuple(
        min(float(obj["position_m"][axis]) for obj in objects)
        for axis in range(3)
    )

    def cell_for(obj):
        return tuple(
            round(
                (float(obj["position_m"][axis]) - minimum_center[axis])
                / float(unit[axis])
            )
            for axis in range(3)
        )

    def visual_position(obj):
        position = [float(value) for value in obj["position_m"]]
        layer = cell_for(obj)[2]
        position[2] += layer * float(unit[2]) * 0.075
        return tuple(position)

    all_corners = [
        corner
        for obj in objects
        for corner in box_corners(
            obj["dimensions_m"],
            visual_position(obj),
            obj["rotation_deg_xyz"],
        )
    ]
    pallet = scene.get("pallet")
    if isinstance(pallet, dict):
        all_corners.extend(
            box_corners(
                pallet["dimensions_m"],
                pallet["center_m"],
                pallet.get("rotation_deg_xyz", [0.0, 0.0, 0.0]),
            )
        )
    raw = [project_raw(point) for point in all_corners]
    transform = fit_projection(raw, rect)
    draw_pallet(canvas, scene, transform)

    occupied = {
        cell_for(obj)
        for obj in objects
    }
    faces = []
    for index, obj in enumerate(objects):
        cell = cell_for(obj)
        corners = box_corners(
            obj["dimensions_m"],
            visual_position(obj),
            obj["rotation_deg_xyz"],
        )
        pixels = [project(point, transform) for point in corners]
        tint = 1.0 + ((index % 3) - 1) * 0.035
        left = tuple(min(255, int(round(value * tint))) for value in BOX_LEFT)
        right = tuple(min(255, int(round(value * tint))) for value in BOX_RIGHT)
        top = tuple(min(255, int(round(value * tint))) for value in BOX_TOP)
        visible_faces = []
        visible_faces.append(((1, 3, 7, 5), top, 2))
        if (cell[0] + 1, cell[1], cell[2]) not in occupied:
            visible_faces.append(((4, 5, 7, 6), right, 1))
        if (cell[0], cell[1] - 1, cell[2]) not in occupied:
            visible_faces.append(((0, 1, 5, 4), left, 0))
        for indices, color, layer in visible_faces:
            face_points = [pixels[item] for item in indices]
            # Camera is at +X, -Y, +Z; smaller camera-depth is farther away.
            face_depth = sum(
                corners[item][0] - corners[item][1] + 0.75 * corners[item][2]
                for item in indices
            ) / len(indices)
            faces.append(
                (
                    cell[2],
                    layer,
                    face_depth,
                    face_points,
                    color,
                )
            )

    for _cell_layer, _layer, _depth, face_points, color in sorted(
        faces,
        key=lambda item: (item[0], item[1], item[2]),
    ):
        canvas.polygon(face_points, color, BOX_EDGE, 1)

    canvas.text(
        (rect[2] - 8, rect[3] - 8),
        diagram_label,
        diagram_label_size,
        (73, 91, 92),
        "mono",
        "rs",
    )


def dashed_path(
    canvas: Canvas,
    points: Sequence[tuple[float, float]],
    fill,
    width: float = 1,
    dash: float = 6,
    gap: float = 5,
) -> None:
    carry = 0.0
    draw_on = True
    for start, end in zip(points, points[1:]):
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        offset = 0.0
        while offset < length:
            segment = min((dash if draw_on else gap) - carry, length - offset)
            if draw_on and segment > 0:
                a = (start[0] + dx * offset / length, start[1] + dy * offset / length)
                b = (
                    start[0] + dx * (offset + segment) / length,
                    start[1] + dy * (offset + segment) / length,
                )
                canvas.line((a, b), fill, width)
            offset += segment
            carry += segment
            threshold = dash if draw_on else gap
            if carry >= threshold - 1e-6:
                draw_on = not draw_on
                carry = 0.0


def draw_camera(canvas: Canvas, point, target, color=CYAN) -> None:
    dashed_path(canvas, (point, target), (58, 113, 124), 1, 4, 5)
    x, y = point
    canvas.rounded_rectangle((x - 10, y - 7, x + 10, y + 7), 3, INK, color, 1)
    canvas.ellipse((x - 4, y - 4, x + 4, y + 4), (12, 28, 35), color, 1)
    canvas.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), color)


def draw_camera_rig(canvas: Canvas, center, radius_x, radius_y) -> None:
    points = []
    for index in range(8):
        angle = math.radians(22 + 136 * index / 7)
        points.append(
            (
                center[0] + math.cos(angle) * radius_x,
                center[1] + math.sin(angle) * radius_y,
            )
        )
    dashed_path(canvas, points, (49, 100, 111), 1.5, 7, 5)
    for point in points:
        draw_camera(canvas, point, center)


def draw_aruco_board(canvas: Canvas, x: float, y: float) -> None:
    canvas.polygon(
        ((x, y), (x + 102, y - 22), (x + 142, y + 31), (x + 38, y + 55)),
        (239, 242, 231),
        (103, 119, 116),
        1,
    )
    for offset in (12, 68):
        marker = (
            (x + offset, y + 3),
            (x + offset + 33, y - 4),
            (x + offset + 46, y + 17),
            (x + offset + 14, y + 26),
        )
        canvas.polygon(marker, (24, 26, 24), None)
        canvas.polygon(
            (
                (x + offset + 8, y + 6),
                (x + offset + 18, y + 3),
                (x + offset + 26, y + 13),
                (x + offset + 15, y + 16),
            ),
            (235, 238, 228),
            None,
        )


def add_photo_overlay(canvas: Canvas) -> None:
    overlay = Image.new("RGBA", canvas.image.size, (5, 13, 18, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    width = canvas.width * SUPERSAMPLE
    for x in range(width):
        logical = x / SUPERSAMPLE
        if logical < 470:
            alpha = 246
        elif logical < 930:
            alpha = int(round(246 * (1.0 - (logical - 470) / 460)))
        else:
            alpha = 0
        overlay_draw.line(((x, 0), (x, canvas.height * SUPERSAMPLE)), fill=(5, 13, 18, alpha))
    canvas.image = Image.alpha_composite(canvas.image.convert("RGBA"), overlay).convert("RGB")
    canvas.draw = ImageDraw.Draw(canvas.image)


def make_hero(config: dict, render_sources: list[dict] | None = None) -> Image.Image:
    width, height = 1280, 640
    canvas = Canvas(width, height)
    add_gradient(canvas, (5, 13, 18), (9, 34, 40))
    if render_sources:
        source = Image.open(render_sources[0]["path"]).convert("RGB")
        photo = ImageOps.fit(
            source,
            (760, height),
            method=Image.Resampling.LANCZOS,
            centering=(0.53, 0.5),
        )
        canvas.paste(photo, (520, 0))
        add_photo_overlay(canvas)
    else:
        add_grid(canvas, 48)
        diagram_rect = (610.0, 100.0, 1210.0, 520.0)
        complete_scene = next(
            scene
            for scene in config["scenes"]
            if scene["scene_id"] == "tune_count_018_brick_grid"
        )
        draw_scene(canvas, complete_scene, diagram_rect, background=(11, 28, 33))

    canvas.text((64, 178), "PALLET VOLUME", 64, WHITE, "bold")
    canvas.text((64, 251), "AUDIT", 64, WHITE, "bold")
    canvas.text(
        (67, 358),
        "8-view metric volume",
        30,
        WHITE,
        "semibold",
    )
    canvas.text(
        (67, 398),
        "from calibrated Unreal scenes.",
        30,
        WHITE,
        "semibold",
    )
    return canvas.finish()


def make_render_showcase(config: dict, render_sources: list[dict]) -> Image.Image:
    width, height = 1600, 600
    canvas = Canvas(width, height, INK)
    add_grid(canvas, 44)
    positions = ((32, 24), (552, 24), (1072, 24))
    by_scene = {
        scene["scene_id"]: scene for scene in config["scenes"]
    }
    for source, (x, y) in zip(render_sources, positions):
        scene = by_scene[source["scene_id"]]
        image = Image.open(source["path"]).convert("RGB")
        fitted = ImageOps.fit(
            image,
            (496, 372),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        canvas.paste(fitted, (x, y))
        canvas.rounded_rectangle(
            (x, y, x + 496, y + 372),
            10,
            None,
            (49, 88, 94),
            2,
        )
        canvas.text(
            (x, y + 401),
            f"{scene['expected_count']} BOXES",
            38,
            WHITE,
            "bold",
        )
        canvas.text(
            (x, y + 463),
            display_layout(scene["layout_variant"]),
            30,
            WHITE,
            "bold",
        )
        canvas.rounded_rectangle(
            (x, y + 520, x + 166, y + 571),
            25,
            GREEN,
        )
        canvas.text((x + 20, y + 546), "COMPLETE", 24, GREEN_DARK, "bold", "lm")
    return canvas.finish()


def make_output_evidence(render_sources: list[dict]) -> Image.Image:
    width, height = 1600, 456
    canvas = Canvas(width, height, INK)
    positions = (32, 552, 1072)
    for source, x in zip(render_sources, positions):
        image = Image.open(source["path"]).convert("RGB")
        fitted = ImageOps.fit(
            image,
            (496, 372),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )
        canvas.paste(fitted, (x, 24))
        canvas.rounded_rectangle(
            (x, 24, x + 496, 396),
            10,
            None,
            (49, 88, 94),
            2,
        )
        canvas.text((x, 421), source["label"], 26, WHITE, "bold")
    return canvas.finish()


def import_ue_renders(dataset_root: Path, source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    for selected in SELECTED_RENDERS:
        source = (
            dataset_root
            / "scenes"
            / selected["scene_id"]
            / "images"
            / f"{selected['camera']}.png"
        )
        if not source.is_file():
            raise FileNotFoundError(source)
        image = Image.open(source).convert("RGB")
        image.save(
            source_dir / selected["filename"],
            format="PNG",
            optimize=True,
            compress_level=9,
        )


def import_highlight_previews(preview_root: Path, source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    for selected in SELECTED_HIGHLIGHTS:
        source = (
            preview_root
            / selected["scene_id"]
            / f"{selected['source_view']}.jpg"
        )
        if not source.is_file():
            raise FileNotFoundError(source)
        image = Image.open(source).convert("RGB")
        image.save(
            source_dir / selected["filename"],
            format="JPEG",
            quality=92,
            subsampling=0,
            optimize=True,
        )


def read_exr_red(path: Path):
    import Imath
    import numpy as np
    import OpenEXR

    source = OpenEXR.InputFile(str(path))
    header = source.header()
    window = header["dataWindow"]
    width = window.max.x - window.min.x + 1
    height = window.max.y - window.min.y + 1
    pixels = np.frombuffer(
        source.channel("R", Imath.PixelType(Imath.PixelType.FLOAT)),
        dtype=np.float32,
    )
    return pixels.reshape((height, width))


def render_instance_mask_overlay(scene_root: Path, rgb_path: Path) -> Image.Image:
    import colorsys
    import numpy as np

    rgb = np.asarray(Image.open(rgb_path).convert("RGB"), dtype=np.float32)
    composited = rgb * 0.36 + np.array((7, 16, 21), dtype=np.float32) * 0.64
    mask_paths = sorted(
        (scene_root / "masks").glob(f"box_*/{EVIDENCE_CAMERA}.png")
    )
    for index, mask_path in enumerate(mask_paths):
        mask = np.asarray(Image.open(mask_path).convert("L")) > 127
        color = colorsys.hsv_to_rgb((0.50 + index * 0.137) % 1.0, 0.38, 0.82)
        color_array = np.asarray(color, dtype=np.float32) * 255.0
        composited[mask] = composited[mask] * 0.22 + color_array * 0.78
    return Image.fromarray(np.clip(composited, 0, 255).astype(np.uint8))


def render_depth_preview(depth_path: Path) -> Image.Image:
    import numpy as np

    depth = read_exr_red(depth_path)
    near = float(np.quantile(depth, 0.02))
    far = float(np.quantile(depth, 0.98))
    normalized = np.clip((depth - near) / max(far - near, 1e-6), 0.0, 1.0)
    proximity = 1.0 - normalized
    stops = np.array((0.0, 0.62, 1.0))
    dark = np.array((7, 16, 21), dtype=np.float32)
    middle = np.array((38, 87, 98), dtype=np.float32)
    near_color = np.array((226, 181, 112), dtype=np.float32)
    channels = [
        np.interp(proximity, stops, (dark[channel], middle[channel], near_color[channel]))
        for channel in range(3)
    ]
    preview = np.stack(channels, axis=-1)
    return Image.fromarray(preview.astype(np.uint8))


def import_output_evidence_sources(dataset_root: Path, source_dir: Path) -> None:
    scene_root = dataset_root / "scenes" / EVIDENCE_SCENE_ID
    rgb_path = scene_root / "images" / f"{EVIDENCE_CAMERA}.png"
    depth_path = scene_root / "depth" / f"{EVIDENCE_CAMERA}.exr"
    for required in (rgb_path, depth_path):
        if not required.is_file():
            raise FileNotFoundError(required)

    source_dir.mkdir(parents=True, exist_ok=True)
    Image.open(rgb_path).convert("RGB").save(
        source_dir / OUTPUT_EVIDENCE_SOURCES[0]["filename"],
        format="PNG",
        optimize=True,
        compress_level=9,
    )
    render_instance_mask_overlay(scene_root, rgb_path).save(
        source_dir / OUTPUT_EVIDENCE_SOURCES[1]["filename"],
        format="PNG",
        optimize=True,
        compress_level=9,
    )
    render_depth_preview(depth_path).save(
        source_dir / OUTPUT_EVIDENCE_SOURCES[2]["filename"],
        format="PNG",
        optimize=True,
        compress_level=9,
    )


def load_render_sources(output_root: Path) -> list[dict] | None:
    source_dir = output_root / "showcase" / "source"
    sources = []
    for selected in SELECTED_RENDERS:
        path = source_dir / selected["filename"]
        if not path.is_file():
            return None
        sources.append({**selected, "path": path})
    return sources


def load_highlight_sources(output_root: Path) -> list[dict] | None:
    source_dir = output_root / "showcase" / "highlights" / "source"
    sources = []
    for selected in SELECTED_HIGHLIGHTS:
        path = source_dir / selected["filename"]
        if not path.is_file():
            return None
        sources.append({**selected, "path": path})
    return sources


def load_output_evidence_sources(output_root: Path) -> list[dict] | None:
    source_dir = output_root / "evidence" / "source"
    sources = []
    for selected in OUTPUT_EVIDENCE_SOURCES:
        path = source_dir / selected["filename"]
        if not path.is_file():
            return None
        sources.append({**selected, "path": path})
    return sources


def draw_status_pill(canvas: Canvas, scene: dict, x: float, y: float, compact=False):
    label, fill, dark = status_label(scene)
    if compact:
        label = "COMPLETE" if "COMPLETE" in label else "PREVIEW / TBD"
        size = 10
        height = 22
    else:
        size = 11
        height = 27
    width = canvas.text_width(label, size, "mono") + 22
    canvas.rounded_rectangle((x, y, x + width, y + height), height / 2, fill)
    canvas.text((x + 11, y + height / 2), label, size, dark, "mono", "lm")
    return width


def draw_card(
    scene: dict,
    width: int,
    height: int,
) -> Canvas:
    canvas = Canvas(width, height, PAPER)
    complete = scene["benchmark_status"] == "benchmark_complete"
    border = GREEN_DARK if complete else AMBER_DARK
    canvas.rounded_rectangle((2, 2, width - 2, height - 2), 15, PAPER, border, 2)

    canvas.text((22, 18), str(scene["expected_count"]), 40, INK, "bold")
    count_width = canvas.text_width(str(scene["expected_count"]), 40, "bold")
    canvas.text((30 + count_width, 33), "BOXES", 11, (91, 103, 101), "mono")
    canvas.text(
        (22, 63),
        display_layout(scene["layout_variant"]),
        18,
        INK_2,
        "semibold",
    )
    status_width = 106 if not complete else 128
    draw_status_pill(canvas, scene, width - status_width - 18, 20, compact=True)

    scene_label = truncate(
        canvas,
        scene["scene_id"],
        10,
        width - 44,
    )
    canvas.text((22, 88), scene_label, 10, (101, 112, 108), "mono")

    diagram = (14, 111, width - 14, height - 54)
    draw_scene(
        canvas,
        scene,
        diagram,
        background=(232, 237, 229),
        diagram_label="NON-METRIC" if height < 350 else "LAYER-SEPARATED / NON-METRIC",
        diagram_label_size=8 if height < 350 else 10,
    )

    split = scene["split"].upper()
    canvas.text((22, height - 35), split, 10, (73, 86, 86), "mono")
    canvas.text(
        (width - 22, height - 35),
        "CONFIG-DERIVED",
        9,
        (113, 122, 118),
        "mono",
        "ra",
    )
    return canvas


def make_overview(config: dict) -> Image.Image:
    card_width, card_height = 370, 290
    gap = 18
    margin = 33
    header = 142
    footer = 68
    width = margin * 2 + card_width * 4 + gap * 3
    height = header + card_height * 5 + gap * 4 + footer
    canvas = Canvas(width, height, INK)
    add_grid(canvas, 42)
    canvas.text((margin, 28), "WAREHOUSE_VOLUME_AUDIT_V1", 13, GREEN, "mono")
    canvas.text((margin, 56), "20 layouts. One audit contract.", 39, WHITE, "bold")
    canvas.text(
        (margin, 104),
        "Projected from the committed scene configuration. Logos, boxes, and pallets are original schematics.",
        14,
        MUTED,
        "regular",
    )
    canvas.rounded_rectangle((width - 224, 40, width - margin, 94), 14, (13, 37, 43), (44, 77, 83), 1)
    canvas.text((width - 208, 50), "MATRIX STATUS", 10, MUTED, "mono")
    canvas.text((width - 208, 66), "3 complete / 17 TBD", 17, WHITE, "semibold")

    for index, scene in enumerate(config["scenes"]):
        row, column = divmod(index, 4)
        x = margin + column * (card_width + gap)
        y = header + row * (card_height + gap)
        card = draw_card(scene, card_width, card_height).finish()
        canvas.paste(card, (x, y))

    canvas.ellipse((margin, height - 47, margin + 9, height - 38), GREEN)
    canvas.text(
        (margin + 18, height - 51),
        "3 benchmark_complete",
        12,
        WHITE,
        "mono",
    )
    canvas.ellipse((margin + 184, height - 47, margin + 193, height - 38), AMBER)
    canvas.text(
        (margin + 202, height - 51),
        "17 preview_only_tbd",
        12,
        WHITE,
        "mono",
    )
    canvas.text(
        (width - margin, height - 51),
        "Counts and layout names come directly from JSON",
        12,
        MUTED,
        "mono",
        "ra",
    )
    return canvas.finish()


def representative_scenes(config: dict) -> list[dict]:
    ids = (
        "tune_count_018_brick_grid",
        "validation_count_024_tall_stack",
        "tune_count_018_long_aspect",
        "held_out_count_036_tilted_neat",
    )
    by_id = {scene["scene_id"]: scene for scene in config["scenes"]}
    return [by_id[scene_id] for scene_id in ids]


def draw_highlight_card(
    scene: dict,
    source: dict,
    width: int,
    height: int,
) -> Canvas:
    canvas = Canvas(width, height, INK_2)
    complete = scene["benchmark_status"] == "benchmark_complete"
    border = GREEN_DARK if complete else AMBER_DARK
    canvas.rounded_rectangle((2, 2, width - 2, height - 2), 15, INK_2, border, 2)

    image = Image.open(source["path"]).convert("RGB")
    fitted = ImageOps.fit(
        image,
        (488, 366),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )
    canvas.paste(fitted, (14, 14))
    canvas.rounded_rectangle((14, 14, 502, 380), 8, None, (86, 111, 115), 1)

    panel_x = 522
    canvas.text(
        (panel_x, 35),
        f"{scene['expected_count']} BOXES",
        34,
        WHITE,
        "bold",
    )
    canvas.text(
        (panel_x, 96),
        display_layout(scene["layout_variant"]),
        27,
        WHITE,
        "bold",
    )
    canvas.line(
        ((panel_x, 150), (width - 24, 150)),
        (45, 76, 82),
        1,
    )
    canvas.text(
        (panel_x, 178),
        display_split(scene["split"]),
        23,
        (207, 220, 218),
        "bold",
    )
    label = "COMPLETE" if complete else "PREVIEW / TBD"
    fill = GREEN if complete else AMBER
    dark = GREEN_DARK if complete else AMBER_DARK
    pill_width = canvas.text_width(label, 23, "bold") + 32
    canvas.rounded_rectangle(
        (panel_x, 238, panel_x + pill_width, 286),
        24,
        fill,
    )
    canvas.text(
        (panel_x + 16, 262),
        label,
        23,
        dark,
        "bold",
        "lm",
    )
    return canvas


def make_highlights(config: dict, render_sources: list[dict]) -> Image.Image:
    card_width, card_height = 750, 394
    gap = 24
    margin = 38
    header = 96
    width = 1600
    height = header + card_height * 2 + gap + 32
    canvas = Canvas(width, height, INK)
    add_grid(canvas, 42)
    canvas.text(
        (margin, 30),
        "4 LAYOUTS  /  3 COMPLETE + 1 TBD",
        38,
        WHITE,
        "bold",
    )
    positions = (
        (margin, header),
        (margin + card_width + gap, header),
        (margin, header + card_height + gap),
        (margin + card_width + gap, header + card_height + gap),
    )
    by_scene = {scene["scene_id"]: scene for scene in config["scenes"]}
    by_source = {source["scene_id"]: source for source in render_sources}
    for scene, position in zip(representative_scenes(config), positions):
        source = by_source[scene["scene_id"]]
        card = draw_highlight_card(
            by_scene[scene["scene_id"]],
            source,
            card_width,
            card_height,
        ).finish()
        canvas.paste(card, position)
    return canvas.finish()


def make_gif_frame(scene: dict, index: int) -> Image.Image:
    width, height = 960, 360
    canvas = Canvas(width, height, INK)
    add_gradient(canvas, (7, 17, 23), (10, 38, 43))
    add_grid(canvas, 40)
    canvas.text((38, 30), "20-SCENE LAYOUT MATRIX", 12, GREEN, "mono")
    canvas.text((38, 72), str(scene["expected_count"]), 74, WHITE, "bold")
    canvas.text((46, 156), "BOXES", 12, MUTED, "mono")
    canvas.text(
        (38, 195),
        display_layout(scene["layout_variant"]),
        28,
        WHITE,
        "semibold",
    )
    canvas.text(
        (38, 238),
        f"{scene['split'].upper()}  /  {scene['benchmark_status']}",
        12,
        (184, 203, 204),
        "mono",
    )
    draw_scene(canvas, scene, (390, 52, 922, 302), background=(12, 31, 37))
    canvas.text(
        (38, 318),
        f"{index + 1:02d} / 04   CONFIG-DERIVED  /  NON-METRIC",
        10,
        MUTED,
        "mono",
    )
    return canvas.finish()


def save_gif(config: dict, path: Path) -> None:
    frames = [
        make_gif_frame(scene, index)
        for index, scene in enumerate(representative_scenes(config))
    ]
    paletted = [
        frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=64)
        for frame in frames
    ]
    paletted[0].save(
        path,
        format="GIF",
        save_all=True,
        append_images=paletted[1:],
        duration=1500,
        loop=0,
        optimize=True,
        disposal=2,
    )


def badge_svg(label: str, value: str, color: str) -> str:
    label_width = max(66, 14 + len(label) * 7.3)
    value_width = max(74, 18 + len(value) * 7.3)
    width = label_width + value_width
    badge_id = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="28" viewBox="0 0 {width:.0f} 28" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}</title>
  <desc>Repository badge for {label}, value {value}.</desc>
  <clipPath id="badge-{badge_id}"><rect width="{width:.0f}" height="28" rx="7"/></clipPath>
  <g clip-path="url(#badge-{badge_id})">
    <rect width="{label_width:.0f}" height="28" fill="#0c171d"/>
    <rect x="{label_width:.0f}" width="{value_width:.0f}" height="28" fill="{color}"/>
  </g>
  <g font-family="Segoe UI,Verdana,sans-serif" font-size="11" font-weight="700" fill="#f5f8f3">
    <text x="{label_width / 2:.1f}" y="18" text-anchor="middle">{label}</text>
    <text x="{label_width + value_width / 2:.1f}" y="18" text-anchor="middle">{value}</text>
  </g>
</svg>
"""


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def image_metadata(path: Path) -> dict:
    with Image.open(path) as image:
        return {
            "width": image.width,
            "height": image.height,
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }


def write_outputs(
    config_path: Path,
    output_root: Path,
    *,
    dataset_root: Path | None = None,
    preview_root: Path | None = None,
    import_renders: bool = False,
    import_previews: bool = False,
    import_output_evidence: bool = False,
) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    branding = output_root / "branding"
    badges = branding / "badges"
    gallery = output_root / "gallery"
    cards = gallery / "cards"
    showcase = output_root / "showcase"
    highlight_sources_dir = showcase / "highlights" / "source"
    evidence = output_root / "evidence"
    evidence_source_dir = evidence / "source"
    for directory in (
        branding,
        badges,
        gallery,
        cards,
        showcase,
        highlight_sources_dir,
        evidence,
        evidence_source_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    if import_renders:
        if dataset_root is None:
            raise ValueError("--import-renders requires --dataset-root")
        import_ue_renders(dataset_root, showcase / "source")
    if import_previews:
        if preview_root is None:
            raise ValueError("--import-previews requires --preview-root")
        import_highlight_previews(preview_root, highlight_sources_dir)
    if import_output_evidence:
        if dataset_root is None:
            raise ValueError("--import-output-evidence requires --dataset-root")
        import_output_evidence_sources(dataset_root, evidence_source_dir)
    render_sources = load_render_sources(output_root)
    if render_sources is None:
        raise FileNotFoundError(
            "Missing selected UE render sources under assets/showcase/source. "
            "Run with --import-renders --dataset-root <min_split_run>."
        )
    highlight_sources = load_highlight_sources(output_root)
    if highlight_sources is None:
        raise FileNotFoundError(
            "Missing selected UE preview sources under "
            "assets/showcase/highlights/source. Run with --import-previews "
            "--preview-root <preview-bundle>/previews."
        )
    evidence_sources = load_output_evidence_sources(output_root)
    if evidence_sources is None:
        raise FileNotFoundError(
            "Missing RGB/mask/depth evidence sources under assets/evidence/source. "
            "Run with --import-output-evidence --dataset-root <min_split_run>."
        )

    hero_path = branding / "hero-banner.png"
    make_hero(config, render_sources).save(
        hero_path,
        format="PNG",
        optimize=True,
        compress_level=9,
    )

    for slug, label, value, color in BADGES:
        (badges / f"{slug}.svg").write_text(
            badge_svg(label, value, color),
            encoding="utf-8",
            newline="\n",
        )

    overview_path = gallery / "layout-overview.png"
    make_overview(config).save(
        overview_path,
        format="PNG",
        optimize=True,
        compress_level=9,
    )
    highlights_path = gallery / "layout-highlights.png"
    make_highlights(config, highlight_sources).save(
        highlights_path,
        format="PNG",
        optimize=True,
        compress_level=9,
    )

    representative_paths = []
    for scene in representative_scenes(config):
        status = "complete" if scene["benchmark_status"] == "benchmark_complete" else "preview"
        slug = f"{status}-{scene['expected_count']}-{scene['layout_variant']}.png"
        path = cards / slug
        draw_card(scene, 750, 400).finish().save(
            path,
            format="PNG",
            optimize=True,
            compress_level=9,
        )
        representative_paths.append(path)

    gif_path = gallery / "layout-motion.gif"
    save_gif(config, gif_path)

    render_showcase_path = showcase / "ue-render-showcase.png"
    make_render_showcase(config, render_sources).save(
        render_showcase_path,
        format="PNG",
        optimize=True,
        compress_level=9,
    )
    output_evidence_path = evidence / "output-evidence.png"
    make_output_evidence(evidence_sources).save(
        output_evidence_path,
        format="PNG",
        optimize=True,
        compress_level=9,
    )

    assets = {}
    for path in (
        hero_path,
        overview_path,
        highlights_path,
        gif_path,
        render_showcase_path,
        output_evidence_path,
        *(source["path"] for source in render_sources),
        *(source["path"] for source in highlight_sources),
        *(source["path"] for source in evidence_sources),
        *representative_paths,
    ):
        key = path.relative_to(output_root).as_posix()
        assets[key] = image_metadata(path)

    manifest = {
        "schema_version": "warehouse-readme-assets-v1",
        "generator": "tools/render_readme_assets.py",
        "source_config": config_path.relative_to(REPO_ROOT).as_posix(),
        "config_sha256": canonical_text_sha256(config_path),
        "counts": {
            "benchmark_complete": sum(
                scene["benchmark_status"] == "benchmark_complete"
                for scene in config["scenes"]
            ),
            "preview_only_tbd": sum(
                scene["benchmark_status"] == "preview_only_tbd"
                for scene in config["scenes"]
            ),
            "total": len(config["scenes"]),
        },
        "scenes": [
            {
                "scene_id": scene["scene_id"],
                "expected_count": scene["expected_count"],
                "layout_variant": scene["layout_variant"],
                "split": scene["split"],
                "benchmark_status": scene["benchmark_status"],
            }
            for scene in config["scenes"]
        ],
        "representatives": [
            scene["scene_id"] for scene in representative_scenes(config)
        ],
        "render_sources": [
            {
                "scene_id": source["scene_id"],
                "camera": source["camera"],
                "source_dataset_path": (
                    "datasets/warehouse_volume_audit_v1/min_split_run_d/scenes/"
                    f"{source['scene_id']}/images/{source['camera']}.png"
                ),
                "asset_path": source["path"].relative_to(output_root).as_posix(),
                "asset_license": "CC-BY-4.0",
            }
            for source in render_sources
        ],
        "highlight_sources": [
            {
                "scene_id": source["scene_id"],
                "source_kind": source["source_view"],
                "source_preview_path": (
                    "artifacts/warehouse_volume_audit_v1/"
                    "preview_bundle_run_d/previews/"
                    f"{source['scene_id']}/{source['source_view']}.jpg"
                ),
                "asset_path": source["path"].relative_to(output_root).as_posix(),
                "asset_license": "CC-BY-4.0",
            }
            for source in highlight_sources
        ],
        "evidence_sources": [
            {
                "scene_id": EVIDENCE_SCENE_ID,
                "camera": EVIDENCE_CAMERA,
                "role": source["role"],
                "source_dataset_path": (
                    "datasets/warehouse_volume_audit_v1/min_split_run_d/scenes/"
                    f"{EVIDENCE_SCENE_ID}/"
                    + {
                        "rgb": f"images/{EVIDENCE_CAMERA}.png",
                        "instance_masks": f"masks/*/{EVIDENCE_CAMERA}.png",
                        "linear_depth": f"depth/{EVIDENCE_CAMERA}.exr",
                    }[source["role"]]
                ),
                "asset_path": source["path"].relative_to(output_root).as_posix(),
                "asset_license": "CC-BY-4.0",
            }
            for source in evidence_sources
        ],
        "assets": assets,
        "policy": (
            "UE render showcase and photographic layout highlights use actual "
            "RGB output from active CC-BY 4.0 packages only. Output evidence "
            "shows actual RGB, per-object masks, and linear depth from the same "
            "benchmark-complete scene. The 20-scene overview remains an "
            "original, non-metric schematic."
        ),
    }
    write_json(gallery / "manifest.json", manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--preview-root", type=Path)
    parser.add_argument(
        "--import-renders",
        action="store_true",
        help="refresh selected RGB sources from a local complete audit run",
    )
    parser.add_argument(
        "--import-previews",
        action="store_true",
        help="refresh photographic highlight sources from a preview bundle",
    )
    parser.add_argument(
        "--import-output-evidence",
        action="store_true",
        help="refresh RGB, mask, and depth evidence from a local audit run",
    )
    args = parser.parse_args()
    manifest = write_outputs(
        args.config.resolve(),
        args.output.resolve(),
        dataset_root=args.dataset_root.resolve() if args.dataset_root else None,
        preview_root=args.preview_root.resolve() if args.preview_root else None,
        import_renders=args.import_renders,
        import_previews=args.import_previews,
        import_output_evidence=args.import_output_evidence,
    )
    print(
        json.dumps(
            {
                "output": str(args.output.resolve()),
                "scenes": len(manifest["scenes"]),
                "complete": manifest["counts"]["benchmark_complete"],
                "preview_only_tbd": manifest["counts"]["preview_only_tbd"],
                "assets": len(manifest["assets"]),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
