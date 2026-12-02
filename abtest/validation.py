"""Experiment configuration validation."""

from __future__ import annotations

import math
from typing import Sequence

from abtest.exceptions import InvalidConfigurationError
from abtest.models import Variant


def validate_experiment_id(experiment_id: str) -> None:
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise InvalidConfigurationError("experiment id must be a non-empty string")
    if any(ch in experiment_id for ch in ("/", "\\", "\0")):
        raise InvalidConfigurationError("experiment id must not contain path separators")


def validate_variants(variants: Sequence[Variant] | Sequence[dict]) -> list[Variant]:
    if not variants:
        raise InvalidConfigurationError("at least one variant is required")

    normalized: list[Variant] = []
    seen: set[str] = set()
    for item in variants:
        if isinstance(item, Variant):
            variant = item
        elif isinstance(item, dict):
            if "name" not in item or "weight" not in item:
                raise InvalidConfigurationError("each variant requires name and weight")
            try:
                weight = float(item["weight"])
            except (TypeError, ValueError) as exc:
                raise InvalidConfigurationError(
                    f"variant weight must be a finite number: {item.get('name')}"
                ) from exc
            variant = Variant(name=str(item["name"]), weight=weight)
        else:
            raise InvalidConfigurationError("variants must be Variant instances or dicts")

        if not variant.name.strip():
            raise InvalidConfigurationError("variant name must be a non-empty string")
        if variant.name in seen:
            raise InvalidConfigurationError(f"duplicate variant name: {variant.name}")
        if not math.isfinite(variant.weight):
            raise InvalidConfigurationError(
                f"variant weight must be a finite number: {variant.name}"
            )
        if variant.weight < 0:
            raise InvalidConfigurationError(f"variant weight must be >= 0: {variant.name}")
        seen.add(variant.name)
        normalized.append(variant)

    total = sum(variant.weight for variant in normalized)
    if not math.isfinite(total) or total <= 0:
        raise InvalidConfigurationError("total variant weight must be a positive finite number")

    return normalized
