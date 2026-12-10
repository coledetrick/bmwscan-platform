"""A deterministic, read-only diagnostic backend backed by captured samples."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from bmwscan_platform.core.contracts import DiagnosticBackend
from bmwscan_platform.core.models import RecordingSession, SignalDefinition, SignalSample, VehicleProfile


class ReplayBackend(DiagnosticBackend):
    """Replay a recording without an interface, ECU, or vehicle.

    `read` returns the last observed value for each requested signal at the current replay
    cursor. Move the cursor with `seek` to drive charts and UI views deterministically.
    """

    name = "fixture-replay"

    def __init__(self, recording: RecordingSession):
        self.recording = recording
        self._samples = sorted(recording.samples, key=lambda sample: sample.captured_at)
        self._cursor = recording.started_at

    @property
    def cursor(self) -> datetime:
        return self._cursor

    def reset(self) -> None:
        self._cursor = self.recording.started_at

    def seek(self, when: datetime) -> None:
        if when.tzinfo is None:
            raise ValueError("Replay cursor must be timezone-aware")
        self._cursor = when

    def discover(self, profile: VehicleProfile) -> Iterable[SignalDefinition]:
        latest: dict[str, SignalSample] = {}
        for sample in self._samples:
            latest[sample.signal_key] = sample
        return [SignalDefinition(key, key.replace(".", " / "), sample.unit, key.split(".", 1)[0])
                for key, sample in sorted(latest.items())]

    def read(self, signal_keys: list[str]) -> Iterable[SignalSample]:
        wanted = set(signal_keys)
        latest: dict[str, SignalSample] = {}
        for sample in self._samples:
            if sample.captured_at > self._cursor:
                break
            if not wanted or sample.signal_key in wanted:
                latest[sample.signal_key] = sample
        return [latest[key] for key in sorted(latest)]

    def timeline(self, signal_keys: list[str] | None = None) -> list[SignalSample]:
        wanted = set(signal_keys or [])
        return [sample for sample in self._samples if not wanted or sample.signal_key in wanted]
