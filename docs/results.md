# Simulation Results v2

> **simulated; illustrative parameters; not validated against real hardware; the author wrote both the models and the policies.**
> Prior v1 results are superseded and archived in [results_v1_superseded.md](results_v1_superseded.md).

- **Protocol v2 commit hash**: `d93c25c` (`docs/experiment_protocol.md`, committed before running TEST v2)
- **DEV v2 tuning (seeds 30–59)**: `pid_target_temp_c = 70.0 °C`, `pid_kp = 0.12`, `mpc_temp_weight = 1.0`
- **TEST v2 evaluation (seeds 200–299, n=100 paired runs)**:

## 1. WIN Policies (`Δ SLO violation <= +1.0 pp`) & Baseline

| Scenario | Policy | Outcome | Energy (kWh) | Δ Energy [95% CI] | Δ PUE [95% CI] | Δ p95 Lat (s) [95% CI] | Δ SLO Viol (pp) [95% CI] | Δ Throttle | Δ Carbon (kg) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| steady | baseline | BASELINE | 2.563 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| steady | ablation_pid | WIN | 2.447 | -0.116 [-0.116, -0.116] | -0.054 [-0.054, -0.054] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.032 |
| steady | ablation_mpc | WIN | 2.457 | -0.106 [-0.106, -0.106] | -0.049 [-0.049, -0.049] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.029 |
| diurnal | baseline | BASELINE | 2.585 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| diurnal | ablation_pid | WIN | 2.479 | -0.106 [-0.106, -0.106] | -0.049 [-0.049, -0.049] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.029 |
| diurnal | ablation_mpc | WIN | 2.490 | -0.095 [-0.096, -0.095] | -0.044 [-0.044, -0.043] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.026 |
| bursty | baseline | BASELINE | 2.175 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| bursty | ablation_dvfs | WIN | 1.945 | -0.230 [-0.232, -0.228] | +0.016 [+0.016, +0.016] | +0.319 [+0.306, +0.333] | +0.79 [+0.77, +0.82] | +0.0 | -0.061 |
| bursty | ablation_pid | WIN | 2.002 | -0.173 [-0.175, -0.172] | -0.096 [-0.098, -0.095] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.047 |
| bursty | ablation_mpc | WIN | 2.009 | -0.166 [-0.168, -0.165] | -0.093 [-0.094, -0.091] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.045 |
| near_capacity | baseline | BASELINE | 3.364 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| near_capacity | ablation_pid | WIN | 3.572 | +0.208 [+0.208, +0.208] | +0.032 [+0.032, +0.032] | -0.964 [-1.136, -0.816] | -13.01 [-13.61, -12.45] | -362.4 | +0.053 |
| near_capacity | ablation_mpc | WIN | 3.585 | +0.221 [+0.221, +0.222] | +0.035 [+0.035, +0.035] | -0.970 [-1.142, -0.822] | -13.19 [-13.79, -12.62] | -636.3 | +0.057 |
| heat_wave | baseline | BASELINE | 2.611 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| heat_wave | ablation_pid | WIN | 2.505 | -0.106 [-0.106, -0.105] | -0.048 [-0.049, -0.048] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.029 |
| heat_wave | ablation_mpc | WIN | 2.516 | -0.094 [-0.095, -0.094] | -0.043 [-0.043, -0.043] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | -0.026 |
| cooling_degradation | baseline | BASELINE | 2.520 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| cooling_degradation | ablation_pid | WIN | 2.623 | +0.104 [+0.103, +0.104] | +0.030 [+0.030, +0.030] | -0.092 [-0.093, -0.091] | -0.32 [-0.33, -0.31] | -240.8 | +0.026 |
| overload | baseline | BASELINE | 3.468 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.0 | +0.000 |
| overload | computing_aware_pid | WIN | 3.356 | -0.112 [-0.113, -0.112] | +0.039 [+0.039, +0.039] | -1095.802 [-1097.651, -1093.980] | -38.22 [-38.90, -37.45] | -1824.0 | -0.033 |
| overload | computing_aware_mpc | WIN | 3.388 | -0.080 [-0.081, -0.079] | +0.042 [+0.042, +0.042] | -1096.002 [-1097.864, -1094.166] | -41.33 [-41.90, -40.73] | -1824.0 | -0.024 |

## 2. TRADE-OFF Policies (`Δ SLO violation > +1.0 pp`)

| Scenario | Policy | Outcome | Energy (kWh) | Δ Energy [95% CI] | Δ p95 Lat (s) [95% CI] | Δ SLO Viol (pp) [95% CI] |
|---|---|---|---:|---:|---:|---:|
| steady | computing_aware_pid | TRADE-OFF | 1.799 | -0.765 [-0.765, -0.764] | +2.997 [+2.992, +3.002] | +51.59 [+51.50, +51.67] |
| diurnal | computing_aware_pid | TRADE-OFF | 1.819 | -0.766 [-0.766, -0.766] | +2.944 [+2.939, +2.948] | +51.23 [+51.13, +51.33] |
| bursty | computing_aware_pid | TRADE-OFF | 1.541 | -0.634 [-0.637, -0.631] | +2.668 [+2.650, +2.686] | +38.13 [+38.02, +38.24] |
| near_capacity | computing_aware_pid | TRADE-OFF | 2.545 | -0.819 [-0.820, -0.818] | +0.144 [-0.032, +0.294] | +12.66 [+11.97, +13.32] |
| heat_wave | computing_aware_pid | TRADE-OFF | 1.837 | -0.773 [-0.774, -0.773] | +2.944 [+2.939, +2.948] | +51.23 [+51.13, +51.33] |
| cooling_degradation | computing_aware_pid | TRADE-OFF | 1.905 | -0.615 [-0.616, -0.614] | +2.839 [+2.833, +2.844] | +50.88 [+50.78, +50.99] |

*(Full 63-row table in `reports/test_v2/summary_table.md`.)*

## 3. ±20% One-at-a-Time Sensitivity Analysis (TEST Seeds 200–209, `diurnal`)

Nominal ranking: `computing_aware_pid < computing_aware_mpc < ablation_pid < ablation_mpc < baseline`.
- Stable (`matches_nominal_ranking = true`) for: `r_th_base -20%`, `p_idle ±20%`, `eta_carnot ±20%`, `fan_exp ±20%`.
- **Ranking flip** at `r_th_base +20%`: `computing_aware_pid < computing_aware_mpc < baseline < ablation_pid < ablation_mpc` (higher thermal resistance forces `ablation_pid`/`ablation_mpc` to spin fans faster than fixed 0.80, exceeding baseline energy while preventing throttling).

## 4. Figures

![Total Energy by Scenario](figures/energy_by_scenario.png)
![Diurnal Ablation](figures/ablation_diurnal.png)
![Heat Wave Time Series](figures/timeseries_heat_wave.png)
![Energy vs SLO Violation Pareto Scatter](figures/pareto_by_scenario.png)
