from __future__ import annotations

import json
from datetime import datetime, timezone

from bmwscan_platform.core.contracts import DiagnosticBackend, SessionRepository
from bmwscan_platform.core.models import RecordingSession, VehicleProfile


class RecordingService:
    def __init__(self, backend: DiagnosticBackend, repository: SessionRepository):
        self.backend = backend
        self.repository = repository

    def capture_once(self, profile: VehicleProfile, signal_keys: list[str]) -> RecordingSession:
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
