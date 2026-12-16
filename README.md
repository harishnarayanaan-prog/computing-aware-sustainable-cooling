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

## Key Simulated Results v2 (TEST Seeds 200–299, n=100 Paired Runs)

*simulated; illustrative parameters; not validated against real hardware; the author wrote both the models and the policies.*

- **WIN policies (`Δ SLO <= +1 pp`)**: `ablation_pid` reduces total energy in `steady` (`-0.116 kWh`), `diurnal` (`-0.106 kWh`), `bursty` (`-0.173 kWh`), and `heat_wave` (`-0.106 kWh`) with `0.00 pp` SLO penalty, and cuts `near_capacity` SLO violations by `-13.01 pp` (`-362.4` throttling events).
- **TRADE-OFF policies**: Under causal end-to-end latency, `computing_aware_pid` and `computing_aware_mpc` achieve larger energy savings (`-0.766 kWh` in `diurnal`) at the cost of `+51.23 pp` SLO violations due to aggressive batching + DVFS, except in `overload` where batching clears the queue (`-38.22 pp` SLO violations).
- **v1 Superseded**: See [docs/results_v1_superseded.md](docs/results_v1_superseded.md) and [docs/results.md](docs/results.md).
  - `bursty`: `computing_aware_pid` increases p95 latency (`54.53 s` vs `46.65 s`, `+16.9%`) and SLO violation rate (`57.9%` vs `56.4%`).
  - `cooling_degradation`: eliminates throttling (`0` vs `1543.4`) but increases PUE (`1.215` vs `1.171`) and SLO violations (`7.6%` vs `0.8%`).
  - `overload`: `computing_aware_mpc` uses `+1.05%` more energy and higher PUE (`1.206` vs `1.162`) due to fan cube-law power at saturation.

## Limitations

- Lumped single-node RC thermal model (not CFD; no spatial hot spots or recirculation).
- Same author wrote both the models and policies.
- Synthetic workload and synthetic carbon intensity profiles.
- See [`docs/model_assumptions.md`](docs/model_assumptions.md) and [`docs/results.md`](docs/results.md) for full details.
