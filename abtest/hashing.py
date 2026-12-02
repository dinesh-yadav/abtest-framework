"""Deterministic user-to-variant assignment helpers."""

from __future__ import annotations

import hashlib
from typing import Sequence

from abtest.models import Variant

# Fixed hash space for stable bucket assignment across process restarts.
_HASH_SPACE = 1 << 32


def assignment_bucket(experiment_id: str, user_id: str) -> int:
    """Return a stable 32-bit bucket for (experiment_id, user_id)."""
    digest = hashlib.sha256(f"{experiment_id}:{user_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def assign_variant(experiment_id: str, user_id: str, variants: Sequence[Variant]) -> str:
    """Pick a variant name using weighted, deterministic hashing.

    Traffic weights are treated as relative shares. For example, weights
    50 / 30 / 20 behave the same as 5 / 3 / 2.
    """
    if not variants:
        raise ValueError("variants must not be empty")

    total_weight = sum(variant.weight for variant in variants)
    if total_weight <= 0:
        raise ValueError("total variant weight must be positive")

    bucket = assignment_bucket(experiment_id, user_id)
    # Map the bucket into [0, total_weight) with integer arithmetic.
    point = (bucket * total_weight) / _HASH_SPACE

    cumulative = 0.0
    for variant in variants:
        cumulative += variant.weight
        if point < cumulative:
            return variant.name

    # Floating-point edge: assign the last variant.
    return variants[-1].name
