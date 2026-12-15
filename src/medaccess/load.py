"""Read and write a District as a folder of CSV files plus district.toml.

The CSVs are the source of truth a person can open in a spreadsheet. The
format is the same for the 6-facility Demo District and for a full
25-30-clinic district later.
"""

from __future__ import annotations

import csv
import tomllib
from datetime import date
from pathlib import Path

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

FILES = {
    "facilities": "facilities.csv",
    "medicines": "medicines.csv",
    "readings": "stock_readings.csv",
    "consumption": "consumption.csv",
    "segments": "road_segments.csv",
    "modes": "modes.csv",
    "trips": "vehicle_trips.csv",
    "deliveries": "natpharm_deliveries.csv",
}


def _rows(folder: Path, key: str) -> list[dict[str, str]]:
    # utf-8-sig: spreadsheet programs that save "CSV UTF-8" put a byte-order mark first.
    with open(folder / FILES[key], newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _bool(value: str) -> bool:
    return value.strip().lower() in {"true", "yes", "1"}


def _date(value: str) -> date | None:
    return date.fromisoformat(value) if value.strip() else None


def _float_or_none(value: str) -> float | None:
    return float(value) if value.strip() else None


def load_district(folder: Path) -> District:
    with open(folder / "district.toml", "rb") as fh:
        meta = tomllib.load(fh)

    facilities = {
        r["id"]: Facility(r["id"], r["name"], r["kind"], int(r["catchment"]), r["source"])  # type: ignore[arg-type]
        for r in _rows(folder, "facilities")
    }
    medicines = {
        r["id"]: Medicine(
            id=r["id"],
            name=r["name"],
            pack_description=r["pack_description"],
            weight_kg_per_pack=float(r["weight_kg_per_pack"]),
            ven=r["ven"],  # type: ignore[arg-type]
            cold_chain=_bool(r["cold_chain"]),
            seasonal=_bool(r["seasonal"]),
            source=r["source"],
        )
        for r in _rows(folder, "medicines")
    }
    readings = {}
    for r in _rows(folder, "readings"):
        reading = StockReading(
            facility_id=r["facility_id"],
            medicine_id=r["medicine_id"],
            as_of=date.fromisoformat(r["as_of"]),
            quantity=int(r["quantity"]),
            short_dated_quantity=int(r["short_dated_quantity"] or 0),
            short_dated_expiry=_date(r["short_dated_expiry"]),
        )
        readings[(reading.facility_id, reading.medicine_id)] = reading

    consumption: dict[tuple[str, str], list[ConsumptionMonth]] = {}
    for r in _rows(folder, "consumption"):
        month = ConsumptionMonth(
            facility_id=r["facility_id"],
            medicine_id=r["medicine_id"],
            month=date.fromisoformat(r["month"] + "-01") if len(r["month"]) == 7 else date.fromisoformat(r["month"]),
            quantity=int(r["quantity"]),
            days_stocked_out=int(r["days_stocked_out"]),
        )
        consumption.setdefault((month.facility_id, month.medicine_id), []).append(month)
    for months in consumption.values():
        months.sort(key=lambda m: m.month)

    segments = [
        RoadSegment(r["a"], r["b"], float(r["distance_km"]), r["road_type"], _bool(r["kombi_route"]))  # type: ignore[arg-type]
        for r in _rows(folder, "segments")
    ]
    modes = {
        r["id"]: Mode(
            id=r["id"],
            name=r["name"],
            motorised=_bool(r["motorised"]),
            road_types=frozenset(t for t in r["road_types"].split(";") if t),
            speed_kmh=float(r["speed_kmh"]),
            wait_hours_per_leg=float(r["wait_hours_per_leg"]),
            max_load_kg=_float_or_none(r["max_load_kg"]),
            cost_usd_fixed=float(r["cost_usd_fixed"]),
            cost_usd_per_km=float(r["cost_usd_per_km"]),
            reliability=float(r["reliability"]),
            cold_chain_capable=_bool(r["cold_chain_capable"]),
            source=r["source"],
        )
        for r in _rows(folder, "modes")
    }
    trips = [
        VehicleTrip(r["id"], date.fromisoformat(r["date"]), float(r["reliability"]), _bool(r["cancelled"]))
        for r in _rows(folder, "trips")
    ]
    trips.sort(key=lambda t: t.date)
    deliveries = {
        r["facility_id"]: ScheduledDelivery(r["facility_id"], date.fromisoformat(r["scheduled_date"]))
        for r in _rows(folder, "deliveries")
    }

    return District(
        name=meta["name"],
        demo_date=meta["demo_date"],
        facilities=facilities,
        medicines=medicines,
        readings=readings,
        consumption=consumption,
        segments=segments,
        modes=modes,
        vehicle_trips=trips,
        deliveries=deliveries,
    )


def _write(folder: Path, key: str, header: list[str], rows: list[list[object]]) -> None:
    with open(folder / FILES[key], "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _fmt(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def save_district(district: District, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "district.toml").write_text(
        f'name = "{district.name}"\ndemo_date = {district.demo_date.isoformat()}\n',
        encoding="utf-8",
        newline="\n",  # identical bytes on every OS
    )
    _write(
        folder,
        "facilities",
        ["id", "name", "kind", "catchment", "source"],
        [[f.id, f.name, f.kind, f.catchment, f.source] for f in district.facilities.values()],
    )
    _write(
        folder,
        "medicines",
        ["id", "name", "pack_description", "weight_kg_per_pack", "ven", "cold_chain", "seasonal", "source"],
        [
            [m.id, m.name, m.pack_description, _fmt(m.weight_kg_per_pack), m.ven, _fmt(m.cold_chain), _fmt(m.seasonal), m.source]
            for m in district.medicines.values()
        ],
    )
    _write(
        folder,
        "readings",
        ["facility_id", "medicine_id", "as_of", "quantity", "short_dated_quantity", "short_dated_expiry"],
        [
            [r.facility_id, r.medicine_id, r.as_of.isoformat(), r.quantity, r.short_dated_quantity, _fmt(r.short_dated_expiry)]
            for r in district.readings.values()
        ],
    )
    _write(
        folder,
        "consumption",
        ["facility_id", "medicine_id", "month", "quantity", "days_stocked_out"],
        [
            [m.facility_id, m.medicine_id, m.month.strftime("%Y-%m"), m.quantity, m.days_stocked_out]
            for months in district.consumption.values()
            for m in months
        ],
    )
    _write(
        folder,
        "segments",
        ["a", "b", "distance_km", "road_type", "kombi_route"],
        [[s.a, s.b, _fmt(s.distance_km), s.road_type, _fmt(s.kombi_route)] for s in district.segments],
    )
    _write(
        folder,
        "modes",
        [
            "id", "name", "motorised", "road_types", "speed_kmh", "wait_hours_per_leg", "max_load_kg",
            "cost_usd_fixed", "cost_usd_per_km", "reliability", "cold_chain_capable", "source",
        ],
        [
            [
                m.id, m.name, _fmt(m.motorised), ";".join(sorted(m.road_types)), _fmt(m.speed_kmh),
                _fmt(m.wait_hours_per_leg), _fmt(m.max_load_kg), _fmt(m.cost_usd_fixed), _fmt(m.cost_usd_per_km),
                _fmt(m.reliability), _fmt(m.cold_chain_capable), m.source,
            ]
            for m in district.modes.values()
        ],
    )
    _write(
        folder,
        "trips",
        ["id", "date", "reliability", "cancelled"],
        [[t.id, t.date.isoformat(), _fmt(t.reliability), _fmt(t.cancelled)] for t in district.vehicle_trips],
    )
    _write(
        folder,
        "deliveries",
        ["facility_id", "scheduled_date"],
        [[d.facility_id, d.scheduled_date.isoformat()] for d in district.deliveries.values()],
    )
