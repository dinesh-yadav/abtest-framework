"""Experiment domain models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ExperimentStatus(str, Enum):
    """Lifecycle states for an experiment.

    Legacy v0.1.0 JSON configs use the same string values
    (``draft``, ``running``, ``paused``, ``completed``) and remain readable.
    Unknown status strings raise ``ValueError`` on load.
    """

    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass(frozen=True)
class Variant:
    """A single experiment arm with a traffic share."""

    name: str
    weight: float

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "weight": self.weight}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Variant:
        return cls(name=str(data["name"]), weight=float(data["weight"]))


@dataclass
class Experiment:
    """Configuration for a multi-variant A/B experiment."""

    id: str
    name: str
    variants: list[Variant]
    status: ExperimentStatus = ExperimentStatus.DRAFT
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "variants": [variant.to_dict() for variant in self.variants],
            "status": self.status.value,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Experiment:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            variants=[Variant.from_dict(item) for item in data["variants"]],
            status=ExperimentStatus(str(data.get("status", ExperimentStatus.DRAFT.value))),
            metadata=dict(data.get("metadata") or {}),
        )

    def copy(self) -> Experiment:
        return Experiment.from_dict(self.to_dict())
