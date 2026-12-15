"""Cooling plant COP, economizer mode, and ambient temperature profile."""

from __future__ import annotations

import math


def compute_cop(
    t_cold_c: float,
    t_ambient_c: float,
    eta_carnot: float = 0.45,
    cop_min: float = 1.5,
    cop_max: float = 8.0,
    t_economizer_c: float = 15.0,
    cop_economizer: float = 18.0,
    t_condenser_approach_k: float = 8.0,
) -> float:
    """Compute chiller Coefficient of Performance (COP).

    Uses free-cooling/economizer COP when t_ambient_c <= t_economizer_c,
    otherwise Carnot-fraction COP clamped to [cop_min, cop_max].
    """
    if eta_carnot <= 0.0 or eta_carnot > 1.0:
        raise ValueError(f"eta_carnot must be in (0, 1], got {eta_carnot}")
    if cop_min <= 0.0 or cop_min > cop_max:
        raise ValueError("Require 0 < cop_min <= cop_max")

    if t_ambient_c <= t_economizer_c:
        return cop_economizer

    t_cold_k = t_cold_c + 273.15
    t_hot_c = max(t_ambient_c + t_condenser_approach_k, t_cold_c + 5.0)
    t_hot_k = t_hot_c + 273.15
    cop_raw = eta_carnot * (t_cold_k / (t_hot_k - t_cold_k))
    return max(cop_min, min(cop_max, cop_raw))


def cooling_power_w(heat_removed_w: float, cop: float) -> float:
    """Cooling plant electrical power [W] = max(0, heat_removed_w) / COP."""
    if cop <= 0.0:
        raise ValueError(f"cop must be > 0, got {cop}")
    return max(0.0, heat_removed_w) / cop


def ambient_temperature_c(
    t_s: float,
    t_mean_c: float,
    t_amp_c: float,
    noise_c: float = 0.0,
    heat_wave_delta_c: float = 0.0,
    heat_wave_start_s: float = 0.0,
    heat_wave_end_s: float = 0.0,
) -> float:
    """Synthetic diurnal ambient temperature [degC] with optional heat wave."""
    period_s = 86400.0
    # Peak at 15:00 (54000s), trough at 03:00 (10800s)
    diurnal = t_mean_c + t_amp_c * math.sin(2.0 * math.pi * (t_s - 32400.0) / period_s)
    hw = heat_wave_delta_c if (heat_wave_start_s <= t_s <= heat_wave_end_s) else 0.0
    return diurnal + hw + noise_c
