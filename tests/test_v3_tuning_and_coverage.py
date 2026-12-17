"""Unit and integration tests for v3 SLO-constrained tuning, CIs, and experiment coverage."""

from pathlib import Path

import numpy as np
import pytest

from coolcompute.config import PolicyConfig
from coolcompute.experiment import (
    _eval_v3_candidate_task,
    _init_v3_worker,
    build_policy_suite_v3,
    format_markdown_report,
    generate_figures,
    is_slo_feasible,
    make_scenario_config,
    run_dev_tuning_v3,
    run_protocol_experiment,
    run_sensitivity_analysis,
)
from coolcompute.metrics import paired_bootstrap_ci


@pytest.mark.parametrize(
    ("slo_diffs", "expected"),
    [
        ({"steady": 0.004, "diurnal": 0.009, "near_capacity": -0.10}, True),
        ({"steady": 0.010, "diurnal": 0.000}, True),
        ({"steady": 0.005, "near_capacity": 0.015}, False),
        ({}, False),
    ],
    ids=["all_feasible", "exact_boundary", "one_infeasible", "empty"],
)
def test_is_slo_feasible(slo_diffs: dict[str, float], expected: bool) -> None:
    assert is_slo_feasible(slo_diffs, max_slo_delta=0.01) is expected


def test_paired_bootstrap_ci_contains_point_estimate() -> None:
    a = np.array([2.1, 2.3, 2.0, 2.4, 2.2, 2.5], dtype=float)
    b = np.array([2.4, 2.5, 2.2, 2.6, 2.3, 2.7], dtype=float)
    mean_diff, lo, hi = paired_bootstrap_ci(a, b, n_resamples=400, seed=42)
    assert lo <= mean_diff <= hi
    assert np.isclose(mean_diff, float(np.mean(a - b)))


def test_dev_tuning_v3_returns_only_feasible_and_resumes(tmp_path: Path) -> None:
    out_file = tmp_path / "dev_partial.json"
    res1 = run_dev_tuning_v3(seeds=[60], out_path=out_file, chunk_limit=5, max_workers=2)
    assert res1["completed"] == 5
    assert out_file.exists()

    # Resume from saved partial file
    res2 = run_dev_tuning_v3(seeds=[60], out_path=out_file, chunk_limit=1, max_workers=2)
    assert res2["completed"] == 6
    for controller in ("pid", "mpc"):
        section = res2[controller]
        if section["status"] == "feasible":
            assert section["best"]["feasible"] is True
            assert section["best"]["max_slo_diff"] <= 0.01


def test_eval_v3_candidate_task_direct_feasible_and_infeasible() -> None:
    _init_v3_worker(["steady", "near_capacity"], [60])
    good_pol = PolicyConfig(
        name="computing_aware_pid",
        placement="thermal_aware",
        enable_deferral=False,
        dvfs_mode="utilization_thermal",
        dvfs_floor=0.80,
        dvfs_util_scale=1.25,
        batch_mode="adaptive_slo",
        batch_budget_frac=0.35,
        cooling_mode="pid",
        pid_target_temp_c=62.0,
        pid_kp=0.14,
    )
    res_good = _eval_v3_candidate_task((good_pol, ["steady", "near_capacity"], [60]))
    assert "steady" in res_good["slo_diffs_by_scenario"]

    bad_pol = PolicyConfig(
        name="bad_deferral",
        placement="thermal_aware",
        enable_deferral=True,
        dvfs_mode="utilization_thermal",
        dvfs_floor=0.40,
        batch_mode="adaptive_slo",
        batch_budget_frac=0.65,
        cooling_mode="pid",
    )
    res_bad = _eval_v3_candidate_task((bad_pol, ["steady", "near_capacity"], [60]))
    assert res_bad["feasible"] is False


def test_experiment_coverage_helpers_and_figures(tmp_path: Path) -> None:
    cfg = make_scenario_config("steady", 60, PolicyConfig(), eta_carnot=0.50)
    assert cfg.cooling.eta_carnot == 0.50

    suite_v3 = build_policy_suite_v3()
    assert any(p.name == "computing_aware_pid" and p.dvfs_floor == 0.80 for p in suite_v3)

    exp_dir = tmp_path / "exp_v3"
    payload = run_protocol_experiment(
        seeds=[60, 61],
        out_dir=exp_dir,
        policies_override=suite_v3,
    )
    figs = generate_figures(exp_dir / "raw_runs.csv", tmp_path / "figs")
    assert len(figs) == 4
    assert all(p.exists() for p in figs)

    # Verify empty worse_cases branch in format_markdown_report
    clean_payload = {**payload, "worse_cases": []}
    md = format_markdown_report(clean_payload)
    assert "## Scenarios Where Computing-Aware Policies Are Worse Than Baseline\nNone." in md

    sens = run_sensitivity_analysis(seeds=[60], policies_override=suite_v3)
    assert len(sens["runs"]) == 9
    assert sens["runs"][0]["matches_nominal_ranking"] is True
