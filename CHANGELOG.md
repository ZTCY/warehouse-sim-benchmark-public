# Changelog

The repository itself is not yet versioned with release tags. Dataset
`generator_version` and `schema_version` values in `configs/` are the versioning
authority for generated data.

## Unreleased

- Added an output-evidence contact sheet built from a benchmark-complete scene's
  actual RGB, per-object masks, and linear depth, with source provenance and
  manifest hashes.
- Added a searchable H1/value block and repaired local badge SVG accessibility
  metadata (`viewBox`, description, and unique clip IDs).
- Replaced the abstract 2×2 layout highlight artwork with four photographic UE
  5.7.4 second-view cards, preserving each audit status and the preview/TBD
  treatment for the 18-box long-aspect scene.
- Simplified the hero and render showcase to prioritize large UE imagery, with
  attribution and detailed status moved into readable README and notice text.
- Enlarged showcase and layout-highlight counts, splits, and status pills for
  legibility at a 1150 px README display width.
- Enlarged the hero subtitle to 30 px semibold text in two natural lines for
  GitHub-width readability.
- Added reproducible photographic highlight sources, dimensions, hashes, and
  provenance to the README asset manifest while keeping the 20-scene schematic
  overview as a secondary coverage index.
- Redesigned the top-level README as a benchmark landing page with a hero,
  local badges, scope framing, visual showcase, architecture, and validation.
- Added original code-rendered branding plus a deterministic 20-scene gallery,
  four representative cards, a small layout GIF, and asset metadata.
- Replaced the schematic hero/realism slot with actual benchmark-complete UE RGB
  views after a date-stamped Fab/Megascans license audit.
- Added a per-package A/B/C/D usage matrix, CC BY attribution, Standard-license
  restrictions, and an evidence-backed private/public release recommendation.
- Added an optional ready-to-paste image-generation handoff while retaining
  code-rendered placeholders so README never depends on external images.
- Added contributor, validation, packaging, and third-party notice documentation.
- Added `tools/check_repo.py` for config, generated-file, Git LFS, and local
  manifest validation.
- Normalized text line endings and expanded Git LFS rules for committed binary
  Unreal and image assets.

## 2026-11-30

- Added the deterministic Unreal solid-box capture/export pipeline.
- Added five-scene smoke and visual regression configurations.
- Added the 20-scene volume-audit layout matrix: 3 `benchmark_complete` scenes and
  17 `preview_only_tbd` scenes.
- Added separate photographic, annotated, and non-metric layout preview outputs.
- Added declared-file hash and same-seed determinism validation.

Initial repository scaffolding is recorded in commit `6ae27d0`; the exporter and
preview milestone is recorded in commit `ae14163`.
