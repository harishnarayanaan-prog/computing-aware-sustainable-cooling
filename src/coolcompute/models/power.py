"""Pure server and fan power models."""

from __future__ import annotations


def voltage_scale(f: float, f_min: float, v_min: float) -> float:
    """Linear relative voltage scaling V(f) over [f_min, 1.0]."""
    if not (0.0 < f_min <= 1.0):
        raise ValueError(f"f_min must be in (0, 1], got {f_min}")
    if not (0.0 < v_min <= 1.0):
        raise ValueError(f"v_min must be in (0, 1], got {v_min}")
    f_clamped = max(f_min, min(1.0, f))
    if f_min == 1.0:
        return 1.0
    return v_min + (1.0 - v_min) * (f_clamped - f_min) / (1.0 - f_min)


def server_power_w(
    u: float,
    f: float,
    p_idle_w: float,
    p_max_w: float,
    f_min: float,
    v_min: float = 0.65,
) -> float:
    """Server power [W]: P = P_idle + (P_max - P_idle) * u * f * V(f)^2.

    Units: watts [W].
    Args:
        u: Utilization in [0, 1].
        f: Relative frequency in [f_min, 1].
        p_idle_w: Idle power [W] (>= 0).
        p_max_w: Max power at u=1, f=1 [W] (>= p_idle_w).
        f_min: Minimum relative frequency in (0, 1].
        v_min: Relative voltage at f_min in (0, 1].
    """
    if p_idle_w < 0.0 or p_max_w < p_idle_w:
        raise ValueError("Require 0 <= p_idle_w <= p_max_w")
    if not (0.0 <= u <= 1.0):
        raise ValueError(f"Utilization u must be in [0, 1], got {u}")
    if not (f_min <= f <= 1.0):
        raise ValueError(f"Frequency f must be in [{f_min}, 1.0], got {f}")

    v = voltage_scale(f, f_min, v_min)
    g_f = f * (v * v)
    return p_idle_w + (p_max_w - p_idle_w) * u * g_f


def airflow_ratio(fan_speed: float, degradation_factor: float = 1.0) -> float:
    """Effective airflow ratio proportional to fan speed * degradation_factor."""
    if not (0.0 <= fan_speed <= 1.0):
        raise ValueError(f"fan_speed must be in [0, 1], got {fan_speed}")
    if not (0.0 < degradation_factor <= 1.0):
        raise ValueError(f"degradation_factor must be in (0, 1], got {degradation_factor}")
    return fan_speed * degradation_factor


def fan_power_w(fan_speed: float, p_fan_max_w: float, num_fans: int = 1) -> float:
    """Fan power [W] via affinity cube law: P_fan = num_fans * P_fan_max * fan_speed^3."""
    if not (0.0 <= fan_speed <= 1.0):
        raise ValueError(f"fan_speed must be in [0, 1], got {fan_speed}")
    if p_fan_max_w < 0.0:
        raise ValueError(f"p_fan_max_w must be >= 0, got {p_fan_max_w}")
    if num_fans < 0:
        raise ValueError(f"num_fans must be >= 0, got {num_fans}")
    return num_fans * p_fan_max_w * (fan_speed**3)
