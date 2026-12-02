"""Deterministic assignment and traffic distribution tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter

import pytest

from abtest import ABTestClient
from abtest.hashing import assign_variant, assignment_bucket
from abtest.models import Variant
from abtest.storage.filesystem import FilesystemStorage


def test_hash_bucket_is_stable():
    assert assignment_bucket("exp", "user-1") == assignment_bucket("exp", "user-1")
    assert assignment_bucket("exp", "user-1") != assignment_bucket("exp", "user-2")


def test_assign_variant_respects_weights_deterministically():
    variants = [
        Variant("A", 50),
        Variant("B", 30),
        Variant("C", 20),
    ]
    first = assign_variant("exp", "user-42", variants)
    for _ in range(100):
        assert assign_variant("exp", "user-42", variants) == first


def test_deterministic_across_repeated_calls_and_restarts(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment(
        "homepage",
        name="Homepage",
        variants=[
            {"name": "A", "weight": 50},
            {"name": "B", "weight": 30},
            {"name": "C", "weight": 20},
        ],
    )
    client.start_experiment("homepage")

    users = [f"user-{i}" for i in range(500)]
    first_pass = {user: client.get_variant("homepage", user) for user in users}
    second_pass = {user: client.get_variant("homepage", user) for user in users}
    assert first_pass == second_pass

    restarted = ABTestClient(storage_dir=tmp_path)
    third_pass = {user: restarted.get_variant("homepage", user) for user in users}
    assert first_pass == third_pass


def test_traffic_distribution_100k_users(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment(
        "dist",
        name="Distribution",
        variants=[
            {"name": "A", "weight": 50},
            {"name": "B", "weight": 30},
            {"name": "C", "weight": 20},
        ],
    )
    client.start_experiment("dist")

    counts = Counter(client.get_variant("dist", f"user-{i}") for i in range(100_000))
    total = sum(counts.values())
    shares = {name: counts[name] / total for name in ("A", "B", "C")}

    assert abs(shares["A"] - 0.50) < 0.02
    assert abs(shares["B"] - 0.30) < 0.02
    assert abs(shares["C"] - 0.20) < 0.02


def test_concurrent_assignments(tmp_path):
    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment(
        "conc",
        name="Concurrent",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    client.start_experiment("conc")

    def work(user_id: str) -> tuple[str, str]:
        return user_id, client.get_variant("conc", user_id)

    users = [f"u-{i}" for i in range(2000)]
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(work, user) for user in users]
        for future in as_completed(futures):
            user_id, variant = future.result()
            results[user_id] = variant

    # Same users again must match previous concurrent results.
    for user_id, variant in results.items():
        assert client.get_variant("conc", user_id) == variant


def test_cached_assignment_avoids_filesystem(tmp_path):
    storage = FilesystemStorage(tmp_path)
    client = ABTestClient(storage=storage)
    client.create_experiment(
        "cache",
        name="Cache",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    client.start_experiment("cache")

    original_load = storage.load
    calls = {"count": 0}

    def counting_load(experiment_id: str):
        calls["count"] += 1
        return original_load(experiment_id)

    storage.load = counting_load  # type: ignore[method-assign]

    for i in range(1000):
        client.get_variant("cache", f"user-{i}")

    assert calls["count"] == 0


def test_storage_failure_on_corrupt_file(tmp_path):
    from abtest.exceptions import StorageError

    client = ABTestClient(storage_dir=tmp_path)
    client.create_experiment(
        "bad",
        name="Bad",
        variants=[{"name": "A", "weight": 1}],
    )
    path = tmp_path / "bad.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(StorageError):
        ABTestClient(storage_dir=tmp_path)
