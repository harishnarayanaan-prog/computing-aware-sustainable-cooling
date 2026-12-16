"""v2 correctness, capacity, paired-difference CI, and power/CLI/experiment branch tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from coolcompute.cli import app
from coolcompute.config import PolicyConfig
from coolcompute.experiment import (
    SCENARIOS,
    format_markdown_report,
    make_scenario_config,
    run_protocol_experiment,
)
from coolcompute.metrics import paired_bootstrap_ci
from coolcompute.models.cooling import compute_cop, cooling_power_w
from coolcompute.models.power import (
    airflow_ratio,
    fan_power_w,
    server_power_w,
    voltage_scale,
)
from coolcompute.simulator import run_simulation
from coolcompute.workload import generate_trace


def test_raising_ambient_lowers_cop_and_raises_cooling_power() -> None:
    cop_cool = compute_cop(t_cold_c=22.0, t_ambient_c=20.0)
    cop_hot = compute_cop(t_cold_c=22.0, t_ambient_c=36.0)
    assert cop_hot < cop_cool
    assert cooling_power_w(1000.0, cop_hot) > cooling_power_w(1000.0, cop_cool)

    # Full-simulation check: heat_wave raises cooling energy vs diurnal
    pol = PolicyConfig()
    res_diu = run_simulation(make_scenario_config("diurnal", 30, pol))
    res_hw = run_simulation(make_scenario_config("heat_wave", 30, pol))
    assert res_hw.summary.cooling_energy_kwh > res_diu.summary.cooling_energy_kwh


@pytest.mark.parametrize(
    "scenario",
    ["steady", "diurnal", "bursty", "near_capacity"],
    ids=["steady", "diurnal", "bursty", "near_cap"],
)
def test_latency_includes_service_time_and_positive(scenario: str) -> None:
    res = run_simulation(make_scenario_config(scenario, 30, PolicyConfig()))
    assert res.summary.p50_latency_s >= 0.35
    assert res.summary.p95_latency_s >= res.summary.p50_latency_s > 0.0
    if scenario in ("steady", "diurnal", "bursty"):
        assert res.summary.slo_violation_rate <= 0.01


@pytest.mark.parametrize(
    "scenario,expected_min_util,expected_max_util",
    [
        pytest.param("steady", 0.45, 0.55, id="steady_50pct"),
        pytest.param("near_capacity", 0.80, 0.90, id="near_cap_85pct"),
        pytest.param("overload", 1.25, 1.45, id="overload_135pct"),
    ],
)
def test_scenario_capacity_utilization_matches_protocol(
    scenario: str, expected_min_util: float, expected_max_util: float
) -> None:
    cfg = make_scenario_config(scenario, 30, PolicyConfig())
    tr = generate_trace(cfg)
    tot_arr = sum(s.realtime_arrivals + s.deferrable_arrivals for s in tr.steps)
    cap_rps = cfg.server.num_servers * cfg.server.max_capacity_rps
    util = (tot_arr / cfg.duration_s) / cap_rps
    assert expected_min_util <= util <= expected_max_util


def test_paired_difference_ci_contains_point_estimate() -> None:
    a = np.array([2.01, 2.05, 1.98, 2.03, 2.04, 1.99, 2.02, 2.00])
    b = np.array([2.50, 2.55, 2.48, 2.52, 2.51, 2.49, 2.53, 2.50])
    diff_mean, lo, hi = paired_bootstrap_ci(a, b, n_resamples=500, seed=42)
    assert lo <= diff_mean <= hi
    assert diff_mean < 0.0


@pytest.mark.parametrize(
    "fn,args",
    [
        pytest.param(voltage_scale, (0.5, 0.0, 0.65), id="vs_bad_fmin"),
        pytest.param(voltage_scale, (0.5, 0.4, 0.0), id="vs_bad_vmin"),
        pytest.param(server_power_w, (0.5, 0.8, -1.0, 400.0, 0.4), id="srv_neg_idle"),
        pytest.param(server_power_w, (1.2, 0.8, 100.0, 400.0, 0.4), id="srv_bad_u"),
        pytest.param(server_power_w, (0.5, 0.2, 100.0, 400.0, 0.4), id="srv_bad_f"),
        pytest.param(airflow_ratio, (1.5, 1.0), id="air_bad_fan"),
        pytest.param(airflow_ratio, (0.5, 0.0), id="air_bad_deg"),
        pytest.param(fan_power_w, (-0.1, 45.0, 1), id="fan_bad_speed"),
        pytest.param(fan_power_w, (0.5, -1.0, 1), id="fan_neg_p"),
        pytest.param(fan_power_w, (0.5, 45.0, -1), id="fan_neg_n"),
    ],
)
def test_power_model_validation_branches(fn: object, args: tuple[object, ...]) -> None:
    with pytest.raises(ValueError):
        fn(*args)  # type: ignore[operator]


def test_experiment_protocol_small_and_cli_smoke(tmp_path: Path) -> None:
    payload = run_protocol_experiment(seeds=[30, 31], out_dir=tmp_path)
    assert len(payload["summary"]) == len(SCENARIOS) * 9
    md = format_markdown_report(payload)
    assert "WIN Policies" in md
    assert "TRADE-OFF Policies" in md

    runner = CliRunner()
    res = runner.invoke(app, ["simulate", "--scenario", "steady", "--seed", "30"])
    assert res.exit_code == 0
