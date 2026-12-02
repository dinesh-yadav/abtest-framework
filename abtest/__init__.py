"""Lightweight high-performance A/B testing framework."""

from abtest.client import ABTestClient
from abtest.events import MetricReport, VariantMetricCounts
from abtest.exceptions import (
    ExperimentError,
    ExperimentNotFoundError,
    ExperimentNotRunningError,
    InvalidConfigurationError,
    StorageError,
)
from abtest.models import Experiment, ExperimentStatus, Variant
from abtest.planner import PlannerResult, SampleSizeResult, plan_binary_experiment

__all__ = [
    "ABTestClient",
    "Experiment",
    "ExperimentError",
    "ExperimentNotFoundError",
    "ExperimentNotRunningError",
    "ExperimentStatus",
    "InvalidConfigurationError",
    "MetricReport",
    "PlannerResult",
    "SampleSizeResult",
    "StorageError",
    "Variant",
    "VariantMetricCounts",
    "plan_binary_experiment",
]

__version__ = "0.2.0"
