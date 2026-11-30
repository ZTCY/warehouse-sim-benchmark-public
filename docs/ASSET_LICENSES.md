# Asset License Audit

Reviewed: **2026-11-30** (Asia/Taipei)

This is a technical, evidence-based repository audit, not legal advice. A result
is intentionally marked `UNVERIFIED` when the official material does not resolve
the exact use.

## Executive decision

| Use | Decision |
|---|---|
| A. Private project and internal benchmark | `ALLOWED` for all recorded packages |
| B. Public README render/social preview | `ALLOWED WITH ATTRIBUTION` for the selected render because the active volume-audit scene uses only CC BY 4.0 appearance packages; `UNVERIFIED` if a Standard-license asset is visible |
| C. Public raw `.uasset`/textures/source | CC BY packages: generally `ALLOWED WITH ATTRIBUTION`; Set of Cardboard Boxes has a listing-description conflict and is `UNVERIFIED` for raw public redistribution. Standard packages: `PROHIBITED` as standalone public source |
| D. Public packaged/demo or dataset | Builds containing Standard assets inside the integrated Project: `ALLOWED` by the Fab summary. Render-derived dataset with no raw third-party assets: current active CC BY assets support `ALLOWED WITH ATTRIBUTION`; Standard-asset-derived datasets remain `UNVERIFIED`. Raw asset distribution follows C |

The repository remains **private** because it contains Standard-license source
assets and project files whose public source redistribution is not permitted by
the documented Standard-license summary.

## Public package boundary

The public `warehouse-sim-benchmark-public` repository is a sanitized publication
subset. It includes source code, configuration, documentation, tests, and selected
render-derived visual evidence, but it excludes the Unreal project, raw Fab
packages, raw textures, `.uasset` files, and the private repository's Git history.

The original source repository remains private. Public visibility of the sanitized
repository does not grant redistribution rights for the excluded source assets.

## Status vocabulary

- `ALLOWED`: an official license or license label expressly permits the use.
- `ALLOWED WITH ATTRIBUTION`: permitted subject to the listed license duties.
- `UNVERIFIED`: the available evidence does not resolve the exact use or conflicts.
- `PROHIBITED`: an official restriction directly excludes the use.

## Official evidence

| Evidence | Relevant statement / interpretation | Checked |
|---|---|---|
| [Fab EULA / Standard License](https://www.fab.com/eula) | The page says assets may be used privately/commercially, modified and incorporated into Projects, and that **Projects containing the assets may be commercially distributed**. It permits sharing assets with Project collaborators **directly, via a private repository, or in the Project**. It prohibits reselling or redistributing an asset **for free on a standalone basis**. Personal and Professional tiers have the same scope of rights. CC-BY items are governed by CC-BY. | 2026-11-30 |
| [Fab Licenses and Pricing](https://dev.epicgames.com/documentation/fab/licenses-and-pricing-in-fab) | Standard assets may be free or paid. Personal applies to buyers with no more than USD 100,000 gross revenue from commercial activity in the prior 12 months; Professional applies above that threshold. Legacy UE Marketplace Licenses are being phased out. | 2026-11-30 |
| [Quixel: Megascans are free again](https://quixel.com/news/update-megascans-are-going-free-again) | 2026-11-05 update: the full Megascans library is free on Fab, and terms were updated to permit AI training on Megascans/Megaplants. Studio licenses continue under their contracts. | 2026-11-30 |
| [CC BY 4.0 legal code](https://creativecommons.org/licenses/by/4.0/legalcode.en) | Grants public reproduction, sharing, and sharing of adapted material, including commercial use. Requires creator identification, copyright/license notices, source link where reasonably practicable, an indication of modifications, and a link to CC BY 4.0. | 2026-11-30 |
| [Unreal Engine EULA](https://www.unrealengine.com/eula/unreal) | Section 4(a)(i) identifies rendered video/image files created with Engine Code as Non-Engine Products and describes their Distribution as royalty-free. Section 1 separately says Fab/marketplace content is not Licensed Technology. Section 7(a) requires Epic notices when a Product has credits. | 2026-11-30 |

Important limitation: the accessible Fab EULA page displayed a convenience summary
and states that the full EULA is legally binding, but did not expose readable full
EULA clauses in the page DOM during this review. Interpretations that depend on
unstated full-text clauses are therefore left `UNVERIFIED`.

“Free” does not mean public domain. It may mean a Standard license with restricted
raw-source redistribution, or a separate CC BY license with attribution duties.

## Personal vs. Professional

- Both Standard pricing tiers have the **same scope of rights** according to the
  Fab EULA summary.
- Personal is the designated tier when the buyer's trailing-12-month gross revenue
  from commercial activity does not exceed USD 100,000.
- Professional is the designated tier above that threshold.
- The distinction does not make Personal non-commercial, and no evidence shows
  that upgrading later changes the scope of rights.

For Megascans, the current 2026-11-05 announcement makes the full library free on
Fab and updates AI-training rights; it also says purchases made on or after
2025-01-01 receive refunds while the buyer keeps the license. This audit does not
reconstruct an unrecorded 2025 purchase tier from memory. The listing label on the
currently published package is treated as Standard unless a receipt proves
otherwise.

## Local acquisition evidence

Repo-side references were checked in:

- `configs/warehouse_visual_v1.json`
- `configs/warehouse_volume_audit_v1.json`
- active Unreal asset references under `unreal/FPWearhouse/Content/Fab/`

Epic Launcher data on this machine contains only engine/plugin manifests for
Unreal Engine, Quixel Bridge, and the Fab UE plugin. No per-package acquisition
receipt or license record was found for the asset directories below. The license
judgements therefore use the public Fab listing labels, not a local receipt.

Local content inventory:

| Package directory | Files | Working-tree size |
|---|---:|---:|
| `unreal/FPWearhouse/Content/Fab/Set_of_Cardboard_Boxes/` | 5 | 61.2 MiB |
| `unreal/FPWearhouse/Content/Fab/Warehouse_Shelving_Unit/` | 10 | 9.4 MiB |
| `unreal/FPWearhouse/Content/Fab/Pallet_wooden_02v1/` | 5 | 63.2 MiB |
| `unreal/FPWearhouse/Content/Fab/Abandoned_Room_Interior/` | 23 | 248.0 MiB |
| `unreal/FPWearhouse/Content/Fab/Double_Metal_Shelving_Unit/` | 12 | 15.3 MiB |
| `unreal/FPWearhouse/Content/Fab/Warehouse_FBX_Model/` | 8 | 4.2 MiB |
| `unreal/FPWearhouse/Content/Fab/Old_Industrial_Building/` | 10 | 131.2 MiB |
| `unreal/FPWearhouse/Content/Fab/Cardboard_Package_Box/` | 25 | 37.8 MiB |
| `unreal/FPWearhouse/Content/Fab/Megascans/3D/Military_Trenches_Sheet_Metal_Corrugated_01_yd0lchcga/` | 6 | 70.5 MiB |
| `unreal/FPWearhouse/Content/Fab/Megascans/3D/Wooden_Pallet_vh1jeck/` | 6 | 66.9 MiB |

## Per-package matrix

`Active` means directly referenced by the current visual/volume-audit configuration.

| Package | Public listing / recorded license | Active | A private | B public render | C public raw source | D demo/dataset |
|---|---|---:|---|---|---|---|
| `Set_of_Cardboard_Boxes` | [Fab listing](https://www.fab.com/listings/79b8d23b-f944-406c-b6fa-1f92688919c2): **CC BY** | Yes | ALLOWED | ALLOWED WITH ATTRIBUTION | **UNVERIFIED / conflict**: listing label CC BY, seller text says not redistributed | Render/demo: ALLOWED WITH ATTRIBUTION. Raw assets: C applies |
| `Warehouse_Shelving_Unit` | [Fab listing](https://www.fab.com/listings/d07fb3b8-6530-40f5-8f94-d33d2def2564): **CC BY** | Yes | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Pallet_wooden_02v1` | [Fab listing](https://www.fab.com/listings/ef5b7d13-bec4-4400-9990-06b72782c495): **CC BY** | Yes | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Abandoned_Room_Interior` | [Fab listing](https://www.fab.com/listings/f64db0d5-d098-412b-9a93-92114d915af2): **CC BY** | Yes | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Double_Metal_Shelving_Unit` | [Fab listing](https://www.fab.com/listings/0ae68265-4aa1-4538-9213-051e260448da): **CC BY** | Included, not current config | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Warehouse_FBX_Model` | [Fab listing](https://www.fab.com/listings/934565e3-4c9f-40b3-8d17-f79f5e144a99): **CC BY** | Included, not current config | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Old_Industrial_Building` | [Fab listing](https://www.fab.com/listings/1fb56077-aed7-4aa7-af64-1356865669a1): **CC BY** | Included, not current config | ALLOWED | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION | ALLOWED WITH ATTRIBUTION |
| `Cardboard_Package_Box` | [Fab listing](https://www.fab.com/listings/0085c8e3-844a-41fd-8a6f-6474e1f08d48): **Standard** | Included and map-referenced; not in selected README render | ALLOWED | UNVERIFIED for a standalone promotional image | **PROHIBITED** as standalone public source redistribution | Packaged Project/demo: ALLOWED with assets incorporated. Render-derived dataset: UNVERIFIED |
| Megascans `Military_Trenches_Sheet_Metal_Corrugated_01_yd0lchcga` | [Fab listing](https://www.fab.com/listings/551a211c-54c2-4e0f-978a-5145b05cff00): **Standard** | Included, not selected README render | ALLOWED | UNVERIFIED for a standalone promotional image | **PROHIBITED** as standalone public source redistribution | Packaged Project/demo: ALLOWED with assets incorporated. Dataset: UNVERIFIED |
| Megascans `Wooden_Pallet_vh1jeck` | [Best-match Fab listing](https://www.fab.com/listings/2f378c98-78f4-49cc-a45d-97b9b536efd6): **Standard** | Included, not selected README render | ALLOWED | UNVERIFIED for a standalone promotional image | **PROHIBITED** as standalone public source redistribution | Packaged Project/demo: ALLOWED with assets incorporated. Dataset: UNVERIFIED |

The Megascans “Wooden Pallet” association is based on the exact title/internal-ID
search and matching published dimensions. Treat the local-to-listing association
as inferred until an acquisition record is retained.

## README render decision

The selected README captures come from the 3 benchmark-complete scenes in
`warehouse_volume_audit_v1`. The exporter creates a new transient level and the
active configuration references only:

- `Set_of_Cardboard_Boxes`
- `Warehouse_Shelving_Unit`
- `Pallet_wooden_02v1`
- `Abandoned_Room_Interior`

All four are labelled CC BY on their public Fab listings. The README render does
not include the Standard-license Cardboard Package Box asset or either Megascans
package. It also excludes raw `.uasset` and texture files.

Accordingly, the selected README render may be public with the required creator,
source, license, change, and disclaimer notices in
[`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md). The unresolved wording
conflict on the cardboard listing applies primarily to raw asset redistribution;
it does not justify claiming the listing is public domain or that every use is
certain.

The Unreal Engine EULA separately supports distributing rendered images as
Non-Engine Products. The README render is therefore treated as a rendered image,
not as redistribution of Engine Code or the raw Fab asset files.

## Recommended publication shape

1. Keep this full Unreal repository private while it contains Standard-license
   raw assets.
2. For a public repository, split into:
   - a public code + README-render + schema repository without raw `.uasset` and
     texture files; and
   - a private source-asset/build repository.
3. Publish render-derived datasets only with source attribution, license links,
   modification notes, and no raw third-party asset files.
4. If raw CC BY redistribution is desired, verify the seller-description conflict
   for `Set_of_Cardboard_Boxes` and retain all required attribution.
5. Review any public packaged build against the current Fab EULA and Unreal Engine
   EULA at release time.

Existing ignored local runs produced before this audit may retain the older
manifest policy `redistribution: not approved`. Treat those generated runs as
historical artifacts; use the policy in the generator source and this audit for
future exports.
