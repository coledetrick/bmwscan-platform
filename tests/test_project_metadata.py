from __future__ import annotations

import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectMetadataTests(unittest.TestCase):
    def test_package_metadata_and_desktop_entrypoint_are_declared(self):
        with (ROOT / "pyproject.toml").open("rb") as handle:
            metadata = tomllib.load(handle)

        self.assertEqual(metadata["project"]["name"], "bmwscan-platform")
        self.assertGreaterEqual(metadata["project"]["requires-python"], ">=3.10")
        self.assertEqual(metadata["project"]["readme"], "README.md")
        self.assertEqual(
            metadata["project"]["scripts"]["bmwscan-desktop"],
            "bmwscan_platform.desktop.app:main",
        )

    def test_quality_and_safety_documents_exist(self):
        for relative_path in (
            "CONTRIBUTING.md",
            "SECURITY.md",
            "docs/architecture.md",
            "docs/roadmap.md",
            "docs/vehicle-validation-plan.md",
            "docs/release-checklist.md",
            "docs/data-handling.md",
            "docs/local-data-operations.md",
            "docs/session-archive-format.md",
            "scripts/Backup-LocalData.ps1",
        ):
            self.assertTrue((ROOT / relative_path).is_file(), relative_path)

    def test_backup_script_requires_operator_confirmation(self):
        script = (ROOT / "scripts" / "Backup-LocalData.ps1").read_text(encoding="utf-8")
        self.assertIn("Read-Host", script)
        self.assertIn('"YES"', script)
        self.assertIn("Copy-Item", script)
