"""In-memory cached experiment engine with deterministic assignment."""

from __future__ import annotations

import threading
from abtest.exceptions import (
    ExperimentNotFoundError,
    ExperimentNotRunningError,
    InvalidConfigurationError,
)
from abtest.hashing import assign_variant
from abtest.models import Experiment, ExperimentStatus, Variant
from abtest.storage.base import StorageBackend
from abtest.validation import validate_experiment_id, validate_variants


class ExperimentEngine:
    """Core experiment lifecycle and high-performance assignment."""

    def __init__(self, storage: StorageBackend) -> None:
        self._storage = storage
        self._cache: dict[str, Experiment] = {}
        self._lock = threading.RLock()
        self.reload()

    def reload(self) -> None:
        """Refresh the in-memory cache from storage."""
        with self._lock:
            experiments = {exp.id: exp.copy() for exp in self._storage.list_experiments()}
            self._cache = experiments

    def create_experiment(
        self,
        experiment_id: str,
        name: str,
        variants: list[Variant] | list[dict],
        metadata: dict | None = None,
    ) -> Experiment:
        validate_experiment_id(experiment_id)
        if not isinstance(name, str) or not name.strip():
            raise InvalidConfigurationError("experiment name must be a non-empty string")
        normalized = validate_variants(variants)

        with self._lock:
            if experiment_id in self._cache or self._storage.load(experiment_id) is not None:
                raise InvalidConfigurationError(f"experiment already exists: {experiment_id}")
            experiment = Experiment(
                id=experiment_id,
                name=name.strip(),
                variants=normalized,
                status=ExperimentStatus.DRAFT,
                metadata=dict(metadata or {}),
            )
            self._storage.save(experiment)
            self._cache[experiment_id] = experiment.copy()
            return experiment.copy()

    def get_experiment(self, experiment_id: str) -> Experiment:
        with self._lock:
            experiment = self._cache.get(experiment_id)
            if experiment is None:
                raise ExperimentNotFoundError(f"experiment not found: {experiment_id}")
            return experiment.copy()

    def update_experiment(
        self,
        experiment_id: str,
        *,
        name: str | None = None,
        variants: list[Variant] | list[dict] | None = None,
        metadata: dict | None = None,
    ) -> Experiment:
        with self._lock:
            experiment = self._require(experiment_id)
            if experiment.status == ExperimentStatus.COMPLETED:
                raise InvalidConfigurationError("completed experiments cannot be updated")
            if name is not None:
                if not isinstance(name, str) or not name.strip():
                    raise InvalidConfigurationError("experiment name must be a non-empty string")
                experiment.name = name.strip()
            if variants is not None:
                experiment.variants = validate_variants(variants)
            if metadata is not None:
                experiment.metadata = dict(metadata)
            self._storage.save(experiment)
            self._cache[experiment_id] = experiment.copy()
            return experiment.copy()

    def start_experiment(self, experiment_id: str) -> Experiment:
        return self._set_status(
            experiment_id,
            ExperimentStatus.RUNNING,
            allowed={ExperimentStatus.DRAFT, ExperimentStatus.PAUSED},
        )

    def pause_experiment(self, experiment_id: str) -> Experiment:
        return self._set_status(
            experiment_id,
            ExperimentStatus.PAUSED,
            allowed={ExperimentStatus.RUNNING},
        )

    def complete_experiment(self, experiment_id: str) -> Experiment:
        return self._set_status(
            experiment_id,
            ExperimentStatus.COMPLETED,
            allowed={
                ExperimentStatus.DRAFT,
                ExperimentStatus.RUNNING,
                ExperimentStatus.PAUSED,
            },
        )

    def get_variant(self, experiment_id: str, user_id: str) -> str:
        """Assign a variant without touching storage when cache is warm."""
        if not isinstance(user_id, str) or not user_id:
            raise InvalidConfigurationError("user_id must be a non-empty string")

        with self._lock:
            experiment = self._cache.get(experiment_id)
            if experiment is None:
                raise ExperimentNotFoundError(f"experiment not found: {experiment_id}")
            if experiment.status != ExperimentStatus.RUNNING:
                raise ExperimentNotRunningError(
                    f"experiment '{experiment_id}' is {experiment.status.value}; "
                    "assignments are only available while running"
                )
            # Snapshot fields used by hashing while holding the lock briefly.
            variants = experiment.variants
            exp_id = experiment.id

        return assign_variant(exp_id, user_id, variants)

    def list_experiments(self) -> list[Experiment]:
        with self._lock:
            return [experiment.copy() for experiment in self._cache.values()]

    def _set_status(
        self,
        experiment_id: str,
        status: ExperimentStatus,
        allowed: set[ExperimentStatus],
    ) -> Experiment:
        with self._lock:
            experiment = self._require(experiment_id)
            if experiment.status not in allowed:
                raise InvalidConfigurationError(
                    f"cannot move experiment '{experiment_id}' from "
                    f"{experiment.status.value} to {status.value}"
                )
            experiment.status = status
            self._storage.save(experiment)
            self._cache[experiment_id] = experiment.copy()
            return experiment.copy()

    def _require(self, experiment_id: str) -> Experiment:
        experiment = self._cache.get(experiment_id)
        if experiment is None:
            raise ExperimentNotFoundError(f"experiment not found: {experiment_id}")
        return experiment
