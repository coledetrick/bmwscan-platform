"""Portable, integrity-checked local session archives.

Archives are intentionally JSON so owners can inspect and retain their own diagnostic data
without a cloud account.  Sensitive identifier keys are redacted by default; callers must
explicitly opt in before exporting them.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from bmwscan_platform.application.recording import StoredSessionError, session_from_dict
from bmwscan_platform.core.models import RecordingSession


ARCHIVE_FORMAT = "bmwscan-platform.session-archive"
ARCHIVE_VERSION = 1
_SENSITIVE_KEY_PARTS = (
    "vin", "fg_nr", "fahrgestell", "vehicle_id", "license", "licence", "plate",
    "latitude", "longitude", "gps",
)


class SessionArchiveError(ValueError):
    """An archive is malformed, unsupported, or failed integrity verification."""


@dataclass(frozen=True)
class ArchiveImport:
    session: RecordingSession
    version: int
    sensitive_data_included: bool
    redacted_fields: tuple[str, ...]


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _digest(value: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def _redact(value: Any, path: str = "") -> tuple[Any, list[str]]:
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        fields: list[str] = []
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            if _is_sensitive(str(key)):
                fields.append(child_path)
                continue
            sanitized[key], nested = _redact(child, child_path)
            fields.extend(nested)
        return sanitized, fields
    if isinstance(value, list):
        sanitized_list: list[Any] = []
        fields: list[str] = []
        for index, child in enumerate(value):
            item, nested = _redact(child, f"{path}[{index}]")
            sanitized_list.append(item)
            fields.extend(nested)
        return sanitized_list, fields
    return value, []


class SessionArchiveService:
    """Exports/imports a standalone JSON session package without network access."""

    @staticmethod
    def export(session: RecordingSession, destination: str | Path, *, include_sensitive: bool = False) -> Path:
        payload = session.to_dict()
        redacted_fields: list[str] = []
        if not include_sensitive:
            payload, redacted_fields = _redact(payload)
        package = {
            "format": ARCHIVE_FORMAT,
            "version": ARCHIVE_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "privacy": {
                "sensitive_data_included": include_sensitive,
                "redacted_fields": sorted(redacted_fields),
            },
            "session": payload,
        }
        package["integrity"] = {"algorithm": "sha256", "session_sha256": _digest(payload)}
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
        try:
            temporary.write_bytes(_canonical_json(package) + b"\n")
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return target

    @staticmethod
    def load(source: str | Path) -> ArchiveImport:
        path = Path(source)
        try:
            package = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SessionArchiveError(f"Could not read session archive {path}: {exc}") from exc
        if not isinstance(package, dict) or package.get("format") != ARCHIVE_FORMAT:
            raise SessionArchiveError("Not a BMWScan Platform session archive")
        if package.get("version") != ARCHIVE_VERSION:
            raise SessionArchiveError(f"Unsupported session archive version: {package.get('version')!r}")
        session_payload = package.get("session")
        integrity = package.get("integrity")
        if not isinstance(session_payload, dict) or not isinstance(integrity, dict):
            raise SessionArchiveError("Archive has no valid session payload or integrity record")
        if integrity.get("algorithm") != "sha256" or integrity.get("session_sha256") != _digest(session_payload):
            raise SessionArchiveError("Session archive integrity check failed")
        try:
            session = session_from_dict(session_payload)
        except StoredSessionError as exc:
            raise SessionArchiveError(str(exc)) from exc
        privacy = package.get("privacy") or {}
        if not isinstance(privacy, dict):
            raise SessionArchiveError("Archive privacy metadata must be an object")
        redacted_fields = privacy.get("redacted_fields", [])
        if not isinstance(redacted_fields, list) or not all(isinstance(field, str) for field in redacted_fields):
            raise SessionArchiveError("Archive redacted_fields must be a list of strings")
        sensitive_data_included = privacy.get("sensitive_data_included", False)
        if not isinstance(sensitive_data_included, bool):
            raise SessionArchiveError("Archive sensitive_data_included must be a boolean")
        return ArchiveImport(
            session=session, version=ARCHIVE_VERSION,
            sensitive_data_included=sensitive_data_included,
            redacted_fields=tuple(redacted_fields),
        )
