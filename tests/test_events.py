"""Exposure / conversion tracking and attribution tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import pytest

from abtest import ABTestClient, InvalidConfigurationError, StorageError


def _client(tmp_path):
    return ABTestClient(
        storage_dir=tmp_path / "config",
        events_db=tmp_path / "events.sqlite3",
    )


def test_exposure_and_conversion_happy_path(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "lesson",
        name="Lesson start",
        variants=[{"name": "control", "weight": 1}, {"name": "treatment", "weight": 1}],
    )
    client.start_experiment("lesson")

    t0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    client.record_exposure(
        "lesson", "u1", "control", event_id="exp-1", timestamp=t0
    )
    client.record_conversion(
        "lesson",
        "u1",
        "lesson_start",
        event_id="conv-1",
        timestamp=t0 + timedelta(days=2),
    )

    report = client.get_metric_report(
        "lesson",
        "lesson_start",
        window_days=7,
        as_of=t0 + timedelta(days=8),
    )
    control = next(v for v in report.variants if v.variant == "control")
    assert control.exposed_users == 1
    assert control.eligible_users == 1
    assert control.converted_users == 1
    assert control.pending_users == 0


def test_event_id_retries_are_idempotent(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "idem",
        name="Idem",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    t0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
    client.record_exposure("idem", "u1", "A", event_id="same", timestamp=t0)
    client.record_exposure("idem", "u1", "A", event_id="same", timestamp=t0)

    with pytest.raises(StorageError):
        client.record_exposure(
            "idem", "u1", "B", event_id="same", timestamp=t0
        )


def test_conversion_before_exposure_or_outside_window(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "win",
        name="Window",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    t0 = datetime(2024, 1, 10, tzinfo=timezone.utc)
    client.record_exposure("win", "u1", "A", event_id="e1", timestamp=t0)
    # Before exposure
    client.record_conversion(
        "win", "u1", "signup", event_id="c0", timestamp=t0 - timedelta(hours=1)
    )
    # Outside window
    client.record_conversion(
        "win", "u1", "signup", event_id="c1", timestamp=t0 + timedelta(days=10)
    )

    report = client.get_metric_report(
        "win", "signup", window_days=7, as_of=t0 + timedelta(days=20)
    )
    arm = next(v for v in report.variants if v.variant == "A")
    assert arm.eligible_users == 1
    assert arm.converted_users == 0


def test_incomplete_windows_are_pending(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "pending",
        name="Pending",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    t0 = datetime(2024, 6, 1, tzinfo=timezone.utc)
    client.record_exposure("pending", "u1", "A", event_id="e1", timestamp=t0)
    report = client.get_metric_report(
        "pending", "purchase", window_days=7, as_of=t0 + timedelta(days=3)
    )
    arm = next(v for v in report.variants if v.variant == "A")
    assert arm.exposed_users == 1
    assert arm.pending_users == 1
    assert arm.eligible_users == 0
    assert arm.converted_users == 0


def test_conversion_after_experiment_stopped_still_counts(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "stop",
        name="Stop",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    client.start_experiment("stop")
    t0 = datetime(2024, 3, 1, tzinfo=timezone.utc)
    client.record_exposure("stop", "u1", "B", event_id="e1", timestamp=t0)
    client.complete_experiment("stop")
    client.record_conversion(
        "stop", "u1", "goal", event_id="c1", timestamp=t0 + timedelta(days=3)
    )
    report = client.get_metric_report(
        "stop", "goal", window_days=7, as_of=t0 + timedelta(days=10)
    )
    arm = next(v for v in report.variants if v.variant == "B")
    assert arm.converted_users == 1


def test_conflicting_exposures_flagged(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "conflict",
        name="Conflict",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    t0 = datetime(2024, 4, 1, tzinfo=timezone.utc)
    client.record_exposure("conflict", "u1", "A", event_id="e1", timestamp=t0)
    client.record_exposure(
        "conflict", "u1", "B", event_id="e2", timestamp=t0 + timedelta(minutes=1)
    )
    report = client.get_metric_report(
        "conflict", "goal", window_days=7, as_of=t0 + timedelta(days=10)
    )
    assert report.conflict_user_ids == ["u1"]
    arm = next(v for v in report.variants if v.variant == "A")
    assert arm.conflict_users == 1
    assert arm.exposed_users == 1


def test_concurrent_event_writes(tmp_path):
    client = _client(tmp_path)
    client.create_experiment(
        "conc",
        name="Conc",
        variants=[{"name": "A", "weight": 1}, {"name": "B", "weight": 1}],
    )
    t0 = datetime(2024, 5, 1, tzinfo=timezone.utc)

    def write(i: int) -> None:
        client.record_exposure(
            "conc",
            f"u-{i}",
            "A" if i % 2 == 0 else "B",
            event_id=f"e-{i}",
            timestamp=t0 + timedelta(seconds=i),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(write, i) for i in range(200)]
        for future in as_completed(futures):
            future.result()

    report = client.get_metric_report(
        "conc", "goal", window_days=1, as_of=t0 + timedelta(days=2)
    )
    assert sum(v.exposed_users for v in report.variants) == 200


def test_events_require_configured_store(tmp_path):
    # Construct with explicit storage and no events_db.
    from abtest.storage.filesystem import FilesystemStorage

    client = ABTestClient(storage=FilesystemStorage(tmp_path))
    with pytest.raises(InvalidConfigurationError):
        client.record_exposure("x", "u", "A", event_id="e1")
