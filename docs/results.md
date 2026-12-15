# Simulation Results

> **Simulated; illustrative parameters; not validated against real hardware.**
> The author wrote both the physical models and the control policies, so these results characterize the behaviour of the simplified lumped model rather than real-world datacenter savings.

## 1. DEV Tuning (Seeds 0–29)

Grid search on `diurnal` and `heat_wave` (DEV seeds `0..29`, fixed grid per `docs/experiment_protocol.md`):
- **PID**: `pid_target_temp_c = 70.0 °C`, `pid_kp = 0.12` (mean energy `2.5985 kWh`, `0` throttling events, mean p95 latency `0.0374 s`).
- **MPC**: `mpc_temp_weight = 1.0` (mean energy `2.6141 kWh`, `0` throttling events, mean p95 latency `0.0374 s`).

Parameters were frozen before evaluating TEST seeds `100..199` once.

## 2. Frozen TEST Results (Seeds 100–199, n=100 Paired Runs)

| Scenario | Policy | Energy (kWh) [95% CI] | % vs Base | PUE | p95 Lat (s) | SLO Viol | Throttle | Carbon (kg) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| steady | baseline | 2.565 [2.564, 2.566] | +0.0% | 1.187 | 0.000 | 0.0% | 0.0 | 0.683 |
| steady | ablation_placement | 2.565 [2.564, 2.566] | +0.0% | 1.187 | 0.000 | 0.0% | 0.0 | 0.683 |
| steady | ablation_dvfs | 2.211 [2.210, 2.212] | -13.8% | 1.205 | 0.049 | 0.0% | 0.0 | 0.589 |
| steady | ablation_batching | 2.565 [2.564, 2.566] | +0.0% | 1.187 | 0.000 | 0.0% | 0.0 | 0.683 |
| steady | ablation_deferral | 2.565 [2.564, 2.566] | +0.0% | 1.187 | 0.000 | 0.0% | 0.0 | 0.683 |
| steady | ablation_pid | 2.449 [2.447, 2.451] | -4.5% | 1.134 | 0.000 | 0.0% | 0.0 | 0.652 |
| steady | ablation_mpc | 2.459 [2.458, 2.461] | -4.1% | 1.139 | 0.000 | 0.0% | 0.0 | 0.655 |
| steady | computing_aware_pid | 2.033 [2.031, 2.034] | -20.7% | 1.108 | 0.049 | 0.0% | 0.0 | 0.541 |
| steady | computing_aware_mpc | 2.039 [2.038, 2.041] | -20.5% | 1.111 | 0.049 | 0.0% | 0.0 | 0.543 |
| diurnal | baseline | 2.955 [2.953, 2.956] | +0.0% | 1.173 | 0.000 | 0.0% | 0.0 | 0.787 |
| diurnal | ablation_dvfs | 2.676 [2.674, 2.678] | -9.4% | 1.182 | 0.037 | 0.0% | 0.0 | 0.712 |
| diurnal | ablation_pid | 2.981 [2.979, 2.983] | +0.9% | 1.183 | 0.000 | 0.0% | 0.0 | 0.792 |
| diurnal | ablation_mpc | 3.001 [2.999, 3.003] | +1.6% | 1.191 | 0.000 | 0.0% | 0.0 | 0.798 |
| diurnal | computing_aware_pid | 2.600 [2.598, 2.603] | -12.0% | 1.148 | 0.037 | 0.0% | 0.0 | 0.691 |
| diurnal | computing_aware_mpc | 2.616 [2.613, 2.618] | -11.5% | 1.155 | 0.037 | 0.0% | 0.0 | 0.695 |
| bursty | baseline | 2.898 [2.871, 2.925] | +0.0% | 1.175 | 46.650 | 56.4% | 75.7 | 0.772 |
| bursty | ablation_dvfs | 2.689 [2.658, 2.721] | -7.2% | 1.183 | 49.155 | 56.9% | 0.0 | 0.717 |
| bursty | computing_aware_pid | 2.608 [2.569, 2.646] | -10.0% | 1.158 | 54.531 | 57.9% | 0.0 | 0.694 |
| bursty | computing_aware_mpc | 2.656 [2.616, 2.696] | -8.3% | 1.167 | 49.663 | 57.0% | 0.0 | 0.707 |
| heat_wave | baseline | 2.955 [2.953, 2.956] | +0.0% | 1.173 | 0.000 | 0.0% | 0.0 | 0.787 |
| heat_wave | computing_aware_pid | 2.600 [2.598, 2.603] | -12.0% | 1.148 | 0.037 | 0.0% | 0.0 | 0.691 |
| heat_wave | computing_aware_mpc | 2.616 [2.613, 2.618] | -11.5% | 1.155 | 0.037 | 0.0% | 0.0 | 0.695 |
| cooling_degradation | baseline | 2.728 [2.727, 2.729] | +0.0% | 1.171 | 0.176 | 0.8% | 1543.4 | 0.728 |
| cooling_degradation | computing_aware_pid | 2.548 [2.547, 2.549] | -6.6% | 1.215 | 1.651 | 7.6% | 0.0 | 0.678 |
| cooling_degradation | computing_aware_mpc | 2.578 [2.577, 2.579] | -5.5% | 1.219 | 1.626 | 7.5% | 0.0 | 0.686 |
| overload | baseline | 3.454 [3.454, 3.454] | +0.0% | 1.162 | 1117.526 | 99.6% | 1776.0 | 0.922 |
| overload | computing_aware_pid | 3.453 [3.453, 3.453] | -0.0% | 1.204 | 1163.794 | 99.6% | 0.0 | 0.921 |
| overload | computing_aware_mpc | 3.490 [3.490, 3.490] | +1.0% | 1.206 | 1151.674 | 99.6% | 0.0 | 0.931 |

## 3. Where Computing-Aware Policies Are Worse Than Baseline

1. **Latency in `steady`, `diurnal`, `heat_wave`**: `p95_latency_s` increases from `0.000 s` to `0.037–0.049 s` due to DVFS frequency scaling (still well within the `0.80 s` SLO).
2. **`bursty` scenario**: `computing_aware_pid` increases `p95_latency_s` from `46.650 s` to `54.531 s` (`+16.89%`) and `slo_violation_rate` from `56.4%` to `57.9%` (`+2.77%`).
3. **`cooling_degradation` scenario**: Both `computing_aware_pid` and `computing_aware_mpc` eliminate throttling (`0.0` vs `1543.4`), but increase PUE (`1.215` / `1.219` vs `1.171`), `p95_latency_s` (`1.651 s` / `1.626 s` vs `0.176 s`), and `slo_violation_rate` (`7.6%` / `7.5%` vs `0.8%`) because proactive thermal DVFS slows down execution.
4. **`overload` scenario**: `computing_aware_mpc` is worse than `baseline` on total energy (`3.490` vs `3.454 kWh`, `+1.05%`), PUE (`1.206` vs `1.162`), `p95_latency_s` (`1151.7 s` vs `1117.5 s`), and carbon (`0.931` vs `0.922 kg`) due to max-speed fan cube-law power (`s^3`) during sustained saturation.

## 4. Figures (Simulated; Illustrative Parameters; Not Validated Against Real Hardware)

![Total Energy by Scenario](figures/energy_by_scenario.png)
![Diurnal Ablation](figures/ablation_diurnal.png)
![Heat Wave Time Series](figures/timeseries_heat_wave.png)
