import json
import tempfile
import unittest
from pathlib import Path

from bmwscan_platform.application.import_artifacts import ArtifactImportService, UnsupportedArtifactError
from bmwscan_platform.application.recording import RecordingService, StoredSessionError, session_from_dict
from bmwscan_platform.core.models import E39_MS43, RecordingSession, SignalSample
from bmwscan_platform.infrastructure.sqlite_repository import SqliteSessionRepository


class ArtifactImportServiceTests(unittest.TestCase):
    def test_imported_raw_scan_is_persisted_and_replayable(self):
        raw = {"profile": "E39_MS43", "run_at": "2026-12-09 10:00:00", "modules": {
            "DME": {"live": {"STATUS": [{"STAT_RPM_WERT": "750", "STAT_RPM_EINH": "rpm"}]}}
        }}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / "scan_raw.json"
            artifact.write_text(json.dumps(raw), encoding="utf-8")
            repository = SqliteSessionRepository(root / "sessions.db")
            imported = ArtifactImportService(repository).import_recording(artifact)
            session = RecordingService(None, repository).load(imported.id)
        self.assertEqual(session.id, imported.id)
        self.assertEqual(session.samples[0].value, 750.0)
        self.assertEqual(session.samples[0].unit, "rpm")

    def test_session_round_trip_preserves_metadata_and_samples(self):
        session = RecordingSession(
            profile_key=E39_MS43.key, notes="Observed at warm idle", metadata={"nested": {"safe": True}}
        )
        session.add(SignalSample("DME.rpm", 750.0, session.started_at, "rpm", "fixture"))
        session.close(session.started_at)
        with tempfile.TemporaryDirectory() as directory:
            repository = SqliteSessionRepository(Path(directory) / "sessions.db")
            service = RecordingService(None, repository)
            service.save(session)
            restored = service.load(session.id)
        self.assertEqual(restored.to_dict(), session.to_dict())
        self.assertEqual(restored.notes, "Observed at warm idle")

    def test_invalid_payload_and_unsupported_artifact_are_rejected(self):
        with self.assertRaises(StoredSessionError):
            session_from_dict({"id": "broken"})
        with tempfile.TemporaryDirectory() as directory:
            repository = SqliteSessionRepository(Path(directory) / "sessions.db")
            with self.assertRaises(UnsupportedArtifactError):
                ArtifactImportService(repository).import_recording(Path(directory) / "report.txt")

    def test_invalid_stored_json_is_reported_as_a_session_error(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SqliteSessionRepository(Path(directory) / "sessions.db")
            repository.save("bad-json", "E39_MS43", "2026-12-09T00:00:00+00:00", None, "fixture", "{")
            with self.assertRaises(StoredSessionError):
                RecordingService(None, repository).load("bad-json")
