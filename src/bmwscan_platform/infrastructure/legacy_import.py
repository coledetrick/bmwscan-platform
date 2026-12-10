"""Import read-only artifacts produced by the legacy BMWScan scanner.

Import deliberately preserves raw field names.  Human-friendly aliases belong in a
profile/capability map after a field has been observed and verified on a vehicle.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from bmwscan_platform.core.models import RecordingSession, SignalSample


class LegacyArtifactError(ValueError):
    """A legacy scanner artifact could not be parsed safely."""


@dataclass(frozen=True)
class ImportedReport:
    """A human-readable legacy report retained without interpretation."""

    path: Path
    content: str
    report_kind: str
    created_at: datetime | None


def _parse_time(value: str | None, fallback: datetime) -> datetime:
    if not value:
        return fallback
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d_%H-%M-%S"):
        try:
            return datetime.strptime(value, pattern).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return fallback


def _value(value: str | None) -> float | str | bool | None:
    if value is None or value == "":
        return None
    normalized = value.strip()
    if normalized.lower() in {"true", "false"}:
        return normalized.lower() == "true"
    try:
        return float(normalized.replace(",", "."))
    except ValueError:
        return normalized


class LegacyArtifactImporter:
    """Converts legacy raw scans and drive logs into a portable recording session."""

    @staticmethod
    def raw_scan(path: str | Path) -> RecordingSession:
        source = Path(path)
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LegacyArtifactError(f"Could not read raw scan {source}: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("modules"), dict):
            raise LegacyArtifactError("Raw scan must contain a modules object")

        fallback = datetime.fromtimestamp(source.stat().st_mtime, tz=timezone.utc)
        started = _parse_time(payload.get("run_at"), fallback)
        profile_key = str(payload.get("profile") or "UNKNOWN")
        metadata: dict[str, Any] = {
            "artifact_type": "legacy_raw_scan",
            "legacy_path": source.name,
            "variant": payload.get("variant"),
            "vin": payload.get("vin"),
            "mode": payload.get("mode"),
            "backend": payload.get("backend"),
            "modules": {},
            "silent": payload.get("silent", []),
        }
        session = RecordingSession(profile_key=profile_key, source="legacy-raw-scan", started_at=started,
                                   metadata=metadata)
        for module_key, module in payload["modules"].items():
            if not isinstance(module, dict):
                continue
            metadata["modules"][module_key] = {
                "name": module.get("name"), "sgbd": module.get("sgbd"),
                "status": module.get("status"), "ident": module.get("ident", {}),
                "faults": module.get("faults", []), "info": module.get("info"),
            }
            for _job, rows in (module.get("live") or {}).items():
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    for field, raw_value in row.items():
                        if not field.endswith("_WERT"):
                            continue
                        unit = str(row.get(field[:-5] + "_EINH", ""))
                        session.add(SignalSample(
                            signal_key=f"{module_key}.{field}", value=_value(str(raw_value)),
                            captured_at=started, unit=unit, source="legacy-raw-scan",
                        ))
        session.close(started)
        return session

    @staticmethod
    def drive_log(path: str | Path, started_at: datetime | None = None) -> RecordingSession:
        source = Path(path)
        fallback = datetime.fromtimestamp(source.stat().st_mtime, tz=timezone.utc)
        started = started_at or fallback
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        session = RecordingSession(
            profile_key="UNKNOWN", source="legacy-drive-log", started_at=started,
            metadata={"artifact_type": "legacy_drive_log", "legacy_path": source.name,
                      "relative_timestamps": True},
        )
        try:
            with source.open(newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames or "t_s" not in reader.fieldnames:
                    raise LegacyArtifactError("Drive log must include a t_s column")
                for row in reader:
                    offset = _value(row.get("t_s"))
                    if not isinstance(offset, float):
                        continue
                    captured = started + timedelta(seconds=offset)
                    for field, raw_value in row.items():
                        if not field or not field.endswith("_WERT"):
                            continue
                        value = _value(raw_value)
                        if value is None:
                            continue
                        session.add(SignalSample(
                            signal_key=f"DME.{field}", value=value, captured_at=captured,
                            unit=str(row.get(field[:-5] + "_EINH", "")), source="legacy-drive-log",
                        ))
        except OSError as exc:
            raise LegacyArtifactError(f"Could not read drive log {source}: {exc}") from exc
        session.close(max((sample.captured_at for sample in session.samples), default=started))
        return session

    @staticmethod
    def report(path: str | Path) -> ImportedReport:
        source = Path(path)
        try:
            content = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = source.read_text(encoding="latin-1")
        except OSError as exc:
            raise LegacyArtifactError(f"Could not read report {source}: {exc}") from exc
        kind = source.stem.split("_", 1)[0] if "_" in source.stem else "report"
        return ImportedReport(source, content, kind, datetime.fromtimestamp(source.stat().st_mtime, timezone.utc))
