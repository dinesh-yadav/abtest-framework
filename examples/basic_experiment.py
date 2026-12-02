#!/usr/bin/env python
"""Complete A/B experiment example using the Python SDK."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from abtest import ABTestClient


def main() -> None:
    data_dir = Path(__file__).resolve().parent / ".example_data"
    client = ABTestClient(storage_dir=data_dir)

    experiment_id = "homepage_cta"
    existing = {exp.id for exp in client.list_experiments()}
    if experiment_id not in existing:
        client.create_experiment(
            experiment_id,
            name="Homepage CTA",
            variants=[
                {"name": "A", "weight": 50},
                {"name": "B", "weight": 30},
                {"name": "C", "weight": 20},
            ],
            metadata={"surface": "homepage"},
        )

    experiment = client.get_experiment(experiment_id)
    if experiment.status.value != "running":
        if experiment.status.value == "draft":
            client.start_experiment(experiment_id)
        elif experiment.status.value == "paused":
            client.start_experiment(experiment_id)

    users = [f"visitor-{i}" for i in range(20)]
    assignments = {user: client.get_variant(experiment_id, user) for user in users}

    print("Experiment:", client.get_experiment(experiment_id).name)
    print("Sample assignments:")
    for user, variant in assignments.items():
        print(f"  {user} -> {variant}")

    # Determinism check
    assert all(
        client.get_variant(experiment_id, user) == variant
        for user, variant in assignments.items()
    )

    # Larger sample for rough traffic share
    counts = Counter(client.get_variant(experiment_id, f"bulk-{i}") for i in range(10_000))
    print("Traffic share over 10,000 users:", dict(counts))


if __name__ == "__main__":
    main()
