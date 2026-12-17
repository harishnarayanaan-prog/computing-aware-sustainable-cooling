"""Scheduling, DVFS, batching, and cooling control policies."""

from __future__ import annotations

from dataclasses import dataclass

from coolcompute.config import CoolingConfig, PolicyConfig, ServerConfig
from coolcompute.models.cooling import compute_cop, cooling_power_w
from coolcompute.models.power import airflow_ratio, fan_power_w
from coolcompute.models.thermal import effective_r_th, step_server_temperature


@dataclass
class ServerStateSnapshot:
    """Read-only server state passed to placement and control policies."""

    server_id: int
    temp_c: float
    utilization: float
    queue_depth: int
    is_shutdown: bool
    freq_cap: float


def select_server(
    servers: list[ServerStateSnapshot],
    placement: str,
    rr_cursor: int,
) -> tuple[int | None, int]:
    """Select an active server index according to placement policy.

    Returns (selected_server_id or None if all shutdown, updated rr_cursor).
    """
    active = [s for s in servers if not s.is_shutdown]
    if not active:
        return None, rr_cursor

    if placement == "round_robin":
        chosen = active[rr_cursor % len(active)]
        return chosen.server_id, (rr_cursor + 1) % len(active)
    if placement == "least_loaded":
        chosen = min(active, key=lambda s: (s.queue_depth, s.utilization, s.server_id))
        return chosen.server_id, rr_cursor
    if placement == "thermal_aware":
        # Prefer cooler servers with lower queue depth and higher thermal headroom
        chosen = min(
            active,
            key=lambda s: (s.temp_c + 2.5 * s.queue_depth, s.utilization, s.server_id),
        )
        return chosen.server_id, rr_cursor
    raise ValueError(f"Unknown placement policy: {placement}")


def select_frequency(
    dvfs_mode: str,
    utilization: float,
    temp_c: float,
    server_cfg: ServerConfig,
    freq_cap: float,
    dvfs_floor: float | None = None,
    dvfs_util_scale: float = 1.15,
) -> float:
    """Choose target relative frequency f in [f_min, freq_cap]."""
    floor = max(server_cfg.f_min, dvfs_floor) if dvfs_floor is not None else server_cfg.f_min
    if dvfs_mode == "fixed_max":
        return max(floor, min(1.0, freq_cap))

    if dvfs_mode == "utilization_thermal":
        # Scale frequency smoothly with utilization, then apply thermal headroom
        f_util = floor + (1.0 - floor) * min(
            1.0, max(0.0, utilization * dvfs_util_scale)
        )
        if temp_c > server_cfg.t_throttle_c - 4.0:
            # Proactive thermal pullback before hitting hard throttle
            headroom = max(0.0, (server_cfg.t_throttle_c - temp_c) / 4.0)
            f_util = floor + headroom * (f_util - floor)
        return max(floor, min(freq_cap, f_util))

    raise ValueError(f"Unknown dvfs_mode: {dvfs_mode}")


def select_batch_size(
    batch_mode: str,
    queue_len: int,
    max_batch_size: int,
    slo_latency_s: float,
    base_service_s: float,
    freq: float,
    batch_budget_frac: float = 0.65,
) -> int:
    """Choose batch size for execution."""
    if queue_len <= 0:
        return 1
    if batch_mode == "fixed_1":
        return 1
    if batch_mode == "adaptive_slo":
        # Estimate how many items can be batched while keeping service time well below SLO
        budget_s = batch_budget_frac * slo_latency_s
        max_by_slo = max(1, int((budget_s * freq / base_service_s) ** 1.4))
        return max(1, min(queue_len, max_batch_size, max_by_slo))
    raise ValueError(f"Unknown batch_mode: {batch_mode}")


class FanController:
    """Base interface for cooling fan controllers."""

    def reset(self) -> None:
        pass

    def step(
        self,
        temps_c: list[float],
        t_air_c: float,
        t_ambient_c: float,
        powers_w: list[float],
        dt_s: float,
    ) -> float:
        raise NotImplementedError


class FixedFanController(FanController):
    """Constant fan speed controller."""

    def __init__(self, speed: float, speed_min: float) -> None:
        self.speed = max(speed_min, min(1.0, speed))

    def step(
        self,
        temps_c: list[float],
        t_air_c: float,
        t_ambient_c: float,
        powers_w: list[float],
        dt_s: float,
    ) -> float:
        return self.speed


class RuleBasedFanController(FanController):
    """Hysteresis rule-based fan controller driven by peak server temperature."""

    def __init__(self, t_low_c: float, t_high_c: float, speed_min: float) -> None:
        if t_low_c >= t_high_c:
            raise ValueError("t_low_c must be < t_high_c")
        self.t_low_c = t_low_c
        self.t_high_c = t_high_c
        self.speed_min = speed_min
        self._high_mode = False

    def reset(self) -> None:
        self._high_mode = False

    def step(
        self,
        temps_c: list[float],
        t_air_c: float,
        t_ambient_c: float,
        powers_w: list[float],
        dt_s: float,
    ) -> float:
        t_peak = max(temps_c) if temps_c else t_air_c
        if t_peak >= self.t_high_c:
            self._high_mode = True
        elif t_peak <= self.t_low_c:
            self._high_mode = False

        if self._high_mode:
            return 1.0
        # Proportional ramp in the deadband
        frac = max(0.0, min(1.0, (t_peak - self.t_low_c) / (self.t_high_c - self.t_low_c)))
        return self.speed_min + 0.45 * (1.0 - self.speed_min) * frac


class PIDFanController(FanController):
    """PID fan controller with output saturation and conditional anti-windup."""

    def __init__(
        self,
        target_temp_c: float,
        kp: float,
        ki: float,
        kd: float,
        speed_min: float,
        base_speed: float = 0.45,
    ) -> None:
        self.target_temp_c = target_temp_c
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.speed_min = speed_min
        self.base_speed = base_speed
        self._integral = 0.0
        self._prev_error: float | None = None

    def reset(self) -> None:
        self._integral = 0.0
        self._prev_error = None

    def step(
        self,
        temps_c: list[float],
        t_air_c: float,
        t_ambient_c: float,
        powers_w: list[float],
        dt_s: float,
    ) -> float:
        t_peak = max(temps_c) if temps_c else t_air_c
        # Positive error means server is hotter than target -> increase fan speed
        error = t_peak - self.target_temp_c
        deriv = 0.0 if self._prev_error is None else (error - self._prev_error) / dt_s
        self._prev_error = error

        candidate_integral = self._integral + error * dt_s
        raw = self.base_speed + self.kp * error + self.ki * candidate_integral + self.kd * deriv
        saturated = max(self.speed_min, min(1.0, raw))

        # Anti-windup: only integrate if not saturated in the direction of error
        is_saturated_high = raw >= 1.0 and error > 0.0
        is_saturated_low = raw <= self.speed_min and error < 0.0
        if not (is_saturated_high or is_saturated_low):
            self._integral = candidate_integral

        return saturated


class MPCFanController(FanController):
    """Finite-horizon grid-search Model Predictive Control over fan speed.

    Evaluates a fixed candidate grid of constant fan speeds over H steps using
    the known lumped RC thermal + affinity fan + Carnot cooling model.
    Limitation: assumes constant power and inlet air temperature over the horizon.
    """

    def __init__(
        self,
        server_cfg: ServerConfig,
        cooling_cfg: CoolingConfig,
        horizon_steps: int = 4,
        temp_weight: float = 2.0,
        energy_weight: float = 1.0,
    ) -> None:
        self.server_cfg = server_cfg
        self.cooling_cfg = cooling_cfg
        self.horizon_steps = horizon_steps
        self.temp_weight = temp_weight
        self.energy_weight = energy_weight
        s_min = cooling_cfg.fan_speed_min
        self.grid = [s_min + i * (1.0 - s_min) / 7.0 for i in range(8)]

    def step(
        self,
        temps_c: list[float],
        t_air_c: float,
        t_ambient_c: float,
        powers_w: list[float],
        dt_s: float,
    ) -> float:
        t_peak = max(temps_c) if temps_c else t_air_c
        p_peak = max(powers_w) if powers_w else self.server_cfg.p_idle_w
        p_total_est = (
            sum(powers_w) if powers_w else self.server_cfg.p_idle_w * self.server_cfg.num_servers
        )
        cop = compute_cop(
            t_cold_c=t_air_c,
            t_ambient_c=t_ambient_c,
            eta_carnot=self.cooling_cfg.eta_carnot,
            cop_min=self.cooling_cfg.cop_min,
            cop_max=self.cooling_cfg.cop_max,
            t_economizer_c=self.cooling_cfg.t_economizer_c,
            cop_economizer=self.cooling_cfg.cop_economizer,
            t_condenser_approach_k=self.cooling_cfg.t_condenser_approach_k,
        )

        best_speed = self.grid[-1]
        best_cost = float("inf")
        n_srv = len(temps_c) if temps_c else self.server_cfg.num_servers

        for speed in self.grid:
            air = airflow_ratio(speed, self.cooling_cfg.fan_degradation_factor)
            r_th = effective_r_th(
                self.server_cfg.r_th_base_k_per_w, air, self.server_cfg.r_th_airflow_exp
            )
            t_sim = t_peak
            cost = 0.0
            for _ in range(self.horizon_steps):
                t_sim, _ = step_server_temperature(
                    t_sim, p_peak, t_air_c, self.server_cfg.c_th_j_per_k, r_th, dt_s
                )
                p_fan = fan_power_w(speed, self.cooling_cfg.p_fan_max_w, num_fans=n_srv)
                p_cool = cooling_power_w(p_total_est, cop)
                energy_kwh = (p_fan + p_cool) * dt_s / 3_600_000.0
                temp_excess = max(0.0, t_sim - (self.server_cfg.t_throttle_c - 6.0))
                throttle_pen = max(0.0, t_sim - self.server_cfg.t_throttle_c) ** 2
                cost += (
                    self.energy_weight * energy_kwh * 100.0
                    + self.temp_weight * (temp_excess**2)
                    + 50.0 * throttle_pen
                )
            if cost < best_cost:
                best_cost = cost
                best_speed = speed

        return max(self.cooling_cfg.fan_speed_min, min(1.0, best_speed))


def build_fan_controller(
    policy: PolicyConfig, server_cfg: ServerConfig, cooling_cfg: CoolingConfig
) -> FanController:
    """Factory for cooling fan controllers."""
    if policy.cooling_mode == "fixed_fan":
        return FixedFanController(policy.fixed_fan_speed, cooling_cfg.fan_speed_min)
    if policy.cooling_mode == "rule_based":
        return RuleBasedFanController(
            policy.rule_t_low_c, policy.rule_t_high_c, cooling_cfg.fan_speed_min
        )
    if policy.cooling_mode == "pid":
        return PIDFanController(
            policy.pid_target_temp_c,
            policy.pid_kp,
            policy.pid_ki,
            policy.pid_kd,
            cooling_cfg.fan_speed_min,
        )
    if policy.cooling_mode == "mpc":
        return MPCFanController(
            server_cfg,
            cooling_cfg,
            horizon_steps=policy.mpc_horizon_steps,
            temp_weight=policy.mpc_temp_weight,
            energy_weight=policy.mpc_energy_weight,
        )
    raise ValueError(f"Unknown cooling_mode: {policy.cooling_mode}")
