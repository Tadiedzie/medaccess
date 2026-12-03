"""Record a live run and replay it with no API call.

A recording holds, for each checkpoint of a run, the exact screen that was
printed (with colours) plus the structured data (tool steps, proposals,
decisions). It never holds API keys or request headers: only what the
console showed and what the core produced.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from rich.console import Console
from rich.text import Text

FORMAT_VERSION = 1


@dataclass
class Recorder:
    """Collects screens and events from a console created with record=True."""

    console: Console
    scenario: str
    model: str
    effort: str
    events: list[dict] = field(default_factory=list)

    def on_event(self, kind: str, data: dict) -> None:
        screen = self.console.export_text(styles=True, clear=True)
        self.events.append({"kind": kind, "data": data, "screen": screen})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": FORMAT_VERSION,
            "tool": "medaccess",
            "scenario": self.scenario,
            "model": self.model,
            "effort": self.effort,
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
            "events": self.events,
        }
        path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def load_recording(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("tool") != "medaccess" or payload.get("format") != FORMAT_VERSION:
        raise ValueError(f"{path} is not a medaccess recording (format {FORMAT_VERSION})")
    return payload


DECISION_WORDS = {"approve": "approved", "reject": "rejected", "revise": "asked for a revision"}


def replay(
    path: Path,
    console: Console,
    wait: Callable[[str], None] | None = None,
    step_delay: float = 0.35,
) -> dict:
    """Print a recorded run. `wait` is called at each pause (default: wait for Enter)."""
    payload = load_recording(path)
    if wait is None:
        def wait(prompt: str) -> None:
            console.input(f"[dim]{prompt}[/dim]")

    console.print(
        f"[bold magenta]REPLAY[/bold magenta] of a recorded run · scenario [bold]{payload['scenario']}[/bold] · "
        f"model {payload['model']} (effort {payload['effort']}) · recorded {payload['recorded_at']} · "
        "[dim]no API calls[/dim]"
    )
    for event in payload["events"]:
        if event["screen"]:
            console.print(Text.from_ansi(event["screen"].rstrip("\n")))
        kind = event["kind"]
        if kind == "start":
            wait("Press Enter to start the agent…")
        elif kind == "step" and step_delay:
            time.sleep(step_delay)
        elif kind == "proposal":
            wait("Press Enter for the District Pharmacy Manager's decision…")
        elif kind == "decision":
            action, text = event["data"]["action"], event["data"].get("text")
            console.print(
                f"[bold]District Pharmacy Manager[/bold] {DECISION_WORDS.get(action, action)}"
                + (f": [italic]{text}[/italic]" if text else "")
                + " [dim](recorded)[/dim]"
            )
    return payload
