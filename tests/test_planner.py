"""Monte Carlo planner reproducibility and calibration tests."""

from __future__ import annotations

from abtest.planner import plan_binary_experiment, two_proportion_z_test_rejects


def test_degenerate_samples_do_not_reject():
    assert two_proportion_z_test_rejects(0, 10, 0, 10, 0.05) is False
    assert two_proportion_z_test_rejects(10, 10, 10, 10, 0.05) is False
    assert two_proportion_z_test_rejects(0, 0, 0, 10, 0.05) is False


def test_planner_is_seed_reproducible():
    kwargs = dict(
        baseline_rate=0.10,
        lift_pp=1.5,
        control_share=0.5,
        candidate_totals=[800, 1200],
        alpha=0.05,
        target_power=0.8,
        simulations=300,
        seed=123,
    )
    first = plan_binary_experiment(**kwargs)
    second = plan_binary_experiment(**kwargs)
    assert first.to_dict() == second.to_dict()


def test_null_calibration_near_alpha():
    result = plan_binary_experiment(
        baseline_rate=0.10,
        lift_pp=1.5,
        control_share=0.5,
        candidate_totals=[2000],
        alpha=0.05,
        target_power=0.8,
        simulations=1500,
        seed=7,
    )
    item = result.results[0]
    # Allow Monte Carlo error: roughly alpha ± 3 SE, with SE ~ sqrt(0.05*0.95/1500)≈0.0056
    assert abs(item.estimated_false_positive_rate - 0.05) < 0.025


def test_power_increases_with_sample_size():
    result = plan_binary_experiment(
        baseline_rate=0.10,
        lift_pp=1.5,
        control_share=0.5,
        candidate_totals=[1000, 8000],
        alpha=0.05,
        target_power=0.8,
        simulations=800,
        seed=21,
    )
    small, large = result.results
    assert large.estimated_power + 0.02 >= small.estimated_power


def test_recommends_smallest_qualifying_or_none():
    result = plan_binary_experiment(
        baseline_rate=0.10,
        lift_pp=1.5,
        control_share=0.5,
        candidate_totals=[200, 400],
        alpha=0.05,
        target_power=0.99,
        simulations=200,
        seed=3,
    )
    assert result.recommended_total is None
