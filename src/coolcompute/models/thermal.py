"""Lumped RC thermal model for servers and cold-aisle air."""

from __future__ import annotations

import math


def effective_r_th(
    r_th_base_k_per_w: float,
    airflow: float,
    exponent: float = 0.55,
    airflow_floor: float = 0.1,
) -> float:
    """Effective thermal resistance [K/W] decreasing with airflow."""
    if r_th_base_k_per_w <= 0.0:
        raise ValueError(f"r_th_base_k_per_w must be > 0, got {r_th_base_k_per_w}")
    if airflow < 0.0:
        raise ValueError(f"airflow must be >= 0, got {airflow}")
    eff_air = max(airflow, airflow_floor)
    return r_th_base_k_per_w * (eff_air ** (-exponent))


def step_server_temperature(
    t_server_c: float,
    p_server_w: float,
    t_air_c: float,
    c_th_j_per_k: float,
    r_th_k_per_w: float,
    dt_s: float,
) -> tuple[float, float]:
    """Advance lumped RC server temperature over dt_s using exact exponential step.

    Solves: C_th * dT/dt = P_server - (T - T_air) / R_th
    Returns:
        (t_next_c, heat_removed_j) where heat_removed_j satisfies exact energy balance:
        P_server * dt_s == C_th * (t_next_c - t_server_c) + heat_removed_j
    """
    if c_th_j_per_k <= 0.0:
        raise ValueError(f"c_th_j_per_k must be > 0, got {c_th_j_per_k}")
    if r_th_k_per_w <= 0.0:
        raise ValueError(f"r_th_k_per_w must be > 0, got {r_th_k_per_w}")
    if dt_s <= 0.0:
        raise ValueError(f"dt_s must be > 0, got {dt_s}")
    if p_server_w < 0.0:
        raise ValueError(f"p_server_w must be >= 0, got {p_server_w}")

    t_steady_c = t_air_c + p_server_w * r_th_k_per_w
    tau_s = r_th_k_per_w * c_th_j_per_k
    decay = math.exp(-dt_s / tau_s)
    t_next_c = t_steady_c + (t_server_c - t_steady_c) * decay

    heat_in_j = p_server_w * dt_s
    heat_stored_j = c_th_j_per_k * (t_next_c - t_server_c)
    heat_removed_j = heat_in_j - heat_stored_j
    return t_next_c, heat_removed_j


def step_air_temperature(
    t_air_c: float,
    t_target_c: float,
    total_heat_removed_w: float,
    c_air_j_per_k: float,
    dt_s: float,
    plant_gain_w_per_k: float = 800.0,
) -> tuple[float, float]:
    """Update cold-aisle inlet air temperature coupled to room cooling loop.

    The cooling plant removes heat proportional to (T_air - T_target) + server load,
    with slight coupling lag so inlet temperature rises under extreme heat load.
    Returns (t_air_next_c, q_plant_removed_w).
    """
    if c_air_j_per_k <= 0.0:
        raise ValueError(f"c_air_j_per_k must be > 0, got {c_air_j_per_k}")
    if dt_s <= 0.0:
        raise ValueError(f"dt_s must be > 0, got {dt_s}")

    # Effective thermal coupling: cooling plant tracks target with finite capacity
    # Excess heat load slightly elevates cold-aisle inlet temperature
    delta_t_eq = 0.0005 * max(0.0, total_heat_removed_w)
    t_eq = t_target_c + delta_t_eq
    tau_air = c_air_j_per_k / max(plant_gain_w_per_k, 1.0)
    t_air_next_c = t_eq + (t_air_c - t_eq) * math.exp(-dt_s / tau_air)

    # Heat removed by cooling plant = server heat into room - air heat stored
    q_air_stored_w = c_air_j_per_k * (t_air_next_c - t_air_c) / dt_s
    q_plant_removed_w = max(0.0, total_heat_removed_w - q_air_stored_w)
    return t_air_next_c, q_plant_removed_w


def thermal_frequency_cap(
    t_server_c: float,
    t_throttle_c: float,
    t_max_c: float,
    f_min: float,
) -> tuple[float, bool]:
    """Return (max_allowed_frequency, is_shutdown) for thermal protection."""
    if t_throttle_c >= t_max_c:
        raise ValueError("t_throttle_c must be < t_max_c")
    if t_server_c >= t_max_c:
        return f_min, True
    if t_server_c <= t_throttle_c:
        return 1.0, False
    # Linear ramp down from 1.0 at t_throttle_c to f_min at t_max_c
    frac = (t_server_c - t_throttle_c) / (t_max_c - t_throttle_c)
    f_cap = 1.0 - frac * (1.0 - f_min)
    return max(f_min, min(1.0, f_cap)), False
