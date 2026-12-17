# Computing-Aware Sustainable Cooling (`coolcompute`)

> **Disclaimer**: `coolcompute` is a **software-only, offline, deterministic simulator** using **illustrative parameters**. All results are **simulated; illustrative parameters; not validated against real hardware; the author wrote both the models and the policies**. Never interpret these numbers as real-world datacenter energy savings.

## What It Simulates

`coolcompute` models how AI/inference workload scheduling, DVFS frequency scaling, adaptive batching, carbon-aware deferral, and cooling fan control interact in an 8-server cluster:
- **Power & Fan**: $P = P_{\text{idle}} + (P_{\max} - P_{\text{idle}}) u f V(f)^2$, fan affinity cube law ($P_{\text{fan}} \propto s^3$).
- **Thermal**: Lumped RC thermal node per server coupled to cold-aisle air, with thermal throttling above $T_{\text{throttle}}$ and shutdown above $T_{\max}$.
- **Cooling Plant**: Carnot-fraction COP with clamping and free-cooling economizer mode below $T_{\text{economizer}}$.
- **Workload**: Poisson arrivals (steady, diurnal, MMPP bursty, overload), adaptive batching, latency SLOs, deferrable jobs with deadlines, and synthetic carbon intensity.
- **Controllers**: `fixed_fan`, `rule_based` (hysteresis), `pid` (anti-windup + saturation), and `mpc` (finite-horizon grid search).

## How to Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
coolcompute simulate --scenario diurnal --policy computing_aware_pid --seed 100
coolcompute tune --out reports/dev_tuning.json
coolcompute experiment --protocol docs/experiment_protocol.md --out reports/test --seed-start 100 --seed-end 199 --pid-target 70.0 --pid-kp 0.12 --mpc-weight 1.0
coolcompute figures --input reports/test/raw_runs.csv --out docs/figures
```

## Key Simulated Results v3 (TEST Seeds 300–399, n=100 Paired Runs)

*simulated; illustrative parameters; not validated against real hardware; the author wrote both the models and the policies.*

- **SLO-constrained feasible-first tuning (Protocol v3)**: Raising the DVFS floor (`0.80`), tightening adaptive batching budget (`0.35`), and disabling carbon deferral under latency SLOs turns both `computing_aware_pid` and `computing_aware_mpc` into **WIN** policies across all 6 non-overload scenarios (`Δ SLO <= +0.51 pp`), cutting energy by **`-0.220` to `-0.472 kWh`** (`-8.7%` to `-18.1%`) with `computing_aware_mpc` saving `-0.469 kWh` (`-18.1%`) in `diurnal` (`Δ SLO = +0.35 pp`) and `-25.17 pp` SLO violations in `near_capacity`. In `overload` (135% load), both are **LOSS** (`+0.101` to `+0.139 kWh` higher energy to eliminate `-1824` throttling events).
- **Sensitivity (`±20%` on `diurnal`)**: Top 2 (`computing_aware_mpc < computing_aware_pid`) hold across all 9 perturbations, while the full 5-policy ranking **flips** at `r_th_base -20%` and `r_th_base +20%`.
- **v1/v2 History**: See [docs/results_v1_superseded.md](docs/results_v1_superseded.md) and [docs/results.md](docs/results.md).

## Limitations

- Lumped single-node RC thermal model (not CFD; no spatial hot spots or recirculation).
- Same author wrote both the models and policies.
- Synthetic workload and synthetic carbon intensity profiles.
- See [`docs/model_assumptions.md`](docs/model_assumptions.md) and [`docs/results.md`](docs/results.md) for full details.
