"""The medaccess command line."""

from __future__ import annotations

import sys
from pathlib import Path

import typer
from rich.console import Console

from ..config import load_config
from ..generate import generate_baseline
from ..load import load_district, save_district

app = typer.Typer(
    help="Medicine access agent for rural clinics (synthetic Demo District).",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


@app.callback()
def main() -> None:
    """Medicine access agent for rural clinics (synthetic Demo District)."""
    # Windows pipes default to cp1252, which can't encode the arrows and flags.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower() not in ("utf-8", "utf8"):
            stream.reconfigure(encoding="utf-8", errors="replace")


@app.command()
def generate() -> None:
    """Build the baseline Demo District CSVs from the seeded generator."""
    config = load_config()
    folder = config.path(config.data.baseline_dir)
    save_district(generate_baseline(), folder)
    district = load_district(folder)
    console.print(
        f"[green]Wrote[/green] {folder}: {len(district.clinics())} clinics + District store, "
        f"{len(district.medicines)} medicines, demo date {district.demo_date}."
    )


@app.command()
def status(
    scenario: str = typer.Option(None, "--scenario", "-s", help="Apply a scenario (see `medaccess scenarios`)."),
) -> None:
    """Show the district's stock status and projected stock-outs (no AI)."""
    from ..core.forecast import ranked_shortages
    from ..scenario import load_world
    from . import render

    try:
        district, config, chosen = load_world(load_config(), scenario)
    except KeyError as exc:
        console.print(f"[red]{exc.args[0]}[/red]")
        raise typer.Exit(1)
    render.header(console, district, config, chosen.name if chosen else None)
    render.status_table(console, district, config)
    render.shortage_list(console, district, ranked_shortages(district, config))


@app.command()
def check(
    folder: Path = typer.Argument(
        None, help="The district folder to check. Default: the baseline_dir folder set in config.toml."
    ),
) -> None:
    """Check a district's spreadsheet files and list every problem found (no AI)."""
    from ..check import check_district
    from . import render

    config = load_config()
    configured = config.path(config.data.baseline_dir)
    target = folder or configured
    console.print("Checking", str(target), style="bold", markup=False)
    console.print()
    report = check_district(target, config)
    render.check_report(console, report)
    if not report.ok:
        raise typer.Exit(1)
    if target.resolve() != configured.resolve():
        console.print(
            "[dim]To run the app on this folder, point baseline_dir in config.toml at it "
            "(see docs/your-district.md).[/dim]"
        )


@app.command()
def run(
    scenario: str = typer.Option("baseline", "--scenario", "-s", help="Scenario to run (see `medaccess scenarios`)."),
    model: str = typer.Option(None, "--model", help="Override the model in config.toml."),
    effort: str = typer.Option(None, "--effort", help="Override the effort in config.toml."),
    record: Path = typer.Option(None, "--record", help="Save the run to this file for `medaccess replay`."),
    auto_approve: bool = typer.Option(
        False, "--auto-approve", help="Approve every valid proposal without asking (for scripted recordings)."
    ),
    runs_dir: Path = typer.Option(None, "--runs-dir", help="Where to write decision logs and drafts (default: runs/)."),
) -> None:
    """Run the agent: a Proposal for each projected stock-out, each approved by you."""
    import os

    from ..agent.runner import make_client
    from ..scenario import load_world
    from .approval import ask
    from .run import run_scenario

    base = load_config()
    if model or effort:
        base = base.model_copy(update={"agent": base.agent.model_copy(update={
            k: v for k, v in (("model", model), ("effort", effort)) if v})})
    try:
        district, config, chosen = load_world(base, scenario)
    except KeyError as exc:
        console.print(f"[red]{exc.args[0]}[/red]")
        raise typer.Exit(1)
    runs_root = runs_dir or base.path("runs")
    if auto_approve:
        from .approval import Decision

        def ask(con):  # noqa: F811 - scripted District Pharmacy Manager
            con.print("[bold]District Pharmacy Manager[/bold]: [green]approved[/green] [dim](--auto-approve)[/dim]")
            return Decision("approve", "auto-approved (scripted run)")

    if not os.environ.get("ANTHROPIC_API_KEY") and not os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        console.print(
            "[yellow]No ANTHROPIC_API_KEY found.[/yellow] Set it (or run `ant auth login`) to run the agent live, "
            "or watch a recorded run with no key: [bold]medaccess replay recordings/<scenario>.json[/bold]"
        )
    if record is None:
        run_scenario(district, config, chosen.name, make_client(), console, ask, runs_root)
        return
    from rich.console import Console

    from ..recording import Recorder

    recording_console = Console(record=True)
    recorder = Recorder(recording_console, chosen.name, config.agent.model, config.agent.effort)
    run_scenario(district, config, chosen.name, make_client(), recording_console, ask, runs_root,
                 on_event=recorder.on_event)
    recorder.save(record)
    console.print(f"[green]Recorded[/green] {record}  ·  play it back with: medaccess replay {record}")


@app.command()
def replay(
    recording: Path = typer.Argument(..., help="A file saved with `medaccess run --record`."),
    no_pause: bool = typer.Option(False, "--no-pause", help="Play straight through without waiting for Enter."),
) -> None:
    """Play back a recorded run. No API key or network needed."""
    from ..recording import replay as play

    try:
        play(recording, console, wait=(lambda prompt: None) if no_pause else None, step_delay=0 if no_pause else 0.35)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1)


@app.command()
def scenarios() -> None:
    """List the reference scenarios."""
    from rich.table import Table

    from ..scenario import list_scenarios

    table = Table(title="Reference scenarios", expand=True)
    for col in ("Scenario", "Expected", "What it shows"):
        table.add_column(col)
    for s in list_scenarios(load_config()):
        table.add_row(s.name, s.expected or "-", s.description)
    console.print(table)


if __name__ == "__main__":
    app()
