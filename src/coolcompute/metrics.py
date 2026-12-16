"""Metrics computation and paired bootstrap confidence intervals."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SimulationSummary:
    """Aggregated simulation metrics for one run."""

    scenario: str
    policy_name: str
    seed: int
    it_energy_kwh: float
    fan_energy_kwh: float
    chiller_energy_kwh: float
    cooling_energy_kwh: float
    total_energy_kwh: float
    pue: float
    p50_latency_s: float
    p95_latency_s: float
    p99_latency_s: float
    slo_violation_rate: float
    throttling_events: int
    shutdown_events: int
    peak_temp_c: float
    mean_temp_c: float
    deferred_total: int
    deferred_deadline_misses: int
    carbon_kg: float
    total_arrivals: int
    total_completed: int
    total_remaining: int


def compute_latency_percentiles(latencies_s: list[float]) -> tuple[float, float, float]:
    """Return (p50, p95, p99) in seconds, or (0.0, 0.0, 0.0) if empty."""
    if not latencies_s:
        return 0.0, 0.0, 0.0
    arr = np.asarray(latencies_s, dtype=float)
    p50, p95, p99 = np.percentile(arr, [50.0, 95.0, 99.0])
    return float(p50), float(p95), float(p99)


def compute_pue(it_energy_kwh: float, cooling_energy_kwh: float) -> float:
    """Compute Power Usage Effectiveness = (IT + Cooling) / IT."""
    if it_energy_kwh <= 0.0:
        raise ValueError("it_energy_kwh must be > 0 to compute PUE")
    return (it_energy_kwh + cooling_energy_kwh) / it_energy_kwh


def paired_bootstrap_ci(
    values_a: list[float] | np.ndarray,
    values_b: list[float] | np.ndarray | None = None,
    n_resamples: int = 2000,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Compute mean and 95% bootstrap CI for values_a or (values_a - values_b).

    Returns (mean, ci_low, ci_high).
    """
    a = np.asarray(values_a, dtype=float)
    if values_b is not None:
        b = np.asarray(values_b, dtype=float)
        if a.shape != b.shape:
            raise ValueError("Paired arrays must have identical shape")
        diff = a - b
    else:
        diff = a

    if diff.size == 0:
        return 0.0, 0.0, 0.0

    mean_val = float(np.mean(diff))
    if diff.size == 1:
        return mean_val, mean_val, mean_val

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, diff.size, size=(n_resamples, diff.size))
    boot_means = np.mean(diff[idx], axis=1)
    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])
    return mean_val, min(float(ci_low), mean_val), max(float(ci_high), mean_val)
