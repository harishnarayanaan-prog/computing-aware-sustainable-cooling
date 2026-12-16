"""Experiment runner, DEV tuning, paired-bootstrap reporting, and figure generation."""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from coolcompute.config import PolicyConfig, ServerConfig, SimulationConfig, WorkloadConfig
from coolcompute.metrics import paired_bootstrap_ci
from coolcompute.simulator import run_simulation
from coolcompute.workload import generate_trace

SCENARIOS: list[str] = [
    "steady",
    "diurnal",
    "bursty",
    "near_capacity",
    "heat_wave",
    "cooling_degradation",
    "overload",
]

SIM_LABEL = "Simulated; illustrative parameters; not validated against real hardware"


def build_policy_suite(
    pid_target_temp_c: float = 66.0,
    pid_kp: float = 0.08,
    mpc_temp_weight: float = 2.0,
) -> list[PolicyConfig]:
    """Return the pre-registered policy and ablation suite."""
    return [
        PolicyConfig(
            name="baseline",
            placement="round_robin",
            enable_deferral=False,
            dvfs_mode="fixed_max",
            batch_mode="fixed_1",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.80,
        ),
        PolicyConfig(
            name="ablation_placement",
            placement="thermal_aware",
            enable_deferral=False,
            dvfs_mode="fixed_max",
            batch_mode="fixed_1",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.80,
        ),
        PolicyConfig(
            name="ablation_dvfs",
            placement="round_robin",
            enable_deferral=False,
            dvfs_mode="utilization_thermal",
            batch_mode="fixed_1",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.80,
        ),
        PolicyConfig(
            name="ablation_batching",
            placement="round_robin",
            enable_deferral=False,
            dvfs_mode="fixed_max",
            batch_mode="adaptive_slo",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.80,
        ),
        PolicyConfig(
            name="ablation_deferral",
            placement="round_robin",
            enable_deferral=True,
            dvfs_mode="fixed_max",
            batch_mode="fixed_1",
            cooling_mode="fixed_fan",
            fixed_fan_speed=0.80,
        ),
        PolicyConfig(
            name="ablation_pid",
            placement="round_robin",
            enable_deferral=False,
            dvfs_mode="fixed_max",
            batch_mode="fixed_1",
            cooling_mode="pid",
            pid_target_temp_c=pid_target_temp_c,
            pid_kp=pid_kp,
        ),
        PolicyConfig(
            name="ablation_mpc",
            placement="round_robin",
            enable_deferral=False,
            dvfs_mode="fixed_max",
            batch_mode="fixed_1",
            cooling_mode="mpc",
            mpc_temp_weight=mpc_temp_weight,
        ),
        PolicyConfig(
            name="computing_aware_pid",
            placement="thermal_aware",
            enable_deferral=True,
            dvfs_mode="utilization_thermal",
            batch_mode="adaptive_slo",
            cooling_mode="pid",
            pid_target_temp_c=pid_target_temp_c,
            pid_kp=pid_kp,
        ),
        PolicyConfig(
            name="computing_aware_mpc",
            placement="thermal_aware",
            enable_deferral=True,
            dvfs_mode="utilization_thermal",
            batch_mode="adaptive_slo",
            cooling_mode="mpc",
            mpc_temp_weight=mpc_temp_weight,
        ),
    ]


def make_scenario_config(
    scenario: str,
    seed: int,
    policy: PolicyConfig,
    server: ServerConfig | None = None,
    eta_carnot: float | None = None,
) -> SimulationConfig:
    """Create the canonical v2 SimulationConfig for a scenario and seed."""
    if scenario == "bursty":
        wl = WorkloadConfig(base_arrival_rps=7.0, burst_multiplier=1.8)
    elif scenario == "near_capacity":
        wl = WorkloadConfig(base_arrival_rps=17.0)
    elif scenario == "steady":
        wl = WorkloadConfig(base_arrival_rps=10.0)
    else:
        wl = WorkloadConfig(base_arrival_rps=8.0, peak_multiplier=1.75)

    cfg = SimulationConfig(
        scenario=scenario,  # type: ignore[arg-type]
        duration_s=3600.0,
        dt_s=10.0,
        seed=seed,
        server=server or ServerConfig(),
        workload=wl,
        policy=policy,
    )
    if eta_carnot is not None:
        cfg.cooling.eta_carnot = eta_carnot
    return cfg


def run_dev_tuning(seeds: list[int] | None = None) -> dict[str, Any]:
    """Tune PID and MPC parameters on DEV seeds (0..29) over pre-registered grid."""
    if seeds is None:
        seeds = list(range(30))

    pid_targets = [62.0, 66.0, 70.0]
    pid_kps = [0.05, 0.08, 0.12]
    mpc_weights = [1.0, 2.0, 4.0]

    # Pre-generate paired DEV traces for diurnal and heat_wave
    dev_scenarios = ["diurnal", "heat_wave"]
    traces = {
        (sc, s): generate_trace(make_scenario_config(sc, s, PolicyConfig()))
        for sc in dev_scenarios
        for s in seeds
    }

    best_pid = (66.0, 0.08)
    best_pid_score = float("inf")
    pid_records = []

    for tgt in pid_targets:
        for kp in pid_kps:
            pol = PolicyConfig(
                name="pid_tune",
                placement="thermal_aware",
                enable_deferral=True,
                dvfs_mode="utilization_thermal",
                batch_mode="adaptive_slo",
                cooling_mode="pid",
                pid_target_temp_c=tgt,
                pid_kp=kp,
            )
            energies = []
            throttles = []
            p95s = []
            for sc in dev_scenarios:
                for s in seeds:
                    res = run_simulation(
                        make_scenario_config(sc, s, pol), trace=traces[(sc, s)]
                    ).summary
                    energies.append(res.total_energy_kwh)
                    throttles.append(res.throttling_events)
                    p95s.append(res.p95_latency_s)
            mean_e = float(np.mean(energies))
            tot_throt = int(sum(throttles))
            mean_p95 = float(np.mean(p95s))
            penalty = 10.0 * tot_throt + (50.0 if mean_p95 > 0.35 else 0.0)
            score = mean_e + penalty
            pid_records.append(
                {
                    "pid_target_temp_c": tgt,
                    "pid_kp": kp,
                    "mean_energy_kwh": mean_e,
                    "total_throttling": tot_throt,
                    "mean_p95_s": mean_p95,
                    "score": score,
                }
            )
            if score < best_pid_score:
                best_pid_score = score
                best_pid = (tgt, kp)

    best_mpc_w = 2.0
    best_mpc_score = float("inf")
    mpc_records = []
    for w in mpc_weights:
        pol = PolicyConfig(
            name="mpc_tune",
            placement="thermal_aware",
            enable_deferral=True,
            dvfs_mode="utilization_thermal",
            batch_mode="adaptive_slo",
            cooling_mode="mpc",
            mpc_temp_weight=w,
        )
        energies = []
        throttles = []
        p95s = []
        for sc in dev_scenarios:
            for s in seeds:
                res = run_simulation(
                    make_scenario_config(sc, s, pol), trace=traces[(sc, s)]
                ).summary
                energies.append(res.total_energy_kwh)
                throttles.append(res.throttling_events)
                p95s.append(res.p95_latency_s)
        mean_e = float(np.mean(energies))
        tot_throt = int(sum(throttles))
        mean_p95 = float(np.mean(p95s))
        penalty = 10.0 * tot_throt + (50.0 if mean_p95 > 0.35 else 0.0)
        score = mean_e + penalty
        mpc_records.append(
            {
                "mpc_temp_weight": w,
                "mean_energy_kwh": mean_e,
                "total_throttling": tot_throt,
                "mean_p95_s": mean_p95,
                "score": score,
            }
        )
        if score < best_mpc_score:
            best_mpc_score = score
            best_mpc_w = w

    return {
        "best_pid_target_temp_c": best_pid[0],
        "best_pid_kp": best_pid[1],
        "best_mpc_temp_weight": best_mpc_w,
        "pid_grid": pid_records,
        "mpc_grid": mpc_records,
    }


def _run_scenario_seed_batch(
    task: tuple[str, int, list[PolicyConfig]],
) -> list[dict[str, Any]]:
    """Run all policies on the same paired trace for one (scenario, seed)."""
    scenario, seed, policies = task
    trace = generate_trace(make_scenario_config(scenario, seed, policies[0]))
    out: list[dict[str, Any]] = []
    for pol in policies:
        cfg = make_scenario_config(scenario, seed, pol)
        res = run_simulation(cfg, trace=trace, record_timeseries=False)
        out.append(asdict(res.summary))
    return out


def run_protocol_experiment(
    seeds: list[int],
    out_dir: Path,
    pid_target_temp_c: float = 66.0,
    pid_kp: float = 0.08,
    mpc_temp_weight: float = 2.0,
) -> dict[str, Any]:
    """Run all scenarios and policies on paired seeds and write CSV/JSON/Markdown."""
    out_dir.mkdir(parents=True, exist_ok=True)
    policies = build_policy_suite(pid_target_temp_c, pid_kp, mpc_temp_weight)

    tasks = [(scenario, s, policies) for scenario in SCENARIOS for s in seeds]
    rows: list[dict[str, Any]] = []
    if len(seeds) >= 10:
        with ProcessPoolExecutor() as pool:
            for batch in pool.map(_run_scenario_seed_batch, tasks):
                rows.extend(batch)
    else:
        for task in tasks:
            rows.extend(_run_scenario_seed_batch(task))

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "raw_runs.csv", index=False)

    # Paired bootstrap summary vs baseline
    metrics_to_report = [
        "total_energy_kwh",
        "pue",
        "p95_latency_s",
        "slo_violation_rate",
        "throttling_events",
        "carbon_kg",
    ]
    summary_rows: list[dict[str, Any]] = []
    worse_cases: list[dict[str, Any]] = []

    for scenario in SCENARIOS:
        df_sc = df[df["scenario"] == scenario]
        base_df = df_sc[df_sc["policy_name"] == "baseline"].sort_values("seed")
        for pol in policies:
            pol_df = df_sc[df_sc["policy_name"] == pol.name].sort_values("seed")
            entry: dict[str, Any] = {"scenario": scenario, "policy_name": pol.name}
            for m in metrics_to_report:
                vals = pol_df[m].to_numpy(dtype=float)
                base_vals = base_df[m].to_numpy(dtype=float)
                mean_v, ci_lo, ci_hi = paired_bootstrap_ci(vals, None, seed=42)
                diff_mean, diff_lo, diff_hi = paired_bootstrap_ci(vals, base_vals, seed=42)
                base_mean = float(np.mean(base_vals))
                pct_change = (diff_mean / base_mean * 100.0) if base_mean > 0 else 0.0
                entry[f"{m}_mean"] = mean_v
                entry[f"{m}_ci_lo"] = ci_lo
                entry[f"{m}_ci_hi"] = ci_hi
                entry[f"{m}_pct_vs_base"] = pct_change
                entry[f"{m}_diff_mean"] = diff_mean
                entry[f"{m}_diff_ci_lo"] = diff_lo
                entry[f"{m}_diff_ci_hi"] = diff_hi

                # Track where computing-aware policies are worse than baseline
                if pol.name.startswith("computing_aware") and diff_mean > 1e-6:
                    worse_cases.append(
                        {
                            "scenario": scenario,
                            "policy": pol.name,
                            "metric": m,
                            "baseline_mean": base_mean,
                            "policy_mean": mean_v,
                            "pct_change": pct_change,
                        }
                    )
            slo_diff = entry["slo_violation_rate_diff_mean"]
            if pol.name == "baseline":
                entry["outcome"] = "BASELINE"
            elif slo_diff <= 0.01:
                entry["outcome"] = "WIN"
            else:
                entry["outcome"] = "TRADE-OFF"
            summary_rows.append(entry)

    payload = {
        "label": SIM_LABEL,
        "n_seeds": len(seeds),
        "seed_range": [min(seeds), max(seeds)],
        "frozen_params": {
            "pid_target_temp_c": pid_target_temp_c,
            "pid_kp": pid_kp,
            "mpc_temp_weight": mpc_temp_weight,
        },
        "summary": summary_rows,
        "worse_cases": worse_cases,
    }
    (out_dir / "summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out_dir / "summary_table.md").write_text(format_markdown_report(payload), encoding="utf-8")
    return payload


def format_markdown_report(payload: dict[str, Any]) -> str:
    """Format summary JSON into a Markdown report with paired-difference CIs and WIN/TRADE-OFF."""
    seed_range = payload["seed_range"]
    lines = [
        f"# Experiment Summary v2 ({payload['label']})",
        "",
        f"Seeds: {seed_range[0]}..{seed_range[1]} (n={payload['n_seeds']} paired runs).",
        "",
        "## WIN Policies (SLO violation rate <= baseline + 1 pp) & Baseline",
        "",
        "| Scenario | Policy | Outcome | Energy (kWh) | Δ Energy [95% CI] | Δ PUE [95% CI] | "
        "Δ p95 Lat (s) [95% CI] | Δ SLO Viol (pp) [95% CI] | Δ Throttle | Δ Carbon (kg) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    tradeoffs: list[dict[str, Any]] = []
    for r in payload["summary"]:
        if r.get("outcome") == "TRADE-OFF":
            tradeoffs.append(r)
            continue
        lines.append(_format_summary_row(r))

    lines.extend(
        [
            "",
            "## TRADE-OFF Policies (SLO violation rate > baseline + 1 pp)",
            "",
            "| Scenario | Policy | Outcome | Energy (kWh) | Δ Energy [95% CI] | Δ PUE [95% CI] | "
            "Δ p95 Lat (s) [95% CI] | Δ SLO Viol (pp) [95% CI] | Δ Throttle | Δ Carbon (kg) |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in tradeoffs:
        lines.append(_format_summary_row(r))

    lines.append("")
    lines.append("## Scenarios Where Computing-Aware Policies Are Worse Than Baseline")
    if not payload["worse_cases"]:
        lines.append("None.")
    else:
        for w in payload["worse_cases"]:
            lines.append(
                f"- **{w['scenario']} / {w['policy']} / {w['metric']}**: "
                f"{w['policy_mean']:.4f} vs baseline {w['baseline_mean']:.4f} "
                f"({w['pct_change']:+.2f}%)"
            )
    return "\n".join(lines) + "\n"


def _fmt_diff(mean: float, lo: float, hi: float, scale: float = 1.0, fmt: str = "+.3f") -> str:
    return f"{mean * scale:{fmt}} [{lo * scale:{fmt}}, {hi * scale:{fmt}}]"


def _format_summary_row(r: dict[str, Any]) -> str:
    de = _fmt_diff(
        r["total_energy_kwh_diff_mean"],
        r["total_energy_kwh_diff_ci_lo"],
        r["total_energy_kwh_diff_ci_hi"],
    )
    dpue = _fmt_diff(r["pue_diff_mean"], r["pue_diff_ci_lo"], r["pue_diff_ci_hi"])
    dlat = _fmt_diff(
        r["p95_latency_s_diff_mean"],
        r["p95_latency_s_diff_ci_lo"],
        r["p95_latency_s_diff_ci_hi"],
    )
    dslo = _fmt_diff(
        r["slo_violation_rate_diff_mean"],
        r["slo_violation_rate_diff_ci_lo"],
        r["slo_violation_rate_diff_ci_hi"],
        scale=100.0,
        fmt="+.2f",
    )
    dthr = f"{r['throttling_events_diff_mean']:+.1f}"
    dcarb = f"{r['carbon_kg_diff_mean']:+.3f}"
    return (
        f"| {r['scenario']} | {r['policy_name']} | {r.get('outcome', 'WIN')} | "
        f"{r['total_energy_kwh_mean']:.3f} | {de} | {dpue} | {dlat} | {dslo} | {dthr} | {dcarb} |"
    )


def generate_figures(raw_csv_path: Path, out_dir: Path) -> list[Path]:
    """Generate small publication-style PNG figures from raw_runs.csv."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(raw_csv_path)
    created: list[Path] = []

    # 1. Total energy by scenario for baseline vs computing_aware_pid vs computing_aware_mpc
    focus_pols = ["baseline", "ablation_pid", "computing_aware_pid", "computing_aware_mpc"]
    sub = df[df["policy_name"].isin(focus_pols)]
    piv = sub.groupby(["scenario", "policy_name"])["total_energy_kwh"].mean().unstack()
    piv = piv.reindex(SCENARIOS)
    ax = piv[focus_pols].plot(kind="bar", figsize=(10, 4.8))
    ax.set_ylabel("Mean Total Energy (kWh)")
    ax.set_title(f"Total Energy by Scenario & Policy\n({SIM_LABEL})", fontsize=10)
    ax.legend(title="Policy", fontsize=8)
    plt.xticks(rotation=20, ha="right")
    plt.tight_layout()
    p1 = out_dir / "energy_by_scenario.png"
    plt.savefig(p1, dpi=130)
    plt.close()
    created.append(p1)

    # 2. Ablation on diurnal scenario
    diu = (
        df[df["scenario"] == "diurnal"]
        .groupby("policy_name")["total_energy_kwh"]
        .mean()
        .sort_values()
    )
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    diu.plot(kind="barh", ax=ax, color="#2b6cb0")
    ax.set_xlabel("Mean Total Energy (kWh)")
    ax.set_title(f"Diurnal Scenario Ablation Study\n({SIM_LABEL})", fontsize=10)
    plt.tight_layout()
    p2 = out_dir / "ablation_diurnal.png"
    plt.savefig(p2, dpi=130)
    plt.close()
    created.append(p2)

    # 3. Heat-wave time series (seed=100) baseline vs computing_aware_pid
    pols = {p.name: p for p in build_policy_suite()}
    trace_hw = generate_trace(make_scenario_config("heat_wave", 100, pols["baseline"]))
    ts_base = pd.DataFrame(
        run_simulation(
            make_scenario_config("heat_wave", 100, pols["baseline"]),
            trace=trace_hw,
            record_timeseries=True,
        ).timeseries
    )
    ts_ca = pd.DataFrame(
        run_simulation(
            make_scenario_config("heat_wave", 100, pols["computing_aware_pid"]),
            trace=trace_hw,
            record_timeseries=True,
        ).timeseries
    )
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.5), sharex=True)
    axes[0].plot(
        ts_base["time_s"] / 60.0, ts_base["peak_temp_c"], label="baseline", color="#c53030"
    )
    axes[0].plot(
        ts_ca["time_s"] / 60.0, ts_ca["peak_temp_c"], label="computing_aware_pid", color="#2f855a"
    )
    axes[0].axhline(75.0, linestyle="--", color="gray", linewidth=1, label="T_throttle (75C)")
    axes[0].set_ylabel("Peak Temp (C)")
    axes[0].set_title(f"Heat-Wave Replay (Seed 100) — {SIM_LABEL}", fontsize=10)
    axes[0].legend(fontsize=8)

    axes[1].plot(ts_base["time_s"] / 60.0, ts_base["pue"], label="baseline PUE", color="#c53030")
    axes[1].plot(
        ts_ca["time_s"] / 60.0, ts_ca["pue"], label="computing_aware_pid PUE", color="#2f855a"
    )
    axes[1].set_ylabel("Instantaneous PUE")
    axes[1].set_xlabel("Time (minutes)")
    axes[1].legend(fontsize=8)
    plt.tight_layout()
    p3 = out_dir / "timeseries_heat_wave.png"
    plt.savefig(p3, dpi=130)
    plt.close()
    created.append(p3)

    # 4. Energy vs SLO Violation Pareto scatter per scenario
    fig, axes = plt.subplots(2, 4, figsize=(15, 7.5))
    axes_flat = axes.flatten()
    for idx, sc in enumerate(SCENARIOS):
        ax = axes_flat[idx]
        sub_sc = (
            df[df["scenario"] == sc]
            .groupby("policy_name")[["total_energy_kwh", "slo_violation_rate"]]
            .mean()
        )
        for pol_name, row in sub_sc.iterrows():
            ax.scatter(row["slo_violation_rate"] * 100.0, row["total_energy_kwh"], s=45)
            ax.annotate(
                str(pol_name).replace("computing_aware_", "ca_").replace("ablation_", "ab_"),
                (row["slo_violation_rate"] * 100.0, row["total_energy_kwh"]),
                fontsize=6.5,
                xytext=(3, 2),
                textcoords="offset points",
            )
        ax.set_title(sc, fontsize=9)
        ax.set_xlabel("SLO Viol (%)", fontsize=8)
        ax.set_ylabel("Energy (kWh)", fontsize=8)
    for j in range(len(SCENARIOS), len(axes_flat)):
        axes_flat[j].axis("off")
    fig.suptitle(f"Energy vs SLO Violation Pareto Scatter ({SIM_LABEL})", fontsize=10)
    plt.tight_layout()
    p4 = out_dir / "pareto_by_scenario.png"
    plt.savefig(p4, dpi=130)
    plt.close()
    created.append(p4)

    return created


def run_sensitivity_analysis(
    seeds: list[int],
    pid_target_temp_c: float = 66.0,
    pid_kp: float = 0.08,
    mpc_temp_weight: float = 2.0,
) -> dict[str, Any]:
    """One-at-a-time +/-20% sensitivity on R_th, P_idle, eta_carnot, and fan exponent."""
    policies = [
        p
        for p in build_policy_suite(pid_target_temp_c, pid_kp, mpc_temp_weight)
        if p.name
        in (
            "baseline",
            "ablation_pid",
            "ablation_mpc",
            "computing_aware_pid",
            "computing_aware_mpc",
        )
    ]
    base_srv = ServerConfig()
    perturbations: list[tuple[str, float, ServerConfig, float | None]] = [
        ("nominal", 1.0, base_srv, None),
        (
            "r_th_base_-20%",
            0.8,
            ServerConfig(r_th_base_k_per_w=base_srv.r_th_base_k_per_w * 0.8),
            None,
        ),
        (
            "r_th_base_+20%",
            1.2,
            ServerConfig(r_th_base_k_per_w=base_srv.r_th_base_k_per_w * 1.2),
            None,
        ),
        ("p_idle_-20%", 0.8, ServerConfig(p_idle_w=base_srv.p_idle_w * 0.8), None),
        ("p_idle_+20%", 1.2, ServerConfig(p_idle_w=base_srv.p_idle_w * 1.2), None),
        ("eta_carnot_-20%", 0.8, base_srv, 0.45 * 0.8),
        ("eta_carnot_+20%", 1.2, base_srv, 0.45 * 1.2),
        ("fan_exp_-20%", 0.8, ServerConfig(r_th_airflow_exp=base_srv.r_th_airflow_exp * 0.8), None),
        ("fan_exp_+20%", 1.2, ServerConfig(r_th_airflow_exp=base_srv.r_th_airflow_exp * 1.2), None),
    ]

    results: list[dict[str, Any]] = []
    nominal_ranking: list[str] | None = None
    for label, mult, srv_cfg, eta in perturbations:
        means: dict[str, float] = {}
        for pol in policies:
            energies: list[float] = []
            for s in seeds:
                cfg = make_scenario_config("diurnal", s, pol, server=srv_cfg, eta_carnot=eta)
                tr = generate_trace(cfg)
                energies.append(
                    run_simulation(cfg, trace=tr, record_timeseries=False).summary.total_energy_kwh
                )
            means[pol.name] = float(np.mean(energies))
        ranking = sorted(means, key=lambda k: means[k])
        if nominal_ranking is None:
            nominal_ranking = ranking
        results.append(
            {
                "perturbation": label,
                "multiplier": mult,
                "mean_energy_kwh": {k: round(v, 4) for k, v in means.items()},
                "ranking": ranking,
                "matches_nominal_ranking": ranking == nominal_ranking,
            }
        )
    return {"nominal_ranking": nominal_ranking, "runs": results}
