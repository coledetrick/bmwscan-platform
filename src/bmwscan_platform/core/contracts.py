from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from .models import SignalDefinition, SignalSample, VehicleProfile


class DiagnosticBackend(ABC):
    """Protocol plug-in boundary. Implementations must declare capabilities first."""

    name: str

    @abstractmethod
    def discover(self, profile: VehicleProfile) -> Iterable[SignalDefinition]:
        """Return signals the connected vehicle/backend actually exposes."""

    @abstractmethod
    def read(self, signal_keys: list[str]) -> Iterable[SignalSample]:
        """Read a bounded set of explicitly supported signals."""

    def close(self) -> None:
        """Release any adapter resources."""


class SessionRepository(ABC):
    @abstractmethod
    def save(self, session_id: str, profile_key: str, started_at: str, ended_at: str | None,
             source: str, payload: str) -> None:
        """Persist a recording as a portable JSON payload."""

    @abstractmethod
    def list_sessions(self, limit: int = 100) -> list[dict[str, str | int | None]]:
        """Return newest sessions first."""

    @abstractmethod
    def load_payload(self, session_id: str) -> str | None:
        """Return the original portable JSON payload, or None when it is absent."""
