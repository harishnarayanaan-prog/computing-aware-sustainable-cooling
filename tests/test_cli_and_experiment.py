"""Tests for Typer CLI exit codes and experiment runner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from coolcompute.cli import app
from coolcompute.experiment import generate_figures, run_protocol_experiment

runner = CliRunner()


def test_cli_simulate_valid_and_bad_input() -> None:
    ok = runner.invoke(
        app, ["simulate", "--scenario", "diurnal", "--policy", "baseline", "--seed", "1"]
    )
    assert ok.exit_code == 0
    assert '"total_energy_kwh"' in ok.stdout

    bad_sc = runner.invoke(app, ["simulate", "--scenario", "unknown_sc"])
    assert bad_sc.exit_code == 2

    bad_pol = runner.invoke(app, ["simulate", "--policy", "unknown_pol"])
    assert bad_pol.exit_code == 2


def test_cli_missing_files_exit_nonzero(tmp_path: Path) -> None:
    r1 = runner.invoke(app, ["experiment", "--protocol", str(tmp_path / "missing.md")])
    assert r1.exit_code == 2

    r2 = runner.invoke(app, ["report", "--input", str(tmp_path / "missing.json")])
    assert r2.exit_code == 2

    r3 = runner.invoke(app, ["figures", "--input", str(tmp_path / "missing.csv")])
    assert r3.exit_code == 2


def test_experiment_runner_and_figures_smoke(tmp_path: Path) -> None:
    out_dir = tmp_path / "exp"
    payload = run_protocol_experiment(seeds=[0, 1], out_dir=out_dir)
    assert payload["n_seeds"] == 2
    assert (out_dir / "raw_runs.csv").exists()
    assert (out_dir / "summary.json").exists()
    assert (out_dir / "summary_table.md").exists()

    fig_dir = tmp_path / "figs"
    figs = generate_figures(out_dir / "raw_runs.csv", fig_dir)
    assert len(figs) == 4
    for p in figs:
        assert p.exists() and p.stat().st_size > 0
