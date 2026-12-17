# Pre-Registered Experiment Protocol v2

> **Label**: All results produced under this protocol are **simulated; illustrative parameters; not validated against real hardware**. The author wrote both the physical models and the control policies, so results characterize the behaviour of the model rather than real-world savings.

## 1. Cluster Capacity & Scenario Calibration

With `num_servers = 8` and `max_capacity_rps = 2.5 req/s` (`batch_base_service_s = 0.40 s` at `f = 1.0, batch = 1`):
$$\text{Cluster Capacity} = 8 \times 2.5 = 20.0\text{ req/s}.$$

| Scenario | Workload Mode | Offered Load (req/s) | Avg Utilization | Ambient / Cooling Condition |
|---|---|---:|---:|---|
| `steady` | `steady` (`base=10.0`) | `10.0` | `50%` | Diurnal ambient (`22 ± 6 °C`) |
| `diurnal` | `diurnal` (`base=8.0, peak=1.75x`) | `5.2–14.0` (avg ~`9.6`) | ~`48%` | Diurnal ambient (`22 ± 6 °C`) |
| `bursty` | `bursty` (`base=7.0, burst=1.8x`) | `5.25–12.6` (avg ~`7.0`) | ~`35%` | Diurnal ambient (`22 ± 6 °C`) |
| `near_capacity` | `near_capacity` (`0.85 × 20.0`) | `17.0` | `85%` | Diurnal ambient (`22 ± 6 °C`) |
| `heat_wave` | `diurnal` (`base=8.0, peak=1.75x`) | `5.2–14.0` (avg ~`9.6`) | ~`48%` | `+14 °C` heat wave during `[0.25T, 0.75T]` |
| `cooling_degradation` | `diurnal` (`base=8.0, peak=1.75x`) | `5.2–14.0` (avg ~`9.6`) | ~`48%` | `fan_degradation_factor = 0.55` |
| `overload` | `overload` (`1.35 × 20.0`) | `27.0` | `135%` | Explicitly overloaded stress test |

End-to-end request latency is defined causally as `queue_wait + batching_delay + service_time` (`finish_t - arr_s >= batch_service_s > 0`).

## 2. Policies & Ablation Suite

Unchanged 9-policy suite: `baseline`, `ablation_placement`, `ablation_dvfs`, `ablation_batching`, `ablation_deferral`, `ablation_pid`, `ablation_mpc`, `computing_aware_pid`, `computing_aware_mpc`.

## 3. DEV / TEST Split v2 & Tuning Grid

- **DEV set v2**: Seeds `30..59` (30 paired seeds). Grid search on `diurnal` and `heat_wave` for `pid_target_temp_c` ∈ `{62.0, 66.0, 70.0}`, `pid_kp` ∈ `{0.05, 0.08, 0.12}`, and `mpc_temp_weight` ∈ `{1.0, 2.0, 4.0}`.
- **Freeze**: Selected parameters are frozen before running TEST v2.
- **TEST set v2**: Seeds `200..299` (100 paired seeds), evaluated **once** after freezing.

## 4. Statistical Method, WIN vs TRADE-OFF, and Sensitivity

- For every `(scenario, policy)` vs `baseline`, report **paired-difference 95% bootstrap CIs** (2000 resamples) for `total_energy_kwh`, `pue`, `p95_latency_s`, `slo_violation_rate`, `throttling_events`, and `carbon_kg`.
- **Outcome classification**:
  - **WIN**: `Δ slo_violation_rate <= +1.0 pp` (not worse than baseline by more than 1 percentage point).
  - **TRADE-OFF**: `Δ slo_violation_rate > +1.0 pp` (reported separately).
- **Sensitivity**: One-at-a-time `±20%` perturbation of `r_th_base_k_per_w`, `p_idle_w`, `eta_carnot`, and `r_th_airflow_exp` on TEST seeds `200..209` to check policy ranking stability.

---

# Pre-Registered Experiment Protocol v3 (SLO-Constrained Tuning)

> **Motivation**: Under v2, `computing_aware_pid` and `computing_aware_mpc` were tuned for energy with only a `mean_p95 > 0.35` penalty on two scenarios, producing `TRADE-OFF` outcomes (`+13` to `+52 pp` SLO violations) in non-overload scenarios, and policy rankings flipped at `r_th_base_k_per_w +20%`.

## 1. DEV / TEST Split v3

- **DEV set v3**: Paired seeds `60..89` (`30` seeds) across all **6 non-overload scenarios** (`steady`, `diurnal`, `bursty`, `near_capacity`, `heat_wave`, `cooling_degradation`).
- **TEST set v3**: Paired seeds `300..399` (`100` seeds) across all 7 scenarios (including `overload`), evaluated **once** after freezing the DEV-selected policy parameters.

## 2. Feasible-First SLO-Constrained Objective

A candidate configuration $\theta$ is **feasible** if and only if in **every** non-overload scenario $s \in \{\text{steady}, \text{diurnal}, \text{bursty}, \text{near\_capacity}, \text{heat\_wave}, \text{cooling\_degradation}\}$:
$$\Delta \text{SLO\_violation\_rate}(s, \theta) = \overline{\text{SLO}}(s, \theta) - \overline{\text{SLO}}(s, \text{baseline}) \le +0.01\text{ (+1.0 percentage point)}.$$

Among feasible candidates, select $\theta^*$ minimizing mean total energy across the 6 non-overload scenarios. If no candidate is feasible for a controller family, report `"No feasible setting found"` explicitly.

## 3. Fixed Search Grids (Pre-Registered)

- **Shared compute/deferral knobs**:
  - `enable_deferral` ∈ `{False, True}`
  - `dvfs_floor` ∈ `{0.60, 0.80, 0.95}`
  - `dvfs_util_scale` ∈ `{1.25, 1.60}`
  - `batch_mode` / `batch_budget_frac` ∈ `{("fixed_1", 0.25), ("adaptive_slo", 0.35), ("adaptive_slo", 0.55)}`
- **PID fan controller gains**:
  - `pid_target_temp_c` ∈ `{58.0, 62.0}`, `pid_kp` ∈ `{0.08, 0.14}`
- **MPC fan controller gains**:
  - `mpc_temp_weight` ∈ `{2.0, 6.0}`

## 4. WIN / TRADE-OFF / LOSS Classification & Sensitivity

- **WIN**: `Δ slo_violation_rate <= +1.0 pp` AND `95% paired-difference bootstrap CI` for `Δ total_energy_kwh` is strictly `< 0` (significant energy reduction).
- **TRADE-OFF**: `Δ slo_violation_rate > +1.0 pp` (even if energy is lower).
- **LOSS**: `Δ slo_violation_rate <= +1.0 pp` AND energy is not significantly lower (CI includes `0` or `> 0`).
- **Sensitivity**: One-at-a-time `±20%` perturbation of `r_th_base_k_per_w`, `p_idle_w`, `eta_carnot`, and `r_th_airflow_exp` on TEST v3 seeds `300..309`; report whether the policy ranking holds or flips.
