from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bmwscan_platform.application.recording import RecordingService, StoredSessionError
from bmwscan_platform.infrastructure.legacy_import import LegacyArtifactError, LegacyArtifactImporter
from bmwscan_platform.infrastructure.sqlite_repository import SqliteSessionRepository


class ResilienceTests(unittest.TestCase):
    def test_malformed_persisted_archive_is_rejected_without_silent_reconstruction(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SqliteSessionRepository(Path(directory) / "sessions.db")
            repository.save("bad", "UNKNOWN", "not-a-time", None, "fixture", "{bad-json")
            with self.assertRaises(StoredSessionError):
                RecordingService(None, repository).load("bad")

    def test_drive_log_without_relative_timestamp_column_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken-drive.csv"
            path.write_text("STAT_RPM_WERT\n750\n", encoding="utf-8")
            with self.assertRaises(LegacyArtifactError):
                LegacyArtifactImporter.drive_log(path)
