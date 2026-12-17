# README Assets

The branding overlays and layout schematics are original code-rendered artwork.
The showcase photographs are actual Unreal Engine RGB renders using the active
CC BY 4.0 appearance packages. No Unreal logo, vendor logo, Megascans texture, or
third-party illustration is committed.

Regenerate the branding, photographic highlights, output evidence, 20-scene
schematic overview, four representative schematic cards, and four-frame layout
motion preview from the committed configuration and selected source images:

```powershell
python tools\render_readme_assets.py
```

Refresh the selected source renders from the local complete audit dataset:

```powershell
python tools\render_readme_assets.py `
  --import-renders `
  --dataset-root datasets\warehouse_volume_audit_v1\min_split_run_d `
  --import-previews `
  --preview-root artifacts\warehouse_volume_audit_v1\preview_bundle_run_d\previews `
  --import-output-evidence
```

| Path | Dimensions | Purpose |
|---|---:|---|
| `branding/hero-banner.png` | 1280x640 | Three-layer GitHub README hero: 64 px title, 30 px semibold subtitle, and a large actual UE RGB render |
| `branding/badges/*.svg` | varying | Local badges; no CDN or release-state dependency |
| `showcase/ue-render-showcase.png` | 1600x600 | Three large benchmark-complete UE RGB views with only count, layout, and status labels |
| `showcase/source/*.png` | 640x480 each | Selected RGB sources for deterministic hero/showcase regeneration |
| `showcase/highlights/source/*.jpg` | 640x480 each | Selected UE second-view sources for the photographic highlight cards |
| `evidence/output-evidence.png` | 1600x456 | Actual RGB, per-object mask overlay, and linear depth from one benchmark-complete scene |
| `evidence/source/*.png` | 640x480 each | Selected and derived RGB, mask, and depth evidence inputs |
| `gallery/layout-overview.png` | 1600x1732 | All 20 count/layout combinations |
| `gallery/layout-highlights.png` | 1600x940 | Four large actual UE second-view cards with wide count/split/status text panels |
| `gallery/cards/*.png` | 750x400 each | Individually reusable representative cards |
| `gallery/layout-motion.gif` | 960x360 | Four-frame layout motion preview |
| `gallery/manifest.json` | n/a | Source config hash, scene status, dimensions, sizes, and image hashes |

The photographic cards preserve the selected 4:3 UE second view and add only
code-rendered count, split, and status metadata from
`configs/warehouse_volume_audit_v1.json`. The isometric overview and reusable
cards use actual object dimensions, positions, and rotations, but remain
deliberately layer-separated, non-metric schematics. The photographic renders are
the realism/reference view; the schematic overview is the coverage index.

The output-evidence contact sheet uses one different UE camera view of
`tune_count_018_brick_grid`. The middle panel is rendered from the exported
per-object binary masks; the right panel normalizes the exported linear-depth EXR
for display only. Neither panel changes benchmark GT.

`branding/IMAGE_GENERATION_BRIEF.md` is an optional, ready-to-paste handoff for a
human-operated image generator. It is not required for README; all referenced
assets are committed and reproducible.
