"""Unit and property tests for physical models and parameter validation."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from coolcompute.config import CoolingConfig, ServerConfig, WorkloadConfig
from coolcompute.models.cooling import ambient_temperature_c, compute_cop, cooling_power_w
from coolcompute.models.power import airflow_ratio, fan_power_w, server_power_w, voltage_scale
from coolcompute.models.thermal import (
    effective_r_th,
    step_server_temperature,
    thermal_frequency_cap,
)


@pytest.mark.parametrize(
    ("u", "f", "expected"),
    [
        (0.0, 0.4, 120.0),
        (0.0, 1.0, 120.0),
        (1.0, 1.0, 420.0),
    ],
    ids=["idle-low-freq", "idle-max-freq", "full-load-max-freq"],
)
def test_server_power_endpoints(u: float, f: float, expected: float) -> None:
    p = server_power_w(u=u, f=f, p_idle_w=120.0, p_max_w=420.0, f_min=0.4, v_min=0.65)
    assert math.isclose(p, expected, rel_tol=1e-9)


@given(
    u1=st.floats(min_value=0.0, max_value=0.9),
    du=st.floats(min_value=0.01, max_value=0.1),
    f1=st.floats(min_value=0.4, max_value=0.9),
    df=st.floats(min_value=0.01, max_value=0.1),
)
def test_server_power_monotonicity_property(u1: float, du: float, f1: float, df: float) -> None:
    u2 = min(1.0, u1 + du)
    f2 = min(1.0, f1 + df)
    p11 = server_power_w(u1, f1, 100.0, 400.0, 0.4, 0.65)
    p21 = server_power_w(u2, f1, 100.0, 400.0, 0.4, 0.65)
    p12 = server_power_w(u1, f2, 100.0, 400.0, 0.4, 0.65)
    assert p21 >= p11
    if u1 > 0.0:
        assert p12 >= p11
    assert math.isfinite(p11) and p11 >= 100.0


@pytest.mark.parametrize(
    ("speed", "expected_ratio"),
    [(0.25, 0.015625), (0.5, 0.125), (1.0, 1.0)],
    ids=["quarter-speed", "half-speed", "full-speed"],
)
def test_fan_affinity_cube_law(speed: float, expected_ratio: float) -> None:
    p_max = 40.0
    p = fan_power_w(speed, p_max, num_fans=2)
    assert math.isclose(p, 2.0 * p_max * expected_ratio, rel_tol=1e-9)
    assert math.isclose(airflow_ratio(speed, 1.0), speed, rel_tol=1e-9)


def test_thermal_steady_state_analytic() -> None:
    t_air = 22.0
    p = 300.0
    r_th = 0.15
    c_th = 5000.0
    t_ss_expected = t_air + p * r_th
    t = 22.0
    for _ in range(2000):
        t, _ = step_server_temperature(t, p, t_air, c_th, r_th, dt_s=10.0)
    assert math.isclose(t, t_ss_expected, abs_tol=1e-6)


@given(
    t0=st.floats(min_value=20.0, max_value=90.0),
    p=st.floats(min_value=50.0, max_value=500.0),
    t_air=st.floats(min_value=15.0, max_value=35.0),
    c_th=st.floats(min_value=1000.0, max_value=20000.0),
    r_th=st.floats(min_value=0.05, max_value=0.4),
    dt=st.floats(min_value=1.0, max_value=60.0),
)
def test_thermal_energy_balance_and_monotonicity(
    t0: float, p: float, t_air: float, c_th: float, r_th: float, dt: float
) -> None:
    t_ss = t_air + p * r_th
    t1, q_removed = step_server_temperature(t0, p, t_air, c_th, r_th, dt)
    assert math.isfinite(t1) and math.isfinite(q_removed)
    # Energy balance: P * dt = C_th * (T1 - T0) + Q_removed
    energy_in = p * dt
    energy_stored = c_th * (t1 - t0)
    assert math.isclose(energy_in, energy_stored + q_removed, rel_tol=1e-9, abs_tol=1e-9)
    # Monotonic step toward steady state
    if t0 < t_ss:
        assert t0 <= t1 <= t_ss + 1e-9
    elif t0 > t_ss:
        assert t_ss - 1e-9 <= t1 <= t0


def test_effective_r_th_decreases_with_airflow() -> None:
    r_low = effective_r_th(0.14, 0.3)
    r_high = effective_r_th(0.14, 1.0)
    assert r_high < r_low


def test_cop_clamping_and_economizer() -> None:
    cop_econ = compute_cop(
        t_cold_c=22.0, t_ambient_c=10.0, t_economizer_c=15.0, cop_economizer=18.0
    )
    assert cop_econ == 18.0

    cop_hot = compute_cop(t_cold_c=22.0, t_ambient_c=50.0, cop_min=1.5, cop_max=8.0)
    assert 1.5 <= cop_hot <= 8.0

    cop_mild = compute_cop(t_cold_c=22.0, t_ambient_c=16.0, cop_min=1.5, cop_max=8.0)
    assert 1.5 <= cop_mild <= 8.0
    assert cop_mild >= cop_hot

    assert math.isclose(cooling_power_w(1000.0, 4.0), 250.0, rel_tol=1e-9)
    assert cooling_power_w(-50.0, 4.0) == 0.0


def test_ambient_heat_wave() -> None:
    t_no_hw = ambient_temperature_c(43200.0, 22.0, 5.0)
    t_hw = ambient_temperature_c(
        43200.0,
        22.0,
        5.0,
        heat_wave_delta_c=10.0,
        heat_wave_start_s=36000.0,
        heat_wave_end_s=50000.0,
    )
    assert math.isclose(t_hw - t_no_hw, 10.0, rel_tol=1e-9)


def test_thermal_frequency_cap() -> None:
    assert thermal_frequency_cap(60.0, 75.0, 88.0, 0.4) == (1.0, False)
    f_mid, shut_mid = thermal_frequency_cap(81.5, 75.0, 88.0, 0.4)
    assert 0.4 < f_mid < 1.0 and not shut_mid
    f_max, shut_max = thermal_frequency_cap(88.0, 75.0, 88.0, 0.4)
    assert f_max == 0.4 and shut_max


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"p_idle_w": -10.0},
        {"p_idle_w": 500.0, "p_max_w": 400.0},
        {"f_min": 0.0},
        {"f_min": 1.2},
        {"r_th_base_k_per_w": 0.0},
        {"c_th_j_per_k": -100.0},
        {"t_throttle_c": 90.0, "t_max_c": 85.0},
    ],
    ids=[
        "negative-idle-power",
        "max-less-than-idle",
        "zero-fmin",
        "fmin-gt-one",
        "zero-rth",
        "negative-cth",
        "inverted-temp-limits",
    ],
)
def test_server_config_rejects_nonphysical(bad_kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        ServerConfig(**bad_kwargs)


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"cop_min": 6.0, "cop_max": 3.0},
        {"p_fan_max_w": -1.0},
        {"heat_wave_start_s": 100.0, "heat_wave_end_s": 50.0},
    ],
    ids=["inverted-cop", "negative-fan-power", "inverted-heat-wave"],
)
def test_cooling_config_rejects_invalid(bad_kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        CoolingConfig(**bad_kwargs)


def test_workload_config_rejects_excess_carbon_amp() -> None:
    with pytest.raises(ValidationError):
        WorkloadConfig(carbon_mean_g_per_kwh=100.0, carbon_amp_g_per_kwh=150.0)


def test_voltage_scale_edge_cases() -> None:
    assert voltage_scale(1.0, 1.0, 0.7) == 1.0
    assert math.isclose(voltage_scale(0.4, 0.4, 0.65), 0.65, rel_tol=1e-9)
    assert math.isclose(voltage_scale(1.0, 0.4, 0.65), 1.0, rel_tol=1e-9)
