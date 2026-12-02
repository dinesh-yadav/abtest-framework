# abtest-framework

Lightweight, high-performance A/B testing framework for Python.

**v0.2.0** supports an end-to-end local workflow:

1. Estimate traffic needed to detect a meaningful lift (Monte Carlo planner)
2. Assign users with the deterministic engine and record exposures/conversions
3. After attribution windows close, retrieve per-variant counts for analysis

Runtime dependencies: **Python standard library only**.

## Features

- Experiment lifecycle: create, retrieve, update, start, pause, complete
- Deterministic assignment via SHA-256 hashing (stable across restarts)
- Variant names/order/weights freeze after an experiment first starts
- Pluggable JSON filesystem config storage with in-memory cache
- SQLite exposure/conversion event store (separate from config files)
- Seeded Monte Carlo sample-size planner + `abtest-plan` CLI
- Optional standalone HTML/JS helper under `ui/` (separate from the engine)

## Install

```bash
python -m pip install -e ".[dev]"
```

## Quick start

```python
from datetime import datetime, timedelta, timezone
from abtest import ABTestClient

client = ABTestClient(storage_dir="./.abtest_data")  # also creates events.sqlite3

client.create_experiment(
    "homepage_cta",
    name="Homepage CTA",
    variants=[
        {"name": "A", "weight": 50},
        {"name": "B", "weight": 50},
    ],
)
client.start_experiment("homepage_cta")

user_id = "user-123"
variant = client.get_variant("homepage_cta", user_id)

# Record what was actually shown (do not recompute later).
client.record_exposure(
    "homepage_cta",
    user_id,
    variant,
    event_id="exp-user-123",
)
client.record_conversion(
    "homepage_cta",
    user_id,
    "lesson_start",
    event_id="conv-user-123",
)

report = client.get_metric_report(
    "homepage_cta",
    "lesson_start",
    window_days=7,
    as_of=datetime.now(timezone.utc) + timedelta(days=8),
)
print(report.to_dict())
```

When an experiment is not `running`, `get_variant(...)` raises
`ExperimentNotRunningError`. Event recording is independent of assignment
status so late conversions inside the attribution window still count.

## Monte Carlo planner

```python
from abtest import plan_binary_experiment

plan = plan_binary_experiment(
    baseline_rate=0.10,
    lift_pp=1.5,
    control_share=0.5,
    candidate_totals=[10000, 15000, 20000, 30000],
    alpha=0.05,
    target_power=0.8,
    simulations=2000,
    seed=42,
)
print(plan.recommended_total)
```

CLI:

```bash
abtest-plan --baseline-rate 0.10 --lift-pp 1.5 --control-share 0.5 \
  --candidates 10000 15000 20000 30000 --simulations 2000 --seed 42

abtest-plan --baseline-rate 0.10 --lift-pp 1.5 --control-share 0.7 \
  --candidates 10000 15000 20000 30000 --simulations 2000 --seed 42
```

The planner uses a **two-sided pooled two-proportion z-test** at fixed horizon.
Sparse/degenerate samples (no variance under the pooled estimate) do not reject.
Power and false-positive estimates depend on the assumed baseline, lift, and
allocation. Reported sample sizes are **exposed users with completed windows**.

## Local storage model

| Concern | Backend | Default location |
|---|---|---|
| Experiment config | JSON files | `storage_dir/*.json` |
| Exposures / conversions | SQLite | `storage_dir/events.sqlite3` |

Config and events are intentionally separate. Assignment (`get_variant`) never
writes storage, records events, or runs simulations.

### Assignment integrity (v0.2)

- Valid existing configurations keep the same `get_variant` hash mapping
- After first start, variant names/order/weights are frozen (including paused)
- Non-finite weights/totals are rejected
- Failed saves leave the active in-memory configuration unchanged
- Legacy v0.1.0 status strings (`draft` / `running` / `paused` / `completed`) remain readable

### Attribution rules

- One binary metric per report (selected `event_name`)
- Each user counted once; first exposure starts the window
- At most one conversion per exposed user inside the window
- Pending windows are reported separately (not silent non-conversions)
- Conflicting exposure variants are preserved and flagged

## Examples

```bash
python examples/basic_experiment.py
python examples/release2_workflow.py
```

## Architecture

```
abtest/
  client.py              # public SDK
  engine.py              # lifecycle + cached assignment
  hashing.py             # deterministic weighted assignment
  events.py              # exposure/conversion models + reporting
  planner.py             # Monte Carlo sample-size planner
  cli_plan.py            # abtest-plan CLI
  models.py / validation.py
  storage/
    filesystem.py        # atomic JSON config backend
    sqlite_events.py     # SQLite event backend
```

## Testing

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
# If global pytest plugins break discovery:
#   set PYTEST_DISABLE_PLUGIN_AUTOLOAD=1   (Windows PowerShell: $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD=1)
python -m pytest -q
python benchmarks/bench_assignment.py
python examples/release2_workflow.py
```

### Release 2 verification (this machine)

Commands:

```bash
python -m pytest -q
python benchmarks/bench_assignment.py
python examples/release2_workflow.py
```

Results:

- **38 passed** in ~2.2s
- Assignment throughput **~519,000 /sec** (mean latency ~2.1 µs); target ≥100,000 /sec
- Planner example: 50/50 recommended **N=15,000**; 70/30 recommended **N=25,000** under baseline 10% / +1.5pp / alpha 0.05 / power 0.8 (500 sims, seed 42)

Limits: Monte Carlo power/FPR are simulation estimates with Monte Carlo error; attribution reports need closed windows (`as_of`) before treating non-conversions as definitive.

## Future note (traffic ramps)

A stable hash salt alone does **not** preserve assignments when variant weights
change, because bucket boundaries move. A later release should use a separate
**entry** bucket (who is in the experiment) and keep the **variant split** fixed
once users enter.

## License

MIT
