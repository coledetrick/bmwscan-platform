from __future__ import annotations

import configparser
import importlib.util
import os
import platform
from pathlib import Path
from typing import Callable

from bmwscan_platform.core.detection import ConnectionState, DetectionReport, EcuIdentity, profiles_for_variant


class EdiabasAutoDetector:
    """Read-only EDIABAS installation and engine-ECU discovery.

    Loading the BMW API is deferred until an explicit ECU probe. The probe runs only
    `IDENT`, never fault clearing, coding, or an actuation job.
    """

    SGBD_CANDIDATES = ("D_MOTOR", "MS430DS0", "MS450DS0")

    def __init__(self, ediabas_root: str | Path = r"C:\EDIABAS",
                 query_ident: Callable[[str], dict[str, str] | None] | None = None):
        self.root = Path(ediabas_root)
        self._query_ident = query_ident

    def detect(self, probe_ecu: bool = True) -> DetectionReport:
        if platform.system() != "Windows":
            return DetectionReport(
                ConnectionState.UNAVAILABLE,
                "EDIABAS connection detection runs on Windows, not inside WSL.",
                warnings=("Run the desktop app with Windows Python when connecting to a vehicle.",),
            )
        bin_dir = self.root / "bin"
        api32 = bin_dir / "api32.dll"
        api64 = bin_dir / "api64.dll"
        obd = bin_dir / "OBD.INI"
        if not bin_dir.is_dir() or not (api32.exists() or api64.exists()):
            return DetectionReport(
                ConnectionState.UNAVAILABLE,
                "EDIABAS runtime was not found.", runtime_path=str(self.root),
                warnings=("Install/configure INPA or EDIABAS, then retry.",),
            )
        port = self._read_port(obd)
        warnings = []
        if not obd.exists():
            warnings.append("OBD.INI was not found; cable port configuration is unknown.")
        if not probe_ecu:
            return DetectionReport(ConnectionState.READY, "EDIABAS runtime detected.", str(self.root), port,
                                   warnings=tuple(warnings))
        try:
            ecu = self._probe_ecu()
        except Exception as exc:  # A disconnected cable must be a report, not a UI crash.
            warnings.append(f"ECU identity probe did not complete: {exc}")
            return DetectionReport(ConnectionState.INCOMPLETE, "EDIABAS is installed; no ECU identified.",
                                   str(self.root), port, warnings=tuple(warnings))
        if ecu is None:
            warnings.append("No engine ECU answered an IDENT request. Check key position, cable, and COM port.")
            return DetectionReport(ConnectionState.INCOMPLETE, "EDIABAS is installed; no ECU identified.",
                                   str(self.root), port, warnings=tuple(warnings))
        candidates = profiles_for_variant(ecu.variant)
        if not candidates:
            warnings.append("The DME variant is not yet mapped to a supported profile; save this discovery result.")
        return DetectionReport(ConnectionState.READY, f"Detected engine ECU: {ecu.variant}.", str(self.root), port,
                               ecu=ecu, candidate_profiles=candidates, warnings=tuple(warnings))

    @staticmethod
    def _read_port(obd_ini: Path) -> str | None:
        if not obd_ini.exists():
            return None
        parser = configparser.ConfigParser()
        try:
            parser.read(obd_ini, encoding="latin-1")
            return parser.get("OBD", "Port", fallback=None)
        except (OSError, configparser.Error):
            return None

    def _probe_ecu(self) -> EcuIdentity | None:
        query = self._query_ident or self._legacy_query
        for sgbd in self.SGBD_CANDIDATES:
            result = query(sgbd)
            if not result:
                continue
            variant = result.get("VARIANTE", "").strip()
            if variant:
                return EcuIdentity(sgbd, variant, result.get("ID_SG_NR", ""), result.get("ID_SW_NR", ""))
        return None

    def _legacy_query(self, sgbd: str) -> dict[str, str] | None:
        legacy = Path(__file__).resolve().parents[3] / "legacy" / "ediabas.py"
        spec = importlib.util.spec_from_file_location("bmwscan_legacy_ediabas", legacy)
        if spec is None or spec.loader is None:
            raise RuntimeError("legacy EDIABAS adapter is unavailable")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # The legacy adapter currently uses C:\\EDIABAS. Keep the explicit path guard
        # above; this is the only compatibility bridge until the adapter is migrated.
        backend = module.Ediabas()
        try:
            response = backend.job(sgbd, "IDENT")
            return response[1] if response and len(response) > 1 else None
        finally:
            backend.close()
