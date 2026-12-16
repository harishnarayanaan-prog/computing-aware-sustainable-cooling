"""Deterministic synthetic workload, ambient, and carbon trace generator."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from coolcompute.config import SimulationConfig
from coolcompute.models.cooling import ambient_temperature_c


@dataclass(frozen=True)
class StepInput:
    """Deterministic exogenous inputs for one simulation time step."""

    step_idx: int
    time_s: float
    realtime_arrivals: int
    deferrable_arrivals: int
    ambient_temp_c: float
    carbon_g_per_kwh: float


@dataclass(frozen=True)
class ScenarioTrace:
    """Pre-generated exogenous trace so paired policies see identical inputs."""

    scenario: str
    seed: int
    dt_s: float
    steps: list[StepInput]


def synthetic_carbon_intensity(t_s: float, mean_g: float, amp_g: float) -> float:
    """Synthetic diurnal carbon intensity [gCO2/kWh] (illustrative only).

    Lower during midday solar peak (12:00-15:00), higher in evening peak.
    """
    period_s = 86400.0
    # Trough around 13:00 (46800s) -> -cos shifted
    return mean_g + amp_g * math.cos(2.0 * math.pi * (t_s - 3600.0) / period_s)


def batch_compute_cost_s(
    batch_size: int,
    base_service_s: float,
    efficiency_alpha: float,
    freq: float,
) -> float:
    """Total server compute-seconds for a batch of size b at frequency f.

    Per-request compute decreases as b^(-alpha), while total batch compute scales as b^(1-alpha).
    """
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if freq <= 0.0:
        raise ValueError("freq must be > 0")
    return base_service_s * (batch_size ** (1.0 - efficiency_alpha)) / freq


def generate_trace(cfg: SimulationConfig) -> ScenarioTrace:
    """Generate a deterministic exogenous trace for a scenario and seed."""
    rng = np.random.default_rng(cfg.seed)
    n_steps = int(math.ceil(cfg.duration_s / cfg.dt_s))
    steps: list[StepInput] = []

    # MMPP state for bursty workload: 0 = normal, 1 = burst
    mmpp_state = 0
    # Start simulation at 08:00 (28800s) by default for realistic diurnal progression
    t_offset_s = 28800.0

    for idx in range(n_steps):
        t_rel_s = idx * cfg.dt_s
        t_clock_s = t_offset_s + t_rel_s

        # Arrival rate [req/s]
        base_rps = cfg.workload.base_arrival_rps
        mode = cfg.workload.mode
        if cfg.scenario == "overload":
            mode = "overload"
        elif cfg.scenario == "bursty":
            mode = "bursty"
        elif cfg.scenario == "near_capacity":
            mode = "near_capacity"
        elif cfg.scenario == "steady":
            mode = "steady"

        if mode == "steady":
            lam_rps = base_rps
        elif mode == "near_capacity":
            cluster_cap = cfg.server.num_servers * cfg.server.max_capacity_rps
            lam_rps = 0.85 * cluster_cap
        elif mode == "diurnal":
            # Peak around 14:00 (50400s)
            diurnal_factor = 0.5 * (1.0 + math.sin(2.0 * math.pi * (t_clock_s - 28800.0) / 86400.0))
            lam_rps = base_rps * (0.65 + (cfg.workload.peak_multiplier - 0.65) * diurnal_factor)
        elif mode == "bursty":
            if mmpp_state == 0 and rng.random() < 0.08:
                mmpp_state = 1
            elif mmpp_state == 1 and rng.random() < 0.25:
                mmpp_state = 0
            mult = cfg.workload.burst_multiplier if mmpp_state == 1 else 0.75
            lam_rps = base_rps * mult
        else:  # overload
            cluster_cap = cfg.server.num_servers * cfg.server.max_capacity_rps
            lam_rps = max(base_rps * 2.5, cluster_cap * 1.35)

        total_arrivals = int(rng.poisson(max(0.0, lam_rps * cfg.dt_s)))
        if total_arrivals > 0 and cfg.workload.deferrable_fraction > 0.0:
            n_def = int(rng.binomial(total_arrivals, cfg.workload.deferrable_fraction))
        else:
            n_def = 0
        n_rt = total_arrivals - n_def

        noise_c = float(rng.normal(0.0, cfg.cooling.ambient_noise_std_c))
        hw_delta = cfg.cooling.heat_wave_delta_c
        hw_start = cfg.cooling.heat_wave_start_s
        hw_end = cfg.cooling.heat_wave_end_s
        if cfg.scenario == "heat_wave" and hw_delta == 0.0:
            hw_delta = 14.0
            hw_start = t_offset_s + 0.25 * cfg.duration_s
            hw_end = t_offset_s + 0.75 * cfg.duration_s

        t_amb = ambient_temperature_c(
            t_s=t_clock_s,
            t_mean_c=cfg.cooling.t_ambient_mean_c,
            t_amp_c=cfg.cooling.t_ambient_amp_c,
            noise_c=noise_c,
            heat_wave_delta_c=hw_delta,
            heat_wave_start_s=hw_start,
            heat_wave_end_s=hw_end,
        )
        carbon = synthetic_carbon_intensity(
            t_clock_s,
            cfg.workload.carbon_mean_g_per_kwh,
            cfg.workload.carbon_amp_g_per_kwh,
        )
        steps.append(
            StepInput(
                step_idx=idx,
                time_s=t_rel_s,
                realtime_arrivals=n_rt,
                deferrable_arrivals=n_def,
                ambient_temp_c=t_amb,
                carbon_g_per_kwh=carbon,
            )
        )

    return ScenarioTrace(scenario=cfg.scenario, seed=cfg.seed, dt_s=cfg.dt_s, steps=steps)
