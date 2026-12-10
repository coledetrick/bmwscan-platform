import json
import tempfile
import unittest
from pathlib import Path

from bmwscan_platform.infrastructure.legacy_import import LegacyArtifactError, LegacyArtifactImporter


class LegacyImportTests(unittest.TestCase):
    def test_raw_scan_preserves_module_samples_and_fault_evidence(self):
        payload = {
            "profile": "E39_MS43", "variant": "MS430", "vin": "REDACTED",
            "run_at": "2026-12-09 10:00:00", "mode": "deep", "backend": "EDIABAS api32",
            "modules": {"DME": {"name": "Engine", "sgbd": "MS430DS0", "status": "faults",
                        "ident": {"ID_SW_NR": "50"}, "faults": [{"F_ORT_NR": "47"}],
                        "info": [], "live": {"STATUS_MOTORDREHZAHL": [{
                            "STAT_MOTORDREHZAHL_WERT": "750", "STAT_MOTORDREHZAHL_EINH": "1/min"
                        }]}}}, "silent": ["EGS"],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scan_raw.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            session = LegacyArtifactImporter.raw_scan(path)
        self.assertEqual(session.profile_key, "E39_MS43")
        self.assertEqual(session.samples[0].signal_key, "DME.STAT_MOTORDREHZAHL_WERT")
        self.assertEqual(session.samples[0].value, 750.0)
        self.assertEqual(session.samples[0].unit, "1/min")
        self.assertEqual(session.metadata["modules"]["DME"]["faults"][0]["F_ORT_NR"], "47")

    def test_drive_log_imports_numeric_and_text_values(self):
        contents = "t_s,STAT_RPM_EINH,STAT_RPM_WERT,STAT_STATE_WERT\n0.0,1/min,750,ready\n1.5,1/min,800,ready\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "drive.csv"
            path.write_text(contents, encoding="utf-8")
            session = LegacyArtifactImporter.drive_log(path)
        self.assertEqual(len(session.samples), 4)
        self.assertEqual(session.samples[0].signal_key, "DME.STAT_RPM_WERT")
        self.assertEqual(session.samples[0].unit, "1/min")
        self.assertEqual(session.samples[-1].value, "ready")
        self.assertEqual((session.ended_at - session.started_at).total_seconds(), 1.5)

    def test_invalid_raw_scan_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(LegacyArtifactError):
                LegacyArtifactImporter.raw_scan(path)

    def test_text_report_is_kept_verbatim(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "health_2026-12-09.txt"
            path.write_text("BMW HEALTH SCAN\n", encoding="utf-8")
            report = LegacyArtifactImporter.report(path)
        self.assertEqual(report.report_kind, "health")
        self.assertEqual(report.content, "BMW HEALTH SCAN\n")
