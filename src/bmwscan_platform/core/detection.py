from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .models import PROFILES


class ConnectionState(str, Enum):
    READY = "ready"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class EcuIdentity:
    sgbd: str
    variant: str
    part_number: str = ""
    software_number: str = ""


@dataclass(frozen=True)
class DetectionReport:
    state: ConnectionState
    summary: str
    runtime_path: str | None = None
    obd_port: str | None = None
    ecu: EcuIdentity | None = None
    candidate_profiles: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    details: dict[str, str] = field(default_factory=dict)


def profiles_for_variant(variant: str) -> tuple[str, ...]:
    value = variant.upper()
    if value.startswith("MS45"):
        return ("E46_MS45",)
    if value.startswith("MS43"):
        # MS43 occurs in both supported chassis families; body-module discovery resolves it.
        return ("E39_MS43", "E46_MS43")
    return ()


def profile_names(keys: tuple[str, ...]) -> str:
    return ", ".join(PROFILES[key].name for key in keys if key in PROFILES)
