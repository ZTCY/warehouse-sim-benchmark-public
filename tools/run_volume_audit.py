"""Run a count-aware warehouse_volume_audit_v1 dataset."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from run_smoke_dataset import DEFAULT_ENGINE_ROOT
from run_visual_preview import finalize_scene, run_unreal_scene


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json"
ARUCO_GENERATOR = REPO_ROOT / "tools" / "generate_aruco_assets.py"
DATASET_FINALIZER = REPO_ROOT / "tools" / "finalize_volume_audit_dataset.py"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine-root", type=Path, default=DEFAULT_ENGINE_ROOT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--wait-seconds", type=int, default=1800)
    args = parser.parse_args()

    config_path = args.config.resolve()
    output_dir = args.output.resolve()
    if output_dir.exists():
        raise FileExistsError(f"Output already exists: {output_dir}")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    scenes = [
        scene
        for scene in config["scenes"]
        if scene.get("benchmark_status") == "benchmark_complete"
    ]
    output_dir.mkdir(parents=True, exist_ok=False)

    marker_dir = output_dir / "_aruco_assets"
    subprocess.run(
        [
            sys.executable,
            str(ARUCO_GENERATOR),
            "--config",
            str(config_path),
            "--output",
            str(marker_dir),
        ],
        cwd=REPO_ROOT,
        check=True,
        text=True,
        capture_output=True,
    )

    build_root = output_dir / "_scene_builds"
    build_root.mkdir(parents=True, exist_ok=True)
    for scene_index, scene in enumerate(scenes):
        scene_id = scene["scene_id"]
        staging_dir = build_root / f"{scene_index:02d}_{scene_id}"
        staging_dir.mkdir(parents=True, exist_ok=False)
        print(
            f"[{scene_index + 1}/{len(scenes)}] "
            f"Exporting {scene['split']}/{scene_id}"
        )
        run_unreal_scene(
            args.engine_root,
            staging_dir,
            scene_index,
            scene_id,
            marker_dir,
            args.wait_seconds,
            config_path,
        )
        finalize_scene(staging_dir, output_dir, scene_id, config_path)
        shutil.rmtree(staging_dir, ignore_errors=True)
    shutil.rmtree(build_root, ignore_errors=True)

    result = subprocess.run(
        [
            sys.executable,
            str(DATASET_FINALIZER),
            "--dataset",
            str(output_dir),
            "--config",
            str(config_path),
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )
    if result.stdout:
        print(result.stdout)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        raise subprocess.CalledProcessError(
            result.returncode,
            result.args,
            result.stdout,
            result.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
