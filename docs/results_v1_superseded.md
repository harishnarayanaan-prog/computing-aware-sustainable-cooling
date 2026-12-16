# Superseded v1 Simulation Results

> **SUPERSEDED**: These v1 results are superseded by v2 (`docs/results.md`) due to four simulator/evaluation defects identified during review:
> 1. `heat_wave` used relative timestamps (`0.25*duration_s..0.75*duration_s`) against `t_clock_s` (`28800+t_rel_s`), so the heat-wave ambient delta was never applied and `heat_wave` produced identical energy to `diurnal`.
> 2. `simulator.py` clamped `finish_t - arr_s` to `0.0` when `finish_t < arr_s` in idle steps, yielding `p95_latency_s = 0.000 s` in `steady` and `diurnal`.
> 3. `bursty` (`base=10.0, burst_multiplier=2.8`) exceeded the `20.0 req/s` cluster capacity during bursts, overloading all policies (`56.4%` baseline SLO violation).
> 4. `summary_table.md` reported per-policy mean CIs rather than paired-difference CIs vs `baseline`, and did not separate `WIN` vs `TRADE-OFF` outcomes.

For historical reference, v1 TEST seeds `100..199` reported:
- `steady`: `baseline` `2.565 kWh` (`p95=0.000s`), `computing_aware_pid` `2.033 kWh` (`-20.7%`), `computing_aware_mpc` `2.039 kWh` (`-20.5%`).
- `diurnal` & `heat_wave`: identical `baseline` `2.955 kWh`, `computing_aware_pid` `2.600 kWh` (`-12.0%`).
- `bursty`: `baseline` `2.898 kWh` (`56.4%` SLO viol), `computing_aware_pid` `2.608 kWh` (`57.9%` SLO viol).
- `cooling_degradation`: `baseline` `2.728 kWh` (`0.8%` SLO viol), `computing_aware_pid` `2.548 kWh` (`7.6%` SLO viol).
- `overload`: `baseline` `3.454 kWh` (`99.6%` SLO viol), `computing_aware_mpc` `3.490 kWh` (`+1.0%`).
