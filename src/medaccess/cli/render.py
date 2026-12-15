"""Rich rendering for the terminal (projector-friendly)."""

from __future__ import annotations

import math

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..config import Config
from ..core.forecast import Projection, StockStatus, project_all
from ..core.transport import is_rainy
from ..model import District

STATUS_STYLE = {
    StockStatus.STOCKED_OUT: ("OUT", "bold white on red"),
    StockStatus.AT_EOP: ("EOP", "bold red"),
    StockStatus.UNDERSTOCKED: ("low", "yellow"),
    StockStatus.ADEQUATE: ("ok", "green"),
    StockStatus.OVERSTOCKED: ("over", "cyan"),
}


def season_line(district: District, config: Config) -> str:
    if not is_rainy(district, config):
        return "dry season"
    closed = [
        district.facilities[f].name
        for s in district.segments
        if s.road_type == "seasonal"
        for f in (s.a, s.b)
        if district.facilities[f].kind == "clinic"
    ]
    return "rainy season" + (f": {', '.join(sorted(set(closed)))} cut off for vehicles" if closed else "")


def header(console: Console, district: District, config: Config, scenario: str | None = None) -> None:
    title = f"[bold]{district.name}[/bold]  ·  {district.demo_date:%d %B %Y}  ·  {season_line(district, config)}"
    if scenario:
        title += f"  ·  scenario [bold]{scenario}[/bold]"
    console.print(Panel(title, subtitle="synthetic data · no real facility", expand=True))


def status_table(console: Console, district: District, config: Config) -> None:
    projections = {(p.facility_id, p.medicine_id): p for p in project_all(district, config)}
    table = Table(title="Stock status (months of stock · ZAPS status)", show_lines=False, expand=True)
    table.add_column("Medicine", no_wrap=True)
    clinics = district.clinics()
    for clinic in clinics:
        table.add_column(clinic.name.replace(" Clinic", ""), justify="center")
    store = district.store()
    table.add_column("Store\n(packs)", justify="right")
    for medicine in district.medicines.values():
        row = [Text(f"{medicine.name.split(' (')[0]}  [{medicine.ven}]")]
        for clinic in clinics:
            p = projections[(clinic.id, medicine.id)]
            label, style = STATUS_STYLE[p.status]
            months = "∞" if math.isinf(p.months_of_stock) else f"{p.months_of_stock:.1f}"
            cell = Text(f"{months} {label}", style=style)
            if p.is_projected_stockout:
                cell.append(" !", style="bold red")
            row.append(cell)
        row.append(Text(str(district.reading(store.id, medicine.id).quantity)))
        table.add_row(*row)
    console.print(table)
    console.print(
        "[dim]Readings as of the last monthly report; projected forward with AMC. "
        "[bold red]![/bold red] = projected stock-out before the expected resupply.[/dim]"
    )


def shortage_list(console: Console, district: District, shortages: list[Projection]) -> None:
    if not shortages:
        console.print(Panel("[green]No projected stock-outs before the expected resupply.[/green]"))
        return
    table = Table(title=f"Projected stock-outs ({len(shortages)}), most urgent first", expand=True)
    for col in ("#", "Clinic", "Medicine", "VEN", "Runs out", "Days left", "Expected resupply", "Needs (packs)"):
        table.add_column(col)
    for i, p in enumerate(shortages, 1):
        medicine = district.medicines[p.medicine_id]
        table.add_row(
            str(i),
            district.facilities[p.facility_id].name,
            medicine.name,
            medicine.ven,
            f"{p.projected_stockout_date:%d %b}",
            f"{p.days_until_stockout:.1f}",
            f"{p.expected_resupply_date:%d %b}" if p.expected_resupply_date else "-",
            str(p.quantity_needed),
        )
    console.print(table)


def shortage_banner(console: Console, district: District, index: int, total: int, p: Projection) -> None:
    medicine = district.medicines[p.medicine_id]
    console.rule(
        f"[bold]{index}/{total}  {district.facilities[p.facility_id].name}: {medicine.name}[/bold]  "
        f"runs out {p.projected_stockout_date:%d %b} ({p.days_until_stockout:.1f} days) · needs {p.quantity_needed} packs"
    )


def step(console: Console, line: str) -> None:
    console.print(f"  [dim]→ {line}…[/dim]")


TYPE_TITLE = {
    "transfer_plan": ("Transfer plan", "green"),
    "escalation": ("Escalation beyond the district", "red"),
    "partial_plus_escalation": ("Partial transfer + Escalation", "yellow"),
}


def proposal_panel(console: Console, district: District, config: Config, proposal, check) -> None:
    from ..core.forecast import project

    title, colour = TYPE_TITLE[proposal.type]
    names = {fid: f.name for fid, f in district.facilities.items()}
    recipient = project(district, config, proposal.recipient, proposal.medicine)
    body = Table.grid(padding=(0, 1))
    body.add_column(style="bold", no_wrap=True)
    body.add_column()

    for i, t in enumerate(proposal.transfers, 1):
        option = check.options[t.transport_option_id]
        tier = "[cyan]Surplus[/cyan]" if t.tier == "surplus" else "[yellow]Borrowing[/yellow] (donor goes down towards its Min)"
        margin = recipient.days_until_stockout - option.lead_time_days
        body.add_row(f"Transfer {i}", f"[bold]{t.quantity} packs[/bold] from [bold]{names[t.donor]}[/bold] · {tier}")
        body.add_row("", f"{option.mode_name}, departs {option.departure:%a %d %b} · "
                         f"{' → '.join(names[f] for f in option.route)}")
        body.add_row("", f"arrives {option.arrival:%a %d %b} (lead time {option.lead_time_days} d) · "
                         f"stock-out {recipient.projected_stockout_date:%d %b} · margin {margin:.1f} d")
        reliability_style = "green" if option.reliability >= config.planning.backup_reliability_threshold else "yellow"
        body.add_row("", f"reliability [{reliability_style}]{option.reliability:.0%}[/{reliability_style}] · "
                         f"cost ${option.cost_usd:.2f} · {option.load_kg:g} kg")
        for flag in option.flags:
            body.add_row("", f"[magenta]⚑ {flag}[/magenta]")
        if t.short_dated_quantity:
            expiry = district.reading(t.donor, proposal.medicine).short_dated_expiry
            body.add_row("", f"[magenta]⚑ includes {t.short_dated_quantity} short-dated packs (expire {expiry})[/magenta]")
        if t.backup_option_id and t.backup_option_id in check.options:
            b = check.options[t.backup_option_id]
            body.add_row("", f"backup: {b.mode_name}, departs {b.departure:%d %b}, arrives {b.arrival:%d %b} "
                             f"({b.reliability:.0%})")

    if proposal.escalation:
        body.add_row("Escalation", f"[bold]{proposal.escalation.quantity_requested} packs[/bold] requested: "
                                   "NatPharm emergency order + notice to the Provincial Pharmacist")
        for r in proposal.escalation.options_ruled_out:
            body.add_row("", f"[dim]✗ {r.option}: {r.reason}[/dim]")

    body.add_row("Coverage", f"{check.total_transferred} of {check.quantity_needed} packs within the district"
                             + (f" · shortfall {check.shortfall}" if check.shortfall else ""))
    for w in check.warnings:
        body.add_row("Warning", f"[yellow]{w}[/yellow]")
    body.add_row("Why", f"[italic]{proposal.rationale}[/italic]")
    console.print(Panel(body, title=f"[bold {colour}]{title}[/bold {colour}]", border_style=colour, expand=True))


def summary(console: Console, decisions: list[dict], run_dir: str | None) -> None:
    table = Table(title="Run summary", expand=True)
    for col in ("#", "Shortage", "Proposal", "Decision", "Note"):
        table.add_column(col)
    style = {"approved": "green", "rejected": "red", "skipped": "yellow", "error": "red"}
    for i, d in enumerate(decisions, 1):
        table.add_row(str(i), d["shortage"], d["proposal_type"] or "-",
                      f"[{style.get(d['decision'], 'white')}]{d['decision']}[/]", d.get("reason") or "")
    console.print(table)
    if run_dir:
        console.print(f"Decision log and draft documents: [bold]{run_dir}[/bold]  [dim](nothing was sent)[/dim]")


def check_report(console: Console, report) -> None:
    """The result of `medaccess check`: every problem, grouped by file."""
    by_file: dict[str, list] = {}
    for problem in report.problems:
        by_file.setdefault(problem.file, []).append(problem)
    for file, problems in by_file.items():
        console.print(Text(file or "The folder", style="bold"))
        grid = Table.grid(padding=(0, 1))
        grid.add_column(no_wrap=True)
        grid.add_column()
        for problem in problems:
            label = Text(f"  {problem.severity}", style="bold red" if problem.severity == "error" else "yellow")
            where = problem.where()
            grid.add_row(label, Text(f"{where}: {problem.message}" if where else problem.message))
        console.print(grid)
        console.print()

    def count(n: int, word: str) -> str:
        return f"{n} {word}" + ("" if n == 1 else "s")

    errors, warnings = len(report.errors), len(report.warnings)
    if errors:
        found = count(errors, "error") + (f" and {count(warnings, 'warning')}" if warnings else "")
        console.print(Text(f"{found}. Fix the errors, then check again.", style="bold red"))
        return
    if warnings:
        console.print(Text(f"No errors, {count(warnings, 'warning')}. The app can run; read the warnings first.", style="yellow"))
    else:
        console.print(Text("No problems found.", style="green"))
    s = report.summary
    if s is not None:
        console.print(
            Text(
                f"{s.name} on {s.demo_date:%d %B %Y}: {count(s.clinics, 'clinic')} and the District store, "
                f"{count(s.medicines, 'medicine')}, {count(s.readings, 'stock reading')}, "
                f"{count(s.projected_stockouts, 'projected stock-out')}.",
                style="dim",
            )
        )
