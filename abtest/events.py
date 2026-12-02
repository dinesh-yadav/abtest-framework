"""Exposure and conversion event models plus metric reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class ExposureEvent:
    event_id: str
    experiment_id: str
    user_id: str
    variant: str
    timestamp: datetime

    def to_row(self) -> dict[str, Any]:
        ts = ensure_utc(self.timestamp)
        return {
            "event_id": self.event_id,
            "experiment_id": self.experiment_id,
            "user_id": self.user_id,
            "variant": self.variant,
            "timestamp_utc": ts.isoformat(),
        }


@dataclass(frozen=True)
class ConversionEvent:
    event_id: str
    experiment_id: str
    user_id: str
    event_name: str
    timestamp: datetime

    def to_row(self) -> dict[str, Any]:
        ts = ensure_utc(self.timestamp)
        return {
            "event_id": self.event_id,
            "experiment_id": self.experiment_id,
            "user_id": self.user_id,
            "event_name": self.event_name,
            "timestamp_utc": ts.isoformat(),
        }


@dataclass
class VariantMetricCounts:
    variant: str
    exposed_users: int = 0
    eligible_users: int = 0
    converted_users: int = 0
    pending_users: int = 0
    conflict_users: int = 0


@dataclass
class MetricReport:
    """Per-variant binary metric summary after attribution.

    ``eligible_users`` are unique exposed users whose attribution window has
    closed by ``as_of``. ``pending_users`` still have an open window and must
    not be treated as non-conversions. ``converted_users`` are counted only
    among eligible users, at most once per user for the selected event name.
    """

    experiment_id: str
    event_name: str
    window: timedelta
    as_of: datetime
    variants: list[VariantMetricCounts] = field(default_factory=list)
    conflict_user_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "event_name": self.event_name,
            "window_seconds": self.window.total_seconds(),
            "as_of": ensure_utc(self.as_of).isoformat(),
            "conflict_user_ids": list(self.conflict_user_ids),
            "variants": [
                {
                    "variant": item.variant,
                    "exposed_users": item.exposed_users,
                    "eligible_users": item.eligible_users,
                    "converted_users": item.converted_users,
                    "pending_users": item.pending_users,
                    "conflict_users": item.conflict_users,
                }
                for item in self.variants
            ],
        }


def build_metric_report(
    *,
    experiment_id: str,
    event_name: str,
    window: timedelta,
    as_of: datetime,
    exposures: list[ExposureEvent],
    conversions: list[ConversionEvent],
    known_variants: list[str] | None = None,
) -> MetricReport:
    """Attribute one binary conversion per exposed user within the window."""
    as_of = ensure_utc(as_of)
    if window.total_seconds() < 0:
        raise ValueError("attribution window must be non-negative")

    by_user: dict[str, list[ExposureEvent]] = {}
    for exposure in exposures:
        if exposure.experiment_id != experiment_id:
            continue
        by_user.setdefault(exposure.user_id, []).append(exposure)

    conversions_by_user: dict[str, list[ConversionEvent]] = {}
    for conversion in conversions:
        if conversion.experiment_id != experiment_id:
            continue
        if conversion.event_name != event_name:
            continue
        conversions_by_user.setdefault(conversion.user_id, []).append(conversion)

    conflict_users: set[str] = set()
    counts: dict[str, VariantMetricCounts] = {}
    if known_variants:
        for name in known_variants:
            counts[name] = VariantMetricCounts(variant=name)

    for user_id, user_exposures in by_user.items():
        ordered = sorted(user_exposures, key=lambda item: ensure_utc(item.timestamp))
        first = ordered[0]
        variants_seen = {item.variant for item in ordered}
        has_conflict = len(variants_seen) > 1
        if has_conflict:
            conflict_users.add(user_id)

        variant = first.variant
        bucket = counts.setdefault(variant, VariantMetricCounts(variant=variant))
        bucket.exposed_users += 1
        if has_conflict:
            bucket.conflict_users += 1

        first_ts = ensure_utc(first.timestamp)
        window_end = first_ts + window
        if window_end > as_of:
            bucket.pending_users += 1
            continue

        bucket.eligible_users += 1
        user_conversions = sorted(
            conversions_by_user.get(user_id, []),
            key=lambda item: ensure_utc(item.timestamp),
        )
        for conversion in user_conversions:
            ts = ensure_utc(conversion.timestamp)
            if first_ts <= ts <= window_end:
                bucket.converted_users += 1
                break

    ordered_variants = list(known_variants) if known_variants else sorted(counts)
    for name in ordered_variants:
        counts.setdefault(name, VariantMetricCounts(variant=name))

    return MetricReport(
        experiment_id=experiment_id,
        event_name=event_name,
        window=window,
        as_of=as_of,
        variants=[counts[name] for name in ordered_variants],
        conflict_user_ids=sorted(conflict_users),
    )
