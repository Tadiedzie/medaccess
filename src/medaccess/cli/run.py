"""`medaccess run`: one agent conversation per projected stock-out, with approval.

The client and the approval prompt are injectable, so the whole flow can be
tested without the API or a keyboard.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from rich.console import Console

from ..agent.runner import AgentError, propose
from ..config import Config
from ..core.forecast import Projection, ranked_shortages
from ..documents import write_documents
from ..model import District, Reservation
from . import render
from .approval import Decision

MAX_REVISIONS = 3


@dataclass
class RunOutcome:
    run_dir: Path
    decisions: list[dict] = field(default_factory=list)


def _display_path(path: Path) -> str:
    """The run folder relative to where medaccess runs, so recordings never hold a home path."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return path.name


def _reserve(district: District, proposal) -> None:
    for t in proposal.transfers:
        district.reservations.append(Reservation(t.donor, proposal.medicine, t.quantity, t.short_dated_quantity))


def run_scenario(
    district: District,
    config: Config,
    scenario_name: str,
    client: Any,
    console: Console,
    ask: Callable[[Console], Decision],
    runs_root: Path,
    on_event: Callable[[str, dict], None] = lambda kind, data: None,
) -> RunOutcome:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = runs_root / f"{stamp}-{scenario_name}"
    documents_dir = run_dir / "documents"
    outcome = RunOutcome(run_dir)
    log_path = run_dir / "decisions.jsonl"

    render.header(console, district, config, scenario_name)
    render.status_table(console, district, config)
    shortages = ranked_shortages(district, config)
    render.shortage_list(console, district, shortages)
    on_event("start", {"scenario": scenario_name, "shortages": len(shortages)})

    def log(entry: dict) -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry) + "\n")
        outcome.decisions.append(entry)

    for index, shortage in enumerate(shortages, 1):
        label = f"{district.facilities[shortage.facility_id].name}: {district.medicines[shortage.medicine_id].name}"
        render.shortage_banner(console, district, index, len(shortages), shortage)
        revision = None
        for attempt in range(MAX_REVISIONS + 1):
            def on_step(line: str) -> None:
                render.step(console, line)
                on_event("step", {"line": line})

            try:
                with console.status("[dim]the agent is working…[/dim]"):
                    result = propose(client, district, config, shortage, on_step=on_step, revision=revision)
            except AgentError as exc:
                console.print(f"[red]{exc}[/red]")
                log({"shortage": label, "proposal_type": None, "decision": "error", "reason": str(exc),
                     "time": datetime.now().isoformat(timespec="seconds")})
                break

            render.proposal_panel(console, district, config, result.proposal, result.check)
            on_event("proposal", {"proposal": result.proposal.model_dump()})
            decision = ask(console)
            on_event("decision", {"action": decision.action, "text": decision.text})
            entry = {
                "shortage": label,
                "facility": shortage.facility_id,
                "medicine": shortage.medicine_id,
                "proposal_type": result.proposal.type,
                "proposal": result.proposal.model_dump(),
                "warnings": result.check.warnings,
                "decision": {"approve": "approved", "reject": "rejected", "revise": "revised"}[decision.action],
                "reason": decision.text,
                "revision": attempt,
                "time": datetime.now().isoformat(timespec="seconds"),
            }
            if decision.action == "approve":
                paths = write_documents(documents_dir, district, config, result.proposal, result.check, index)
                _reserve(district, result.proposal)
                entry["documents"] = [p.name for p in paths]
                log(entry)
                console.print(f"[green]Approved.[/green] Drafts: {', '.join(p.name for p in paths)}")
                break
            if decision.action == "reject":
                log(entry)
                console.print("[red]Rejected.[/red]")
                break
            log(entry)
            if attempt == MAX_REVISIONS:
                console.print("[yellow]Revision limit reached; moving on.[/yellow]")
                break
            revision = (result.proposal, decision.text)
            console.print("[yellow]Revising…[/yellow]")

    final = [d for d in outcome.decisions if d["decision"] != "revised"]
    render.summary(console, final, _display_path(run_dir) if run_dir.exists() else None)
    on_event("end", {"decisions": [{k: d.get(k) for k in ("shortage", "proposal_type", "decision", "reason")} for d in final]})
    return outcome
