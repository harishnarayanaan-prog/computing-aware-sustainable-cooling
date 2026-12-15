# Verification Matrix

| Requirement | Implementation | Test File / Check | Status |
|---|---|---|---|
| Server power model ($P_{\text{idle}}, P_{\max}, f \cdot V(f)^2$) & fan cube law | `src/coolcompute/models/power.py` | `tests/test_models.py` (unit + Hypothesis) | Unit-test verified |
| Lumped RC thermal steady-state & exact energy balance | `src/coolcompute/models/thermal.py` | `tests/test_models.py` (analytic + Hypothesis) | Unit-test verified |
| Cooling COP clamping & free-cooling economizer | `src/coolcompute/models/cooling.py` | `tests/test_models.py` | Unit-test verified |
| Physical parameter validation | `src/coolcompute/config.py` | `tests/test_models.py` | Unit-test verified |
| Deterministic seeded workload & paired traces | `src/coolcompute/workload.py` | `tests/test_simulator.py` | Unit-test verified |
| PID anti-windup/saturation, rule hysteresis, MPC bounds | `src/coolcompute/policies.py` | `tests/test_simulator.py` | Unit-test verified |
| Job conservation, thermal safety, overload behaviour | `src/coolcompute/simulator.py` | `tests/test_simulator.py` | Unit-test verified |
| Metrics, PUE, percentiles, paired bootstrap CI | `src/coolcompute/metrics.py` | `tests/test_simulator.py` | Unit-test verified |
| Typer CLI exit codes & experiment runner | `src/coolcompute/cli.py`, `experiment.py` | `tests/test_cli_and_experiment.py` | Unit-test verified |
| DEV tuning (`0..29`) & frozen TEST (`100..199`) | `reports/dev_tuning.json`, `reports/test/` | `coolcompute tune` & `coolcompute experiment` | Simulation verified |
| Code style & linting | `pyproject.toml` | `ruff check .` | Lint verified |
