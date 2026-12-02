"""Simple Python SDK for managing and assigning A/B experiments."""

from __future__ import annotations

import os
from pathlib import Path

from abtest.engine import ExperimentEngine
from abtest.models import Experiment, Variant
from abtest.storage.base import StorageBackend
from abtest.storage.filesystem import FilesystemStorage


class ABTestClient:
    """High-level API around the experiment engine.

    Example::

        client = ABTestClient(storage_dir="./experiments")
        client.create_experiment(
            "homepage_cta",
            name="Homepage CTA",
            variants=[
                {"name": "A", "weight": 50},
                {"name": "B", "weight": 30},
                {"name": "C", "weight": 20},
            ],
        )
        client.start_experiment("homepage_cta")
        variant = client.get_variant("homepage_cta", user_id="user-123")
    """

    def __init__(
        self,
        storage: StorageBackend | None = None,
        storage_dir: str | os.PathLike[str] | None = None,
    ) -> None:
        if storage is not None and storage_dir is not None:
            raise ValueError("pass either storage or storage_dir, not both")
        if storage is None:
            root = Path(storage_dir) if storage_dir is not None else Path.cwd() / ".abtest_data"
            storage = FilesystemStorage(root)
        self._engine = ExperimentEngine(storage)

    @property
    def engine(self) -> ExperimentEngine:
        return self._engine

    def create_experiment(
        self,
        experiment_id: str,
        name: str,
        variants: list[Variant] | list[dict],
        metadata: dict | None = None,
    ) -> Experiment:
        return self._engine.create_experiment(experiment_id, name, variants, metadata)

    def get_experiment(self, experiment_id: str) -> Experiment:
        return self._engine.get_experiment(experiment_id)

    def update_experiment(
        self,
        experiment_id: str,
        *,
        name: str | None = None,
        variants: list[Variant] | list[dict] | None = None,
        metadata: dict | None = None,
    ) -> Experiment:
        return self._engine.update_experiment(
            experiment_id,
            name=name,
            variants=variants,
            metadata=metadata,
        )

    def start_experiment(self, experiment_id: str) -> Experiment:
        return self._engine.start_experiment(experiment_id)

    def pause_experiment(self, experiment_id: str) -> Experiment:
        return self._engine.pause_experiment(experiment_id)

    def complete_experiment(self, experiment_id: str) -> Experiment:
        return self._engine.complete_experiment(experiment_id)

    def get_variant(self, experiment_id: str, user_id: str) -> str:
        return self._engine.get_variant(experiment_id, user_id)

    def list_experiments(self) -> list[Experiment]:
        return self._engine.list_experiments()

    def reload(self) -> None:
        self._engine.reload()
