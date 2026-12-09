import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bmwscan_platform.core.detection import ConnectionState, profiles_for_variant
from bmwscan_platform.infrastructure.ediabas_detection import EdiabasAutoDetector


class EdiabasDetectionTests(unittest.TestCase):
    def test_profile_mapping_does_not_claim_e46_for_ms43(self):
        self.assertEqual(profiles_for_variant("MS430"), ("E39_MS43", "E46_MS43"))
        self.assertEqual(profiles_for_variant("MS450"), ("E46_MS45",))

    def test_detects_runtime_and_read_only_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "bin").mkdir()
            (root / "bin" / "api32.dll").touch()
            (root / "bin" / "OBD.INI").write_text("[OBD]\nPort=Com1\n", encoding="latin-1")
            detector = EdiabasAutoDetector(root, lambda sgbd: {"VARIANTE": "MS450", "ID_SG_NR": "7541234"}
                                              if sgbd == "D_MOTOR" else None)
            with patch("bmwscan_platform.infrastructure.ediabas_detection.platform.system", return_value="Windows"):
                report = detector.detect()
        self.assertEqual(report.state, ConnectionState.READY)
        self.assertEqual(report.obd_port, "Com1")
        self.assertEqual(report.ecu.variant, "MS450")
        self.assertEqual(report.candidate_profiles, ("E46_MS45",))
