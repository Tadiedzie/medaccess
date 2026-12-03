"""Seeded generator for the baseline Demo District.

Everything is synthetic. Numbers marked "illustrative" are plausible round
figures, not official values. No real facility is described.

The generator is driven by a layout (facilities, roads) and a short profile
per clinic, so a full 25-30-clinic district later is a bigger layout, not new
code. The same seed always produces the same CSVs.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date

from .model import (
    ConsumptionMonth,
    District,
    Facility,
    Medicine,
    Mode,
    RoadSegment,
    ScheduledDelivery,
    StockReading,
    VehicleTrip,
)

SEED = 20270115
DISTRICT_NAME = "Demo District"
DEMO_DATE = date(2027, 1, 15)  # mid-January: rainy season, malaria peak
READING_DATE = date(2026, 12, 31)  # last monthly stock count before the demo date
HISTORY_MONTHS = [date(2026, m, 1) for m in range(7, 13)]  # Jul-Dec 2026
NEXT_ZAPS_DELIVERY = date(2027, 2, 22)  # next quarterly NatPharm round

ILLUSTRATIVE = "illustrative"

# --- Medicines -------------------------------------------------------------
# base_per_1000: packs per 1,000 catchment per month, before malaria/seasonal factors.


@dataclass(frozen=True)
class MedicineSpec:
    medicine: Medicine
    base_per_1000: float
    malaria_driven: bool = False


def _med(id, name, pack, kg, ven, base, cold=False, seasonal=False, malaria=False) -> MedicineSpec:
    return MedicineSpec(
        Medicine(id, name, pack, kg, ven, cold, seasonal, ILLUSTRATIVE),
        base_per_1000=base,
        malaria_driven=malaria,
    )


MEDICINES: list[MedicineSpec] = [
    _med("al", "Artemether-lumefantrine 20/120 mg", "treatment pack of 24 tablets", 0.03, "V", 6.0, seasonal=True, malaria=True),
    _med("rdt", "Malaria rapid diagnostic test", "kit of 25 tests", 0.4, "E", 1.2, seasonal=True, malaria=True),
    _med("amox", "Amoxicillin 250 mg dispersible", "pack of 100 tablets", 0.1, "V", 3.0),
    _med("para", "Paracetamol 500 mg", "tin of 1,000 tablets", 0.7, "N", 1.5),
    _med("ors", "ORS and zinc co-pack", "co-pack", 0.05, "V", 5.0),
    _med("oxy", "Oxytocin 10 IU injection", "box of 10 ampoules", 0.08, "V", 0.8, cold=True),
    _med("tld", "Tenofovir/lamivudine/dolutegravir (TLD)", "bottle of 30 tablets", 0.06, "V", 8.0),
    _med("rhze", "RHZE (TB first line)", "blister pack of 28 tablets", 0.05, "V", 1.0),
    _med("amlo", "Amlodipine 5 mg", "bottle of 100 tablets", 0.05, "E", 4.0),
    _med("metf", "Metformin 500 mg", "bottle of 100 tablets", 0.08, "E", 3.0),
]

# Malaria seasonality by calendar month (rains Nov-Mar).
MALARIA_SEASON = {1: 1.6, 2: 1.5, 3: 1.3, 4: 1.0, 5: 0.7, 6: 0.5, 7: 0.5, 8: 0.4, 9: 0.5, 10: 0.7, 11: 1.0, 12: 1.4}

# --- Facilities ------------------------------------------------------------


@dataclass(frozen=True)
class ClinicProfile:
    facility: Facility
    malaria_factor: float
    default_stock_months: float  # stock at the last reading, as months of AMC
    stock_months: dict[str, float] = field(default_factory=dict)  # per-medicine overrides
    stockout_days: dict[tuple[str, int], int] = field(default_factory=dict)  # (medicine, month) -> days


STORE = Facility("store", "District store (District Hospital)", "store", 0, ILLUSTRATIVE)

CLINICS: list[ClinicProfile] = [
    ClinicProfile(
        Facility("market", "Market Clinic", "clinic", 9000, ILLUSTRATIVE),
        malaria_factor=0.6,
        default_stock_months=8.5,  # near town, big catchment, usually overstocked: the natural donor
        stock_months={"amlo": 10.0},  # enough Surplus to cover Mine Road's amlodipine gap
    ),
    ClinicProfile(
        Facility("mine_road", "Mine Road Clinic", "clinic", 8000, ILLUSTRATIVE),
        malaria_factor=1.0,
        default_stock_months=5.0,
        stock_months={"amlo": 0.9, "metf": 2.5},  # chronic-disease gaps
        stockout_days={("amlo", 11): 6},
    ),
    ClinicProfile(
        Facility("hilltop", "Hilltop Clinic", "clinic", 4000, ILLUSTRATIVE),
        malaria_factor=1.8,  # remote, high malaria
        default_stock_months=4.5,
    ),
    ClinicProfile(
        Facility("valley", "Valley Clinic", "clinic", 5000, ILLUSTRATIVE),
        malaria_factor=1.0,
        default_stock_months=5.5,
    ),
    ClinicProfile(
        Facility("river_crossing", "River Crossing Clinic", "clinic", 3000, ILLUSTRATIVE),
        malaria_factor=1.5,
        default_stock_months=4.5,  # on a seasonal track: cut off for vehicles in the rains
    ),
]

# District store stock as months of the whole district's AMC. It doesn't consume.
STORE_STOCK_MONTHS = {"amlo": 0.0, "metf": 0.0, "tld": 0.3, "oxy": 0.5}
STORE_DEFAULT_MONTHS = 0.6

# --- Roads -----------------------------------------------------------------
# Real road and path segments; routes between any two facilities are computed.

ROADS: list[RoadSegment] = [
    RoadSegment("store", "market", 12, "tarred", kombi_route=True),
    RoadSegment("store", "mine_road", 35, "gravel", kombi_route=True),
    RoadSegment("store", "hilltop", 60, "gravel"),  # remote: no kombi service
    RoadSegment("store", "valley", 22, "gravel", kombi_route=True),
    RoadSegment("store", "river_crossing", 28, "seasonal"),
    RoadSegment("market", "mine_road", 40, "gravel", kombi_route=True),  # the kombi route through town
    RoadSegment("valley", "river_crossing", 8, "footpath"),
]

# --- Transport modes -------------------------------------------------------

MODES: list[Mode] = [
    Mode(
        id="district_vehicle",
        name="District vehicle",
        motorised=True,
        road_types=frozenset({"tarred", "gravel", "seasonal"}),
        speed_kmh=40,
        wait_hours_per_leg=0.5,
        max_load_kg=None,
        cost_usd_fixed=0,
        cost_usd_per_km=0.35,  # fuel and wear
        reliability=0.5,  # an unplanned trip (fuel and DMO approval needed)
        cold_chain_capable=True,  # carries a cooler box
        source=ILLUSTRATIVE,
    ),
    Mode(
        id="public_transport",
        name="Staff on public transport",
        motorised=True,
        road_types=frozenset({"tarred", "gravel"}),  # kombi routes only
        speed_kmh=35,
        wait_hours_per_leg=1.5,
        max_load_kg=20,
        cost_usd_fixed=0,
        cost_usd_per_km=0.06,  # roughly $2-5 a leg
        reliability=0.9,
        cold_chain_capable=False,
        source=ILLUSTRATIVE,
    ),
    Mode(
        id="informal",
        name="Informal (bicycle, motorbike or scotch cart)",
        motorised=False,
        road_types=frozenset({"tarred", "gravel", "seasonal", "footpath"}),
        speed_kmh=8,
        wait_hours_per_leg=0.5,
        max_load_kg=10,
        cost_usd_fixed=5,
        cost_usd_per_km=0,
        reliability=0.6,
        cold_chain_capable=False,
        source=ILLUSTRATIVE,
    ),
]

VEHICLE_TRIPS: list[VehicleTrip] = [
    VehicleTrip("trip-2027-01-19", date(2027, 1, 19), 0.6),
    VehicleTrip("trip-2027-02-02", date(2027, 2, 2), 0.6),
    VehicleTrip("trip-2027-02-16", date(2027, 2, 16), 0.6),
]


def _monthly_base(profile: ClinicProfile, spec: MedicineSpec) -> float:
    base = spec.base_per_1000 * profile.facility.catchment / 1000
    if spec.malaria_driven:
        base *= profile.malaria_factor
    return base


def _month_factor(spec: MedicineSpec, month: int) -> float:
    return MALARIA_SEASON[month] if spec.malaria_driven else 1.0


def generate_baseline(seed: int = SEED) -> District:
    rng = random.Random(seed)
    facilities = {STORE.id: STORE, **{p.facility.id: p.facility for p in CLINICS}}
    medicines = {s.medicine.id: s.medicine for s in MEDICINES}

    consumption: dict[tuple[str, str], list[ConsumptionMonth]] = {}
    readings: dict[tuple[str, str], StockReading] = {}
    district_amc: dict[str, float] = {s.medicine.id: 0.0 for s in MEDICINES}

    for profile in CLINICS:
        fid = profile.facility.id
        for spec in MEDICINES:
            mid = spec.medicine.id
            base = _monthly_base(profile, spec)
            months = []
            for month in HISTORY_MONTHS:
                days_out = profile.stockout_days.get((mid, month.month), 0)
                days_in_month = 31 if month.month in (7, 8, 10, 12) else 30
                expected = base * _month_factor(spec, month.month) * rng.uniform(0.9, 1.1)
                used = round(expected * (days_in_month - days_out) / days_in_month)
                months.append(ConsumptionMonth(fid, mid, month, used, days_out))
            consumption[(fid, mid)] = months

            # Stock at the last reading, as months of AMC over the same window the
            # core uses (docs/rules.md §1), so a clinic's status matches its profile.
            window = months[-(6 if spec.medicine.seasonal else 3):]
            days_with_stock = sum(
                (31 if m.month.month in (7, 8, 10, 12) else 30) - m.days_stocked_out for m in window
            )
            amc = sum(m.quantity for m in window) / days_with_stock * 30
            district_amc[mid] += amc
            months_of_stock = profile.stock_months.get(mid, profile.default_stock_months)
            readings[(fid, mid)] = StockReading(fid, mid, READING_DATE, round(amc * months_of_stock))

    for spec in MEDICINES:
        mid = spec.medicine.id
        months_of_stock = STORE_STOCK_MONTHS.get(mid, STORE_DEFAULT_MONTHS)
        readings[(STORE.id, mid)] = StockReading(STORE.id, mid, READING_DATE, round(district_amc[mid] * months_of_stock))

    deliveries = {p.facility.id: ScheduledDelivery(p.facility.id, NEXT_ZAPS_DELIVERY) for p in CLINICS}

    return District(
        name=DISTRICT_NAME,
        demo_date=DEMO_DATE,
        facilities=facilities,
        medicines=medicines,
        readings=readings,
        consumption=consumption,
        segments=list(ROADS),
        modes={m.id: m for m in MODES},
        vehicle_trips=list(VEHICLE_TRIPS),
        deliveries=deliveries,
    )
