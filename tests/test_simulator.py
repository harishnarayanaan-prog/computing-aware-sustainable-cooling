"""Tests for workload generation, policies, controllers, metrics, and simulator invariants."""

from __future__ import annotations

import math

import pytest

from coolcompute.config import CoolingConfig, PolicyConfig, ServerConfig, SimulationConfig
from coolcompute.metrics import compute_latency_percentiles, compute_pue, paired_bootstrap_ci
from coolcompute.policies import (
    MPCFanController,
    PIDFanController,
    RuleBasedFanController,
    ServerStateSnapshot,
    select_server,
)
from coolcompute.simulator import run_simulation
from coolcompute.workload import generate_trace


def test_pid_sign_saturation_and_anti_windup() -> None:
    ctrl = PIDFanController(
        target_temp_c=65.0, kp=0.1, ki=0.05, kd=0.0, speed_min=0.25, base_speed=0.45
    )
    # Hot server -> speed should increase toward 1.0
    s_hot = ctrl.step([80.0], t_air_c=22.0, t_ambient_c=22.0, powers_w=[300.0], dt_s=10.0)
    assert s_hot == 1.0
    # Repeated saturation should not wind up integral unboundedly
    for _ in range(20):
        ctrl.step([85.0], t_air_c=22.0, t_ambient_c=22.0, powers_w=[300.0], dt_s=10.0)
    # Once temperature drops below target, controller should recover below 1.0 promptly
    s_cool = ctrl.step([55.0], t_air_c=22.0, t_ambient_c=22.0, powers_w=[150.0], dt_s=10.0)
    assert s_cool < 1.0
    assert s_cool >= 0.25


def test_rule_based_hysteresis() -> None:
    ctrl = RuleBasedFanController(t_low_c=58.0, t_high_c=70.0, speed_min=0.25)
    s1 = ctrl.step([64.0], 22.0, 22.0, [200.0], 10.0)
    assert 0.25 < s1 < 1.0
    # Cross high threshold -> latches to 1.0
    s2 = ctrl.step([71.0], 22.0, 22.0, [300.0], 10.0)
    assert s2 == 1.0
    # Still at 64.0 -> stays latched at 1.0 due to hysteresis
    s3 = ctrl.step([64.0], 22.0, 22.0, [200.0], 10.0)
    assert s3 == 1.0
    # Drop below low threshold -> releases latch
    s4 = ctrl.step([57.0], 22.0, 22.0, [150.0], 10.0)
    assert s4 == 0.25


def test_mpc_never_selects_out_of_range_speeds() -> None:
    srv = ServerConfig()
    cool = CoolingConfig(fan_speed_min=0.3)
    ctrl = MPCFanController(srv, cool, horizon_steps=4)
    for t in [25.0, 60.0, 78.0, 90.0]:
        speed = ctrl.step([t] * 4, 22.0, 30.0, [350.0] * 4, 10.0)
        assert 0.3 <= speed <= 1.0


def test_select_server_respects_shutdown() -> None:
    snaps = [
        ServerStateSnapshot(
            0, temp_c=90.0, utilization=0.0, queue_depth=0, is_shutdown=True, freq_cap=0.4
        ),
        ServerStateSnapshot(
            1, temp_c=60.0, utilization=0.5, queue_depth=2, is_shutdown=False, freq_cap=1.0
        ),
    ]
    sid, _ = select_server(snaps, "thermal_aware", 0)
    assert sid == 1
    sid_none, _ = select_server([snaps[0]], "round_robin", 0)
    assert sid_none is None


def test_metrics_hand_computed() -> None:
    assert math.isclose(compute_pue(10.0, 2.5), 1.25, rel_tol=1e-9)
    p50, p95, p99 = compute_latency_percentiles([1.0, 2.0, 3.0, 4.0, 5.0])
    assert p50 == 3.0
    assert p95 >= p50 and p99 >= p95
    mean, lo, hi = paired_bootstrap_ci([2.0, 4.0, 6.0], [1.0, 2.0, 3.0], n_resamples=500, seed=1)
    assert math.isclose(mean, 2.0, rel_tol=1e-9)
    assert lo <= mean <= hi


def test_determinism_and_paired_traces() -> None:
    cfg1 = SimulationConfig(
        scenario="diurnal",
        duration_s=600.0,
        seed=7,
        policy=PolicyConfig(name="p1", placement="thermal_aware", cooling_mode="pid"),
    )
    cfg2 = SimulationConfig(
        scenario="diurnal",
        duration_s=600.0,
        seed=7,
        policy=PolicyConfig(name="p1", placement="thermal_aware", cooling_mode="pid"),
    )
    r1 = run_simulation(cfg1)
    r2 = run_simulation(cfg2)
    assert r1.summary == r2.summary

    trace_a = generate_trace(cfg1)
    trace_b = generate_trace(cfg2)
    assert trace_a.steps == trace_b.steps


@pytest.mark.parametrize(
    "scenario",
    ["steady", "diurnal", "bursty", "heat_wave", "cooling_degradation"],
    ids=["steady", "diurnal", "bursty", "heat-wave", "cooling-degradation"],
)
def test_simulator_job_conservation_and_safety(scenario: str) -> None:
    cfg = SimulationConfig(
        scenario=scenario,  # type: ignore[arg-type]
        duration_s=900.0,
        dt_s=10.0,
        seed=42,
        policy=PolicyConfig(
            name="computing_aware",
            placement="thermal_aware",
            enable_deferral=True,
            dvfs_mode="utilization_thermal",
            batch_mode="adaptive_slo",
            cooling_mode="pid",
        ),
    )
    res = run_simulation(cfg, record_timeseries=True)
    s = res.summary
    assert s.total_arrivals == s.total_completed + s.total_remaining
    assert s.total_energy_kwh > 0.0
    assert s.pue >= 1.0
    assert s.peak_temp_c <= cfg.server.t_max_c
    assert len(res.timeseries) == 90


def test_overload_triggers_throttling_or_queue_buildup() -> None:
    cfg = SimulationConfig(
        scenario="overload",
        duration_s=900.0,
        dt_s=10.0,
        seed=11,
        server=ServerConfig(num_servers=4, max_capacity_rps=8.0, t_throttle_c=60.0, t_max_c=88.0),
        policy=PolicyConfig(
            name="baseline",
            placement="round_robin",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.4,
        ),
    )
    res = run_simulation(cfg)
    s = res.summary
    assert s.total_arrivals == s.total_completed + s.total_remaining
    assert s.throttling_events > 0 or s.total_remaining > 0
