from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


class Verification(str, Enum):
    VERIFIED = "verified"
    DISCOVERY = "discovery"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class VehicleProfile:
    key: str
    name: str
    chassis: str
    engine_management: str
    verification: Verification
    notes: str = ""


E39_MS43 = VehicleProfile(
    key="E39_MS43",
    name="BMW E39 / Siemens MS43",
    chassis="E39",
    engine_management="MS43",
    verification=Verification.VERIFIED,
    notes="Legacy EDIABAS profile has real-car evidence; individual jobs retain their own verification status.",
)
E46_MS43 = VehicleProfile(
    key="E46_MS43",
    name="BMW E46 / Siemens MS43",
    chassis="E46",
    engine_management="MS43",
    verification=Verification.DISCOVERY,
    notes="Requires E46-specific module and job discovery.",
)
E46_MS45 = VehicleProfile(
    key="E46_MS45",
    name="BMW E46 / Siemens MS45",
    chassis="E46",
    engine_management="MS45",
    verification=Verification.DISCOVERY,
    notes="Do not infer MS43 jobs or field semantics; capture capabilities from a real car first.",
)

PROFILES = {p.key: p for p in (E39_MS43, E46_MS43, E46_MS45)}


@dataclass(frozen=True)
class SignalDefinition:
    key: str
    label: str
    unit: str
    group: str
    verification: Verification = Verification.UNVERIFIED


@dataclass(frozen=True)
class SignalSample:
    signal_key: str
    value: float | str | bool | None
    captured_at: datetime
    unit: str = ""
    source: str = ""


@dataclass
class RecordingSession:
    profile_key: str
    vehicle_id: str | None = None
    id: str = field(default_factory=lambda: str(uuid4()))
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    ended_at: datetime | None = None
    source: str = "live"
    notes: str = ""
    samples: list[SignalSample] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def add(self, sample: SignalSample) -> None:
        if self.ended_at:
            raise RuntimeError("cannot append to a closed recording")
        self.samples.append(sample)

    def close(self, ended_at: datetime | None = None) -> None:
        self.ended_at = ended_at or datetime.now(timezone.utc)

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "profile_key": self.profile_key,
            "vehicle_id": self.vehicle_id,
            "source": self.source,
            "notes": self.notes,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "sample_count": len(self.samples),
            "metadata": self.metadata,
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.summary()
        data["samples"] = [
            {**asdict(sample), "captured_at": sample.captured_at.isoformat()}
            for sample in self.samples
        ]
        return data
