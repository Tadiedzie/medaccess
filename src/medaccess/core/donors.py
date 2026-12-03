"""What donors can give: Surplus, Borrowing, short-dated stock (docs/rules.md §3)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from ..config import Config
from ..model import District
from .forecast import project


@dataclass(frozen=True)
class DonorCapacity:
    facility_id: str
    medicine_id: str
    estimated_stock_today: float
    max_level: float | None  # None for the District store
    min_level: float | None
    keep_level: float | None
    surplus: int  # net of reservations
    borrowing: int  # net of reservations
    short_dated_quantity: int
    short_dated_expiry: date | None
    reserved: int

    @property
    def available(self) -> int:
        return self.surplus + self.borrowing


def donor_capacity(district: District, config: Config, facility_id: str, medicine_id: str) -> DonorCapacity:
    today = district.demo_date
    reading = district.reading(facility_id, medicine_id)
    reserved, reserved_short = district.reserved(facility_id, medicine_id)
    short_left = max(0, reading.short_dated_quantity - reserved_short)

    if district.facilities[facility_id].kind == "store":
        return DonorCapacity(
            facility_id=facility_id,
            medicine_id=medicine_id,
            estimated_stock_today=float(reading.quantity),
            max_level=None,
            min_level=None,
            keep_level=None,
            surplus=max(0, reading.quantity - reserved),
            borrowing=0,
            short_dated_quantity=short_left,
            short_dated_expiry=reading.short_dated_expiry,
            reserved=reserved,
        )

    p = project(district, config, facility_id, medicine_id)
    rules = config.stock_rules
    max_level = rules.max_months * p.amc
    min_level = rules.min_months * p.amc

    free_short = 0.0
    if reading.short_dated_quantity and reading.short_dated_expiry:
        days_to_expiry = max(0, (reading.short_dated_expiry - today).days)
        free_short = max(0.0, reading.short_dated_quantity - p.daily_rate * days_to_expiry)

    surplus = math.floor(max(p.estimated_stock_today - max_level, free_short, 0.0))

    days_to_own_resupply = (p.expected_resupply_date - today).days if p.expected_resupply_date else 0
    keep = max(min_level, p.daily_rate * days_to_own_resupply)
    borrowing = max(0, math.floor(p.estimated_stock_today - keep) - surplus)

    # Reservations come off Surplus first, then Borrowing.
    from_surplus = min(reserved, surplus)
    surplus -= from_surplus
    borrowing = max(0, borrowing - (reserved - from_surplus))

    return DonorCapacity(
        facility_id=facility_id,
        medicine_id=medicine_id,
        estimated_stock_today=p.estimated_stock_today,
        max_level=max_level,
        min_level=min_level,
        keep_level=keep,
        surplus=surplus,
        borrowing=borrowing,
        short_dated_quantity=short_left,
        short_dated_expiry=reading.short_dated_expiry,
        reserved=reserved,
    )


def find_donors(district: District, config: Config, medicine_id: str, recipient_id: str) -> list[DonorCapacity]:
    """Every facility that could give this medicine to the recipient, most available first.

    A clinic with its own projected stock-out of the medicine is never a donor.
    """
    donors = []
    for facility_id in district.facilities:
        if facility_id == recipient_id or (facility_id, medicine_id) not in district.readings:
            continue
        if district.facilities[facility_id].kind == "clinic":
            if project(district, config, facility_id, medicine_id).is_projected_stockout:
                continue
        capacity = donor_capacity(district, config, facility_id, medicine_id)
        if capacity.available > 0:
            donors.append(capacity)
    return sorted(donors, key=lambda d: (-d.surplus, -d.available, d.facility_id))
