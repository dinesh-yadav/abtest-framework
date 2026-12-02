"""Simple Python SDK for managing and assigning A/B experiments."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from abtest.engine import ExperimentEngine
from abtest.events import (
    ConversionEvent,
    ExposureEvent,
    MetricReport,
    build_metric_report,
    utc_now,
)
from abtest.exceptions import InvalidConfigurationError
from abtest.models import Experiment, Variant
from abtest.storage.base import StorageBackend
from abtest.storage.filesystem import FilesystemStorage
from abtest.storage.sqlite_events import SqliteEventStore


class ABTestClient:
    """High-level API around the experiment engine and optional event store.

    Experiment configuration uses JSON files. Exposure/conversion events use a
    separate local SQLite database so assignment config and event logs can evolve
    independently.
    """

    def __init__(
        self,
        storage: StorageBackend | None = None,
        storage_dir: str | os.PathLike[str] | None = None,
        events_db: str | os.PathLike[str] | None = None,
        event_store: SqliteEventStore | None = None,
    ) -> None:
        if storage is not None and storage_dir is not None:
            raise ValueError("pass either storage or storage_dir, not both")
        if event_store is not None and events_db is not None:
            raise ValueError("pass either event_store or events_db, not both")

        self._default_events_db: Path | None = None
        if storage is None:
            root = Path(storage_dir) if storage_dir is not None else Path.cwd() / ".abtest_data"
            storage = FilesystemStorage(root)
            if events_db is None and event_store is None:
                self._default_events_db = root / "events.sqlite3"
        self._engine = ExperimentEngine(storage)

        self._event_store: SqliteEventStore | None
        self._events_db_path: Path | None = None
        if event_store is not None:
            self._event_store = event_store
        elif events_db is not None:
            self._events_db_path = Path(events_db)
            self._event_store = None  # opened lazily on first event API use
        else:
            self._event_store = None
            self._events_db_path = self._default_events_db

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

    def record_exposure(
        self,
        experiment_id: str,
        user_id: str,
        variant: str,
        *,
        event_id: str,
        timestamp: datetime | None = None,
    ) -> None:
        """Record that the assigned variant was actually shown to the user.

        Pass the variant the application served. Logging does not recompute
        assignment, so lifecycle changes after serve cannot rewrite history.
        """
        store = self._require_event_store()
        if not user_id:
            raise InvalidConfigurationError("user_id must be a non-empty string")
        if not variant:
            raise InvalidConfigurationError("variant must be a non-empty string")
        store.record_exposure(
            ExposureEvent(
                event_id=event_id,
                experiment_id=experiment_id,
                user_id=user_id,
                variant=variant,
                timestamp=timestamp or utc_now(),
            )
        )

    def record_conversion(
        self,
        experiment_id: str,
        user_id: str,
        event_name: str,
        *,
        event_id: str,
        timestamp: datetime | None = None,
    ) -> None:
        """Record a named conversion event for a user."""
        store = self._require_event_store()
        if not user_id:
            raise InvalidConfigurationError("user_id must be a non-empty string")
        if not event_name:
            raise InvalidConfigurationError("event_name must be a non-empty string")
        store.record_conversion(
            ConversionEvent(
                event_id=event_id,
                experiment_id=experiment_id,
                user_id=user_id,
                event_name=event_name,
                timestamp=timestamp or utc_now(),
            )
        )

    def get_metric_report(
        self,
        experiment_id: str,
        event_name: str,
        *,
        window: timedelta | None = None,
        window_days: float = 7.0,
        as_of: datetime | None = None,
    ) -> MetricReport:
        """Summarize unique exposures and attributed conversions per variant."""
        store = self._require_event_store()
        attribution_window = window if window is not None else timedelta(days=window_days)
        experiment = self._engine.get_experiment(experiment_id)
        return build_metric_report(
            experiment_id=experiment_id,
            event_name=event_name,
            window=attribution_window,
            as_of=as_of or utc_now(),
            exposures=store.list_exposures(experiment_id),
            conversions=store.list_conversions(experiment_id, event_name=event_name),
            known_variants=[variant.name for variant in experiment.variants],
        )

    def close(self) -> None:
        """Close any open SQLite event connection."""
        if self._event_store is not None:
            self._event_store.close()
            self._event_store = None

    def _require_event_store(self) -> SqliteEventStore:
        if self._event_store is not None:
            return self._event_store
        if self._events_db_path is None:
            raise InvalidConfigurationError(
                "event store is not configured; pass events_db=... when constructing ABTestClient"
            )
        self._event_store = SqliteEventStore(self._events_db_path)
        return self._event_store
