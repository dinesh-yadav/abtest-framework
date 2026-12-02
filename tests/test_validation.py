"""Validation and configuration error tests."""

from __future__ import annotations

import pytest

from abtest import ABTestClient, InvalidConfigurationError


def test_rejects_empty_variants(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    with pytest.raises(InvalidConfigurationError):
        client.create_experiment("exp", name="Exp", variants=[])


def test_rejects_duplicate_variant_names(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    with pytest.raises(InvalidConfigurationError):
        client.create_experiment(
            "exp",
            name="Exp",
            variants=[{"name": "A", "weight": 50}, {"name": "A", "weight": 50}],
        )


def test_rejects_zero_total_weight(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    with pytest.raises(InvalidConfigurationError):
        client.create_experiment(
            "exp",
            name="Exp",
            variants=[{"name": "A", "weight": 0}, {"name": "B", "weight": 0}],
        )


def test_rejects_invalid_experiment_id(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    with pytest.raises(InvalidConfigurationError):
        client.create_experiment(
            "bad/id",
            name="Exp",
            variants=[{"name": "A", "weight": 1}],
        )


def test_rejects_duplicate_experiment(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment("exp", name="Exp", variants=[{"name": "A", "weight": 1}])
    with pytest.raises(InvalidConfigurationError):
        client.create_experiment("exp", name="Again", variants=[{"name": "A", "weight": 1}])
