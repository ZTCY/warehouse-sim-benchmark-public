"""Render lightweight Unreal previews for the 17 TBD layout scenes."""

from __future__ import annotations

import argparse
import json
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
CONFIG = REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json"
UNREAL_SCRIPT = (
    REPO_ROOT / "tools" / "unreal" / "render_volume_audit_previews.py"
)
ARUCO_GENERATOR = REPO_ROOT / "tools" / "generate_aruco_assets.py"
COMPOSER = REPO_ROOT / "tools" / "make_volume_audit_preview_bundle.py"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine-root", type=Path, default=DEFAULT_ENGINE_ROOT)
    parser.add_argument(
        "--output",
        type=Path,
        default=(
            REPO_ROOT
            / "artifacts"
            / "warehouse_volume_audit_v1"
            / "preview_bundle"
        ),
    )
    parser.add_argument("--wait-seconds", type=int, default=1800)
    args = parser.parse_args()
    output_dir = args.output.resolve()
    if output_dir.exists():
        raise FileExistsError(f"Output already exists: {output_dir}")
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
        capture_output=True,
        text=True,
    )

    remote_module = load_remote_execution(args.engine_root)
    remote = remote_module.RemoteExecution()
    remote.start()
    try:
        deadline = time.monotonic() + args.wait_seconds
        nodes = []
        discovery_deadline = time.monotonic() + 10.0
        while time.monotonic() < discovery_deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(0.5)
        if not nodes and not editor_is_running():
            launch_editor(args.engine_root)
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

        script = str(UNREAL_SCRIPT).replace("\\", "/")
        output = str(output_dir).replace("\\", "/")
        markers = str(marker_dir).replace("\\", "/")
        config = str(CONFIG).replace("\\", "/")
        command = (
            "import os,runpy,sys;"
            f"os.environ['WAREHOUSE_VOLUME_CONFIG']={config!r};"
            f"os.environ['WAREHOUSE_ARUCO_ASSET_DIR']={markers!r};"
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
            raise RuntimeError(f"Preview renderer failed to start: {result}")

        status_path = output_dir / "_preview_run_status.json"
        status = None
        while time.monotonic() < deadline:
            if status_path.exists():
                try:
                    status = json.loads(status_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pass
                if status and status.get("state") in {"complete", "error"}:
                    break
            time.sleep(1.0)
        if not status:
            raise TimeoutError("Preview renderer wrote no status")
        if status.get("state") != "complete":
            raise RuntimeError(
                f"Preview renderer failed: {status.get('error')}\n"
                f"{status.get('traceback', '')}"
            )
        exit_deadline = time.monotonic() + 60.0
        while time.monotonic() < exit_deadline and editor_is_running():
            time.sleep(0.5)
    finally:
        remote.stop()

    result = subprocess.run(
        [
            sys.executable,
            str(COMPOSER),
            "--bundle",
            str(output_dir),
            "--config",
            str(CONFIG),
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )
    print(result.stdout)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
