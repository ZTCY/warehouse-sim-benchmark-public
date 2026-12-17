"""Generate deterministic OpenCV ArUco marker textures and geometry metadata."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def rotation_xyz_deg(angles):
    roll, pitch, yaw = np.deg2rad(angles)
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    return np.array(
        [
            [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr],
        ],
        dtype=np.float64,
    )


def generate(config: dict, output_dir: Path) -> dict:
    aruco_config = config["aruco"]
    dictionary = cv2.aruco.getPredefinedDictionary(
        getattr(cv2.aruco, aruco_config["dictionary"])
    )
    board = aruco_config["board"]
    board_rotation = rotation_xyz_deg(board["rotation_deg_xyz"])
    board_center = np.asarray(board["center_m"], dtype=np.float64)
    half = aruco_config["marker_side_m"] * 0.5
    texture_dir = output_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)

    markers = []
    for marker_config in aruco_config["markers"]:
        marker_id = int(marker_config["marker_id"])
        texture = cv2.aruco.generateImageMarker(dictionary, marker_id, 256)
        texture_path = texture_dir / f"marker_{marker_id:03d}.png"
        if not cv2.imwrite(str(texture_path), texture):
            raise RuntimeError(f"Could not write {texture_path}")

        board_center_local = np.asarray(
            marker_config["board_center_m"], dtype=np.float64
        )
        marker_center_world = (
            board_rotation @ board_center_local + board_center
        )
        corners_local = []
        for x, y in (
            (-half, half),
            (half, half),
            (half, -half),
            (-half, -half),
        ):
            corners_local.append(
                (board_center_local + np.asarray([x, y, 0.0])).tolist()
            )
        corners_world = [
            (board_rotation @ np.asarray(corner) + board_center).tolist()
            for corner in corners_local
        ]
        markers.append(
            {
                "marker_id": marker_id,
                "texture_path": texture_path.relative_to(output_dir).as_posix(),
                "texture_sha256": hashlib.sha256(
                    texture_path.read_bytes()
                ).hexdigest(),
                "board_center_m": board_center_local.tolist(),
                "center_world_m": marker_center_world.tolist(),
                "corners_local_m": corners_local,
                "corners_world_m": corners_world,
            }
        )

    centers = np.asarray([marker["center_world_m"] for marker in markers])
    measured_distance = float(np.linalg.norm(centers[1] - centers[0]))
    if not np.isclose(
        measured_distance,
        aruco_config["center_distance_m"],
        atol=1e-9,
    ):
        raise ValueError(
            f"Marker center distance {measured_distance} does not match config"
        )

    result = {
        "dictionary": aruco_config["dictionary"],
        "marker_side_m": aruco_config["marker_side_m"],
        "center_distance_m": aruco_config["center_distance_m"],
        "measured_center_distance_m": measured_distance,
        "corner_order": aruco_config["corner_order"],
        "board": {
            **board,
            "rotation_matrix": board_rotation.tolist(),
            "corner_axes": "marker local +X=board right, +Y=board up, +Z=board front",
        },
        "markers": markers,
    }
    (output_dir / "markers_spec.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    result = generate(config, args.output.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
