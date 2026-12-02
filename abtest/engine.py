"""In-memory cached experiment engine with deterministic assignment."""

from __future__ import annotations

import threading

from abtest.exceptions import (
    ExperimentNotFoundError,
    ExperimentNotRunningError,
    InvalidConfigurationError,
    StorageError,
)
from abtest.hashing import assign_variant
from abtest.models import Experiment, ExperimentStatus, Variant
from abtest.storage.base import StorageBackend
from abtest.validation import validate_experiment_id, validate_variants

# Statuses that mean the experiment has left draft at least once.
# Variant names/order/weights are frozen from the first start onward,
# including while paused. Legacy v0.1.0 JSON files use the same status
# strings (draft/running/paused/completed) and remain readable.
_STARTED_STATUSES = {
    ExperimentStatus.RUNNING,
    ExperimentStatus.PAUSED,
    ExperimentStatus.COMPLETED,
}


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
        experiment = Experiment(
            id=experiment_id,
            name=name.strip(),
            variants=normalized,
            status=ExperimentStatus.DRAFT,
            metadata=dict(metadata or {}),
        )

        with self._lock:
            if experiment_id in self._cache or self._storage.load(experiment_id) is not None:
                raise InvalidConfigurationError(f"experiment already exists: {experiment_id}")
            try:
                self._storage.save(experiment)
            except StorageError:
                raise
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
            current = self._require(experiment_id).copy()
            if current.status == ExperimentStatus.COMPLETED:
                raise InvalidConfigurationError("completed experiments cannot be updated")

            if variants is not None:
                if current.status in _STARTED_STATUSES:
                    raise InvalidConfigurationError(
                        "variant names, order, and weights are frozen after an "
                        "experiment first starts (including while paused)"
                    )
                current.variants = validate_variants(variants)

            if name is not None:
                if not isinstance(name, str) or not name.strip():
                    raise InvalidConfigurationError("experiment name must be a non-empty string")
                current.name = name.strip()
            if metadata is not None:
                current.metadata = dict(metadata)

            try:
                self._storage.save(current)
            except StorageError:
                # Cache still holds the previous configuration.
                raise
            self._cache[experiment_id] = current.copy()
            return current.copy()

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
        """Assign a variant without storage writes, events, or simulation work."""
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
            current = self._require(experiment_id).copy()
            if current.status not in allowed:
                raise InvalidConfigurationError(
                    f"cannot move experiment '{experiment_id}' from "
                    f"{current.status.value} to {status.value}"
                )
            current.status = status
            try:
                self._storage.save(current)
            except StorageError:
                raise
            self._cache[experiment_id] = current.copy()
            return current.copy()

    def _require(self, experiment_id: str) -> Experiment:
        experiment = self._cache.get(experiment_id)
        if experiment is None:
            raise ExperimentNotFoundError(f"experiment not found: {experiment_id}")
        return experiment
