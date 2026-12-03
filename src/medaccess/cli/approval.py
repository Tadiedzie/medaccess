"""The District Pharmacy Manager's decision on a Proposal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from rich.console import Console
from rich.prompt import Prompt

Action = Literal["approve", "reject", "revise"]


@dataclass(frozen=True)
class Decision:
    action: Action
    text: str = ""  # the reason (reject) or the instruction (revise)


def ask(console: Console) -> Decision:
    choice = Prompt.ask(
        "[bold]District Pharmacy Manager[/bold]: [green]a[/green]pprove / [red]r[/red]eject / re[yellow]v[/yellow]ise",
        choices=["a", "r", "v"],
        console=console,
    )
    if choice == "a":
        return Decision("approve")
    if choice == "r":
        return Decision("reject", Prompt.ask("Reason for rejecting", console=console))
    return Decision("revise", Prompt.ask("Instruction for the agent", console=console))
