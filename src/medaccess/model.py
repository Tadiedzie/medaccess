"""The district's data model. Names follow GLOSSARY.md.

All stock quantities are in packs, as described per medicine
(`Medicine.pack_description`). Nothing here hard-codes the number of
clinics: a district is whatever the data describes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

FacilityKind = Literal["store", "clinic"]
RoadType = Literal["tarred", "gravel", "seasonal", "footpath"]
VenClass = Literal["V", "E", "N"]


@dataclass(frozen=True)
class Facility:
    id: str
    name: str
    kind: FacilityKind
    catchment: int  # people served; 0 for the District store
    source: str


@dataclass(frozen=True)
class Medicine:
    id: str
    name: str
    pack_description: str
    weight_kg_per_pack: float
    ven: VenClass
    cold_chain: bool
    seasonal: bool  # seasonal products use the longer AMC window
    source: str


@dataclass(frozen=True)
class StockReading:
    """Stock on hand for one medicine at one facility, as of a stated date.

    Never assumed to be live: it is the facility's last monthly report.
    """

    facility_id: str
    medicine_id: str
    as_of: date
    quantity: int
    short_dated_quantity: int = 0  # part of `quantity` expiring within the short-dated window
    short_dated_expiry: date | None = None


@dataclass(frozen=True)
class ConsumptionMonth:
    facility_id: str
    medicine_id: str
    month: date  # first day of the month
    quantity: int
    days_stocked_out: int


@dataclass(frozen=True)
class RoadSegment:
    """One road or path between two facilities. Routes are built from segments."""

    a: str
    b: str
    distance_km: float
    road_type: RoadType
    kombi_route: bool = False  # public transport (kombis, buses) runs here


@dataclass(frozen=True)
class Mode:
    """A way to move stock: district vehicle, staff on public transport, or informal."""

    id: str
    name: str
    motorised: bool  # motorised modes can't use seasonal tracks in the rains
    road_types: frozenset[str]
    speed_kmh: float
    wait_hours_per_leg: float
    max_load_kg: float | None  # None = effectively unlimited
    cost_usd_fixed: float
    cost_usd_per_km: float
    reliability: float  # for the district vehicle: an unplanned trip
    cold_chain_capable: bool
    source: str


@dataclass(frozen=True)
class VehicleTrip:
    """A planned district-vehicle trip date."""

    id: str
    date: date
    reliability: float
    cancelled: bool = False


@dataclass(frozen=True)
class ScheduledDelivery:
    """A clinic's next routine NatPharm (ZAPS) delivery, as scheduled."""

    facility_id: str
    scheduled_date: date


@dataclass(frozen=True)
class Reservation:
    """Stock promised by an approved Transfer earlier in the same run."""

    donor_id: str
    medicine_id: str
    quantity: int
    short_dated_quantity: int = 0


@dataclass
class District:
    name: str
    demo_date: date
    facilities: dict[str, Facility]
    medicines: dict[str, Medicine]
    readings: dict[tuple[str, str], StockReading]
    consumption: dict[tuple[str, str], list[ConsumptionMonth]]
    segments: list[RoadSegment]
    modes: dict[str, Mode]
    vehicle_trips: list[VehicleTrip]
    deliveries: dict[str, ScheduledDelivery]
    reservations: list[Reservation] = field(default_factory=list)

    def clinics(self) -> list[Facility]:
        return [f for f in self.facilities.values() if f.kind == "clinic"]

    def store(self) -> Facility:
        stores = [f for f in self.facilities.values() if f.kind == "store"]
        if len(stores) != 1:
            raise ValueError(f"expected exactly one District store, found {len(stores)}")
        return stores[0]

    def reading(self, facility_id: str, medicine_id: str) -> StockReading:
        return self.readings[(facility_id, medicine_id)]

    def history(self, facility_id: str, medicine_id: str) -> list[ConsumptionMonth]:
        return self.consumption.get((facility_id, medicine_id), [])

    def reserved(self, facility_id: str, medicine_id: str) -> tuple[int, int]:
        """Total (quantity, short-dated quantity) reserved at a donor."""
        q = sum(r.quantity for r in self.reservations if (r.donor_id, r.medicine_id) == (facility_id, medicine_id))
        s = sum(
            r.short_dated_quantity
            for r in self.reservations
            if (r.donor_id, r.medicine_id) == (facility_id, medicine_id)
        )
        return q, s
