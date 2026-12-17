# Contributing

This repository is the deterministic Unreal source of truth for homogeneous
solid-box pallet volume-audit data. Perception/model code belongs in its own
repository.

## Before changing files

1. Run `git status` and confirm no other active contributor is editing the same
   checkout.
2. Run `git lfs install` and `git lfs pull` in a fresh checkout.
3. Install the Python tooling with `python -m pip install -r requirements.txt`.
4. Read [README.md](README.md), [docs/DATASET_SCHEMA.md](docs/DATASET_SCHEMA.md),
   and [docs/UNREAL_EXPORT.md](docs/UNREAL_EXPORT.md).

Do not force-push `main`. Keep commits coherent and do not mix generated evidence
with source or documentation changes.

## Scope and data boundaries

- Keep a pallet scene homogeneous: one SKU and identical solid-box dimensions.
- Preserve tight packing and non-overlap. Fully occluded boxes still count.
- Do not add mixed-SKU, hollow/open-top, irregular-shape, shortage, or
  missing-part counterfactual scenes to the active benchmark.
- Treat ArUco boards as calibration markers, never as target objects.
- Do not edit `unreal/FPWearhouse/Content/` unless the task explicitly requires a
  scene or asset change. Never replace the only source map.
- Do not commit generated datasets, previews, caches, packaged builds, or private
  Fab/Megascans assets outside their existing LFS-tracked project location.

## Validation gate

Run the source-only gate before every commit:

```powershell
python tools\check_repo.py
python -m py_compile (Get-ChildItem tools -Recurse -Filter *.py | ForEach-Object FullName)
python -m unittest discover -s tests -v
git diff --check
```

If the volume-audit scene matrix or status changes, regenerate the README gallery
and let the checker verify its config hash, dimensions, labels, and image hashes:

```powershell
python tools\render_readme_assets.py
python tools\check_repo.py
```

After producing local evidence, validate its manifests and hashes:

```powershell
python tools\check_repo.py `
  --evidence datasets\warehouse_volume_audit_v1\<run_id> `
  --evidence artifacts\warehouse_volume_audit_v1\<preview_run> `
  --verify-hashes
```

For a visual determinism check, run two same-seed exports and then:

```powershell
python tools\compare_visual_runs.py <run_a> <run_b>
```

The checker must pass before staging. Also run `git lfs fsck --pointers --dry-run`
and inspect `git status` after staging. CI is intentionally not configured because
the repository contains large licensed Unreal LFS assets; run the local gate and
report its result with the commit.

## Commit and review checklist

- The change preserves the documented homogeneous solid-box scope.
- Config status changes do not promote `preview_only_tbd` without full RGB, depth,
  binary masks, GT mesh/occupancy, markers, and manifest validation.
- Generated outputs remain ignored.
- README assets remain original code-rendered schematics; do not substitute
  Fab/Megascans renders or third-party logos.
- New third-party assets have a recorded source and license decision in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), or the change is rejected.
- README render changes must use screenshots from the active CC BY 4.0 asset set
  or a separately documented permission; Standard-license assets must not enter a
  public showcase until their exact promotional/source use is cleared.
- No secrets, tokens, private keys, or machine-local paths are committed.
- `git diff --check` is clean, tests pass, and the final worktree is clean.
