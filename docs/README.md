# Documentation Index

Start with the top-level [README](../README.md) for project positioning, setup,
current dataset status, and common commands.

| Document | Use it for |
|---|---|
| [DATASET_SCHEMA.md](DATASET_SCHEMA.md) | Required files, coordinate system, ArUco, count/volume audit, preview status, and manifest contract |
| [UNREAL_EXPORT.md](UNREAL_EXPORT.md) | Capture protocol, deterministic rendering, UE-to-OpenCV conventions, export commands, and acceptance checks |
| [ASSET_LICENSES.md](ASSET_LICENSES.md) | Dated Fab/Megascans evidence audit and A/B/C/D publication matrix |
| [PUBLICATION_BOUNDARY.md](PUBLICATION_BOUNDARY.md) | What the public package includes, excludes, and why |
| [../assets/README.md](../assets/README.md) | README branding, reproducible gallery assets, and dimensions |
| [../assets/branding/IMAGE_GENERATION_BRIEF.md](../assets/branding/IMAGE_GENERATION_BRIEF.md) | Optional external image-generation handoff and integration rules |
| [../CONTRIBUTING.md](../CONTRIBUTING.md) | Contribution boundaries, validation gate, Git LFS, and review checklist |
| [../THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) | Third-party source inventory and unresolved redistribution status |

`configs/warehouse_volume_audit_v1.json` is the machine-readable source of truth for
scene status and splits. `tools/check_repo.py` validates that contract and is the
canonical repository gate. Documentation describes the contract; it does not
promote a preview to benchmark-complete.
