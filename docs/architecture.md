# Architecture (`coolcompute`)

```mermaid
flowchart LR
    CFG["config.py (Pydantic v2)"] --> WL["workload.py (Seeded ScenarioTrace)"]
    WL --> SIM["simulator.py (Fixed-Step Loop)"]
    CFG --> SIM
    SIM --> POL["policies.py (Placement, DVFS, Batching, Fan PID/MPC)"]
    SIM --> MOD["models/ (power, thermal, cooling)"]
    POL --> MOD
    SIM --> MET["metrics.py (Energy, PUE, Latency, Paired Bootstrap CIs)"]
    MET --> EXP["experiment.py (DEV Tuning & TEST Runner + Figures)"]
    EXP --> CLI["cli.py (Typer CLI)"]
```

## Module Responsibilities

- `config.py`: Physical parameter schemas and validation bounds.
- `models/`: Pure functions with explicit units (`power.py`, `thermal.py`, `cooling.py`).
- `workload.py`: Deterministic seeded Poisson/MMPP workload, ambient temperature, and synthetic carbon traces.
- `policies.py`: Placement (`round_robin`, `least_loaded`, `thermal_aware`), DVFS, adaptive batching, and fan controllers (`fixed_fan`, `rule_based`, `pid`, `mpc`).
- `simulator.py`: Fixed-step cluster + cooling loop ensuring job conservation and paired trace replay.
- `metrics.py`: Energy, PUE, latency percentiles, and paired-bootstrap 95% confidence intervals.
- `experiment.py`: DEV grid tuning, frozen TEST evaluation, CSV/JSON/Markdown/figure generation.
- `cli.py`: `coolcompute` Typer CLI (`simulate`, `experiment`, `report`, `figures`).
