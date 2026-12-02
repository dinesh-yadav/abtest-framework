#!/usr/bin/env python
"""Release 2 end-to-end workflow: plan, assign, expose, convert, report."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from abtest import ABTestClient, plan_binary_experiment


def main() -> None:
    print("=== 1) Monte Carlo planning (before launch) ===")
    print(
        "Assumptions: baseline=10%, MDE=+1.5pp, alpha=0.05, target power=0.8.\n"
        "Sample sizes are exposed users with completed observation windows.\n"
        "Compare 50/50 vs 70/30 allocation.\n"
    )
    candidates = [8000, 15000, 25000, 40000]
    for label, control_share in (("50/50", 0.5), ("70/30", 0.7)):
        plan = plan_binary_experiment(
            baseline_rate=0.10,
            lift_pp=1.5,
            control_share=control_share,
            candidate_totals=candidates,
            alpha=0.05,
            target_power=0.8,
            simulations=500,
            seed=42,
        )
        print(f"{label}: recommended_total={plan.recommended_total}")
        for item in plan.results:
            print(
                f"  N={item.total_sample_size} "
                f"power={item.estimated_power:.3f} "
                f"fpr={item.estimated_false_positive_rate:.3f}"
            )
        print()

    print("=== 2) Assign + record exposures/conversions ===")
    root = Path(__file__).resolve().parent / ".example_data_r2"
    client = ABTestClient(storage_dir=root, events_db=root / "events.sqlite3")

    experiment_id = "onboarding_v2"
    existing = {exp.id for exp in client.list_experiments()}
    if experiment_id not in existing:
        client.create_experiment(
            experiment_id,
            name="Onboarding CTA",
            variants=[
                {"name": "control", "weight": 50},
                {"name": "treatment", "weight": 50},
            ],
        )
        client.start_experiment(experiment_id)

    t0 = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
    for i in range(40):
        user = f"user-{i}"
        variant = client.get_variant(experiment_id, user)
        client.record_exposure(
            experiment_id,
            user,
            variant,
            event_id=f"exp-{user}",
            timestamp=t0 + timedelta(minutes=i),
        )
        # Deterministic faux conversions for the demo.
        if i % 4 == 0:
            client.record_conversion(
                experiment_id,
                user,
                "lesson_start",
                event_id=f"conv-{user}",
                timestamp=t0 + timedelta(days=1, minutes=i),
            )

    print("=== 3) Metric report after attribution windows close ===")
    report = client.get_metric_report(
        experiment_id,
        "lesson_start",
        window_days=7,
        as_of=t0 + timedelta(days=10),
    )
    for arm in report.variants:
        print(
            f"  {arm.variant}: exposed={arm.exposed_users} "
            f"eligible={arm.eligible_users} converted={arm.converted_users} "
            f"pending={arm.pending_users} conflicts={arm.conflict_users}"
        )
    if report.conflict_user_ids:
        print("  conflict users:", report.conflict_user_ids)


if __name__ == "__main__":
    main()
