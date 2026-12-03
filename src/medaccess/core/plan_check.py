"""Checking a Proposal against every rule (docs/rules.md §5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ..config import Config
from ..model import District
from ..proposal import Proposal
from .donors import donor_capacity
from .forecast import project
from .transport import TransportOption, find_option


@dataclass
class PlanCheck:
    valid: bool
    errors: list[str]
    quantity_needed: int
    total_transferred: int
    shortfall: int
    days_added: float  # days of stock the transfers add for the recipient
    warnings: list[str] = field(default_factory=list)  # shown to the District Pharmacy Manager
    options: dict[str, TransportOption] = field(default_factory=dict)  # resolved options by id


def _short_dated_ok(
    district: District, config: Config, recipient_id: str, medicine_id: str, arrival: date | None,
    expiry: date | None, quantity: int,
) -> bool:
    if quantity == 0:
        return True
    if expiry is None or arrival is None:
        return False
    rate = project(district, config, recipient_id, medicine_id).daily_rate
    return rate * max(0, (expiry - arrival).days) >= quantity


def independent(option_id: str, other_id: str) -> bool:
    """A backup must be a different way: another mode or another departure date."""
    mode_a, _, date_a = option_id.split(":")
    mode_b, _, date_b = other_id.split(":")
    return (mode_a, date_a) != (mode_b, date_b)


def backup_candidates(
    district: District, config: Config, recipient_id: str, medicine_id: str, quantity: int, exclude: str
) -> list[str]:
    """Ids of other possible, in-time options that could carry the same quantity."""
    from .donors import find_donors
    from .transport import list_transport_options

    ids = []
    for donor in find_donors(district, config, medicine_id, recipient_id):
        if donor.available < quantity:
            continue
        for option in list_transport_options(district, config, donor.facility_id, recipient_id, medicine_id, quantity):
            if option.possible and option.in_time and independent(option.id, exclude):
                ids.append(option.id)
    return ids


def check_plan(district: District, config: Config, proposal: Proposal) -> PlanCheck:
    errors: list[str] = []
    options: dict[str, TransportOption] = {}
    warnings: list[str] = []
    names = {fid: f.name for fid, f in district.facilities.items()}

    if proposal.recipient not in district.facilities or district.facilities[proposal.recipient].kind != "clinic":
        return PlanCheck(False, [f"unknown recipient clinic '{proposal.recipient}'"], 0, 0, 0, 0.0)
    if proposal.medicine not in district.medicines:
        return PlanCheck(False, [f"unknown medicine '{proposal.medicine}'"], 0, 0, 0, 0.0)

    recipient = project(district, config, proposal.recipient, proposal.medicine)
    needed = recipient.quantity_needed

    # Shape by type.
    if proposal.type == "transfer_plan" and (not proposal.transfers or proposal.escalation):
        errors.append("a transfer_plan needs at least one transfer and no escalation")
    if proposal.type == "escalation" and (proposal.transfers or not proposal.escalation):
        errors.append("an escalation needs an escalation section and no transfers")
    if proposal.type == "partial_plus_escalation" and (not proposal.transfers or not proposal.escalation):
        errors.append("a partial_plus_escalation needs both transfers and an escalation section")

    # Per donor totals.
    by_donor: dict[str, int] = {}
    for t in proposal.transfers:
        by_donor[t.donor] = by_donor.get(t.donor, 0) + t.quantity

    for donor_id, total in by_donor.items():
        if donor_id not in district.facilities or donor_id == proposal.recipient:
            errors.append(f"'{donor_id}' is not a valid donor")
            continue
        if district.facilities[donor_id].kind == "clinic" and project(
            district, config, donor_id, proposal.medicine
        ).is_projected_stockout:
            errors.append(f"{names[donor_id]} has its own projected stock-out and can't donate")
            continue
        capacity = donor_capacity(district, config, donor_id, proposal.medicine)
        if total > capacity.available:
            errors.append(
                f"{names[donor_id]} can give at most {capacity.available} packs "
                f"(Surplus {capacity.surplus} + Borrowing {capacity.borrowing}), not {total}"
            )
        expected_tier = "borrowing" if total > capacity.surplus else "surplus"
        for t in proposal.transfers:
            if t.donor == donor_id and t.tier != expected_tier:
                errors.append(
                    f"transfer from {names[donor_id]} should be marked '{expected_tier}' "
                    f"(Surplus is {capacity.surplus} packs, total requested {total})"
                )
        short_total = sum(t.short_dated_quantity for t in proposal.transfers if t.donor == donor_id)
        if short_total > capacity.short_dated_quantity:
            errors.append(
                f"{names[donor_id]} has only {capacity.short_dated_quantity} short-dated packs, not {short_total}"
            )

    # Per transfer: option validity, timing, reliability, short-dated use.
    threshold = config.planning.backup_reliability_threshold
    for t in proposal.transfers:
        if t.donor not in district.facilities:
            continue
        option = find_option(district, config, t.transport_option_id, t.quantity, proposal.medicine)
        if option is None or option.donor_id != t.donor or option.recipient_id != proposal.recipient:
            errors.append(f"unknown transport option '{t.transport_option_id}' for {t.donor} -> {proposal.recipient}")
            continue
        options[option.id] = option
        if not option.possible:
            errors.append(f"option {option.id} is impossible: {option.reason}")
            continue
        if not option.in_time:
            errors.append(
                f"option {option.id} arrives {option.arrival} (lead time {option.lead_time_days} days), "
                f"not in time with the {config.planning.safety_margin_days}-day safety margin"
            )
        if option.reliability < threshold:
            if not t.backup_option_id:
                alternatives = backup_candidates(district, config, proposal.recipient, proposal.medicine, t.quantity, option.id)
                if alternatives:
                    errors.append(
                        f"option {option.id} is {option.reliability:.0%} reliable, below {threshold:.0%}: "
                        f"name a backup, for example {alternatives[0]}"
                    )
                else:
                    warnings.append(
                        f"option {option.id} is {option.reliability:.0%} reliable and no backup option exists"
                    )
            else:
                backup = find_option(district, config, t.backup_option_id, t.quantity, proposal.medicine)
                if backup is None or not independent(backup.id, option.id) or not backup.possible or not backup.in_time:
                    errors.append(
                        f"backup option '{t.backup_option_id}' must be a possible option that arrives in time, "
                        "by another mode or on another date"
                    )
                else:
                    options[backup.id] = backup
        if t.uses_short_dated != (t.short_dated_quantity > 0):
            errors.append("uses_short_dated must be true exactly when short_dated_quantity > 0")
        if t.short_dated_quantity:
            expiry = district.reading(t.donor, proposal.medicine).short_dated_expiry
            if not _short_dated_ok(district, config, proposal.recipient, proposal.medicine, option.arrival, expiry,
                                   t.short_dated_quantity):
                errors.append(
                    f"{names[proposal.recipient]} can't use {t.short_dated_quantity} short-dated packs before they expire"
                )

    # Coverage.
    total = sum(t.quantity for t in proposal.transfers)
    shortfall = max(0, needed - total)
    if proposal.type == "transfer_plan" and shortfall > 0:
        errors.append(f"the transfers cover {total} of the {needed} packs needed; use partial_plus_escalation")
    if proposal.type == "partial_plus_escalation" and shortfall == 0:
        errors.append("the transfers already cover the full need; use transfer_plan")
    if proposal.escalation and proposal.escalation.quantity_requested < shortfall:
        errors.append(
            f"the escalation requests {proposal.escalation.quantity_requested} packs but {shortfall} are still missing"
        )
    if proposal.type == "escalation" and proposal.escalation and not proposal.escalation.options_ruled_out:
        errors.append("an escalation must list the options considered and why each was ruled out")

    days_added = total / recipient.daily_rate if recipient.daily_rate > 0 else 0.0
    return PlanCheck(
        valid=not errors,
        errors=errors,
        quantity_needed=needed,
        total_transferred=total,
        shortfall=shortfall,
        days_added=round(days_added, 1),
        warnings=warnings,
        options=options,
    )
