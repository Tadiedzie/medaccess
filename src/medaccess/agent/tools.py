"""The five agent tools. Each one wraps a domain-core function and returns JSON.

The model never computes a number: it reads them from these tools and refers to
transport options by id. submit_proposal runs the plan checker, so an invalid
Proposal goes back to the model with the errors to fix.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Callable

from anthropic import beta_tool

from ..config import Config
from ..core import donors as core_donors
from ..core import forecast, transport
from ..core.plan_check import PlanCheck, check_plan
from ..model import District
from ..proposal import Proposal


@dataclass
class RunContext:
    """What one agent conversation works on, and what it produced."""

    district: District
    config: Config
    recipient: str
    medicine: str
    on_step: Callable[[str], None] = lambda line: None
    submitted: Proposal | None = None
    submitted_check: PlanCheck | None = None
    tool_calls: list[dict] = field(default_factory=list)


def _json(value: object) -> str:
    def default(obj: object) -> object:
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        if isinstance(obj, float) and math.isinf(obj):
            return None
        raise TypeError(type(obj).__name__)

    return json.dumps(value, default=default)


def _num(value: float, places: int = 1) -> float | None:
    return None if math.isinf(value) else round(value, places)


def build_tools(ctx: RunContext) -> list:
    district, config = ctx.district, ctx.config
    name = lambda fid: district.facilities[fid].name if fid in district.facilities else fid  # noqa: E731
    med = lambda mid: district.medicines[mid].name if mid in district.medicines else mid  # noqa: E731

    def record(tool: str, args: dict, step: str) -> None:
        ctx.tool_calls.append({"tool": tool, "input": args})
        ctx.on_step(step)

    def unknown(facility: str | None = None, medicine: str | None = None) -> str | None:
        if facility is not None and facility not in district.facilities:
            return _json({"error": f"unknown facility '{facility}'", "facilities": sorted(district.facilities)})
        if medicine is not None and medicine not in district.medicines:
            return _json({"error": f"unknown medicine '{medicine}'", "medicines": sorted(district.medicines)})
        return None

    @beta_tool
    def project_stock(facility: str, medicine: str) -> str:
        """Project one facility's stock of one medicine from its last dated stock reading.

        Returns the reading and its date, AMC, estimated stock today, projected
        stock-out date, expected resupply date, stock status and quantity needed.

        Args:
            facility: Facility id, for example "mine_road" or "store".
            medicine: Medicine id, for example "amlo".
        """
        record("project_stock", {"facility": facility, "medicine": medicine},
               f"projecting {med(medicine)} at {name(facility)}")
        if error := unknown(facility, medicine):
            return error
        p = forecast.project(district, config, facility, medicine)
        return _json({
            "facility": facility,
            "medicine": medicine,
            "reading_quantity": p.reading_quantity,
            "reading_as_of": p.reading_as_of,
            "amc": _num(p.amc, 2),
            "daily_rate": _num(p.daily_rate, 3),
            "estimated_stock_today": _num(p.estimated_stock_today),
            "days_until_stockout": _num(p.days_until_stockout),
            "projected_stockout_date": p.projected_stockout_date,
            "expected_resupply_date": p.expected_resupply_date,
            "is_projected_stockout": p.is_projected_stockout,
            "stock_status": p.status.value,
            "quantity_needed": p.quantity_needed,
        })

    @beta_tool
    def find_donors(medicine: str, recipient: str) -> str:
        """List every facility that could give this medicine to the recipient.

        For each donor: Surplus (stock above its Max; moving it never hurts the
        donor), Borrowing (what it could lend down to its Min, only when Surplus
        isn't enough; always flagged), and short-dated stock with its expiry.
        Quantities are net of stock already promised earlier in this run.

        Args:
            medicine: Medicine id.
            recipient: Facility id of the clinic that will run short.
        """
        record("find_donors", {"medicine": medicine, "recipient": recipient},
               f"finding donors for {med(medicine)}")
        if error := unknown(recipient, medicine):
            return error
        found = core_donors.find_donors(district, config, medicine, recipient)
        return _json({
            "medicine": medicine,
            "recipient": recipient,
            "donors": [
                {
                    "facility": d.facility_id,
                    "name": name(d.facility_id),
                    "surplus": d.surplus,
                    "borrowing": d.borrowing,
                    "short_dated_quantity": d.short_dated_quantity,
                    "short_dated_expiry": d.short_dated_expiry,
                    "already_reserved": d.reserved,
                }
                for d in found
            ],
        })

    @beta_tool
    def list_transport_options(donor: str, recipient: str, medicine: str, quantity: int) -> str:
        """List every way to move `quantity` packs from donor to recipient, possible or not.

        Possible options have an id, departure, route, lead time, arrival date,
        whether they arrive in time (with the safety margin), reliability, cost
        and flags. Impossible options say why (for example "seasonal track closed
        in the rains", "cold chain", "over capacity"); use those reasons when
        explaining an Escalation.

        Args:
            donor: Facility id of the donor.
            recipient: Facility id of the recipient clinic.
            medicine: Medicine id.
            quantity: Packs to move.
        """
        record("list_transport_options",
               {"donor": donor, "recipient": recipient, "medicine": medicine, "quantity": quantity},
               f"checking transport {name(donor)} → {name(recipient)} ({quantity} packs)")
        if error := unknown(donor, medicine) or unknown(recipient):
            return error
        options = transport.list_transport_options(district, config, donor, recipient, medicine, quantity)
        return _json({
            "options": [
                {
                    "id": o.id,
                    "mode": o.mode_name,
                    "departure": o.departure,
                    "possible": o.possible,
                    **(
                        {
                            "route": [name(f) for f in o.route],
                            "lead_time_days": o.lead_time_days,
                            "arrival": o.arrival,
                            "arrives_in_time": o.in_time,
                            "reliability": o.reliability,
                            "cost_usd": o.cost_usd,
                            "load_kg": o.load_kg,
                            "flags": list(o.flags),
                        }
                        if o.possible
                        else {"reason": o.reason}
                    ),
                }
                for o in options
            ]
        })

    def _check(proposal: Proposal) -> PlanCheck:
        return check_plan(district, config, proposal)

    def _check_json(result: PlanCheck) -> dict:
        return {
            "valid": result.valid,
            "errors": result.errors,
            "warnings": result.warnings,
            "quantity_needed": result.quantity_needed,
            "total_transferred": result.total_transferred,
            "shortfall": result.shortfall,
            "days_of_stock_added": result.days_added,
        }

    @beta_tool(name="check_plan")
    def check_plan_tool(proposal: Proposal) -> str:
        """Check a draft Proposal against every rule without submitting it.

        Returns whether it is valid, any errors to fix, warnings to mention, the
        quantity needed, the total transferred and any shortfall.

        Args:
            proposal: The draft Proposal.
        """
        record("check_plan", {"proposal": proposal.model_dump()}, "checking the plan")
        return _json(_check_json(_check(proposal)))

    @beta_tool
    def submit_proposal(proposal: Proposal) -> str:
        """Submit the final Proposal to the District Pharmacy Manager. Always finish with this.

        The Proposal is checked first. If it is invalid, the errors come back
        and you must fix them and submit again. If it is valid, end your turn.

        Args:
            proposal: The final Proposal.
        """
        record("submit_proposal", {"proposal": proposal.model_dump()}, "submitting the proposal")
        if (proposal.recipient, proposal.medicine) != (ctx.recipient, ctx.medicine):
            return _json({"accepted": False, "errors": [
                f"this conversation is about {ctx.recipient} / {ctx.medicine}, not "
                f"{proposal.recipient} / {proposal.medicine}"
            ]})
        result = _check(proposal)
        if not result.valid:
            return _json({"accepted": False, **_check_json(result)})
        ctx.submitted = proposal
        ctx.submitted_check = result
        ctx.on_step("proposal ready")
        return _json({"accepted": True, "message": "Proposal submitted. End your turn now; do not call more tools."})

    return [project_stock, find_donors, list_transport_options, check_plan_tool, submit_proposal]

