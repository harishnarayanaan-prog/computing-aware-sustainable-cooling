"""Pydantic configuration models with physical parameter validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ServerConfig(BaseModel):
    """Lumped server power and thermal parameters (illustrative)."""

    num_servers: int = Field(default=8, ge=1, le=256)
    p_idle_w: float = Field(default=120.0, ge=0.0, description="Idle power per server [W]")
    p_max_w: float = Field(default=420.0, gt=0.0, description="Max power at u=1, f=1 [W]")
    f_min: float = Field(default=0.4, gt=0.0, le=1.0, description="Minimum relative frequency")
    v_min: float = Field(
        default=0.65, gt=0.0, le=1.0, description="Relative voltage at f_min (linear in f)"
    )
    c_th_j_per_k: float = Field(
        default=6500.0, gt=0.0, description="Lumped thermal capacitance per server [J/K]"
    )
    r_th_base_k_per_w: float = Field(
        default=0.14, gt=0.0, description="Base thermal resistance at fan speed 1.0 [K/W]"
    )
    r_th_airflow_exp: float = Field(
        default=0.55, ge=0.0, le=2.0, description="Exponent for R_th ~ fan_speed^(-exp)"
    )
    t_init_c: float = Field(default=40.0, gt=-20.0, lt=120.0)
    t_throttle_c: float = Field(default=75.0, gt=0.0, lt=150.0)
    t_max_c: float = Field(default=88.0, gt=0.0, lt=150.0)
    max_capacity_rps: float = Field(
        default=2.5, gt=0.0, description="Baseline inference capacity at f=1, batch=1 [req/s]"
    )

    @model_validator(mode="after")
    def _check_physical_bounds(self) -> ServerConfig:
        if self.p_max_w < self.p_idle_w:
            raise ValueError("p_max_w must be >= p_idle_w")
        if self.t_throttle_c >= self.t_max_c:
            raise ValueError("t_throttle_c must be < t_max_c")
        if self.t_init_c >= self.t_max_c:
            raise ValueError("t_init_c must be < t_max_c")
        return self


class CoolingConfig(BaseModel):
    """Cooling plant, fan, and ambient parameters (illustrative)."""

    p_fan_max_w: float = Field(default=45.0, ge=0.0, description="Max fan power per server [W]")
    fan_speed_min: float = Field(default=0.25, gt=0.0, le=1.0)
    t_cold_aisle_target_c: float = Field(default=22.0, gt=0.0, lt=50.0)
    t_air_init_c: float = Field(default=22.0, gt=0.0, lt=60.0)
    c_air_j_per_k: float = Field(
        default=120000.0, gt=0.0, description="Lumped cold-aisle air thermal capacitance [J/K]"
    )
    eta_carnot: float = Field(default=0.45, gt=0.0, le=1.0)
    cop_min: float = Field(default=1.5, gt=0.0)
    cop_max: float = Field(default=8.0, gt=0.0)
    t_economizer_c: float = Field(default=15.0, gt=-40.0, lt=50.0)
    cop_economizer: float = Field(default=18.0, gt=1.0)
    t_condenser_approach_k: float = Field(default=8.0, ge=0.0)
    t_ambient_mean_c: float = Field(default=22.0, gt=-40.0, lt=60.0)
    t_ambient_amp_c: float = Field(default=6.0, ge=0.0, lt=40.0)
    ambient_noise_std_c: float = Field(default=0.3, ge=0.0)
    heat_wave_delta_c: float = Field(default=0.0, ge=0.0)
    heat_wave_start_s: float = Field(default=0.0, ge=0.0)
    heat_wave_end_s: float = Field(default=0.0, ge=0.0)
    fan_degradation_factor: float = Field(
        default=1.0,
        gt=0.0,
        le=1.0,
        description="Effective airflow multiplier (<1 = partial failure)",
    )

    @model_validator(mode="after")
    def _check_cooling_bounds(self) -> CoolingConfig:
        if self.cop_min > self.cop_max:
            raise ValueError("cop_min must be <= cop_max")
        if self.heat_wave_end_s < self.heat_wave_start_s:
            raise ValueError("heat_wave_end_s must be >= heat_wave_start_s")
        return self


class WorkloadConfig(BaseModel):
    """Synthetic inference workload and carbon intensity parameters."""

    mode: Literal["steady", "diurnal", "bursty", "near_capacity", "overload"] = "diurnal"
    base_arrival_rps: float = Field(default=10.0, ge=0.0)
    peak_multiplier: float = Field(default=1.8, ge=1.0)
    burst_multiplier: float = Field(default=2.8, ge=1.0)
    deferrable_fraction: float = Field(default=0.25, ge=0.0, le=1.0)
    deferrable_deadline_s: float = Field(default=1800.0, gt=0.0)
    slo_latency_s: float = Field(default=2.0, gt=0.0)
    batch_base_service_s: float = Field(default=0.40, gt=0.0)
    batch_efficiency_alpha: float = Field(
        default=0.35,
        ge=0.0,
        le=0.9,
        description="Per-request compute reduction with batching: service(b)=b^(1-alpha)/b",
    )
    max_batch_size: int = Field(default=8, ge=1, le=64)
    carbon_mean_g_per_kwh: float = Field(default=320.0, ge=0.0)
    carbon_amp_g_per_kwh: float = Field(default=140.0, ge=0.0)

    @model_validator(mode="after")
    def _check_carbon(self) -> WorkloadConfig:
        if self.carbon_amp_g_per_kwh > self.carbon_mean_g_per_kwh:
            raise ValueError("carbon_amp_g_per_kwh must be <= carbon_mean_g_per_kwh")
        return self


class PolicyConfig(BaseModel):
    """Combined scheduling, DVFS/batching, and cooling control policy."""

    name: str = "baseline"
    placement: Literal["round_robin", "least_loaded", "thermal_aware"] = "round_robin"
    enable_deferral: bool = False
    deferral_carbon_threshold_g_per_kwh: float = Field(default=300.0, ge=0.0)
    dvfs_mode: Literal["fixed_max", "utilization_thermal"] = "fixed_max"
    dvfs_floor: float | None = Field(default=None, gt=0.0, le=1.0)
    dvfs_util_scale: float = Field(default=1.15, gt=0.0)
    batch_mode: Literal["fixed_1", "adaptive_slo"] = "fixed_1"
    batch_budget_frac: float = Field(default=0.65, gt=0.0, le=1.0)
    cooling_mode: Literal["fixed_fan", "rule_based", "pid", "mpc"] = "fixed_fan"
    fixed_fan_speed: float = Field(default=0.8, gt=0.0, le=1.0)
    # Rule-based hysteresis parameters
    rule_t_low_c: float = Field(default=58.0, gt=0.0)
    rule_t_high_c: float = Field(default=70.0, gt=0.0)
    # PID parameters
    pid_target_temp_c: float = Field(default=66.0, gt=0.0)
    pid_kp: float = Field(default=0.08, ge=0.0)
    pid_ki: float = Field(default=0.004, ge=0.0)
    pid_kd: float = Field(default=0.02, ge=0.0)
    # MPC parameters
    mpc_horizon_steps: int = Field(default=4, ge=1, le=20)
    mpc_temp_weight: float = Field(default=2.0, ge=0.0)
    mpc_energy_weight: float = Field(default=1.0, ge=0.0)


class SimulationConfig(BaseModel):
    """Top-level deterministic simulation configuration."""

    scenario: Literal[
        "steady",
        "diurnal",
        "bursty",
        "near_capacity",
        "heat_wave",
        "cooling_degradation",
        "overload",
    ] = "diurnal"
    duration_s: float = Field(default=3600.0, gt=0.0)
    dt_s: float = Field(default=10.0, gt=0.0, le=120.0)
    seed: int = Field(default=0, ge=0)
    server: ServerConfig = Field(default_factory=ServerConfig)
    cooling: CoolingConfig = Field(default_factory=CoolingConfig)
    workload: WorkloadConfig = Field(default_factory=WorkloadConfig)
    policy: PolicyConfig = Field(default_factory=PolicyConfig)
