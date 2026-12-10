"""Pure presentation helpers for the desktop shell.

These functions deliberately do not depend on PySide6 so session and import behaviour can be
tested in the offline test suite.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from bmwscan_platform.core.models import RecordingSession, SignalSample
from bmwscan_platform.infrastructure.replay_backend import ReplayBackend


@dataclass(frozen=True)
class SessionRow:
    session_id: str
    started_at: str
    profile_key: str
    source: str
    state: str


@dataclass(frozen=True)
class ImportPreview:
    path: Path
    kind: str
    summary: str
    details: tuple[str, ...]
    replayable: bool


@dataclass(frozen=True)
class ReplayWorkspace:
    """Display-ready state for a read-only, in-memory replay."""

    cursor: datetime
    sample_count: int
    channel_count: int
    timeline_start: datetime | None
    timeline_end: datetime | None
    snapshot: tuple[SignalSample, ...]


@dataclass(frozen=True)
class SnapshotRow:
    """One visible, unit-preserving current value in a replay workspace."""

    channel: str
    value: str
    unit: str
    captured_at: str


def session_rows(sessions: list[dict[str, Any]]) -> list[SessionRow]:
    """Turn repository records into stable, display-ready rows."""
    return [
        SessionRow(
            session_id=str(session.get("id", "")),
            started_at=str(session.get("started_at", "")),
            profile_key=str(session.get("profile_key", "unknown")),
            source=str(session.get("source", "unknown")),
            state="Recorded" if session.get("ended_at") else "In progress",
        )
        for session in sessions
    ]


def inspect_import_file(path: str | Path) -> ImportPreview:
    """Inspect a candidate safely; no data is persisted or sent anywhere.

    Legacy raw scan JSON is replayable because it includes a module result map. Drive logs and
    readable reports are previewable now; their durable import is handled by the data layer.
    """
    candidate = Path(path)
    if not candidate.is_file():
        raise ValueError("Select an existing file.")
    suffix = candidate.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unreadable JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON must contain an object at its top level.")
        modules = data.get("modules")
        if isinstance(modules, dict):
            profile = str(data.get("profile", "unknown profile"))
            run_at = str(data.get("run_at", "unknown time"))
            return ImportPreview(
                candidate,
                "Raw scan JSON",
                f"{profile} scan captured {run_at}",
                (f"Modules: {len(modules)}", f"Backend: {data.get('backend', 'unknown')}"),
                True,
            )
        return ImportPreview(candidate, "JSON document", "JSON is valid but is not a raw scan export.", (), False)
    if suffix == ".csv":
        try:
            with candidate.open(encoding="utf-8", newline="") as stream:
                columns = next(csv.reader(stream), [])
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            raise ValueError(f"Unreadable CSV: {exc}") from exc
        return ImportPreview(
            candidate,
            "Drive-log CSV",
            f"{len(columns)} channels found in the header.",
            tuple(columns[:6]) or ("No header row",),
            True,
        )
    if suffix in {".txt", ".md"}:
        return ImportPreview(candidate, "Readable report", "Report is available for review and future indexing.", (), False)
    raise ValueError("Supported offline imports are JSON, CSV, TXT, and Markdown files.")


def replay_workspace(recording: RecordingSession, backend: ReplayBackend) -> ReplayWorkspace:
    """Summarize the backend without mutating its cursor or the imported artifact."""
    timeline = backend.timeline()
    channels = sorted({sample.signal_key for sample in timeline})
    return ReplayWorkspace(
        cursor=backend.cursor,
        sample_count=len(timeline),
        channel_count=len(channels),
        timeline_start=timeline[0].captured_at if timeline else None,
        timeline_end=timeline[-1].captured_at if timeline else None,
        snapshot=tuple(backend.read(channels)),
    )


def snapshot_rows(workspace: ReplayWorkspace) -> list[SnapshotRow]:
    """Format the current replay snapshot for a table without changing replay state."""
    return [
        SnapshotRow(
            channel=sample.signal_key,
            value=str(sample.value) if sample.value is not None else "—",
            unit=sample.unit or "—",
            captured_at=sample.captured_at.isoformat(),
        )
        for sample in workspace.snapshot
    ]
