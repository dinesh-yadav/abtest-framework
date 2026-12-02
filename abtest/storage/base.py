"""Abstract storage interface for experiment persistence."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from abtest.models import Experiment


class StorageBackend(ABC):
    """Persistence contract used by the experiment engine."""

    @abstractmethod
    def save(self, experiment: Experiment) -> None:
        """Create or overwrite an experiment configuration."""

    @abstractmethod
    def load(self, experiment_id: str) -> Experiment | None:
        """Return an experiment by ID, or None if missing."""

    @abstractmethod
    def delete(self, experiment_id: str) -> bool:
        """Delete an experiment. Return True if it existed."""

    @abstractmethod
    def list_ids(self) -> Iterable[str]:
        """Return all known experiment IDs."""

    def list_experiments(self) -> list[Experiment]:
        """Load every stored experiment."""
        experiments: list[Experiment] = []
        for experiment_id in self.list_ids():
            experiment = self.load(experiment_id)
            if experiment is not None:
                experiments.append(experiment)
        return experiments
