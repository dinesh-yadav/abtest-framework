"""CLI for the Monte Carlo experiment planner."""

from __future__ import annotations

import argparse
import json
import sys

from abtest.planner import plan_binary_experiment


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="abtest-plan",
        description=(
            "Seeded Monte Carlo planner for two-arm binary A/B experiments. "
            "Sample sizes refer to exposed users with completed observation windows."
        ),
    )
    parser.add_argument("--baseline-rate", type=float, required=True, help="Control conversion rate in (0, 1)")
    parser.add_argument(
        "--lift-pp",
        type=float,
        required=True,
        help="Minimum detectable lift in absolute percentage points (e.g. 1.5)",
    )
    parser.add_argument(
        "--control-share",
        type=float,
        default=0.5,
        help="Share of traffic in control (default: 0.5 for a 50/50 split)",
    )
    parser.add_argument(
        "--candidates",
        type=int,
        nargs="+",
        required=True,
        help="Candidate total sample sizes to evaluate",
    )
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--target-power", type=float, default=0.8)
    parser.add_argument("--simulations", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = plan_binary_experiment(
        baseline_rate=args.baseline_rate,
        lift_pp=args.lift_pp,
        control_share=args.control_share,
        candidate_totals=args.candidates,
        alpha=args.alpha,
        target_power=args.target_power,
        simulations=args.simulations,
        seed=args.seed,
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
        return 0

    print("Monte Carlo binary experiment planner")
    print(
        f"  baseline={result.baseline_rate:.4f}  lift_pp={result.lift_pp}  "
        f"control_share={result.control_share:.2f}"
    )
    print(
        f"  alpha={result.alpha}  target_power={result.target_power}  "
        f"simulations={result.simulations}  seed={result.seed}"
    )
    print(
        "  test=two-sided pooled two-proportion z-test "
        "(fixed horizon; sparse/degenerate samples do not reject)"
    )
    print("  note=power depends on these assumptions; N = exposed users with closed windows")
    print()
    for item in result.results:
        print(
            f"  N={item.total_sample_size:<8d} "
            f"arms={item.control_n}/{item.treatment_n}  "
            f"power={item.estimated_power:.4f}+/-{item.power_monte_carlo_se:.4f}  "
            f"fpr={item.estimated_false_positive_rate:.4f}+/-{item.fpr_monte_carlo_se:.4f}"
        )
    if result.recommended_total is None:
        print("\nNo evaluated sample size met the power target.")
    else:
        print(f"\nSmallest evaluated N meeting power target: {result.recommended_total}")
    return 0


def main(argv: list[str] | None = None) -> None:
    raise SystemExit(run(argv))


if __name__ == "__main__":
    main()
