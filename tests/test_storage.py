"""Filesystem storage behavior tests."""

from __future__ import annotations

import pytest

from abtest.exceptions import StorageError
from abtest.models import Experiment, ExperimentStatus, Variant
from abtest.storage.filesystem import FilesystemStorage


def test_atomic_save_roundtrip(tmp_path):
    storage = FilesystemStorage(tmp_path)
    experiment = Experiment(
        id="save-me",
        name="Save Me",
        variants=[Variant("A", 1), Variant("B", 1)],
        status=ExperimentStatus.DRAFT,
    )
    storage.save(experiment)
    loaded = storage.load("save-me")
    assert loaded is not None
    assert loaded.to_dict() == experiment.to_dict()
    assert (tmp_path / "save-me.json").exists()


def test_delete_and_missing(tmp_path):
    storage = FilesystemStorage(tmp_path)
    storage.save(
        Experiment(
            id="temp",
            name="Temp",
            variants=[Variant("A", 1)],
        )
    )
    assert storage.delete("temp") is True
    assert storage.load("temp") is None
    assert storage.delete("temp") is False


def test_corrupt_json_raises(tmp_path):
    storage = FilesystemStorage(tmp_path)
    (tmp_path / "broken.json").write_text("{not-json", encoding="utf-8")
    with pytest.raises(StorageError):
        list(storage.list_ids())
