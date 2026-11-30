# Render Showcase Provenance

The selected RGB files under `source/` are copied from
`datasets/warehouse_volume_audit_v1/min_split_run_d`. The generated dataset itself
is intentionally not committed.

| File | Dataset scene | Camera | Status |
|---|---|---|---|
| `source/ue-18-brick-grid-cam002.png` | `tune_count_018_brick_grid` | `cam_002` | `benchmark_complete` |
| `source/ue-24-tall-stack-cam005.png` | `validation_count_024_tall_stack` | `cam_005` | `benchmark_complete` |
| `source/ue-36-tilted-neat-cam005.png` | `held_out_count_036_tilted_neat` | `cam_005` | `benchmark_complete` |

`ue-render-showcase.png` is a code-composited README image built from those three
RGB captures. Text, labels, crops, and colors added by the repository are not part
of the original render.

The photographic layout highlights are built from four clean UE `second_view.jpg`
previews under
`artifacts/warehouse_volume_audit_v1/preview_bundle_run_d/previews/`. The original
4:3 frames are preserved; count, split, and adjudicated status are code-rendered
metadata from the benchmark config.

| Highlight source | Dataset scene | Status | License |
|---|---|---|---|
| `highlights/source/ue-18-brick-grid-second-view.jpg` | `tune_count_018_brick_grid` | `benchmark_complete` | CC BY 4.0 |
| `highlights/source/ue-24-tall-stack-second-view.jpg` | `validation_count_024_tall_stack` | `benchmark_complete` | CC BY 4.0 |
| `highlights/source/ue-18-long-aspect-second-view.jpg` | `tune_count_018_long_aspect` | `preview_only_tbd` | CC BY 4.0 |
| `highlights/source/ue-36-tilted-neat-second-view.jpg` | `held_out_count_036_tilted_neat` | `benchmark_complete` | CC BY 4.0 |

`../evidence/output-evidence.png` uses a different camera from the same
benchmark-complete brick-grid scene. It combines the actual UE RGB capture with
an instance-mask overlay assembled from the exported per-object PNG masks and a
display-normalized rendering of the exported linear-depth EXR. It does not alter
or reinterpret benchmark ground truth.

The selected renders use only these appearance packages:

- **Set of Cardboard Boxes** by NotAnotherApocalypticCo,
  [source listing](https://www.fab.com/listings/79b8d23b-f944-406c-b6fa-1f92688919c2),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Warehouse Shelving Unit** by Jimbogies,
  [source listing](https://www.fab.com/listings/d07fb3b8-6530-40f5-8f94-d33d2def2564),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Pallet wooden 02v1** by Simple Assets Store,
  [source listing](https://www.fab.com/listings/ef5b7d13-bec4-4400-9990-06b72782c495),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Abandoned Room Interior** by Jimbogies,
  [source listing](https://www.fab.com/listings/f64db0d5-d098-412b-9a93-92114d915af2),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Changes: Unreal Engine rendered the assets in a synthetic scene; the repository
then cropped, arranged, and overlaid benchmark labels. This is not an endorsement
by any asset creator. See [`docs/ASSET_LICENSES.md`](../../docs/ASSET_LICENSES.md)
for the dated, per-package audit.

Rendered with Unreal® Engine. Unreal® is a trademark or registered trademark of
Epic Games, Inc. in the United States of America and elsewhere. Unreal® Engine,
Copyright 1998–2026, Epic Games, Inc. All rights reserved.
