"""Assignment integrity and failed-write behavior for v0.2."""

from __future__ import annotations

import math

import pytest

from abtest import ABTestClient, InvalidConfigurationError, StorageError
from abtest.hashing import assign_variant
from abtest.models import Experiment, ExperimentStatus, Variant
from abtest.storage.base import StorageBackend
from abtest.storage.filesystem import FilesystemStorage


class FlakyStorage(StorageBackend):
    """Filesystem storage that can fail on demand after N successful saves."""

    def __init__(self, root, fail_after: int) -> None:
        self._inner = FilesystemStorage(root)
        self._saves = 0
        self.fail_after = fail_after

    def save(self, experiment: Experiment) -> None:
        if self._saves >= self.fail_after:
            raise StorageError("simulated save failure")
        self._saves += 1
        self._inner.save(experiment)

    def load(self, experiment_id: str):
        return self._inner.load(experiment_id)

    def delete(self, experiment_id: str) -> bool:
        return self._inner.delete(experiment_id)

    def list_ids(self):
        return self._inner.list_ids()


def test_rejects_non_finite_weights(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(InvalidConfigurationError):
            client.create_experiment(
                "bad",
                name="Bad",
                variants=[{"name": "A", "weight": bad}, {"name": "B", "weight": 1}],
            )


def test_variants_frozen_after_start_including_paused(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment(
        "freeze",
        name="Freeze",
        variants=[{"name": "A", "weight": 50}, {"name": "B", "weight": 50}],
    )
    client.start_experiment("freeze")
    with pytest.raises(InvalidConfigurationError, match="frozen"):
        client.update_experiment(
            "freeze",
            variants=[{"name": "A", "weight": 70}, {"name": "B", "weight": 30}],
        )

    client.pause_experiment("freeze")
    with pytest.raises(InvalidConfigurationError, match="frozen"):
        client.update_experiment(
            "freeze",
            variants=[{"name": "A", "weight": 10}, {"name": "B", "weight": 90}],
        )

    # Name updates remain allowed while paused.
    updated = client.update_experiment("freeze", name="Freeze v2")
    assert updated.name == "Freeze v2"
    assert updated.variants[0].weight == 50


def test_failed_save_leaves_cache_intact(tmp_path):
    storage = FlakyStorage(tmp_path, fail_after=1)
    client = ABTestClient(storage=storage, events_db=tmp_path / "events.sqlite3")
    client.create_experiment(
        "stable",
        name="Stable",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    before = client.get_experiment("stable")
    with pytest.raises(StorageError):
        client.update_experiment("stable", name="Should Not Stick")
    after = client.get_experiment("stable")
    assert after.name == before.name == "Stable"


def test_get_variant_hash_compatibility(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    variants = [{"name": "A", "weight": 50}, {"name": "B", "weight": 30}, {"name": "C", "weight": 20}]
    client.create_experiment("compat", name="Compat", variants=variants)
    client.start_experiment("compat")
    expected = assign_variant(
        "compat",
        "user-99",
        [Variant("A", 50), Variant("B", 30), Variant("C", 20)],
    )
    assert client.get_variant("compat", "user-99") == expected


def test_legacy_status_strings_readable(tmp_path):
    storage = FilesystemStorage(tmp_path)
    storage.save(
        Experiment(
            id="legacy",
            name="Legacy",
            variants=[Variant("A", 1), Variant("B", 1)],
            status=ExperimentStatus.RUNNING,
        )
    )
    client = ABTestClient(storage_dir=tmp_path)
    assert client.get_experiment("legacy").status == ExperimentStatus.RUNNING
