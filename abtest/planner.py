"""Seeded Monte Carlo sample-size planner for two-arm binary experiments.

Assumptions of the fixed-horizon test used inside each simulation
---------------------------------------------------------------
* Two independent binomial arms (control / treatment).
* Fixed sample sizes decided before looking at outcomes.
* Two-sided pooled two-proportion z-test at significance level ``alpha``.
* Null: equal conversion probabilities. Alternative in power sims: treatment
  rate equals baseline + lift (in absolute percentage points / 100).
* Sparse / degenerate samples (zero total conversions, zero non-conversions,
  or zero standard error) are treated as non-significant (do not reject).

Sample sizes refer to exposed users with completed observation windows.
Power estimates depend on the assumed baseline, lift, and allocation.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence


def _norm_ppf(p: float) -> float:
    """Approximate inverse CDF of the standard normal (Acklam's rational approx)."""
    if not 0.0 < p < 1.0:
        raise ValueError("probability must be in (0, 1)")

    a = [
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614736e01,
        2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    ]

    plow = 0.02425
    phigh = 1 - plow
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    q = p - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5])
        * q
        / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    )


def two_proportion_z_test_rejects(
    successes_a: int,
    n_a: int,
    successes_b: int,
    n_b: int,
    alpha: float,
) -> bool:
    """Return True if the two-sided pooled z-test rejects equal rates."""
    if n_a <= 0 or n_b <= 0:
        return False
    if successes_a < 0 or successes_b < 0 or successes_a > n_a or successes_b > n_b:
        return False

    p_a = successes_a / n_a
    p_b = successes_b / n_b
    p_pool = (successes_a + successes_b) / (n_a + n_b)
    # Degenerate: no variation under the pooled estimate.
    if p_pool <= 0.0 or p_pool >= 1.0:
        return False
    se = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n_a + 1.0 / n_b))
    if se == 0.0 or not math.isfinite(se):
        return False
    z = (p_b - p_a) / se
    critical = _norm_ppf(1.0 - alpha / 2.0)
    return abs(z) > critical


def _split_sample(total: int, control_share: float) -> tuple[int, int]:
    if total < 0:
        raise ValueError("sample size must be non-negative")
    if not 0.0 < control_share < 1.0:
        raise ValueError("control_share must be in (0, 1)")
    n_control = int(round(total * control_share))
    n_treatment = total - n_control
    if n_control <= 0 or n_treatment <= 0:
        raise ValueError("allocation must leave at least one user in each arm")
    return n_control, n_treatment


def _binomial(rng: random.Random, n: int, p: float) -> int:
    """Draw Binomial(n, p) using the process RNG (seed-stable)."""
    if n <= 0:
        return 0
    if p <= 0.0:
        return 0
    if p >= 1.0:
        return n
    # Invert when p is large so the geometric waiting-time path stays short.
    if p > 0.5:
        return n - _binomial(rng, n, 1.0 - p)
    # Waiting-time method: number of failures before n successes inverted.
    # For general p, fall back to direct Bernoulli trials (exact, seed-stable).
    return sum(1 for _ in range(n) if rng.random() < p)


@dataclass(frozen=True)
class SampleSizeResult:
    total_sample_size: int
    control_n: int
    treatment_n: int
    estimated_power: float
    estimated_false_positive_rate: float
    power_monte_carlo_se: float
    fpr_monte_carlo_se: float


@dataclass(frozen=True)
class PlannerResult:
    baseline_rate: float
    lift_pp: float
    control_share: float
    alpha: float
    target_power: float
    simulations: int
    seed: int
    results: tuple[SampleSizeResult, ...]
    recommended_total: int | None

    def to_dict(self) -> dict:
        return {
            "baseline_rate": self.baseline_rate,
            "lift_pp": self.lift_pp,
            "control_share": self.control_share,
            "alpha": self.alpha,
            "target_power": self.target_power,
            "simulations": self.simulations,
            "seed": self.seed,
            "recommended_total": self.recommended_total,
            "results": [
                {
                    "total_sample_size": item.total_sample_size,
                    "control_n": item.control_n,
                    "treatment_n": item.treatment_n,
                    "estimated_power": item.estimated_power,
                    "estimated_false_positive_rate": item.estimated_false_positive_rate,
                    "power_monte_carlo_se": item.power_monte_carlo_se,
                    "fpr_monte_carlo_se": item.fpr_monte_carlo_se,
                }
                for item in self.results
            ],
        }


def plan_binary_experiment(
    *,
    baseline_rate: float,
    lift_pp: float,
    control_share: float = 0.5,
    candidate_totals: Sequence[int],
    alpha: float = 0.05,
    target_power: float = 0.8,
    simulations: int = 2000,
    seed: int = 0,
) -> PlannerResult:
    """Estimate power and false-positive rate for candidate total sample sizes.

    ``lift_pp`` is absolute percentage points (e.g. 1.5 means +1.5pp, so a 10%
    baseline becomes 11.5% under the alternative).
    """
    if not 0.0 < baseline_rate < 1.0:
        raise ValueError("baseline_rate must be in (0, 1)")
    treatment_rate = baseline_rate + (lift_pp / 100.0)
    if not 0.0 < treatment_rate < 1.0:
        raise ValueError("baseline_rate + lift_pp/100 must be in (0, 1)")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not 0.0 < target_power < 1.0:
        raise ValueError("target_power must be in (0, 1)")
    if simulations <= 0:
        raise ValueError("simulations must be positive")
    if not candidate_totals:
        raise ValueError("candidate_totals must not be empty")

    rng = random.Random(seed)
    ordered = sorted({int(n) for n in candidate_totals})
    results: list[SampleSizeResult] = []

    for total in ordered:
        n_c, n_t = _split_sample(total, control_share)
        alt_rejects = 0
        null_rejects = 0
        for _ in range(simulations):
            # Alternative: treatment improved by lift.
            x_c = _binomial(rng, n_c, baseline_rate)
            x_t = _binomial(rng, n_t, treatment_rate)
            if two_proportion_z_test_rejects(x_c, n_c, x_t, n_t, alpha):
                alt_rejects += 1

            # Null: equal rates at baseline.
            x_c0 = _binomial(rng, n_c, baseline_rate)
            x_t0 = _binomial(rng, n_t, baseline_rate)
            if two_proportion_z_test_rejects(x_c0, n_c, x_t0, n_t, alpha):
                null_rejects += 1

        power = alt_rejects / simulations
        fpr = null_rejects / simulations
        results.append(
            SampleSizeResult(
                total_sample_size=total,
                control_n=n_c,
                treatment_n=n_t,
                estimated_power=power,
                estimated_false_positive_rate=fpr,
                power_monte_carlo_se=math.sqrt(power * (1 - power) / simulations),
                fpr_monte_carlo_se=math.sqrt(fpr * (1 - fpr) / simulations),
            )
        )

    recommended = None
    for item in results:
        if item.estimated_power >= target_power:
            recommended = item.total_sample_size
            break

    return PlannerResult(
        baseline_rate=baseline_rate,
        lift_pp=lift_pp,
        control_share=control_share,
        alpha=alpha,
        target_power=target_power,
        simulations=simulations,
        seed=seed,
        results=tuple(results),
        recommended_total=recommended,
    )
