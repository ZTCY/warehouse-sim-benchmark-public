"""Compare deterministic file hashes between two warehouse_visual_v1 runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def compare(left: Path, right: Path) -> dict:
    left_manifest = json.loads((left / "manifest.json").read_text(encoding="utf-8"))
    right_manifest = json.loads((right / "manifest.json").read_text(encoding="utf-8"))
    left_files = left_manifest["files"]
    right_files = right_manifest["files"]
    common = sorted(set(left_files) & set(right_files))
    different = [
        relative_path
        for relative_path in common
        if left_files[relative_path] != right_files[relative_path]
    ]
    return {
        "left": str(left.resolve()),
        "right": str(right.resolve()),
        "seed": left_manifest["seed"],
        "common_declared_files": len(common),
        "only_in_left": sorted(set(left_files) - set(right_files)),
        "only_in_right": sorted(set(right_files) - set(left_files)),
        "different_file_hashes": different,
        "validation_identical": (
            left_manifest["validation"] == right_manifest["validation"]
        ),
        "capture_protocol_identical": (
            left_manifest["capture_protocol"]
            == right_manifest["capture_protocol"]
        ),
        "deterministic": (
            not different
            and set(left_files) == set(right_files)
            and left_manifest["validation"] == right_manifest["validation"]
            and left_manifest["capture_protocol"]
            == right_manifest["capture_protocol"]
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    result = compare(args.left, args.right)
    print(json.dumps(result, indent=2))
    return 0 if result["deterministic"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
