from __future__ import annotations

import json
from datetime import datetime, timezone

from bmwscan_platform.core.contracts import DiagnosticBackend, SessionRepository
from bmwscan_platform.core.models import RecordingSession, SignalSample, VehicleProfile


class StoredSessionError(ValueError):
    """A persisted session payload cannot be restored safely."""


def session_from_dict(payload: dict) -> RecordingSession:
    """Restore a portable recording payload without inventing values or timestamps."""
    try:
        started = datetime.fromisoformat(payload["started_at"])
        ended_value = payload.get("ended_at")
        ended = datetime.fromisoformat(ended_value) if ended_value else None
        session = RecordingSession(
            id=str(payload["id"]), profile_key=str(payload["profile_key"]),
            vehicle_id=payload.get("vehicle_id"), started_at=started, ended_at=ended,
            source=str(payload.get("source", "unknown")), notes=str(payload.get("notes", "")),
            metadata=dict(payload.get("metadata") or {}),
        )
        for raw_sample in payload.get("samples", []):
            session.samples.append(SignalSample(
                signal_key=str(raw_sample["signal_key"]), value=raw_sample.get("value"),
                captured_at=datetime.fromisoformat(raw_sample["captured_at"]),
                unit=str(raw_sample.get("unit", "")), source=str(raw_sample.get("source", "")),
            ))
    except (KeyError, TypeError, ValueError) as exc:
        raise StoredSessionError(f"Invalid recording session payload: {exc}") from exc
    return session


class RecordingService:
    def __init__(self, backend: DiagnosticBackend | None, repository: SessionRepository):
        self.backend = backend
        self.repository = repository

    def capture_once(self, profile: VehicleProfile, signal_keys: list[str]) -> RecordingSession:
        if self.backend is None:
            raise RuntimeError("A diagnostic backend is required for live capture")
        session = RecordingSession(profile_key=profile.key, source=self.backend.name)
        for sample in self.backend.read(signal_keys):
            session.add(sample)
        session.close(datetime.now(timezone.utc))
        self.save(session)
        return session

    def save(self, session: RecordingSession) -> None:
        self.repository.save(
            session.id, session.profile_key, session.started_at.isoformat(),
            session.ended_at.isoformat() if session.ended_at else None,
            session.source, json.dumps(session.to_dict(), separators=(",", ":")),
        )

    def load(self, session_id: str) -> RecordingSession | None:
        payload = self.repository.load_payload(session_id)
        if not payload:
            return None
        try:
            return session_from_dict(json.loads(payload))
        except json.JSONDecodeError as exc:
            raise StoredSessionError(f"Invalid recording session JSON: {exc}") from exc
