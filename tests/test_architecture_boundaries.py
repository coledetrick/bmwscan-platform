from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "src" / "bmwscan_platform" / "core"
DETECTOR = ROOT / "src" / "bmwscan_platform" / "infrastructure" / "ediabas_detection.py"


class ArchitectureBoundaryTests(unittest.TestCase):
    def test_core_has_no_ui_storage_or_transport_imports(self):
        forbidden_roots = {"PySide6", "sqlite3", "ctypes", "requests", "httpx"}
        for source_path in CORE.glob("*.py"):
            module = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
            imports = []
            for statement in ast.walk(module):
                if isinstance(statement, ast.Import):
                    imports.extend(alias.name.split(".", 1)[0] for alias in statement.names)
                elif isinstance(statement, ast.ImportFrom) and statement.module:
                    imports.append(statement.module.split(".", 1)[0])
            self.assertFalse(
                forbidden_roots.intersection(imports),
                f"{source_path.name} crosses a core boundary: {imports}",
            )

    def test_auto_detection_remains_identity_only(self):
        source = DETECTOR.read_text(encoding="utf-8")
        self.assertIn('"IDENT"', source)
        for forbidden_job in ("FS_LOESCHEN", "STEUERN", "CODIER", "PROGRAMMIER"):
            self.assertNotIn(forbidden_job, source)
