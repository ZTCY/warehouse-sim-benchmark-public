"""Validate repository contracts and, optionally, local generated evidence.

The default gate is offline and needs only Git, Git LFS, and the Python standard
library. Pass ``--evidence`` to validate exported manifest folders and
``--verify-hashes`` to hash every declared dataset file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import urllib.parse
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    "README.md",
    "assets/README.md",
    "assets/branding/hero-banner.png",
    "assets/branding/IMAGE_GENERATION_BRIEF.md",
    "assets/branding/badges/unreal.svg",
    "assets/branding/badges/python.svg",
    "assets/branding/badges/git-lfs.svg",
    "assets/branding/badges/matrix.svg",
    "assets/branding/badges/scope.svg",
    "assets/gallery/layout-overview.png",
    "assets/gallery/layout-highlights.png",
    "assets/gallery/layout-motion.gif",
    "assets/gallery/manifest.json",
    "assets/showcase/README.md",
    "assets/showcase/ue-render-showcase.png",
    "assets/showcase/source/ue-18-brick-grid-cam002.png",
    "assets/showcase/source/ue-24-tall-stack-cam005.png",
    "assets/showcase/source/ue-36-tilted-neat-cam005.png",
    "assets/showcase/highlights/source/ue-18-brick-grid-second-view.jpg",
    "assets/showcase/highlights/source/ue-24-tall-stack-second-view.jpg",
    "assets/showcase/highlights/source/ue-18-long-aspect-second-view.jpg",
    "assets/showcase/highlights/source/ue-36-tilted-neat-second-view.jpg",
    "assets/evidence/output-evidence.png",
    "assets/evidence/source/ue-18-brick-grid-cam004-rgb.png",
    "assets/evidence/source/ue-18-brick-grid-cam004-instance-masks.png",
    "assets/evidence/source/ue-18-brick-grid-cam004-linear-depth.png",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "THIRD_PARTY_NOTICES.md",
    "requirements.txt",
    ".gitattributes",
    ".gitignore",
    "docs/README.md",
    "docs/DATASET_SCHEMA.md",
    "docs/UNREAL_EXPORT.md",
    "docs/ASSET_LICENSES.md",
    "tools/check_repo.py",
)

EXPECTED_DATASET_IDS = {
    "smoke_scenes.json": "controlled-solid-box-smoke",
    "warehouse_visual_v1.json": "warehouse_visual_v1",
    "warehouse_volume_audit_v1.json": "warehouse_volume_audit_v1",
}

REQUIRED_LFS_PATTERNS = (
    "*.uasset",
    "*.umap",
    "*.uexp",
    "*.ubulk",
    "*.fbx",
    "*.obj",
    "*.glb",
    "*.gltf",
    "*.png",
    "*.PNG",
    "*.jpg",
    "*.jpeg",
    "*.exr",
    "*.tga",
    "*.TGA",
    "*.wav",
    "*.mp4",
    "*.gif",
)

IGNORE_PROBES = (
    "datasets/check_repo_probe/run/manifest.json",
    "artifacts/check_repo_probe/preview.jpg",
    "unreal/FPWearhouse/Intermediate/check_repo_probe.bin",
    "unreal/FPWearhouse/Saved/check_repo_probe.json",
    "unreal/FPWearhouse/Content/Developers/check_repo_probe.uasset",
    "tools/__pycache__/check_repo_probe.pyc",
    ".venv/check_repo_probe",
)

TEXT_SUFFIXES = {
    ".bat",
    ".cfg",
    ".gitattributes",
    ".gitignore",
    ".ini",
    ".json",
    ".md",
    ".ps1",
    ".py",
    ".toml",
    ".txt",
    ".uproject",
    ".yaml",
    ".yml",
}

SECRET_PATTERNS = (
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(
        r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"
    ),
)


class Checker:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passes: list[str] = []

    def require(self, condition: bool, message: str) -> None:
        if not condition:
            self.failures.append(message)

    def passed(self, message: str) -> None:
        self.passes.append(message)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_text_sha256(path: Path) -> str:
    """Hash text identically after Windows or Unix checkout normalization."""

    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()


def run(
    args: Iterable[str],
    *,
    cwd: Path = REPO_ROOT,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args),
        cwd=cwd,
        text=True,
        capture_output=True,
        check=check,
    )


def _close_vector(left: Any, right: Any) -> bool:
    if not isinstance(left, list) or not isinstance(right, list):
        return False
    return len(left) == len(right) and all(
        isinstance(a, (int, float))
        and isinstance(b, (int, float))
        and math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=1e-9)
        for a, b in zip(left, right)
    )


def validate_config_data(name: str, config: dict[str, Any]) -> list[str]:
    """Return contract violations for one committed configuration."""

    issues: list[str] = []

    def require(condition: bool, message: str) -> None:
        if not condition:
            issues.append(f"{name}: {message}")

    require(
        config.get("dataset_id") == EXPECTED_DATASET_IDS.get(name),
        "dataset_id must match the declared dataset namespace",
    )
    require(isinstance(config.get("schema_version"), str), "schema_version is required")
    require(isinstance(config.get("seed"), int), "seed must be an integer")
    require(config.get("units") == "metre", "units must be metre")
    require(
        isinstance(config.get("world_frame"), dict)
        and config["world_frame"].get("handedness") == "right"
        and config["world_frame"].get("up_axis") == "+Z",
        "world frame must be right-handed with +Z up",
    )

    capture = config.get("capture")
    require(isinstance(capture, dict), "capture contract is required")
    if isinstance(capture, dict):
        require(capture.get("views_per_scene") == 8, "capture must use 8 views")
        require(
            capture.get("width") == 640 and capture.get("height") == 480,
            "capture resolution must be 640x480",
        )
        require(
            str(capture.get("camera_convention", "")).startswith(
                "OpenCV camera-to-world"
            ),
            "camera convention must be OpenCV camera-to-world",
        )
        require(
            capture.get("mask_format") == "PNG8-binary",
            "instance masks must be binary PNG8",
        )

    scenes = config.get("scenes")
    require(isinstance(scenes, list) and bool(scenes), "scenes must be a non-empty list")
    if not isinstance(scenes, list):
        return issues

    scene_ids = [scene.get("scene_id") for scene in scenes if isinstance(scene, dict)]
    require(
        len(scene_ids) == len(set(scene_ids)),
        "scene_id values must be unique",
    )

    for scene in scenes:
        if not isinstance(scene, dict):
            issues.append(f"{name}: every scene must be an object")
            continue
        scene_id = scene.get("scene_id", "<missing>")
        objects = scene.get("objects")
        require(
            isinstance(objects, list) and bool(objects),
            f"{scene_id}: objects must be a non-empty list",
        )
        if not isinstance(objects, list):
            continue
        object_ids = [
            obj.get("object_id") for obj in objects if isinstance(obj, dict)
        ]
        require(
            len(object_ids) == len(set(object_ids)),
            f"{scene_id}: object_id values must be unique",
        )
        require(
            all(obj.get("class") == "cuboid" for obj in objects),
            f"{scene_id}: active scope permits cuboid objects only",
        )

    if name == "warehouse_volume_audit_v1.json":
        volume = config.get("volume_audit")
        require(isinstance(volume, dict), "volume_audit contract is required")
        if isinstance(volume, dict):
            split_plan = volume.get("split_plan")
            require(isinstance(split_plan, dict), "volume_audit.split_plan is required")
            require(volume.get("forbid_mixed_sku") is True, "mixed SKU must be forbidden")
            require(volume.get("forbid_hollow") is True, "hollow boxes must be forbidden")
            require(
                volume.get("require_tight_layout") is True,
                "tight packing must be required",
            )
        else:
            split_plan = None

        statuses = Counter(
            scene.get("benchmark_status")
            for scene in scenes
            if isinstance(scene, dict)
        )
        splits = Counter(
            scene.get("split") for scene in scenes if isinstance(scene, dict)
        )
        require(len(scenes) == 20, "benchmark matrix must contain 20 scenes")
        require(
            statuses == Counter({"preview_only_tbd": 17, "benchmark_complete": 3}),
            "benchmark matrix must contain 3 complete and 17 preview-only scenes",
        )
        require(
            splits == Counter({"tune": 8, "validation": 8, "held_out": 4}),
            "benchmark split assignment must be tune=8, validation=8, held_out=4",
        )

        for scene in scenes:
            if not isinstance(scene, dict):
                continue
            scene_id = scene.get("scene_id", "<missing>")
            objects = scene.get("objects", [])
            expected_count = scene.get("expected_count")
            unit_dimensions = scene.get("unit_box_dimensions_m")
            require(
                isinstance(expected_count, int)
                and expected_count == len(objects),
                f"{scene_id}: expected_count must equal the configured object count",
            )
            require(
                isinstance(unit_dimensions, list) and len(unit_dimensions) == 3,
                f"{scene_id}: unit_box_dimensions_m must contain three values",
            )
            sku_ids = {
                obj.get("sku_id") for obj in objects if isinstance(obj, dict)
            }
            require(len(sku_ids) == 1, f"{scene_id}: exactly one SKU is required")
            for obj in objects:
                if not isinstance(obj, dict):
                    continue
                require(
                    obj.get("sku_id") == scene.get("sku_id"),
                    f"{scene_id}: object {obj.get('object_id')} has the wrong SKU",
                )
                require(
                    _close_vector(obj.get("dimensions_m"), unit_dimensions),
                    f"{scene_id}: object {obj.get('object_id')} has non-uniform dimensions",
                )

            if isinstance(split_plan, dict):
                split_name = scene.get("split")
                split_contract = split_plan.get(split_name, {})
                require(
                    isinstance(split_contract, dict),
                    f"{scene_id}: split is not declared in split_plan",
                )
                if isinstance(split_contract, dict):
                    require(
                        expected_count in split_contract.get("counts", []),
                        f"{scene_id}: count is not allowed for its split",
                    )
                    require(
                        scene.get("layout_variant")
                        in split_contract.get("layout_variants", []),
                        f"{scene_id}: layout is not allowed for its split",
                    )

    if name in {"warehouse_visual_v1.json", "smoke_scenes.json"}:
        require(len(scenes) == 5, "regression config must contain 5 scenes")

    if name == "warehouse_visual_v1.json":
        geometry = config.get("geometry")
        require(
            isinstance(geometry, dict)
            and geometry.get("target_geometry") == "exact solid cuboid"
            and geometry.get("mesh_matches_render_geometry") is True,
            "visual config must bind exact solid-cuboid render geometry to GT",
        )
        aruco = config.get("aruco")
        require(isinstance(aruco, dict), "ArUco contract is required")
        if isinstance(aruco, dict):
            require(aruco.get("dictionary") == "DICT_4X4_50", "wrong ArUco dictionary")
            require(
                math.isclose(float(aruco.get("marker_side_m", 0)), 0.2),
                "ArUco marker side must be 0.200 m",
            )
            require(
                math.isclose(float(aruco.get("center_distance_m", 0)), 0.4),
                "ArUco center distance must be 0.400 m",
            )
            require(
                int(aruco.get("minimum_detected_views", 0)) >= 3,
                "ArUco must be detected in at least three views",
            )

    return issues


def check_configs(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    configs = sorted((root / "configs").glob("*.json"))
    checker.require(
        {path.name for path in configs}
        == {
            "smoke_scenes.json",
            "warehouse_visual_v1.json",
            "warehouse_volume_audit_v1.json",
        },
        "configs/ must contain exactly the three declared dataset configurations",
    )
    for path in configs:
        try:
            config = load_json(path)
        except (OSError, json.JSONDecodeError) as error:
            checker.failures.append(f"{path.relative_to(root)}: invalid JSON: {error}")
            continue
        if not isinstance(config, dict):
            checker.failures.append(f"{path.relative_to(root)}: root must be an object")
            continue
        checker.failures.extend(validate_config_data(path.name, config))
    if configs and len(checker.failures) == failures_before:
        checker.passed(f"dataset configurations ({len(configs)}) satisfy the repo contract")


def check_tracked_files(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    result = run(("git", "ls-files", "-z"), cwd=root)
    checker.require(result.returncode == 0, "git ls-files failed")
    if result.returncode != 0:
        return

    tracked = [path for path in result.stdout.split("\0") if path]
    generated = [
        path
        for path in tracked
        if (
            path.startswith("datasets/")
            and path != "datasets/README.md"
        )
        or (
            path.startswith("artifacts/")
            and path != "artifacts/README.md"
        )
        or path.startswith("unreal/FPWearhouse/DerivedDataCache/")
        or path.startswith("unreal/FPWearhouse/Intermediate/")
        or path.startswith("unreal/FPWearhouse/Saved/")
        or "__pycache__/" in path
        or path.endswith(".pyc")
    ]
    checker.require(
        not generated,
        "tracked generated files are forbidden: " + ", ".join(generated[:8]),
    )

    for relative in tracked:
        path = root / relative
        if not path.is_file():
            continue
        if path.stat().st_size > 10 * 1024 * 1024:
            checker.require(
                path.suffix.lower()
                in {
                    ".uasset",
                    ".umap",
                    ".uexp",
                    ".ubulk",
                    ".fbx",
                    ".obj",
                    ".glb",
                    ".gltf",
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".exr",
                    ".tga",
                    ".wav",
                    ".mp4",
                },
                f"non-LFS tracked file exceeds 10 MiB: {relative}",
            )
        if path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size <= 2 * 1024 * 1024:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if any(pattern.search(text) for pattern in SECRET_PATTERNS):
                checker.failures.append(f"possible credential in tracked file: {relative}")

    if len(checker.failures) == failures_before:
        checker.passed(f"tracked file boundary ({len(tracked)} files)")


def check_gitignore(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    ignore_file = root / ".gitignore"
    checker.require(ignore_file.is_file(), ".gitignore is missing")
    if not ignore_file.is_file():
        return
    text = ignore_file.read_text(encoding="utf-8")
    for pattern in (
        "datasets/*",
        "artifacts/*",
        "DerivedDataCache/",
        "Intermediate/",
        "Saved/",
        "__pycache__/",
        ".venv/",
    ):
        checker.require(pattern in text, f".gitignore must contain {pattern!r}")
    for probe in IGNORE_PROBES:
        result = run(("git", "check-ignore", "-q", probe), cwd=root)
        checker.require(
            result.returncode == 0,
            f".gitignore does not cover expected generated path: {probe}",
        )
    if len(checker.failures) == failures_before:
        checker.passed("generated, local tooling, and editor output boundaries")


def check_lfs(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    attributes_path = root / ".gitattributes"
    checker.require(attributes_path.is_file(), ".gitattributes is missing")
    if not attributes_path.is_file():
        return

    attributes = attributes_path.read_text(encoding="utf-8")
    checker.require(
        "text=auto" in attributes,
        ".gitattributes must enable deterministic text normalization",
    )
    for pattern in REQUIRED_LFS_PATTERNS:
        matching_lines = [
            line
            for line in attributes.splitlines()
            if line.split(maxsplit=1)[0:1] == [pattern]
        ]
        checker.require(
            bool(matching_lines)
            and all("filter=lfs" in line and "-text" in line for line in matching_lines),
            f".gitattributes must mark {pattern!r} as binary Git LFS",
        )

    version = run(("git", "lfs", "version"), cwd=root)
    checker.require(
        version.returncode == 0,
        "Git LFS is required but unavailable",
    )
    if version.returncode != 0:
        return

    files = run(("git", "lfs", "ls-files", "--name-only"), cwd=root)
    checker.require(files.returncode == 0, "git lfs ls-files failed")
    lfs_paths = [line for line in files.stdout.splitlines() if line]
    checker.require(bool(lfs_paths), "no Git LFS-tracked assets were found")

    pointers = run(
        ("git", "lfs", "fsck", "--pointers", "--dry-run"),
        cwd=root,
    )
    checker.require(
        pointers.returncode == 0,
        "Git LFS pointer check failed: "
        + (pointers.stderr or pointers.stdout).strip(),
    )
    if len(checker.failures) == failures_before:
        checker.passed(
            f"Git LFS attributes and canonical pointers ({len(lfs_paths)} assets)"
        )


def image_size(path: Path) -> tuple[int, int] | None:
    try:
        header = path.read_bytes()[:32]
    except OSError:
        return None
    if (
        len(header) >= 24
        and header.startswith(b"\x89PNG\r\n\x1a\n")
        and header[12:16] == b"IHDR"
    ):
        return (
            int.from_bytes(header[16:20], "big"),
            int.from_bytes(header[20:24], "big"),
        )
    if len(header) >= 10 and header[:6] in {b"GIF87a", b"GIF89a"}:
        return (
            int.from_bytes(header[6:8], "little"),
            int.from_bytes(header[8:10], "little"),
        )
    if header.startswith(b"\xff\xd8"):
        try:
            data = path.read_bytes()
        except OSError:
            return None
        offset = 2
        while offset + 9 <= len(data):
            if data[offset] != 0xFF:
                offset += 1
                continue
            while offset < len(data) and data[offset] == 0xFF:
                offset += 1
            if offset >= len(data):
                break
            marker = data[offset]
            offset += 1
            if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
                continue
            if offset + 2 > len(data):
                break
            segment_length = int.from_bytes(data[offset : offset + 2], "big")
            if segment_length < 2 or offset + segment_length > len(data):
                break
            if marker in {
                0xC0,
                0xC1,
                0xC2,
                0xC3,
                0xC5,
                0xC6,
                0xC7,
                0xC9,
                0xCA,
                0xCB,
                0xCD,
                0xCE,
                0xCF,
            }:
                height = int.from_bytes(data[offset + 3 : offset + 5], "big")
                width = int.from_bytes(data[offset + 5 : offset + 7], "big")
                return (width, height)
            offset += segment_length
    return None


def check_readme_assets(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    expected_images = {
        "assets/branding/hero-banner.png": (1280, 640, 750_000),
        "assets/gallery/layout-overview.png": (1600, 1732, 1_500_000),
        "assets/gallery/layout-highlights.png": (1600, 940, 1_400_000),
        "assets/gallery/layout-motion.gif": (960, 360, 500_000),
        "assets/gallery/cards/complete-18-brick_grid.png": (750, 400, 250_000),
        "assets/gallery/cards/complete-24-tall_stack.png": (750, 400, 250_000),
        "assets/gallery/cards/complete-36-tilted_neat.png": (750, 400, 250_000),
        "assets/gallery/cards/preview-18-long_aspect.png": (750, 400, 250_000),
        "assets/showcase/ue-render-showcase.png": (1600, 600, 1_200_000),
        "assets/showcase/source/ue-18-brick-grid-cam002.png": (640, 480, 450_000),
        "assets/showcase/source/ue-24-tall-stack-cam005.png": (640, 480, 450_000),
        "assets/showcase/source/ue-36-tilted-neat-cam005.png": (640, 480, 450_000),
        "assets/showcase/highlights/source/ue-18-brick-grid-second-view.jpg": (640, 480, 180_000),
        "assets/showcase/highlights/source/ue-24-tall-stack-second-view.jpg": (640, 480, 180_000),
        "assets/showcase/highlights/source/ue-18-long-aspect-second-view.jpg": (640, 480, 180_000),
        "assets/showcase/highlights/source/ue-36-tilted-neat-second-view.jpg": (640, 480, 180_000),
        "assets/evidence/output-evidence.png": (1600, 456, 900_000),
        "assets/evidence/source/ue-18-brick-grid-cam004-rgb.png": (640, 480, 400_000),
        "assets/evidence/source/ue-18-brick-grid-cam004-instance-masks.png": (640, 480, 300_000),
        "assets/evidence/source/ue-18-brick-grid-cam004-linear-depth.png": (640, 480, 150_000),
    }
    for relative, (width, height, maximum_bytes) in expected_images.items():
        path = root / relative
        checker.require(path.is_file(), f"README image is missing: {relative}")
        if not path.is_file():
            continue
        checker.require(
            image_size(path) == (width, height),
            f"{relative}: expected {width}x{height}",
        )
        checker.require(
            path.stat().st_size <= maximum_bytes,
            f"{relative}: exceeds {maximum_bytes} byte presentation budget",
        )

    manifest_path = root / "assets/gallery/manifest.json"
    checker.require(manifest_path.is_file(), "README asset manifest is missing")
    if not manifest_path.is_file():
        return
    try:
        manifest = load_json(manifest_path)
        config = load_json(root / "configs/warehouse_volume_audit_v1.json")
    except (OSError, json.JSONDecodeError) as error:
        checker.failures.append(f"README asset metadata is invalid: {error}")
        return
    if not isinstance(manifest, dict) or not isinstance(config, dict):
        checker.failures.append("README asset metadata must contain JSON objects")
        return

    config_path = root / "configs/warehouse_volume_audit_v1.json"
    checker.require(
        manifest.get("source_config") == "configs/warehouse_volume_audit_v1.json",
        "README asset manifest points at the wrong source config",
    )
    checker.require(
        manifest.get("config_sha256") == canonical_text_sha256(config_path),
        "README gallery is stale: source config SHA256 changed",
    )
    expected_counts = {
        "benchmark_complete": sum(
            scene["benchmark_status"] == "benchmark_complete"
            for scene in config["scenes"]
        ),
        "preview_only_tbd": sum(
            scene["benchmark_status"] == "preview_only_tbd"
            for scene in config["scenes"]
        ),
        "total": len(config["scenes"]),
    }
    checker.require(
        manifest.get("counts") == expected_counts,
        "README gallery counts do not match the source config",
    )
    expected_scenes = [
        {
            "scene_id": scene["scene_id"],
            "expected_count": scene["expected_count"],
            "layout_variant": scene["layout_variant"],
            "split": scene["split"],
            "benchmark_status": scene["benchmark_status"],
        }
        for scene in config["scenes"]
    ]
    checker.require(
        manifest.get("scenes") == expected_scenes,
        "README gallery scene status matrix is stale",
    )
    known_scene_ids = {scene["scene_id"] for scene in config["scenes"]}
    representatives = manifest.get("representatives", [])
    checker.require(
        set(representatives) <= known_scene_ids,
        "README representative cards reference unknown scene IDs",
    )
    render_sources = manifest.get("render_sources")
    checker.require(
        isinstance(render_sources, list) and len(render_sources) == 3,
        "README render manifest must list three selected UE captures",
    )
    if isinstance(render_sources, list):
        for source in render_sources:
            checker.require(
                isinstance(source, dict)
                and source.get("asset_license") == "CC-BY-4.0"
                and source.get("scene_id") in known_scene_ids,
                "Selected README render must be a known CC BY 4.0 active scene",
            )

    highlight_sources = manifest.get("highlight_sources")
    checker.require(
        isinstance(highlight_sources, list) and len(highlight_sources) == 4,
        "README highlight manifest must list four selected UE previews",
    )
    if isinstance(highlight_sources, list):
        by_scene = {scene["scene_id"]: scene for scene in config["scenes"]}
        checker.require(
            [
                source.get("scene_id") if isinstance(source, dict) else None
                for source in highlight_sources
            ]
            == representatives,
            "README highlights must match the ordered representative scenes",
        )
        for source in highlight_sources:
            scene_id = source.get("scene_id") if isinstance(source, dict) else None
            scene = by_scene.get(scene_id, {})
            checker.require(
                isinstance(source, dict)
                and source.get("asset_license") == "CC-BY-4.0"
                and source.get("source_kind") == "second_view",
                "Photographic README highlights must use selected CC BY 4.0 second views",
            )
            checker.require(
                scene.get("benchmark_status") == "benchmark_complete"
                or scene.get("scene_id") == "tune_count_018_long_aspect",
                "README highlight has an unexpected benchmark status",
            )
        long_aspect = next(
            (
                by_scene.get(source.get("scene_id"), {})
                for source in highlight_sources
                if source.get("scene_id") == "tune_count_018_long_aspect"
            ),
            {},
        )
        checker.require(
            long_aspect.get("benchmark_status") == "preview_only_tbd",
            "README long-aspect highlight must remain preview_only_tbd",
        )

    evidence_sources = manifest.get("evidence_sources")
    checker.require(
        isinstance(evidence_sources, list) and len(evidence_sources) == 3,
        "README output evidence must list RGB, mask, and depth sources",
    )
    if isinstance(evidence_sources, list):
        roles = {
            source.get("role")
            for source in evidence_sources
            if isinstance(source, dict)
        }
        checker.require(
            roles == {"rgb", "instance_masks", "linear_depth"},
            "README output evidence roles are incomplete",
        )
        for source in evidence_sources:
            checker.require(
                isinstance(source, dict)
                and source.get("scene_id")
                == "tune_count_018_brick_grid"
                and source.get("asset_license") == "CC-BY-4.0",
                "README output evidence must use the selected CC BY 4.0 scene",
            )

    assets = manifest.get("assets")
    checker.require(isinstance(assets, dict), "README asset manifest lacks assets")
    if isinstance(assets, dict):
        for relative, metadata in assets.items():
            path = (root / "assets" / relative).resolve()
            checker.require(
                path.is_file() and root.joinpath("assets").resolve() in path.parents,
                f"README manifest references a missing or unsafe asset: {relative}",
            )
            if not path.is_file() or not isinstance(metadata, dict):
                continue
            checker.require(
                image_size(path) == (metadata.get("width"), metadata.get("height")),
                f"README manifest dimensions are stale: {relative}",
            )
            checker.require(
                path.stat().st_size == metadata.get("bytes"),
                f"README manifest size is stale: {relative}",
            )
            checker.require(
                sha256(path) == metadata.get("sha256"),
                f"README manifest hash is stale: {relative}",
            )
        checker.require(
            set(expected_images) == {
                f"assets/{relative}" for relative in assets
            },
            "README asset manifest does not list the complete presentation set",
        )
    if len(checker.failures) == failures_before:
        checker.passed("README branding, dimensions, gallery status, and image hashes")


def check_license_audit(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    audit_path = root / "docs/ASSET_LICENSES.md"
    notice_path = root / "THIRD_PARTY_NOTICES.md"
    checker.require(audit_path.is_file(), "license audit is missing")
    checker.require(notice_path.is_file(), "third-party notice is missing")
    if not audit_path.is_file() or not notice_path.is_file():
        return
    audit = audit_path.read_text(encoding="utf-8")
    notice = notice_path.read_text(encoding="utf-8")
    for package in (
        "Set_of_Cardboard_Boxes",
        "Warehouse_Shelving_Unit",
        "Pallet_wooden_02v1",
        "Abandoned_Room_Interior",
        "Double_Metal_Shelving_Unit",
        "Warehouse_FBX_Model",
        "Old_Industrial_Building",
        "Cardboard_Package_Box",
        "Military_Trenches_Sheet_Metal_Corrugated_01_yd0lchcga",
        "Wooden_Pallet_vh1jeck",
    ):
        checker.require(package in audit, f"license audit omits {package}")
        checker.require(package in notice, f"third-party notice omits {package}")
    for evidence in (
        "https://www.fab.com/eula",
        "https://dev.epicgames.com/documentation/fab/licenses-and-pricing-in-fab",
        "https://quixel.com/news/update-megascans-are-going-free-again",
        "https://creativecommons.org/licenses/by/4.0/legalcode.en",
        "https://www.unrealengine.com/eula/unreal",
    ):
        checker.require(evidence in audit, f"license audit omits evidence {evidence}")
    for decision in (
        "A. Private project and internal benchmark",
        "B. Public README render/social preview",
        "C. Public raw `.uasset`/textures/source",
        "D. Public packaged/demo or dataset",
        "UNVERIFIED",
        "PROHIBITED",
    ):
        checker.require(decision in audit, f"license audit omits decision {decision}")
    checker.require(
        "Reviewed: **2026-11-30**" in audit,
        "license audit review date is missing or stale",
    )
    checker.require(
        "CC BY 4.0" in notice and "Fab Standard" in notice,
        "third-party notice does not distinguish CC BY and Standard assets",
    )
    if len(checker.failures) == failures_before:
        checker.passed("dated license audit, package matrix, and attribution notice")


def check_markdown_links(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    documents = sorted(
        set(root.glob("*.md"))
        | set((root / "docs").glob("*.md"))
        | set((root / "datasets").glob("*.md"))
        | set((root / "artifacts").glob("*.md"))
        | set((root / "assets").rglob("*.md"))
    )
    markdown_link = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[^)]*)?\)")
    html_attribute = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", re.I)
    skipped_schemes = ("#", "http://", "https://", "mailto:", "data:", "codex://")
    for document in documents:
        text = document.read_text(encoding="utf-8")
        targets = [
            match.group(1).strip("<>")
            for match in markdown_link.finditer(text)
        ]
        targets.extend(
            match.group(1).strip()
            for match in html_attribute.finditer(text)
        )
        for target in targets:
            if not target or target.startswith(skipped_schemes):
                continue
            local = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not local:
                continue
            candidate = (document.parent / local).resolve()
            checker.require(
                candidate.exists(),
                f"{document.relative_to(root)}: broken local link {target}",
            )
    if len(checker.failures) == failures_before:
        checker.passed(f"local Markdown links ({len(documents)} documents)")


def check_readme_presentation(root: Path, checker: Checker) -> None:
    failures_before = len(checker.failures)
    readme_path = root / "README.md"
    checker.require(readme_path.is_file(), "README.md is missing")
    if not readme_path.is_file():
        return
    readme = readme_path.read_text(encoding="utf-8")
    config = load_json(root / "configs/warehouse_volume_audit_v1.json")
    complete = sum(
        scene["benchmark_status"] == "benchmark_complete"
        for scene in config["scenes"]
    )
    preview = sum(
        scene["benchmark_status"] == "preview_only_tbd"
        for scene in config["scenes"]
    )
    total = len(config["scenes"])
    for heading in (
        "## Why this benchmark",
        "## What it measures",
        "## Output evidence",
        "## Scope",
        "## Rendered showcase",
        "## Layout matrix",
        "## Quickstart",
        "## Architecture",
        "## Dataset tiers",
        "## Validation",
        "## Assets and licensing",
    ):
        checker.require(heading in readme, f"README.md is missing {heading}")
    for phrase in (
        "Not a general warehouse-perception benchmark",
        "homogeneous cardboard-box SKU per pallet",
        "shortage counterfactuals",
        "preview_only_tbd",
        "non-metric",
        "Actual UE 5.7.4 render",
        "Active CC BY 4.0 scene assets",
        "20/20 config-derived index",
        "**18 boxes**",
        "**0.54 m³**",
        "**4 fully occluded boxes**",
        f"**{complete} / {total}**",
        f"**{preview} / {total}**",
    ):
        checker.require(
            phrase in readme,
            f"README.md is missing scope/status phrase: {phrase}",
        )
    if len(checker.failures) == failures_before:
        checker.passed("README information architecture and scope/status language")


def _resolve_declared_path(raw: Any, base: Path) -> Path | None:
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = base / path
    try:
        return path.resolve()
    except OSError:
        return None


def _check_sidecar(manifest: Path, checker: Checker) -> None:
    sidecar = manifest.with_name(f"{manifest.stem}.sha256")
    if not sidecar.is_file():
        return
    line = sidecar.read_text(encoding="ascii").strip().split()
    checker.require(bool(line), f"{sidecar}: empty manifest checksum")
    if line:
        checker.require(
            len(line[0]) == 64 and line[0] == sha256(manifest),
            f"{sidecar}: manifest SHA256 does not match",
        )


def _check_preview_manifest(manifest: Path, data: dict[str, Any], checker: Checker) -> None:
    base = manifest.parent
    scenes = data.get("scenes")
    checker.require(isinstance(scenes, list), f"{manifest}: scenes must be a list")
    if not isinstance(scenes, list):
        return

    coverage = data.get("coverage")
    require_complete_coverage = (
        isinstance(coverage, dict) and coverage.get("planned_scenes") == 20
    )
    if require_complete_coverage:
        checker.require(len(scenes) == 20, f"{manifest}: expected 20 preview scenes")
        checker.require(
            data.get("counts") == {"benchmark_complete": 3, "preview_only": 17},
            f"{manifest}: preview counts must be 3 complete and 17 preview-only",
        )
        checker.require(
            len(data.get("tbd_scene_ids", [])) == 17,
            f"{manifest}: expected 17 TBD scene IDs",
        )
        checker.require(
            not set(data.get("tbd_scene_ids", []))
            & set(data.get("accuracy_denominator_scene_ids", [])),
            f"{manifest}: preview-only scenes must not enter the accuracy denominator",
        )

    for scene in scenes:
        if not isinstance(scene, dict):
            checker.failures.append(f"{manifest}: every preview scene must be an object")
            continue
        scene_id = scene.get("scene_id", "<missing>")
        for key in ("photographic_preview", "annotated_preview", "layout_diagram"):
            path = _resolve_declared_path(scene.get(key), base)
            checker.require(
                path is not None and path.is_file(),
                f"{manifest}: {scene_id} is missing {key}",
            )


def _check_dataset_manifest(
    manifest: Path,
    data: dict[str, Any],
    checker: Checker,
    verify_hashes: bool,
    hashed_files: set[Path],
) -> None:
    base = manifest.parent
    checker.require(
        isinstance(data.get("dataset_id"), str),
        f"{manifest}: dataset_id is required",
    )
    checker.require(
        isinstance(data.get("schema_version"), str),
        f"{manifest}: schema_version is required",
    )
    checker.require(
        isinstance(data.get("validation"), dict),
        f"{manifest}: validation summary is required",
    )
    files = data.get("files")
    checker.require(isinstance(files, dict), f"{manifest}: files hash map is required")
    if not isinstance(files, dict):
        return

    for raw_path, expected in files.items():
        checker.require(
            isinstance(expected, str)
            and len(expected) == 64
            and all(char in "0123456789abcdef" for char in expected.lower()),
            f"{manifest}: invalid SHA256 for {raw_path}",
        )
        if not verify_hashes:
            continue
        path = _resolve_declared_path(raw_path, base)
        checker.require(
            path is not None and path.is_file(),
            f"{manifest}: declared file is missing: {raw_path}",
        )
        if path is None or not path.is_file():
            continue
        try:
            path.relative_to(base.resolve())
        except ValueError:
            checker.failures.append(
                f"{manifest}: declared file escapes the dataset root: {raw_path}"
            )
            continue
        if path not in hashed_files:
            checker.require(
                sha256(path) == expected,
                f"{manifest}: SHA256 mismatch for {raw_path}",
            )
            hashed_files.add(path)


def check_evidence(
    evidence_roots: list[Path],
    verify_hashes: bool,
    checker: Checker,
) -> None:
    if not evidence_roots:
        return

    failures_before = len(checker.failures)
    manifests: set[Path] = set()
    for evidence in evidence_roots:
        resolved = evidence.resolve()
        checker.require(resolved.exists(), f"evidence path does not exist: {evidence}")
        if not resolved.exists():
            continue
        if resolved.is_file():
            if resolved.name in {"manifest.json", "preview_manifest.json"}:
                manifests.add(resolved)
        else:
            manifests.update(resolved.rglob("manifest.json"))
            manifests.update(resolved.rglob("preview_manifest.json"))

    checker.require(bool(manifests), "no manifests found in the requested evidence paths")
    hashed_files: set[Path] = set()
    for manifest in sorted(manifests):
        try:
            data = load_json(manifest)
        except (OSError, json.JSONDecodeError) as error:
            checker.failures.append(f"{manifest}: invalid JSON: {error}")
            continue
        if not isinstance(data, dict):
            checker.failures.append(f"{manifest}: manifest root must be an object")
            continue
        _check_sidecar(manifest, checker)
        if manifest.name == "preview_manifest.json":
            _check_preview_manifest(manifest, data, checker)
        else:
            _check_dataset_manifest(
                manifest,
                data,
                checker,
                verify_hashes,
                hashed_files,
            )

    suffix = f", {len(hashed_files)} files hashed" if verify_hashes else ""
    if len(checker.failures) == failures_before:
        checker.passed(
            f"local evidence manifests ({len(manifests)} manifests{suffix})"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate repository configuration, generated-file boundaries, "
            "Git LFS pointers, and optional local dataset evidence."
        )
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="repository checkout to validate (default: parent of tools/)",
    )
    parser.add_argument(
        "--evidence",
        action="append",
        type=Path,
        default=[],
        help="manifest file or directory containing generated evidence; repeatable",
    )
    parser.add_argument(
        "--verify-hashes",
        action="store_true",
        help="hash every file declared by dataset manifests",
    )
    args = parser.parse_args()

    root = args.repo_root.resolve()
    checker = Checker()
    checker.require(root.is_dir(), f"repository root does not exist: {root}")
    if not root.is_dir():
        print("\n".join(f"[FAIL] {item}" for item in checker.failures), file=sys.stderr)
        return 1

    for relative in REQUIRED_FILES:
        checker.require((root / relative).is_file(), f"required file is missing: {relative}")

    check_configs(root, checker)
    check_tracked_files(root, checker)
    check_gitignore(root, checker)
    check_lfs(root, checker)
    check_readme_assets(root, checker)
    check_license_audit(root, checker)
    check_markdown_links(root, checker)
    check_readme_presentation(root, checker)
    if args.verify_hashes and not args.evidence:
        checker.failures.append("--verify-hashes requires at least one --evidence path")
    check_evidence(args.evidence, args.verify_hashes, checker)

    for message in checker.passes:
        print(f"[PASS] {message}")
    for message in checker.failures:
        print(f"[FAIL] {message}", file=sys.stderr)
    if checker.failures:
        print(
            f"Repository check failed with {len(checker.failures)} issue(s).",
            file=sys.stderr,
        )
        return 1
    print("Repository check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
