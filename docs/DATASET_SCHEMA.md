# Dataset Schema

## Coordinate and unit contract

- World frame: right-handed, Z-up unless a scene explicitly overrides it.
- Length unit: metre.
- Volume unit: cubic metre.
- Camera convention: OpenCV camera-to-world; camera axes are right/down/forward.
- Intrinsics are stored after the final render resolution is fixed.

## Required dataset files

```text
dataset/
  manifest.json
  manifest.sha256
  scenes/
    <scene_id>/
      images/cam_000.png
      depth/cam_000.exr
      masks/object_000/cam_000.png
      cameras.json
      objects.json
      markers.json
      meshes/object_000.obj
      occupancy/object_000.npz
```

## Dataset qualification

- `controlled_solid_smoke` is an exporter/schema smoke test only. It must not be
  presented as a visual warehouse benchmark or used to report MASt3R accuracy.
- `warehouse_visual_v1` is the visual benchmark namespace. A single-scene preview is
  not a complete benchmark; the manifest must retain
  `full_benchmark_complete: false` until all configured scenes pass.
- `warehouse_volume_audit_v1` is the primary synthetic count/volume benchmark.
  A representative split subset must be marked with
  `qualification: minimum_split_benchmark` and must not be presented as the complete
  planned matrix.

## Object metadata

Each object must define:

- `object_id`, class and source asset;
- `render_geometry_asset` and an explicit statement that it matches the GT mesh;
- dimensions in metres;
- metric volume;
- transform relative to scene/world;
- visibility by view;
- GT mesh and optional occupancy path;
- known hollow/interior status;
- whether the object is complete in the captured views.

For controlled solid boxes, target render geometry is the engine Cube primitive scaled
to `dimensions_m`. A decorative closed-lid/cardboard mesh is not valid target GT.
Cardboard texture or material is appearance metadata only and must not alter geometry.

## ArUco marker metadata

`markers.json` defines one rigid board and all markers attached to it:

- dictionary name, marker IDs and side length in metres;
- configured and measured marker-center distance in metres;
- board ID, pose, rotation matrix and dimensions;
- each marker's board-local and world-space center;
- each marker's four 3D corners in OpenCV order:
  top-left, top-right, bottom-right, bottom-left.

Every camera view must contain:

- `visible_marker_ids` from frustum/projection checks;
- projected 3D corners in pixels;
- `detected_marker_ids` from actual OpenCV `cv2.aruco` detection;
- `detection_gt.markers` using OpenCV's `id` and 4x2 `corners` ordering;
- target-mask overlap pixels for each detected marker.

Markers are scene calibration targets, not benchmark object instances. They must not be
listed in `objects.json`, and every marker-to-target-mask overlap must be zero. The
`DICT_4X4_50`, 0.200 m marker, 0.400 m center-distance protocol must be identical in all
scenes.

## Count and volume audit metadata

Every pallet scene in `warehouse_volume_audit_v1` must contain one SKU only. All target
boxes in that scene use identical `unit_box_dimensions_m`, are solid, and are tightly
packed without interior overlap.

Each scene's `audit.json` and manifest summary must include:

- `expected_count` and `actual_count`;
- `visible_instance_count` and `fully_occluded_object_ids`;
- `unit_box_dimensions_m` and `unit_box_volume_m3`;
- `stack_volume_m3 = actual_count * unit_box_volume_m3`;
- per-box world transforms and per-camera instance-mask paths;
- pallet pose/dimensions and containment result;
- `same_sku`, `all_solid`, `boxes_non_overlapping` and `tightly_packed`.

Fully occluded GT instances remain in `objects.json` and retain an all-zero mask for
every camera. They are not removed from `actual_count`.

The dataset manifest must include `split_plan`, `split_summary`, and disjoint
`tune`/`validation`/`held_out` assignments. Planned layouts include `brick_grid`,
`tall_stack`, `long_aspect` and `tilted_neat`. AI appearance augmentation is a separate
optional branch and may not alter count, geometry, camera, depth, masks, ArUco or GT.

### Preview-only scene status

`preview_only` means that a scene has a camera/layout preview image but no complete
depth, binary instance masks, GT mesh or occupancy export. Preview-only scenes:

- must be labeled `preview_only` or `preview_only_tbd`;
- must not set `full_benchmark_complete`;
- must not be listed in `accuracy_denominator_scene_ids`;
- remain useful only for visual layout coverage and planning.

The machine-readable scene status is `benchmark_status` in
`configs/warehouse_volume_audit_v1.json`. The top-level README reports the current
release summary. Consumers must trust the exported manifest over a preview directory
name or contact sheet.

Each scene in the preview bundle must preserve these separate evidence files:

- `photographic_preview`: original UE render without annotation;
- `annotated_preview`: all configured individual boxes projected as per-instance
  green/yellow 12-edge wireframes;
- `layout_diagram`: non-metric exploded isometric diagram with per-box numbering.

Annotated previews must never replace or modify the photographic preview. The benchmark
scope is homogeneous solid rectangular boxes; shortage counterfactual scenes are not
part of this schema.

## Manifest requirements

- dataset and scene IDs;
- qualification tier and `full_benchmark_complete`;
- generator version and git commit;
- UE and plugin versions;
- random seed;
- scene configuration path and hash;
- file hashes;
- train/validation/held-out split;
- ArUco protocol and minimum-detection-view validation;
- geometry/render match, camera, mask and marker validation results;
- expected/actual count and volumetric audit validation;
- warnings for missing GT or unobservable geometry.
