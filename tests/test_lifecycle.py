"""Experiment lifecycle and SDK behavior tests."""

from __future__ import annotations

import pytest

from abtest import (
    ABTestClient,
    ExperimentNotFoundError,
    ExperimentNotRunningError,
    ExperimentStatus,
    InvalidConfigurationError,
)


def _client(tmp_path):
    return ABTestClient(storage_dir=tmp_path)


def test_create_retrieve_and_update(tmp_path):
    client = _client(tmp_path)
    created = client.create_experiment(
        "pricing",
        name="Pricing Test",
        variants=[
            {"name": "control", "weight": 50},
            {"name": "treatment", "weight": 50},
        ],
        metadata={"owner": "growth"},
    )
    assert created.status == ExperimentStatus.DRAFT
    assert created.metadata["owner"] == "growth"

    fetched = client.get_experiment("pricing")
    assert fetched.name == "Pricing Test"
    assert len(fetched.variants) == 2

    updated = client.update_experiment(
        "pricing",
        name="Pricing Test v2",
        variants=[
            {"name": "A", "weight": 70},
            {"name": "B", "weight": 30},
        ],
    )
    assert updated.name == "Pricing Test v2"
    assert updated.variants[0].weight == 70


def test_start_pause_complete(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "cta",
        name="CTA",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )

    running = client.start_experiment("cta")
    assert running.status == ExperimentStatus.RUNNING

    paused = client.pause_experiment("cta")
    assert paused.status == ExperimentStatus.PAUSED

    client.start_experiment("cta")
    completed = client.complete_experiment("cta")
    assert completed.status == ExperimentStatus.COMPLETED

    with pytest.raises(InvalidConfigurationError):
        client.start_experiment("cta")


def test_assignment_requires_running_status(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "cta",
        name="CTA",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )

    with pytest.raises(ExperimentNotRunningError):
        client.get_variant("cta", "user-1")

    client.start_experiment("cta")
    assert client.get_variant("cta", "user-1") in {"A", "B"}

    client.pause_experiment("cta")
    with pytest.raises(ExperimentNotRunningError):
        client.get_variant("cta", "user-1")


def test_missing_experiment(tmp_path):
    client = _client(tmp_path)
    with pytest.raises(ExperimentNotFoundError):
        client.get_experiment("missing")
    with pytest.raises(ExperimentNotFoundError):
        client.get_variant("missing", "user-1")


def test_persists_across_client_restarts(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "persist",
        name="Persist",
        variants=[{"name": "A", "weight": 60}, {"name": "B", "weight": 40}],
    )
    client.start_experiment("persist")
    variant = client.get_variant("persist", "stable-user")

    restarted = _client(tmp_path)
    assert restarted.get_experiment("persist").status == ExperimentStatus.RUNNING
    assert restarted.get_variant("persist", "stable-user") == variant
