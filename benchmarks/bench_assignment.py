#!/usr/bin/env python
"""Benchmark deterministic assignment throughput and latency."""

from __future__ import annotations

import statistics
import time
from pathlib import Path
import tempfile

from abtest import ABTestClient


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        # Assignment-only: use filesystem config storage without opening SQLite.
        from abtest.storage.filesystem import FilesystemStorage

        client = ABTestClient(storage=FilesystemStorage(Path(tmp)))
        try:
            client.create_experiment(
                "bench",
                name="Benchmark",
                variants=[
                    {"name": "A", "weight": 50},
                    {"name": "B", "weight": 30},
                    {"name": "C", "weight": 20},
                ],
            )
            client.start_experiment("bench")

            # Warm cache / hash path.
            for i in range(10_000):
                client.get_variant("bench", f"warm-{i}")

            n = 200_000
            users = [f"user-{i}" for i in range(n)]
            start = time.perf_counter()
            for user in users:
                client.get_variant("bench", user)
            elapsed = time.perf_counter() - start
            throughput = n / elapsed

            # Sample per-call latency on a smaller batch.
            latencies_ns: list[float] = []
            for i in range(20_000):
                t0 = time.perf_counter_ns()
                client.get_variant("bench", f"latency-{i}")
                latencies_ns.append(time.perf_counter_ns() - t0)

            p50 = statistics.median(latencies_ns) / 1000.0
            p95 = statistics.quantiles(latencies_ns, n=20)[18] / 1000.0
            mean = statistics.fmean(latencies_ns) / 1000.0

            print("Assignment benchmark")
            print(f"  assignments: {n:,}")
            print(f"  elapsed_s:   {elapsed:.4f}")
            print(f"  throughput:  {throughput:,.0f} assignments/sec")
            print(f"  latency_us:  mean={mean:.3f}  p50={p50:.3f}  p95={p95:.3f}")
            if throughput >= 100_000:
                print("  target:      PASS (>= 100,000/s)")
            else:
                print("  target:      BELOW 100,000/s on this machine")
        finally:
            client.close()


if __name__ == "__main__":
    main()
