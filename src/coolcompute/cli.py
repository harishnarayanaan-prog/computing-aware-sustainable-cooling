"""Typer CLI for coolcompute."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from coolcompute.experiment import (
    SCENARIOS,
    build_policy_suite,
    format_markdown_report,
    generate_figures,
    make_scenario_config,
    run_dev_tuning,
    run_protocol_experiment,
)
from coolcompute.simulator import run_simulation

app = typer.Typer(help="Offline computing-aware sustainable cooling simulator.")


@app.command()
def simulate(
    scenario: str = typer.Option("diurnal", help="Scenario name"),
    policy: str = typer.Option("baseline", help="Policy name"),
    seed: int = typer.Option(100, min=0, help="Random seed"),
) -> None:
    """Run a single deterministic simulation and print JSON summary."""
    if scenario not in SCENARIOS:
        typer.echo(f"Error: unknown scenario '{scenario}'. Valid: {SCENARIOS}", err=True)
        raise typer.Exit(code=2)
    policies = {p.name: p for p in build_policy_suite()}
    if policy not in policies:
        typer.echo(f"Error: unknown policy '{policy}'. Valid: {list(policies.keys())}", err=True)
        raise typer.Exit(code=2)
    cfg = make_scenario_config(scenario, seed, policies[policy])
    res = run_simulation(cfg)
    typer.echo(json.dumps(res.summary.__dict__, indent=2))


@app.command()
def tune(
    out: Annotated[Path, typer.Option(help="Output JSON path")] = Path("reports/dev_tuning.json"),
) -> None:
    """Run DEV grid tuning on seeds 0..29."""
    out.parent.mkdir(parents=True, exist_ok=True)
    res = run_dev_tuning(list(range(30)))
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    typer.echo(json.dumps(res, indent=2))


@app.command()
def experiment(
    protocol: Annotated[Path, typer.Option(help="Protocol doc path")] = Path(
        "docs/experiment_protocol.md"
    ),
    out: Annotated[Path, typer.Option(help="Output directory")] = Path("reports/test"),
    seed_start: int = typer.Option(100, min=0),
    seed_end: int = typer.Option(199, min=0),
    pid_target: float = typer.Option(66.0),
    pid_kp: float = typer.Option(0.08),
    mpc_weight: float = typer.Option(2.0),
) -> None:
    """Run full paired experiment across all scenarios and policies."""
    if not protocol.exists():
        typer.echo(f"Error: protocol file not found: {protocol}", err=True)
        raise typer.Exit(code=2)
    if seed_end < seed_start:
        typer.echo("Error: seed_end must be >= seed_start", err=True)
        raise typer.Exit(code=2)
    seeds = list(range(seed_start, seed_end + 1))
    payload = run_protocol_experiment(
        seeds=seeds,
        out_dir=out,
        pid_target_temp_c=pid_target,
        pid_kp=pid_kp,
        mpc_temp_weight=mpc_weight,
    )
    typer.echo(f"Completed {len(seeds)} seeds x {len(SCENARIOS)} scenarios -> {out}")
    typer.echo(f"Worse cases logged: {len(payload['worse_cases'])}")


@app.command()
def report(
    input_json: Annotated[Path, typer.Option("--input", help="Summary JSON")] = Path(
        "reports/test/summary.json"
    ),
) -> None:
    """Print Markdown report from summary.json."""
    if not input_json.exists():
        typer.echo(f"Error: summary file not found: {input_json}", err=True)
        raise typer.Exit(code=2)
    payload = json.loads(input_json.read_text(encoding="utf-8"))
    typer.echo(format_markdown_report(payload))


@app.command()
def figures(
    input_csv: Annotated[Path, typer.Option("--input", help="Raw CSV")] = Path(
        "reports/test/raw_runs.csv"
    ),
    out: Annotated[Path, typer.Option(help="Figures output directory")] = Path("docs/figures"),
) -> None:
    """Generate PNG figures from raw_runs.csv."""
    if not input_csv.exists():
        typer.echo(f"Error: raw CSV not found: {input_csv}", err=True)
        raise typer.Exit(code=2)
    paths = generate_figures(input_csv, out)
    for p in paths:
        typer.echo(f"Generated {p}")
