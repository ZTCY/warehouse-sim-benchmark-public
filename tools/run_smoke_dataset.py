"""Run the controlled solid-box Unreal smoke dataset end to end."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENGINE_ROOT = Path(r"C:\Program Files\Epic Games\UE_5.7")
PROJECT = REPO_ROOT / "unreal" / "FPWearhouse" / "FPWearhouse.uproject"
EXPORTER = REPO_ROOT / "tools" / "unreal" / "export_smoke_scenes.py"
FINALIZER = REPO_ROOT / "tools" / "finalize_smoke_dataset.py"
CONFIG = REPO_ROOT / "configs" / "smoke_scenes.json"


def load_remote_execution(engine_root: Path):
    module_path = (
        engine_root
        / "Engine"
        / "Plugins"
        / "Experimental"
        / "PythonScriptPlugin"
        / "Content"
        / "Python"
        / "remote_execution.py"
    )
    spec = importlib.util.spec_from_file_location("unreal_remote_execution", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def choose_node(nodes, project_hint: str):
    preferred = [
        node
        for node in nodes
        if project_hint.lower() in json.dumps(node).lower()
    ]
    return (preferred or nodes)[0]


def launch_editor(engine_root: Path) -> subprocess.Popen:
    editor = engine_root / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
    return subprocess.Popen(
        [
            str(editor),
            str(PROJECT),
            "/Engine/Maps/Entry",
            "-nosplash",
            "-NoSound",
        ],
        cwd=REPO_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def editor_is_running() -> bool:
    try:
        output = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        return "UnrealEditor.exe" in output
    except Exception:
        return False


def run_dataset(engine_root: Path, output_dir: Path, wait_seconds: int) -> dict:
    remote_module = load_remote_execution(engine_root)
    remote = remote_module.RemoteExecution()
    remote.start()
    launch = None
    try:
        discovery_deadline = time.monotonic() + 10.0
        nodes = []
        while time.monotonic() < discovery_deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(0.5)
        if not nodes and not editor_is_running():
            print("No existing Unreal Python node; launching Unreal Editor.")
            launch = launch_editor(engine_root)
        elif not nodes:
            print("Unreal Editor is running; waiting for its Python node.")

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline and not nodes:
            nodes = remote.remote_nodes
            if not nodes:
                time.sleep(1.0)
        if not nodes:
            raise TimeoutError(
                "Unreal Python Remote Execution node did not appear. "
                "Verify PythonScriptPlugin and bRemoteExecution are enabled."
            )
        node = choose_node(nodes, "FPWearhouse")
        print(
            f"Connected remotely to node {node.get('node_id')} "
            f"({node.get('project_name', node.get('executable_path', 'unknown'))})"
        )
        remote.open_command_connection(node["node_id"])

        output_dir.mkdir(parents=True, exist_ok=True)
        status_path = output_dir / "_run_status.json"
        escaped_script = str(EXPORTER).replace("\\", "/")
        escaped_output = str(output_dir).replace("\\", "/")
        command = (
            "import os,runpy,sys;"
            f"os.environ['WAREHOUSE_DATASET_OUTPUT']={escaped_output!r};"
            f"sys.argv=[{escaped_script!r},{escaped_output!r}];"
            f"runpy.run_path({escaped_script!r},run_name='__main__')"
        )
        result = remote.run_command(
            command,
            unattended=True,
            exec_mode=remote_module.MODE_EXEC_STATEMENT,
            raise_on_failure=False,
        )
        print(json.dumps({"remote_start": result}, indent=2))
        if not result.get("success", False):
            raise RuntimeError(f"Unreal exporter failed to start: {result}")

        state = None
        while time.monotonic() < deadline:
            if status_path.exists():
                try:
                    state = json.loads(status_path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    pass
                if state and state.get("state") in {
                    "unreal_export_complete",
                    "error",
                }:
                    break
            time.sleep(1.0)
        if not state:
            raise TimeoutError("Unreal exporter did not write a completion status")
        if state.get("state") == "error":
            raise RuntimeError(
                f"Unreal exporter failed: {state.get('error')}\n"
                f"{state.get('traceback', '')}"
            )
        if state.get("state") != "unreal_export_complete":
            raise TimeoutError(
                f"Unreal exporter timed out in state {state.get('state')!r}"
            )
    finally:
        remote.stop()

    finalizer = subprocess.run(
        [
            sys.executable,
            str(FINALIZER),
            "--dataset",
            str(output_dir),
            "--config",
            str(CONFIG),
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )
    print(finalizer.stdout)
    if finalizer.returncode != 0:
        print(finalizer.stderr, file=sys.stderr)
        raise subprocess.CalledProcessError(
            finalizer.returncode, finalizer.args, finalizer.stdout, finalizer.stderr
        )
    return json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--engine-root",
        type=Path,
        default=Path(os.environ.get("UE_ROOT", DEFAULT_ENGINE_ROOT)),
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--wait-seconds", type=int, default=1800)
    args = parser.parse_args()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = (
        args.output.resolve()
        if args.output
        else REPO_ROOT / "datasets" / "controlled_solid_smoke" / run_id
    )
    manifest = run_dataset(args.engine_root, output_dir, args.wait_seconds)
    print(
        json.dumps(
            {
                "dataset_dir": str(output_dir),
                "manifest": str(output_dir / "manifest.json"),
                "scenes": manifest["validation"]["scene_count"],
                "minimum_adjacent_mask_overlap": manifest["validation"][
                    "minimum_adjacent_mask_overlap"
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
