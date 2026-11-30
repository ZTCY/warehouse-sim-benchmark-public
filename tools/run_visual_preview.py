"""Run the warehouse_visual_v1 five-scene benchmark end to end."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from run_smoke_dataset import (
    DEFAULT_ENGINE_ROOT,
    editor_is_running,
    launch_editor,
    load_remote_execution,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG = REPO_ROOT / "configs" / "warehouse_visual_v1.json"
EXPORTER = REPO_ROOT / "tools" / "unreal" / "export_visual_scene.py"
SCENE_FINALIZER = REPO_ROOT / "tools" / "finalize_visual_scene.py"
DATASET_FINALIZER = REPO_ROOT / "tools" / "finalize_visual_dataset.py"
ARUCO_GENERATOR = REPO_ROOT / "tools" / "generate_aruco_assets.py"


def run_unreal_scene(
    engine_root: Path,
    output_dir: Path,
    scene_index: int,
    scene_id: str,
    marker_dir: Path,
    wait_seconds: int,
    config_path: Path = CONFIG,
) -> None:
    remote_module = load_remote_execution(engine_root)
    remote = remote_module.RemoteExecution()
    remote.start()
    try:
        discovery_deadline = time.monotonic() + 10.0
        nodes = []
        while time.monotonic() < discovery_deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(0.5)
        if not nodes and not editor_is_running():
            print(f"Launching Unreal Editor for {scene_id}.")
            launch_editor(engine_root)

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(1.0)
        if not nodes:
            raise TimeoutError("Unreal Python Remote Execution node did not appear")
        node = next(
            (
                candidate
                for candidate in nodes
                if "FPWearhouse" in json.dumps(candidate)
            ),
            nodes[0],
        )
        remote.open_command_connection(node["node_id"])

        script = str(EXPORTER).replace("\\", "/")
        output = str(output_dir.resolve()).replace("\\", "/")
        markers = str(marker_dir.resolve()).replace("\\", "/")
        config = str(config_path).replace("\\", "/")
        command = (
            "import os,runpy,sys;"
            f"os.environ['WAREHOUSE_VISUAL_CONFIG']={config!r};"
            f"os.environ['WAREHOUSE_ARUCO_ASSET_DIR']={markers!r};"
            f"os.environ['WAREHOUSE_VISUAL_SCENE_INDEX']={str(scene_index)!r};"
            f"sys.argv=[{script!r},{output!r}];"
            f"runpy.run_path({script!r},run_name='__main__')"
        )
        result = remote.run_command(
            command,
            unattended=True,
            exec_mode=remote_module.MODE_EXEC_STATEMENT,
            raise_on_failure=False,
        )
        if not result.get("success", False):
            raise RuntimeError(
                f"Unreal visual exporter failed to start for {scene_id}: {result}"
            )

        status_path = output_dir / "_run_status.json"
        status = None
        while time.monotonic() < deadline:
            if status_path.exists():
                try:
                    status = json.loads(status_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pass
                if status and status.get("state") in {
                    "unreal_export_complete",
                    "error",
                }:
                    break
            time.sleep(1.0)
        if not status:
            raise TimeoutError(f"{scene_id}: no Unreal completion status")
        if status.get("state") != "unreal_export_complete":
            raise RuntimeError(
                f"{scene_id}: Unreal export failed: {status.get('error')}\n"
                f"{status.get('traceback', '')}"
            )
        if status.get("scene_id") != scene_id:
            raise RuntimeError(
                f"Unreal exported {status.get('scene_id')} while expecting {scene_id}"
            )

        exit_deadline = time.monotonic() + 60.0
        while time.monotonic() < exit_deadline and editor_is_running():
            time.sleep(0.5)
    finally:
        remote.stop()


def finalize_scene(
    staging_dir: Path,
    output_dir: Path,
    scene_id: str,
    config_path: Path = CONFIG,
) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            str(SCENE_FINALIZER),
            "--dataset",
            str(staging_dir),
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

    source_scene = staging_dir / "scenes" / scene_id
    destination_scene = output_dir / "scenes" / scene_id
    if destination_scene.exists():
        raise FileExistsError(f"Scene already exists: {destination_scene}")
    shutil.copytree(source_scene, destination_scene)

    scene_manifest_dir = output_dir / "_scene_manifests"
    scene_manifest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        staging_dir / "manifest.json",
        scene_manifest_dir / f"{scene_id}.json",
    )
    return json.loads((staging_dir / "manifest.json").read_text(encoding="utf-8"))


def run_benchmark(engine_root: Path, output_dir: Path, wait_seconds: int) -> dict:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=False)
    marker_dir = output_dir / "_aruco_assets"
    subprocess.run(
        [
            sys.executable,
            str(ARUCO_GENERATOR),
            "--config",
            str(CONFIG),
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
    for scene_index, scene in enumerate(config["scenes"]):
        scene_id = scene["scene_id"]
        staging_dir = build_root / f"{scene_index:02d}_{scene_id}"
        staging_dir.mkdir(parents=True, exist_ok=False)
        print(
            f"[{scene_index + 1}/{len(config['scenes'])}] Exporting {scene_id}"
        )
        run_unreal_scene(
            engine_root,
            staging_dir,
            scene_index,
            scene_id,
            marker_dir,
            wait_seconds,
            CONFIG,
        )
        finalize_scene(staging_dir, output_dir, scene_id, CONFIG)
        shutil.rmtree(staging_dir, ignore_errors=True)

    shutil.rmtree(build_root, ignore_errors=True)
    aggregate = subprocess.run(
        [
            sys.executable,
            str(DATASET_FINALIZER),
            "--dataset",
            str(output_dir),
            "--config",
            str(CONFIG),
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )
    if aggregate.stdout:
        print(aggregate.stdout)
    if aggregate.returncode != 0:
        print(aggregate.stderr, file=sys.stderr)
        raise subprocess.CalledProcessError(
            aggregate.returncode,
            aggregate.args,
            aggregate.stdout,
            aggregate.stderr,
        )
    return json.loads(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--engine-root",
        type=Path,
        default=Path(os.environ.get("UE_ROOT", DEFAULT_ENGINE_ROOT)),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            REPO_ROOT
            / "datasets"
            / "warehouse_visual_v1"
            / "seed_20261130_warehouse_visual_v1"
        ),
    )
    parser.add_argument("--wait-seconds", type=int, default=1800)
    args = parser.parse_args()
    output_dir = args.output.resolve()
    if output_dir.exists():
        raise FileExistsError(
            f"Output already exists: {output_dir}. Choose a new --output path."
        )
    manifest = run_benchmark(args.engine_root, output_dir, args.wait_seconds)
    print(
        json.dumps(
            {
                "dataset_dir": str(output_dir),
                "preview": str(
                    REPO_ROOT
                    / "artifacts"
                    / "warehouse_visual_v1"
                    / "warehouse_visual_v1_contact_sheet.jpg"
                ),
                "manifest": str(output_dir / "manifest.json"),
                "scenes": [
                    {
                        "scene_id": scene["scene_id"],
                        "marker_detection_views": scene[
                            "marker_detection_views"
                        ],
                    }
                    for scene in manifest["scenes"]
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
