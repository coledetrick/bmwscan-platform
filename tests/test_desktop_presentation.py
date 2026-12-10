import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bmwscan_platform.core.models import RecordingSession, SignalSample
from bmwscan_platform.desktop.presentation import inspect_import_file, replay_workspace, session_rows, snapshot_rows
from bmwscan_platform.infrastructure.replay_backend import ReplayBackend


class DesktopPresentationTests(unittest.TestCase):
    def test_session_rows_mark_incomplete_sessions(self):
        rows = session_rows([{"id": "a", "started_at": "2026-12-09", "profile_key": "E39_MS43",
                              "source": "fixture", "ended_at": None}])
        self.assertEqual(rows[0].state, "In progress")

    def test_raw_scan_preview_is_replayable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan_raw.json"
            path.write_text(json.dumps({"profile": "E39_MS43", "run_at": "now", "backend": "fixture",
                                        "modules": {"DME": {}}}), encoding="utf-8")
            preview = inspect_import_file(path)
        self.assertTrue(preview.replayable)
        self.assertEqual(preview.kind, "Raw scan JSON")

    def test_unknown_extension_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan.bin"
            path.write_bytes(b"not a scan")
            with self.assertRaises(ValueError):
                inspect_import_file(path)

    def test_drive_log_preview_is_replayable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "drive.csv"
            path.write_text("t_s,STAT_RPM_WERT\n0,700\n", encoding="utf-8")
            preview = inspect_import_file(path)
        self.assertEqual(preview.kind, "Drive-log CSV")
        self.assertTrue(preview.replayable)

    def test_replay_workspace_exposes_snapshot_and_timeline_counts(self):
        started = datetime(2026, 12, 9, tzinfo=timezone.utc)
        session = RecordingSession(profile_key="E39_MS43", started_at=started)
        session.add(SignalSample("DME.rpm", 700, started, "rpm", "fixture"))
        session.add(SignalSample("DME.rpm", 800, started + timedelta(seconds=1), "rpm", "fixture"))
        session.add(SignalSample("DME.coolant", 90, started + timedelta(seconds=1), "C", "fixture"))
        session.close(started + timedelta(seconds=1))
        backend = ReplayBackend(session)
        state = replay_workspace(session, backend)
        self.assertEqual(state.sample_count, 3)
        self.assertEqual(state.channel_count, 2)
        self.assertEqual(len(state.snapshot), 1)
        self.assertEqual(state.snapshot[0].value, 700)
        visible_rows = snapshot_rows(state)
        self.assertEqual(visible_rows[0].channel, "DME.rpm")
        self.assertEqual(visible_rows[0].value, "700")
        self.assertEqual(visible_rows[0].unit, "rpm")


if __name__ == "__main__":
    unittest.main()
