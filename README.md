# abtest-framework

Lightweight, high-performance A/B testing framework for Python.

Release 1 focuses on the core experiment engine: multi-variant experiments,
deterministic user assignment, pluggable storage, and a simple Python SDK.
The core library has no web-server dependency and uses the Python standard
library only.

## Features

- Experiment lifecycle: create, retrieve, update, start, pause, complete
- Deterministic assignment via SHA-256 hashing (stable across restarts)
- Configurable traffic weights across any number of variants
- Pluggable storage interface with a filesystem JSON backend
- In-memory configuration cache so assignment does not touch the filesystem
- Optional standalone HTML/JS helper under `ui/` (separate from the engine)

## Install

```bash
python -m pip install -e ".[dev]"
```

## Quick start

```python
from abtest import ABTestClient

client = ABTestClient(storage_dir="./.abtest_data")

client.create_experiment(
    "homepage_cta",
    name="Homepage CTA",
    variants=[
        {"name": "A", "weight": 50},
        {"name": "B", "weight": 30},
        {"name": "C", "weight": 20},
    ],
)
client.start_experiment("homepage_cta")

variant = client.get_variant("homepage_cta", user_id="user-123")
print(variant)
```

When an experiment is not `running`, `get_variant(...)` raises
`ExperimentNotRunningError`.

## Example

```bash
python examples/basic_experiment.py
```

## Architecture

```
abtest/
  client.py      # public SDK
  engine.py      # lifecycle + cached assignment
  hashing.py     # deterministic weighted assignment
  models.py      # Experiment / Variant / status
  validation.py  # configuration checks
  storage/
    base.py      # StorageBackend interface
    filesystem.py# atomic JSON file backend
```

Assignment path:

1. Experiment config is loaded into memory on startup and after writes
2. `get_variant(experiment_id, user_id)` reads only the in-memory cache
3. A stable hash maps the user into a traffic bucket and selects a variant

## Testing

Prefer a virtual environment so only this project's test dependencies are loaded:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
```

Coverage includes:

- creation / validation / lifecycle
- deterministic assignment across restarts
- traffic distribution over 100,000 users
- concurrent assignment with multiple threads
- cached assignment with no filesystem reads
- corrupt storage / invalid configuration failures

## Benchmarks

```bash
python benchmarks/bench_assignment.py
```

Target: at least 100,000 assignments/sec on a typical developer machine.
The script prints measured throughput and latency for your host.

Reference run on a Windows developer machine during Release 1:

- ~465,000 assignments/sec
- mean latency ~2.2 µs

## Optional UI

Open `ui/index.html` in a browser for a local assignment preview. It is not
connected to the Python storage backend and is not required to use the SDK.

## License

MIT
