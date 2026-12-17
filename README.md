<p align="center">
  <img src="assets/branding/hero-banner.png" alt="Pallet Volume Audit title with a large two-line metric-volume subtitle beside an actual UE 5.7.4 render of a homogeneous solid-box pallet scene" width="100%">
</p>

<h1 align="center">Pallet Volume Audit</h1>

<p align="center">
  <a href="#quickstart"><img src="assets/branding/badges/unreal.svg" alt="Unreal 5.7.4"></a>
  <a href="#quickstart"><img src="assets/branding/badges/python.svg" alt="Python 3.10+"></a>
  <a href="#assets-and-licensing"><img src="assets/branding/badges/git-lfs.svg" alt="Assets stored with Git LFS"></a>
  <a href="#layout-matrix"><img src="assets/branding/badges/matrix.svg" alt="3 of 20 scenes benchmark complete"></a>
  <a href="#scope"><img src="assets/branding/badges/scope.svg" alt="Homogeneous solid-box scope"></a>
</p>

<p align="center">
  <strong>Deterministic homogeneous solid-box count and metric-volume auditing from eight calibrated Unreal views.</strong><br>
  Not a general warehouse-perception benchmark.
</p>

> [!NOTE]
> **Public benchmark package.** This repository publishes the benchmark code,
> contracts, documentation, deterministic render-derived evidence, and selected
> visual assets. It intentionally excludes the Unreal project and raw third-party
> `.uasset`, texture, and mesh sources. Running the complete exporter requires
> access to the private source repository described in
> [Publication Boundary](docs/PUBLICATION_BOUNDARY.md).

<p align="center">
  <sub>Actual UE 5.7 RGB render. Appearance assets are CC BY 4.0; attribution and audit are in
  <a href="docs/ASSET_LICENSES.md">Asset Licenses</a>.</sub>
</p>

## Why this benchmark

Volume audit is a narrower and more measurable problem than open-ended warehouse
perception: one SKU, identical solid boxes, tight packing, known metric geometry,
and fully specified cameras.

This repository isolates that problem so exporters, perception adapters, and
evaluators can be tested against the same synthetic truth:

- **Count-aware capture:** fully occluded boxes remain in the actual count.
- **Metric geometry:** volume comes from exact solid-cuboid geometry, not appearance
  meshes or bounding-box guesses.
- **Calibrated multi-view evidence:** eight fixed-intrinsics views, depth, binary
  masks, camera poses, and ArUco detection ground truth.
- **Deterministic delivery:** same-seed runs compare every manifest-declared file.
- **Honest maturity markers:** only three scenes are currently eligible for
  accuracy claims; preview-only scenes remain visibly TBD.

## What it measures

| Quantity | Ground truth / evidence | Current gate |
|---|---|---|
| Box count | Per-object GT instances, including fully occluded boxes | Expected equals actual |
| Stack volume | `actual_count × unit_box_volume_m3` | Exact solid-cuboid geometry |
| Camera geometry | OpenCV camera-to-world poses and fixed intrinsics | Reprojection and overlap checks |
| Segmentation target | One binary instance mask per object/view | Same dimensions as RGB |
| Calibration coverage | Two-marker rigid ArUco board | Detection in at least three views |
| Reproducibility | SHA256 for every declared file | Same-seed byte comparison |

The machine-readable scene and split contract is
[`configs/warehouse_volume_audit_v1.json`](configs/warehouse_volume_audit_v1.json).
The full export contract is [`docs/DATASET_SCHEMA.md`](docs/DATASET_SCHEMA.md).

## Output evidence

Actual export channels from one `benchmark_complete` scene, not a mockup: UE RGB,
the composite of its per-object binary masks, and normalized linear depth. The
scene audit reports **18 boxes**, **0.54 m³**, **4 fully occluded boxes**, and
**14 objects visible across the eight-view capture set**.

<p align="center">
  <img src="assets/evidence/output-evidence.png" alt="Actual UE RGB, per-object instance mask overlay, and normalized linear depth for the 18-box benchmark-complete brick-grid scene" width="100%">
</p>

The exported contract also includes OpenCV camera poses, a rigid two-marker ArUco
board, exact cuboid meshes, occupancy volumes, and SHA256-declared manifests. The
selected appearance render uses active CC BY 4.0 scene assets.

## Scope

### In scope

- homogeneous cardboard-box SKU per pallet;
- identical solid rectangular boxes;
- tight, non-overlapping layouts, including neatly tilted stacks;
- metric count, volume, camera, depth, mask, and occupancy GT;
- synthetic studio/warehouse appearance with calibration markers.

### Out of scope

- mixed-SKU inventory;
- irregular, deformable, translucent, hollow, or open-top objects;
- shortage counterfactuals or missing-part scenes;
- real-world generalization claims;
- general semantic perception, arbitrary shelf understanding, or robotic control;
- appearance-based shortcuts that are not backed by exact geometry.

> [!IMPORTANT]
> The visual richness comes from Unreal appearance assets and warehouse dressing.
> Target GT remains an exact solid-cuboid primitive. The benchmark does not infer
> hidden shortages or mixed inventory.

## Rendered showcase

Three actual benchmark-complete RGB views from UE 5.7.4, not AI-generated concept
art and not a schematic. The image intentionally carries no fine print; labels
below provide status and licensing context.

<p align="center">
  <img src="assets/showcase/ue-render-showcase.png" alt="Actual UE renders of 18-box brick-grid, 24-box tall-stack, and 36-box tilted-neat pallet audit scenes" width="100%">
</p>

The active volume-audit scene uses only the four CC BY 4.0 appearance packages
listed in [Asset Licenses](docs/ASSET_LICENSES.md), with the required attribution
also collected in [Third-Party Notices](THIRD_PARTY_NOTICES.md). The selected
Standard-license packages are not part of these rendered views.

## Layout matrix

<p align="center">
  <img src="assets/gallery/layout-highlights.png" alt="Actual UE 5.7.4 render cards with large labels for 18-box brick-grid, 24-box tall-stack, 18-box long-aspect preview/TBD, and 36-box tilted-neat complete" width="100%">
</p>

Actual UE 5.7.4 render. Active CC BY 4.0 scene assets. Card composition and
large count/split/status labels are non-metric annotations. The 18-box
long-aspect scene remains `preview_only_tbd`; it is not part of the
benchmark-complete count.

### 20/20 config-derived index

The photographic cards above are the primary visual reference. The full
schematic index is a secondary, configuration-derived view for checking coverage
across all 20 count × layout combinations:

[Open the 1600×1732 non-metric layout overview](assets/gallery/layout-overview.png).

| Matrix status | Scenes | Eligible for accuracy denominator |
|---|---:|---|
| `benchmark_complete` | **3 / 20** | Yes |
| `preview_only_tbd` | **17 / 20** | No |

Coverage spans counts `12/18/24/30/36` and four layouts:
`brick_grid`, `tall_stack`, `long_aspect`, and `tilted_neat`.

Every schematic index card is generated from object dimensions, positions, and
rotations in the committed config:

```powershell
python tools\render_readme_assets.py
```

To refresh the selected source renders after a local export:

```powershell
python tools\render_readme_assets.py `
  --import-renders `
  --dataset-root datasets\warehouse_volume_audit_v1\<run_id> `
  --import-previews `
  --preview-root artifacts\warehouse_volume_audit_v1\<preview_bundle>\previews `
  --import-output-evidence
```

The layout drawings are deliberately layer-separated and non-metric; the
photographic renders above are the visual-reference source.

<details>
  <summary><strong>Four-frame layout motion preview</strong> (small GIF)</summary>
  <p align="center">
    <img src="assets/gallery/layout-motion.gif" alt="Animated views of four representative solid-box pallet layouts" width="100%">
  </p>
</details>

The generator also writes a scene-status and image-hash manifest to
[`assets/gallery/manifest.json`](assets/gallery/manifest.json).

## Quickstart

This public repository can be inspected and validated without the Unreal Editor.
The complete scene export remains a private-source workflow.

Prerequisites:

- Python 3.10+ (64-bit);
- Git and Git LFS;
- Unreal Engine 5.7.4 and the private project checkout only when running the full
  exporter.

```powershell
git clone https://github.com/ZTCY/warehouse-sim-benchmark-public.git
cd warehouse-sim-benchmark-public
git lfs install
git lfs pull
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python tools\check_repo.py
python -m unittest discover -s tests -v
```

Run the export regressions from the private source checkout:

```powershell
# 5-scene exporter/schema smoke
python tools\run_smoke_dataset.py

# 5-scene visual/export regression
python tools\run_visual_preview.py
```

Export the three currently `benchmark_complete` audit scenes:

```powershell
python tools\run_volume_audit.py `
  --output datasets\warehouse_volume_audit_v1\<run_id>
```

All output commands reject existing output directories. Generated data remains
under ignored `datasets/` and `artifacts/` paths.

## Architecture

```mermaid
flowchart LR
    CFG[Committed JSON config<br/>seed + splits] --> UE[Unreal scene<br/>one solid-box SKU]
    UE --> CAP[8 calibrated views<br/>90-degree arc]
    CAP --> RGB[RGB + linear depth]
    CAP --> MASK[Binary instance masks]
    CAP --> CAM[OpenCV cameras]
    CAP --> ARUCO[ArUco poses + detections]
    UE --> GT[Exact cuboid GT<br/>mesh / occupancy / volume]
    RGB --> EXP[Deterministic exporter]
    MASK --> EXP
    CAM --> EXP
    ARUCO --> EXP
    GT --> EXP
    EXP --> MAN[Manifest<br/>SHA256 + validation]
    MAN --> ADAPTER[External perception<br/>adapter]
    MAN --> EVAL[Count / volume<br/>evaluation]
```

The perception adapter and evaluator are downstream consumers; this repository
owns the synthetic scene and export contract only.

## Dataset tiers

| Namespace | Status | Intended use |
|---|---|---|
| `controlled_solid_smoke` | 5-scene exporter smoke complete | Schema, camera, and hash regression only |
| `warehouse_visual_v1` | 5-scene visual regression complete | Visual direction and exporter regression |
| `warehouse_volume_audit_v1` | 3 complete + 17 preview/TBD | Accuracy evidence only for the 3 complete scenes |

The representative audit split covers counts `18`, `24`, and `36` across tune,
validation, and held-out assignment. Preview-only scenes must pass the complete
RGB/depth/mask/GT/marker/hash pipeline before promotion.

## Commands

| Command | Purpose |
|---|---|
| `python tools\check_repo.py` | Config, Markdown link, image, Git boundary, LFS pointer, and secret gate |
| `python -m unittest discover -s tests -v` | Fast contract tests |
| `python tools\render_readme_assets.py` | Rebuild hero, badges, 20-scene gallery, representative cards, GIF, and manifest |
| `python tools\compare_visual_runs.py <run_a> <run_b>` | Require same-seed declared-file equality |
| `python tools\build_volume_audit_config.py` | Deterministically rebuild the 20-scene configuration |
| `python tools\run_volume_audit.py --output <run>` | Export the complete audit scenes |
| `python tools\run_volume_audit_previews.py --output <run>` | Render previews for TBD scenes |
| `python tools\make_volume_audit_preview_bundle.py --bundle <run>` | Build photographic contact sheets |
| `python tools\annotate_volume_audit_previews.py --bundle <run>` | Add annotations and non-metric diagrams |

## Validation

Source-only gate:

```powershell
python tools\check_repo.py
python -m py_compile (Get-ChildItem tools -Recurse -Filter *.py | ForEach-Object FullName)
python -m unittest discover -s tests -v
git diff --check
```

Generated-evidence gate:

```powershell
python tools\check_repo.py `
  --evidence datasets\warehouse_volume_audit_v1\<run_id> `
  --evidence artifacts\warehouse_volume_audit_v1\<preview_run> `
  --verify-hashes
```

Determinism disables TAA, post-process AA, auto-exposure, motion blur, ray tracing,
Lumen, virtual shadow maps, and anisotropic filtering. RGB uses deterministic PNG
encoding; depth uses single-threaded OpenEXR ZIP compression.

## Assets and licensing

The current package and usage audit is complete enough to distinguish the public
README render from raw-asset redistribution:

- Binary Unreal and image assets use Git LFS.
- Generated datasets and previews stay outside Git.
- The active audit render uses CC BY 4.0 assets and is published here with
  attribution; generated schematics remain original artwork.
- Raw CC BY assets require attribution if publicly redistributed. Standard-license
  raw assets are not approved for standalone public redistribution.
- This **public repository excludes** the Unreal project and all raw Standard
  license source assets. The private source repository remains private because it
  contains those files.
- Image-generation prompts, if used, are optional and handed off through
  [`assets/branding/IMAGE_GENERATION_BRIEF.md`](assets/branding/IMAGE_GENERATION_BRIEF.md).

Read the dated evidence matrix in
[`docs/ASSET_LICENSES.md`](docs/ASSET_LICENSES.md) and the attribution record in
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). This is a documented technical
audit, not a substitute for legal advice.

## Repository map

| Path | Purpose |
|---|---|
| `configs/` | Deterministic scene, capture, and split contracts |
| `tools/` | Public runner, exporter, finalizer, validator, and asset renderer |
| `assets/` | UE render showcase, original branding, and deterministic layout gallery |
| `docs/` | Schema, export protocol, licensing, publication boundary, and docs index |
| `tests/` | Fast configuration, README, and licensing contract tests |

Not included: `unreal/` source project, raw third-party asset packages, generated
`datasets/`, and local `artifacts/`.

See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CHANGELOG.md`](CHANGELOG.md), and the
[`docs/` index](docs/README.md) for development workflow and history.

## License

Original benchmark code, including the tools and tests, is licensed under [Apache 2.0](LICENSE). This grant excludes datasets, rendered media, Unreal Engine content and third-party assets. See the [asset license audit](docs/ASSET_LICENSES.md) and [third-party notices](THIRD_PARTY_NOTICES.md) for attribution and reuse terms.
