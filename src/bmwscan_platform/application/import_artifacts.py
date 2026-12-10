"""Read-only offline artifact import workflow."""

from __future__ import annotations

from pathlib import Path

from bmwscan_platform.application.recording import RecordingService
from bmwscan_platform.core.contracts import SessionRepository
from bmwscan_platform.core.models import RecordingSession
from bmwscan_platform.infrastructure.legacy_import import LegacyArtifactError, LegacyArtifactImporter


class UnsupportedArtifactError(ValueError):
    """The selected file is not a supported recording artifact."""


class ArtifactImportService:
    """Imports legacy read-only captures and persists them locally.

    This workflow never creates a live connection and never emits a write-capable command.
    """

    def __init__(self, repository: SessionRepository):
        self.repository = repository

    def import_recording(self, path: str | Path) -> RecordingSession:
        source = Path(path)
        suffix = source.suffix.lower()
        if suffix == ".json":
            session = LegacyArtifactImporter.raw_scan(source)
        elif suffix == ".csv":
            session = LegacyArtifactImporter.drive_log(source)
        else:
            raise UnsupportedArtifactError(
                f"Unsupported recording artifact {source.name}; expected legacy raw JSON or drive-log CSV"
            )
        # Saving an imported artifact has no live-backend dependency.
        RecordingService(None, self.repository).save(session)
        return session

    def import_report(self, path: str | Path):
        """Read a text report without persisting it as live telemetry."""
        try:
            return LegacyArtifactImporter.report(path)
        except LegacyArtifactError:
            raise
