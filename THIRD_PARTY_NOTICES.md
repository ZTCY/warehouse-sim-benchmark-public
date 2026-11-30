# Third-Party Notices

Reviewed 2026-11-30. This notice records third-party assets visible in this
repository and the attribution for the selected public README render. It does not
override the source licenses and is not legal advice.

The detailed A/B/C/D use matrix, evidence and unresolved conflicts are in
[`docs/ASSET_LICENSES.md`](docs/ASSET_LICENSES.md).

## README render attribution

The selected files under `assets/showcase/source/` are actual Unreal Engine 5.7.4
RGB renders composited into `assets/showcase/ue-render-showcase.png` and the README
hero. The repository cropped, arranged, recolored, and annotated those renders.

The active volume-audit scene uses these CC BY 4.0 works:

1. **Set of Cardboard Boxes** — NotAnotherApocalypticCo
   - Source: https://www.fab.com/listings/79b8d23b-f944-406c-b6fa-1f92688919c2
   - License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
   - Used as: cardboard appearance material.

2. **Warehouse Shelving Unit** — Jimbogies
   - Source: https://www.fab.com/listings/d07fb3b8-6530-40f5-8f94-d33d2def2564
   - License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
   - Used as: warehouse background dressing.

3. **Pallet wooden 02v1** — Simple Assets Store
   - Source: https://www.fab.com/listings/ef5b7d13-bec4-4400-9990-06b72782c495
   - License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
   - Used as: pallet appearance.

4. **Abandoned Room Interior** — Jimbogies
   - Source: https://www.fab.com/listings/f64db0d5-d098-412b-9a93-92114d915af2
   - License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
   - Used as: floor and wall appearance.

Changes include 3D scene assembly, rendering, cropping, image composition, labels,
and color treatment. No contributor endorses this benchmark.

Rendered with Unreal® Engine. Unreal® is a trademark or registered trademark of
Epic Games, Inc. in the United States of America and elsewhere.

Unreal® Engine, Copyright 1998–2026, Epic Games, Inc. All rights reserved.

The seller description for **Set of Cardboard Boxes** says the models “may not be
resold or redistributed,” while the Fab listing carries a CC BY license label.
That conflict is retained in the audit and means raw public redistribution of that
package remains `UNVERIFIED`. The README use is a rendered/adapted image with full
attribution, not redistribution of the raw package.

## Package inventory and license labels

| Local package | Creator / Fab listing | Recorded license | Current use |
|---|---|---|---|
| `Set_of_Cardboard_Boxes` | [NotAnotherApocalypticCo](https://www.fab.com/listings/79b8d23b-f944-406c-b6fa-1f92688919c2) | CC BY 4.0 | Active; README render |
| `Warehouse_Shelving_Unit` | [Jimbogies](https://www.fab.com/listings/d07fb3b8-6530-40f5-8f94-d33d2def2564) | CC BY 4.0 | Active; README render |
| `Pallet_wooden_02v1` | [Simple Assets Store](https://www.fab.com/listings/ef5b7d13-bec4-4400-9990-06b72782c495) | CC BY 4.0 | Active; README render |
| `Abandoned_Room_Interior` | [Jimbogies](https://www.fab.com/listings/f64db0d5-d098-412b-9a93-92114d915af2) | CC BY 4.0 | Active; README render |
| `Double_Metal_Shelving_Unit` | [Jimbogies](https://www.fab.com/listings/0ae68265-4aa1-4538-9213-051e260448da) | CC BY 4.0 | Included, not current config |
| `Warehouse_FBX_Model` | [Nicholas 3D](https://www.fab.com/listings/934565e3-4c9f-40b3-8d17-f79f5e144a99) | CC BY 4.0 | Included, not current config |
| `Old_Industrial_Building` | [gazda.hrco](https://www.fab.com/listings/1fb56077-aed7-4aa7-af64-1356865669a1) | CC BY 4.0 | Included, not current config |
| `Cardboard_Package_Box` | [Ruslan Sokolovsky](https://www.fab.com/listings/0085c8e3-844a-41fd-8a6f-6474e1f08d48) | Fab Standard | Map/tooling use; excluded from selected README render |
| Megascans `Military_Trenches_Sheet_Metal_Corrugated_01_yd0lchcga` | [Quixel Megascans](https://www.fab.com/listings/551a211c-54c2-4e0f-978a-5145b05cff00) | Fab Standard | Included; excluded from selected README render |
| Megascans `Wooden_Pallet_vh1jeck` | [Quixel Megascans best match](https://www.fab.com/listings/2f378c98-78f4-49cc-a45d-97b9b536efd6) | Fab Standard | Included; excluded from selected README render |

## License notes

- Fab Standard permits private/commercial use and distributing Projects with the
  assets incorporated, but prohibits free standalone asset redistribution.
- Personal and Professional Standard tiers have the same scope of rights; the tier
  is selected according to the buyer's trailing-12-month gross commercial revenue
  threshold described by Fab.
- Megascans became free again on Fab under the 2026-11-05 announcement, with
  updated AI-training terms. The two installed Megascans listings sampled here are
  still labelled Standard, so “free” is not treated as public domain or CC BY.
- CC BY 4.0 permits sharing and adaptation with attribution; it does not transfer
  trademarks and does not imply endorsement.

## Generated content and code

Benchmark RGB/depth/mask/GT outputs are generated by this repository. Raw
third-party `.uasset`, texture, mesh, and source-package files are not part of the
selected README assets. The project does not yet declare a public license for the
repository as a whole.

Python tools use NumPy, OpenCV, Pillow, and OpenEXR under their respective
licenses; these packages are not vendored.

## Release rule

Keep this repository private while it includes Standard-license source assets.
For public distribution, separate public code/render/dataset material from private
raw assets unless the exact redistribution use is cleared and recorded.
