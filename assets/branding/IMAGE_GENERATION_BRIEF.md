# Optional Image-Generation Brief

This is an optional art-direction handoff for **Gemini Banana Pro (Nano Banana
Pro)**. The repository already has deterministic actual-UE-render and code-overlay
assets and does not depend on these generations.

## Global art direction

- Use case: `scientific-educational` / `stylized-concept`
- Subject: one homogeneous, tightly packed pallet of solid rectangular cardboard
  boxes; eight camera positions around a shallow 90-degree capture arc; one small
  rigid board carrying two ArUco-style square fiducials.
- Visual language: precise isometric technical illustration, dark ink/navy
  background, deep teal atmosphere, soft warm cardboard/orange accents, thin cyan
  technical lines. Premium benchmark infrastructure, not a product advert.
- The pallet stack must visibly contain **one box type only**. No mixed sizes,
  irregular cartons, open tops, holograms, shelves of assorted goods, or generic
  warehouse-perception imagery.
- No text, letters, metrics, numbers, UI labels, watermarks, brands, vendor logos,
  Unreal logo, OpenCV logo, or copied illustration.
- No photoreal Fab/Megascans assets, no third-party game asset renders, and no
  recognizable real warehouse brand.

## Deliverables

| Priority | Expected file in `assets/branding/` | Size / ratio | Format | Limit | Background |
|---|---|---|---:|---|---|
| Primary | `hero-background-ai.png` | 1600x600 / 8:3 | PNG or WebP | 3.5 MB | Opaque |
| Social | `social-preview-ai.png` | 1280x640 / 2:1 | PNG | 2.5 MB | Opaque |
| Optional | `benchmark-icon-ai.png` | 1024x1024 / 1:1 | PNG | 1.5 MB | Transparent or white |
| Optional | `layout-motif-ai.png` | 1600x900 / 16:9 | PNG or WebP | 3.0 MB | Transparent or white |

Do not overwrite the committed UE-render-derived `hero-banner.png`. New files must
use the `*-ai.png` or `*-ai.webp` names above so integration remains reviewable.

## Ready-to-paste prompts

### 1. Wide GitHub hero background

```text
Create a premium dark technical hero illustration for a scientific benchmark.
Wide 1600x600 composition, 8:3 aspect ratio. On the right 45% of the frame, show
one compact pallet loaded with identical closed solid rectangular cardboard boxes
in a tight, orderly stack, drawn as a clean isometric technical illustration.
Around it, show exactly eight small camera nodes arranged across a shallow
90-degree capture arc with thin dashed cyan sight lines. Add one small rigid
calibration board with exactly two simple square ArUco-style fiducials near the
pallet. Use deep ink/navy and dark teal background, subtle technical grid, warm
cardboard and restrained orange highlights, thin cyan linework, soft cinematic
light. Leave the left 50-55% calm and almost empty for later programmatic text
overlay. No text, no letters, no numbers, no metrics, no logos, no watermark, no
third-party assets. One homogeneous solid-box SKU only; do not show mixed SKU,
irregular objects, shelves, generalized warehouse perception, people, robots, or
open boxes.
```

### 2. 1280x640 social preview

```text
Design a crisp 1280x640 social preview background, exactly 2:1, for a focused
solid-box pallet volume-audit benchmark. Isometric technical illustration of one
tightly packed pallet containing identical closed solid rectangular cardboard
boxes, exactly eight camera viewpoints around a 90-degree arc, and one calibration
board with two simple square ArUco-style fiducials. Put the main schematic toward
the right and preserve a deliberate dark negative-space panel on the left for
future title text. Deep navy and teal atmosphere, subtle grid, warm cardboard,
orange edge highlights, fine cyan technical lines. Clean, credible, reproducible
engineering aesthetic. No text, letters, digits, charts, metrics, logos,
watermarks, vendor marks, third-party assets, people, robots, mixed-SKU shelves,
irregular packages, hollow boxes, or general warehouse-perception cues.
```

### 3. Optional icon or four-layout motif

```text
Create a minimal geometric benchmark mark on a transparent or clean white
background. Square 1024x1024 (or a 1600x900 four-layout variant). Combine a simple
isometric pallet of identical solid closed boxes with a thin eight-node camera arc
and one small two-marker calibration board. Optionally show four restrained layout
silhouettes: regular grid, tall stack, long aspect, and neatly tilted. Use dark ink,
teal, warm orange/cardboard, and a single green completion accent. Flat technical
illustration with crisp edges and generous margin. No text, no numbers, no logos,
no watermark, no third-party artwork, no mixed SKU, no irregular shapes, no
photorealism, no people, no robots, no warehouse shelves.
```

## Safe-area and overlay rules

- Preserve at least 48 px edge padding at 1600x600 and 1280x640.
- Preserve a calm left panel for title, subtitle, and badges:
  - 1600x600: left 760 px;
  - 1280x640: left 600 px;
- Keep the pallet, camera arc, and ArUco board inside the right visual field.
- Leave the lower 80 px free of critical details in all banners.
- README titles, subtitles, metrics, counts, layout names, status labels, and
  validations must always be added by SVG, Python, or README markup after receipt.

## Post-processing and acceptance

1. Reject any image containing legible text, invented numbers, logos, watermarks,
   mixed SKUs, irregular boxes, or general-perception cues.
2. Crop or mask to the exact requested output size; do not stretch.
3. Keep the output as an illustration/background only. Do not bake status or
   benchmark claims into it.
4. Record the prompt version, model, seed (if available), source filename, and
   final integration filename next to the asset.
5. Confirm the image does not introduce third-party or identifiable brand assets.
6. Update `gallery/manifest.json` or the asset metadata after integration and run
   `python tools\check_repo.py`.

Until AI files are received and accepted, README continues to use the committed
UE-render-derived `assets/branding/hero-banner.png`; no `*-ai.*` link is referenced.

## Integration record template

| Field | Recorded value |
|---|---|
| Prompt version | `hero-v1` / `social-v1` / `motif-v1` |
| Generator model | Banana Pro model/version, if displayed |
| Seed | Record if available; otherwise `not exposed` |
| Source output filename | |
| Final repository filename | |
| Reviewer | |
| Acceptance date | |
| Rejection reason, if applicable | |
