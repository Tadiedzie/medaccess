"""Forecasting: AMC, projections, stock status, ranked shortages (docs/rules.md §1-2)."""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

from ..config import Config
from ..model import District

VEN_ORDER = {"V": 0, "E": 1, "N": 2}


class StockStatus(str, Enum):
    STOCKED_OUT = "stocked_out"
    AT_EOP = "at_emergency_order_point"
    UNDERSTOCKED = "understocked"
    ADEQUATE = "adequate"
    OVERSTOCKED = "overstocked"


@dataclass(frozen=True)
class Projection:
    facility_id: str
    medicine_id: str
    reading_quantity: int
    reading_as_of: date
    amc: float
    daily_rate: float
    days_since_reading: int
    estimated_stock_today: float
    days_until_stockout: float  # math.inf when nothing is consumed
    projected_stockout_date: date | None  # None when nothing is consumed
    expected_resupply_date: date | None
    is_projected_stockout: bool
    months_of_stock: float  # math.inf when AMC is 0
    status: StockStatus
    quantity_needed: int  # 0 unless projected to stock out


def amc(district: District, config: Config, facility_id: str, medicine_id: str) -> float:
    """Average monthly consumption, adjusted for days stocked out."""
    medicine = district.medicines[medicine_id]
    window = (
        config.stock_rules.seasonal_amc_window_months if medicine.seasonal else config.stock_rules.amc_window_months
    )
    reading = district.reading(facility_id, medicine_id)
    history = [m for m in district.history(facility_id, medicine_id) if m.month <= reading.as_of][-window:]
    used = sum(m.quantity for m in history)
    days_with_stock = sum(calendar.monthrange(m.month.year, m.month.month)[1] - m.days_stocked_out for m in history)
    if days_with_stock <= 0:
        return 0.0
    return used / days_with_stock * 30


def expected_resupply_date(district: District, config: Config, facility_id: str) -> date | None:
    delivery = district.deliveries.get(facility_id)
    if delivery is None:
        return None
    return delivery.scheduled_date + timedelta(days=config.planning.delivery_delay_allowance_days)


def _status(estimated: float, months: float, config: Config) -> StockStatus:
    rules = config.stock_rules
    if estimated <= 0:
        return StockStatus.STOCKED_OUT
    if months <= rules.emergency_order_point_months:
        return StockStatus.AT_EOP
    if months < rules.min_months:
        return StockStatus.UNDERSTOCKED
    if months > rules.max_months:
        return StockStatus.OVERSTOCKED
    return StockStatus.ADEQUATE


def project(district: District, config: Config, facility_id: str, medicine_id: str) -> Projection:
    """Project one facility's stock of one medicine from its dated reading."""
    today = district.demo_date
    reading = district.reading(facility_id, medicine_id)
    days_since = (today - reading.as_of).days
    is_store = district.facilities[facility_id].kind == "store"

    monthly = 0.0 if is_store else amc(district, config, facility_id, medicine_id)
    rate = monthly / 30
    estimated = max(0.0, reading.quantity - rate * days_since)
    resupply = None if is_store else expected_resupply_date(district, config, facility_id)

    if rate > 0:
        days_left = estimated / rate
        stockout_date = today + timedelta(days=math.floor(days_left))
        months = estimated / monthly
    else:
        days_left = math.inf
        stockout_date = None
        months = math.inf

    projected = stockout_date is not None and resupply is not None and stockout_date < resupply
    needed = 0
    if projected and resupply is not None:
        horizon = (resupply - today).days + config.planning.coverage_buffer_days
        needed = max(0, math.ceil(rate * horizon - estimated))

    return Projection(
        facility_id=facility_id,
        medicine_id=medicine_id,
        reading_quantity=reading.quantity,
        reading_as_of=reading.as_of,
        amc=monthly,
        daily_rate=rate,
        days_since_reading=days_since,
        estimated_stock_today=estimated,
        days_until_stockout=days_left,
        projected_stockout_date=stockout_date,
        expected_resupply_date=resupply,
        is_projected_stockout=projected,
        months_of_stock=months,
        status=StockStatus.ADEQUATE if is_store else _status(estimated, months, config),
        quantity_needed=needed,
    )


def project_all(district: District, config: Config) -> list[Projection]:
    """Projections for every clinic and medicine (the District store has no forecast)."""
    return [
        project(district, config, clinic.id, medicine_id)
        for clinic in district.clinics()
        for medicine_id in district.medicines
    ]


def ranked_shortages(district: District, config: Config) -> list[Projection]:
    """Projected stock-outs in handling order: most urgent first, then VEN class."""
    shortages = [p for p in project_all(district, config) if p.is_projected_stockout]
    return sorted(
        shortages,
        key=lambda p: (
            p.days_until_stockout,
            VEN_ORDER[district.medicines[p.medicine_id].ven],
            p.facility_id,
            p.medicine_id,
        ),
    )
