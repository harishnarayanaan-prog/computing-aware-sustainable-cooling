# Pre-Registered Experiment Protocol

> **Label**: All results produced under this protocol are **simulated; illustrative parameters; not validated against real hardware**. The author wrote both the physical models and the control policies, so results characterize the behaviour of the model rather than real-world savings.

## 1. Scenarios (6)

All runs use an 8-server cluster (`num_servers=8`, `duration_s=3600.0`, `dt_s=10.0`, `base_arrival_rps=10.0`, `slo_latency_s=0.80`, `t_throttle_c=75.0`, `t_max_c=88.0`).
1. `steady`: Constant Poisson arrival rate (`base_arrival_rps`), diurnal ambient.
2. `diurnal`: Diurnal sinusoidal arrival modulation (`peak_multiplier=1.8`).
3. `bursty`: 2-state Markov-modulated Poisson process (`burst_multiplier=2.8`).
4. `heat_wave`: Diurnal workload + $+12\,^\circ\text{C}$ ambient heat wave during $[0.25 T, 0.75 T]$.
5. `cooling_degradation`: Diurnal workload + partial fan failure (`fan_degradation_factor=0.55`).
6. `overload`: Arrival rate exceeds cluster capacity (`1.35x` max cluster RPS) to test throttling and queue buildup.

## 2. Policies & Ablation Suite

- `baseline`: `round_robin` placement, `fixed_max` DVFS, `fixed_1` batching, `fixed_fan` (speed `0.80`), no deferral.
- `ablation_placement`: `thermal_aware` placement only (other settings baseline).
- `ablation_dvfs`: `utilization_thermal` DVFS only.
- `ablation_batching`: `adaptive_slo` batching only.
- `ablation_deferral`: Carbon-aware deferral only (`deferral_carbon_threshold=300 g/kWh`).
- `ablation_pid`: `pid` cooling controller only.
- `ablation_mpc`: `mpc` cooling controller only.
- `computing_aware_pid`: Combined `thermal_aware` + deferral + `utilization_thermal` DVFS + `adaptive_slo` batching + `pid` cooling.
- `computing_aware_mpc`: Combined `thermal_aware` + deferral + `utilization_thermal` DVFS + `adaptive_slo` batching + `mpc` cooling.

## 3. DEV / TEST Split & Tuning Grid

- **DEV set**: Seeds `0..29` (30 paired seeds). Used exclusively to select:
  - PID `pid_target_temp_c` from fixed grid `{62.0, 66.0, 70.0}` and `pid_kp` from `{0.05, 0.08, 0.12}` on `diurnal` and `heat_wave` (minimizing total energy subject to zero throttling events and `p95_latency_s <= slo_latency_s`).
  - MPC `mpc_temp_weight` from `{1.0, 2.0, 4.0}` on the same criterion.
- **Freeze**: Selected parameters are frozen in code/config before running TEST.
- **TEST set**: Seeds `100..199` (100 paired seeds), evaluated **once** after freezing. Every policy receives the exact same `ScenarioTrace` per `(scenario, seed)`.

## 4. Reported Metrics & Statistical Method

For each `(scenario, policy)`:
- Mean and **paired-bootstrap 95% CI** (2000 resamples) vs `baseline` for: `total_energy_kwh`, `pue`, `p95_latency_s`, `slo_violation_rate`, `throttling_events`, `carbon_kg`.
- Percentage change vs `baseline`.
- Explicit identification of every scenario/metric where a computing-aware policy performs **worse** than `baseline` or violates thermal/SLO constraints.
