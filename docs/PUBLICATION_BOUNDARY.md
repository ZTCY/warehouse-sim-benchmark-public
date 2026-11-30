# Publication Boundary

This is the public release of the warehouse simulation benchmark. It is designed
for review, integration, and contract testing without redistributing raw
third-party Unreal assets whose public source rights are not cleared.

## Included

- deterministic scene and capture configuration;
- exporter, validator, comparison, and presentation tooling;
- dataset and export schemas;
- fast repository contract tests;
- selected render-derived JPG/PNG/GIF evidence;
- asset, license, and third-party attribution records.

## Excluded

- `unreal/FPWearhouse/` and the complete Unreal project;
- raw `.uasset`, `.umap`, texture, mesh, and source packages;
- private Git history and source LFS objects;
- generated `datasets/` and local `artifacts/`;
- checkpoints, local environments, and machine-specific output.

## Running the full exporter

The code documents the complete Unreal workflow, but a full export requires a
separate private checkout that contains the licensed Unreal project and source
assets. Access to that checkout does not grant rights to publish its raw assets.

## Evidence boundary

The public images are render-derived evidence. They do not redistribute the raw
appearance packages. Exact provenance, creator attribution, license links, and
modification notes are in [`ASSET_LICENSES.md`](ASSET_LICENSES.md) and
[`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).

The benchmark status remains factual: three scenes are benchmark-complete and
seventeen scenes are preview-only/TBD. The public package does not promote preview
coverage into learned or population-level accuracy.
