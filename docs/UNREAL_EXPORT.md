# Unreal Benchmark Export

## Current availability

Unreal Engine 5.7.4 is installed locally and opens `FPWearhouse` with the
`PythonScriptPlugin` and `EditorScriptingUtilities` enabled. Automated export uses
Unreal's Python Remote Execution channel.

The current runner is Windows-specific. Repository/config/manifest validation is
cross-platform and does not require Unreal.

Three export tiers are available:

- `python tools/run_smoke_dataset.py`: five-scene pure-color exporter/schema smoke.
  This is not a visual benchmark.
- `python tools/run_visual_preview.py`: five-scene `warehouse_visual_v1`
  geometry/export regression with warehouse dressing, exact cuboid geometry and ArUco.
- `python tools/run_volume_audit.py`: count-aware `warehouse_volume_audit_v1`
  scenes with same-SKU stacks and split manifests.
- `python tools/run_volume_audit_previews.py`: two-view Unreal layout previews for
  the 17 TBD scenes only. It does not export depth, masks, occupancy or full GT.
- `python tools/annotate_volume_audit_previews.py`: adds per-instance wireframe
  previews and non-metric exploded diagrams without changing photographic previews.

These commands write generated data under `datasets/`, which is ignored by Git.

Run the canonical offline gate before export:

```powershell
python tools\check_repo.py
```

After any export or preview annotation, validate the resulting manifests and hashes:

```powershell
python tools\check_repo.py `
  --evidence <dataset-or-preview-run> `
  --verify-hashes
```

The source project is:

- Project: `unreal/FPWearhouse/FPWearhouse.uproject`
- Map: `Content/FirstPerson/Lvl_FirstPerson.umap`
- Engine association: UE 5.7

## Required export set

Each scene must provide all of the following:

- 3/5/8/12 RGB views with identical object state;
- calibrated intrinsics and OpenCV camera-to-world extrinsics for every view;
- one binary instance mask per object and camera, without antialiasing at the boundary;
- rigid-board `DICT_4X4_50` ArUco markers with OpenCV detection ground truth;
- each object's world pose and metric dimensions;
- GT mesh or exact occupancy grid;
- exact object volume in cubic metres;
- canonical up axis and metric scale;
- scene/object IDs and train/validation/test split.

Use `docs/DATASET_SCHEMA.md` as the acceptance contract.

## warehouse_visual_v1 capture protocol

1. Load `configs/warehouse_visual_v1.json`.
2. Generate marker IDs 0 and 1 deterministically with
   `cv2.aruco.generateImageMarker`.
3. Create a transient Unreal level without saving or replacing the existing map.
4. Use `/Engine/BasicShapes/Cube` for every target and scale it exactly to the
   metric dimensions in `objects.json`. Use `Cardboard_Box_Mat` as appearance.
5. Place one rigid board with two 0.200 m markers whose centers are 0.400 m apart.
6. Render eight camera poses from the existing 90-degree close-up arc.
7. Render RGB and linear depth with warehouse materials, lighting and clutter visible.
8. Switch target actors to identity colors and hide every non-target actor for the
   mask pass. Markers must never enter a target instance mask.
9. Run OpenCV `cv2.aruco.ArucoDetector.detectMarkers` on every rendered RGB view.
10. Finalize meshes, occupancy, marker corners, per-view detections, hashes and
    `manifest.json`; fail if both markers are detected in fewer than three views.

The visual acceptance gate additionally requires no large pure-black background, no
pure red/blue benchmark boxes, readable lighting, discernible box edges and an
unambiguous warehouse appearance.

## Deterministic rendering requirements

- Disable TAA, post-process AA, auto-exposure, motion blur, ray tracing, Lumen,
  virtual shadow maps and anisotropic filtering.
- Use fixed render resolution and fixed intrinsics.
- Perform multiple warmed captures before exporting the first view.
- Re-encode identical RGB pixels with deterministic PNG settings.
- Re-encode identical depth pixels with single-threaded OpenEXR ZIP compression.
- Compare every manifest-declared file hash across two same-seed runs.

The current deterministic reproducer passes all declared-file comparisons.

## Manual UE 5.7 procedure

1. Install Unreal Engine 5.7 and open `FPWearhouse.uproject`.
2. Create a dedicated benchmark level or duplicate the map. Do not mutate the only source level.
3. Use metres consistently in exported metadata. UE's default 1 Unreal Unit is 1 cm, so world coordinates must be multiplied by 0.01 unless the project changes the unit convention.
4. Place closed, manifold GT meshes in the active solid-box scope only: cuboid,
   aspect-ratio variants, rotated/tilted cuboid, stacked boxes and a multi-object
   assembly. Hollow/open-top geometry is outside the active scope.
5. Name objects with stable IDs such as `BENCH_OBJ_box_000`. Use the same IDs in masks and metadata.
6. Create camera actors around each object at the planned 3/5/8/12 views. Keep object pose fixed for the complete view set.
7. For each view, record width, height, horizontal FOV, focal intrinsics, camera pose, and RGB.
8. Convert UE camera axes to OpenCV before writing metadata:
   - UE camera local basis is X-forward, Y-right, Z-up.
   - OpenCV camera basis is X-right, Y-down, Z-forward.
   - A useful camera-local conversion is `[UE_Y, -UE_Z, UE_X]` as columns; apply it to the camera rotation, not to world geometry.
9. Render instance masks using object ID/custom stencil output. Verify each mask has the same dimensions as its RGB and contains no antialiased values.
10. Export selected meshes as OBJ/GLB and record the asset SHA256.
11. Compute volume from the design geometry or a verified watertight signed-volume calculation. Never use the bounding box as object volume.
12. Create occupancy by sampling inside/outside the GT solid. Never infer occupancy by filling the bounding box.
13. Run the matching finalizer to write `manifest.json`, validate paths/hashes and
    inspect the generated preview or contact sheet.
14. Run the evaluator on a baseline before changing the product model or segmentation thresholds.

## UE-to-OpenCV checks

- `determinant(R) ~= +1` and `R.T @ R ~= I`.
- Projected GT object points using intrinsics/extrinsics align with RGB and mask.
- Mask bounding box equals projected GT mesh bounding box within one pixel.
- Occupancy voxel volume matches signed mesh volume within the declared grid discretization error.
- Re-projecting the mesh and masks in at least three views catches axis/sign/aspect mistakes.

## Export checklist

- [ ] Engine version and map recorded.
- [ ] Scene/object IDs stable and unique.
- [ ] All views correspond to one immutable object pose.
- [ ] RGB and mask dimensions match exactly.
- [ ] Masks are binary instance masks.
- [ ] Camera matrices pass orthogonality/reprojection checks.
- [ ] Metric scale source is documented.
- [ ] Up axis is explicit.
- [ ] Volume comes from geometry, not a bounding-box guess.
- [ ] Cuboid occupancy is generated from voxel centers and records its discretization error.
- [ ] Every file has a SHA256 in the manifest.
- [ ] Test captures are isolated from validation and tuning.

## First recommended Unreal batch

| Scene | Views | Purpose |
|---|---:|---|
| Box, 3 size ratios | 8 each | relative volume and scale |
| Box, low/high elevation | 5 each | camera coverage |
| Long-aspect box | 8 | aspect-ratio and volume |
| Rotated/tilted box | 8 | full solid-box pose variation |
| Stacked boxes | 8 | vertical association |
| Two-box assembly | 8 | association and ratio |

Generate one fixed smoke scene first. Only expand to the full matrix after RGB/mask/camera/GT consistency checks pass.

## Count-aware benchmark batch

The minimum representative `warehouse_volume_audit_v1` batch contains one scene per
split:

| Split | Count | Layout |
|---|---:|---|
| tune | 18 | brick grid |
| validation | 24 | tall stack |
| held-out | 36 | long-aspect, neatly rotated stack |

The planned full matrix remains 20 scenes covering counts 12/18, 24/30 and 36 across
four layout variants. Generated GT is original Unreal output only.

Scene counts and statuses are not duplicated as static results in this document.
Inspect `configs/warehouse_volume_audit_v1.json`; the top-level README summarizes the
current release state. Preview-only scenes are excluded from
`full_benchmark_complete` and all accuracy denominators.

The count/volume audit contains homogeneous solid rectangular boxes on pallets. It does
not include a shortage counterfactual or mixed-SKU scenes.
