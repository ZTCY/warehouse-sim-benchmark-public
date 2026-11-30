"""Fast checks for the committed benchmark configuration contract."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_repo  # noqa: E402


class RepoContractTests(unittest.TestCase):
    def test_committed_configs_satisfy_contract(self) -> None:
        for path in sorted((REPO_ROOT / "configs").glob("*.json")):
            with self.subTest(path=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(
                    [],
                    check_repo.validate_config_data(path.name, data),
                )

    def test_volume_matrix_rejects_incorrect_status_split(self) -> None:
        path = REPO_ROOT / "configs" / "warehouse_volume_audit_v1.json"
        data = copy.deepcopy(json.loads(path.read_text(encoding="utf-8")))
        complete_scene = next(
            scene
            for scene in data["scenes"]
            if scene["benchmark_status"] == "benchmark_complete"
        )
        complete_scene["benchmark_status"] = "preview_only_tbd"
        issues = check_repo.validate_config_data(path.name, data)
        self.assertTrue(
            any("3 complete and 17 preview-only" in issue for issue in issues)
        )

    def test_readme_assets_match_config_and_manifest(self) -> None:
        checker = check_repo.Checker()
        check_repo.check_readme_assets(REPO_ROOT, checker)
        self.assertEqual([], checker.failures)

    def test_local_markdown_links_resolve(self) -> None:
        checker = check_repo.Checker()
        check_repo.check_markdown_links(REPO_ROOT, checker)
        self.assertEqual([], checker.failures)

    def test_readme_presentation_contract(self) -> None:
        checker = check_repo.Checker()
        check_repo.check_readme_presentation(REPO_ROOT, checker)
        self.assertEqual([], checker.failures)

    def test_license_audit_covers_packages_and_uses(self) -> None:
        checker = check_repo.Checker()
        check_repo.check_license_audit(REPO_ROOT, checker)
        self.assertEqual([], checker.failures)


if __name__ == "__main__":
    unittest.main()
