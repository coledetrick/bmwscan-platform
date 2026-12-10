import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from bmwscan_platform.application.session_archive import SessionArchiveError, SessionArchiveService
from bmwscan_platform.core.models import RecordingSession, SignalSample


class SessionArchiveTests(unittest.TestCase):
    def setUp(self):
        started = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
        self.session = RecordingSession(
            profile_key="E39_MS43", vehicle_id="vehicle-private", started_at=started,
            notes="Warm idle", metadata={
                "vin": "WBAREDACTED", "modules": {"DME": {"ID_SW_NR": "50"}},
                "location": {"latitude": 32.8, "longitude": -96.8},
            },
        )
        self.session.add(SignalSample("DME.rpm", 750.0, started, "rpm", "fixture"))
        self.session.close(started)

    def test_default_export_redacts_identifiers_and_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "session.bmwscan.json"
            SessionArchiveService.export(self.session, archive_path)
            archive = SessionArchiveService.load(archive_path)
            raw = json.loads(archive_path.read_text(encoding="utf-8"))
        self.assertFalse(archive.sensitive_data_included)
        self.assertIn("vehicle_id", archive.redacted_fields)
        self.assertNotIn("vehicle_id", raw["session"])
        self.assertNotIn("vin", raw["session"]["metadata"])
        self.assertEqual(archive.session.samples[0].value, 750.0)
        self.assertEqual(archive.session.notes, "Warm idle")
        self.assertEqual(archive.session.metadata["modules"]["DME"]["ID_SW_NR"], "50")

    def test_sensitive_export_is_explicit_and_preserves_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "session.bmwscan.json"
            SessionArchiveService.export(self.session, archive_path, include_sensitive=True)
            archive = SessionArchiveService.load(archive_path)
        self.assertTrue(archive.sensitive_data_included)
        self.assertEqual(archive.session.vehicle_id, "vehicle-private")
        self.assertEqual(archive.session.metadata["vin"], "WBAREDACTED")

    def test_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "session.bmwscan.json"
            SessionArchiveService.export(self.session, archive_path)
            package = json.loads(archive_path.read_text(encoding="utf-8"))
            package["session"]["samples"][0]["value"] = 9999
            archive_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(SessionArchiveError, "integrity"):
                SessionArchiveService.load(archive_path)

    def test_malformed_privacy_metadata_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "session.bmwscan.json"
            SessionArchiveService.export(self.session, archive_path)
            package = json.loads(archive_path.read_text(encoding="utf-8"))
            package["privacy"] = "not an object"
            archive_path.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(SessionArchiveError, "privacy"):
                SessionArchiveService.load(archive_path)
