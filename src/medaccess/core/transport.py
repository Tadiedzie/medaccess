"""Transport options, routes and lead times (docs/rules.md §4).

Every candidate option is returned, including impossible ones with the reason,
so the agent can explain an Escalation honestly.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..config import Config
from ..model import District, Mode, RoadSegment
from .forecast import project

HOURS_PER_TRAVEL_DAY = 8


@dataclass(frozen=True)
class TransportOption:
    id: str
    mode: str
    mode_name: str
    donor_id: str
    recipient_id: str
    medicine_id: str
    quantity: int
    departure: date
    possible: bool
    reason: str | None = None  # why it's impossible
    route: tuple[str, ...] = ()  # facilities visited up to the recipient
    km: float = 0.0  # distance travelled up to arrival
    loop_km: float = 0.0  # whole distance the trip covers (the cost is based on this)
    hours: float = 0.0
    arrival: date | None = None
    lead_time_days: int | None = None
    in_time: bool | None = None
    cost_usd: float = 0.0
    reliability: float = 0.0
    load_kg: float = 0.0
    max_load_kg: float | None = None
    flags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Leg:
    route: tuple[str, ...]
    km: float
    hours: float


def is_rainy(district: District, config: Config) -> bool:
    return district.demo_date.month in config.season.rainy_months


def _segment_usable(segment: RoadSegment, mode: Mode, rainy: bool, ignore_closures: bool = False) -> bool:
    if segment.road_type not in mode.road_types:
        return False
    if mode.id == "public_transport" and not segment.kombi_route:
        return False  # kombis only run on kombi routes
    if mode.motorised and rainy and segment.road_type == "seasonal" and not ignore_closures:
        return False
    return True


def _segment_hours(segment: RoadSegment, mode: Mode, rainy: bool, config: Config) -> float:
    hours = segment.distance_km / mode.speed_kmh
    if rainy and segment.road_type == "gravel":
        hours *= config.season.gravel_rainy_multiplier
    return hours


def shortest_leg(
    district: District,
    config: Config,
    mode: Mode,
    start: str,
    end: str,
    ignore_closures: bool = False,
) -> Leg | None:
    """Shortest-distance route for a mode between two facilities, or None."""
    if start == end:
        return Leg((start,), 0.0, 0.0)
    rainy = is_rainy(district, config)
    graph: dict[str, list[tuple[str, RoadSegment]]] = {}
    for s in district.segments:
        if _segment_usable(s, mode, rainy, ignore_closures):
            graph.setdefault(s.a, []).append((s.b, s))
            graph.setdefault(s.b, []).append((s.a, s))

    best: dict[str, float] = {start: 0.0}
    queue: list[tuple[float, str, tuple[str, ...], float]] = [(0.0, start, (start,), 0.0)]
    while queue:
        km, node, path, hours = heapq.heappop(queue)
        if node == end:
            return Leg(path, km, hours + mode.wait_hours_per_leg)
        if km > best.get(node, math.inf):
            continue
        for nxt, seg in graph.get(node, []):
            nkm = km + seg.distance_km
            if nkm < best.get(nxt, math.inf):
                best[nxt] = nkm
                heapq.heappush(queue, (nkm, nxt, path + (nxt,), hours + _segment_hours(seg, mode, rainy, config)))
    return None


def _no_route_reason(district: District, config: Config, mode: Mode, start: str, end: str) -> str:
    if mode.id == "public_transport" and shortest_leg(district, config, mode, start, end, ignore_closures=True) is None:
        return f"no kombi route between {district.facilities[start].name} and {district.facilities[end].name}"
    if shortest_leg(district, config, mode, start, end, ignore_closures=True) is not None:
        return f"no {mode.name.lower()} route from {district.facilities[start].name} to {district.facilities[end].name}: seasonal track closed in the rains"
    return f"no road the {mode.name.lower()} can use between {district.facilities[start].name} and {district.facilities[end].name}"


def _arrival(departure: date, hours: float) -> date:
    return departure + timedelta(days=max(0, math.ceil(hours / HOURS_PER_TRAVEL_DAY) - 1))


def _option_id(mode: str, donor: str, recipient: str, departure: date) -> str:
    return f"{mode}:{donor}>{recipient}:{departure.isoformat()}"


def list_transport_options(
    district: District,
    config: Config,
    donor_id: str,
    recipient_id: str,
    medicine_id: str,
    quantity: int,
) -> list[TransportOption]:
    """Every way to move `quantity` packs from donor to recipient, possible or not."""
    today = district.demo_date
    medicine = district.medicines[medicine_id]
    load_kg = round(quantity * medicine.weight_kg_per_pack, 3)
    recipient_days_left = project(district, config, recipient_id, medicine_id).days_until_stockout
    margin = config.planning.safety_margin_days
    tomorrow = today + timedelta(days=1)

    def blocked(mode: Mode) -> str | None:
        if medicine.cold_chain and not mode.cold_chain_capable:
            return f"cold chain: {medicine.name} can only travel by district vehicle with a cooler box"
        if mode.max_load_kg is not None and load_kg > mode.max_load_kg:
            return f"over capacity: {load_kg:g} kg is more than the {mode.max_load_kg:g} kg a {mode.name.lower()} can carry"
        return None

    def finish(mode: Mode, departure: date, route: tuple[str, ...], km: float, hours: float, cost: float,
               reliability: float, flags: tuple[str, ...], loop_km: float | None = None) -> TransportOption:
        arrival = _arrival(departure, hours)
        lead = (arrival - today).days
        return TransportOption(
            id=_option_id(mode.id, donor_id, recipient_id, departure),
            mode=mode.id,
            mode_name=mode.name,
            donor_id=donor_id,
            recipient_id=recipient_id,
            medicine_id=medicine_id,
            quantity=quantity,
            departure=departure,
            possible=True,
            route=route,
            km=round(km, 2),
            loop_km=round(km if loop_km is None else loop_km, 2),
            hours=round(hours, 2),
            arrival=arrival,
            lead_time_days=lead,
            in_time=lead + margin < recipient_days_left,
            cost_usd=round(cost, 2),
            reliability=reliability,
            load_kg=load_kg,
            max_load_kg=mode.max_load_kg,
            flags=flags,
        )

    def impossible(mode: Mode, departure: date, reason: str) -> TransportOption:
        return TransportOption(
            id=_option_id(mode.id, donor_id, recipient_id, departure),
            mode=mode.id,
            mode_name=mode.name,
            donor_id=donor_id,
            recipient_id=recipient_id,
            medicine_id=medicine_id,
            quantity=quantity,
            departure=departure,
            possible=False,
            reason=reason,
            reliability=mode.reliability,
            load_kg=load_kg,
            max_load_kg=mode.max_load_kg,
        )

    options: list[TransportOption] = []
    names = {fid: f.name for fid, f in district.facilities.items()}

    # Staff on public transport: a recipient worker goes to the donor and back.
    if (mode := district.modes.get("public_transport")) is not None:
        reason = blocked(mode)
        out = shortest_leg(district, config, mode, recipient_id, donor_id)
        if reason is None and out is None:
            reason = _no_route_reason(district, config, mode, recipient_id, donor_id)
        if reason:
            options.append(impossible(mode, tomorrow, reason))
        else:
            assert out is not None
            back = Leg(tuple(reversed(out.route)), out.km, out.hours)
            hours = out.hours + back.hours
            arrival = _arrival(tomorrow, hours)
            away = "a worker is away from {} on {}".format(
                names[recipient_id],
                tomorrow.isoformat() if arrival == tomorrow else f"{tomorrow.isoformat()} to {arrival.isoformat()}",
            )
            options.append(
                finish(mode, tomorrow, out.route + back.route[1:], out.km + back.km, hours,
                       mode.cost_usd_fixed + mode.cost_usd_per_km * (out.km + back.km), mode.reliability, (away,))
            )

    # Informal: a courier from donor to recipient, short trips only.
    if (mode := district.modes.get("informal")) is not None:
        reason = blocked(mode)
        leg = shortest_leg(district, config, mode, donor_id, recipient_id)
        if reason is None and leg is None:
            reason = _no_route_reason(district, config, mode, donor_id, recipient_id)
        if reason is None and leg is not None and leg.km > config.planning.informal_max_km:
            reason = f"route is {leg.km:g} km, over the {config.planning.informal_max_km:g} km limit for informal transport"
        if reason:
            options.append(impossible(mode, tomorrow, reason))
        else:
            assert leg is not None
            options.append(
                finish(mode, tomorrow, leg.route, leg.km, leg.hours,
                       mode.cost_usd_fixed + mode.cost_usd_per_km * leg.km, mode.reliability,
                       ("non-standard transport",))
            )

    # District vehicle: store -> donor -> recipient -> store, on planned or unplanned trips.
    if (mode := district.modes.get("district_vehicle")) is not None:
        store = district.store().id
        departures: list[tuple[date, float, tuple[str, ...]]] = [
            (t.date, t.reliability, (f"planned trip {t.date.isoformat()}",))
            for t in district.vehicle_trips
            if t.date >= tomorrow and not t.cancelled
        ]
        departures.append(
            (today + timedelta(days=2), mode.reliability,
             ("unplanned trip: needs fuel and the District Medical Officer's approval",))
        )
        reason = blocked(mode)
        legs = None
        if reason is None:
            first = shortest_leg(district, config, mode, store, donor_id)
            second = shortest_leg(district, config, mode, donor_id, recipient_id)
            home = shortest_leg(district, config, mode, recipient_id, store)
            missing = [
                (a, b) for (a, b), leg in (((store, donor_id), first), ((donor_id, recipient_id), second),
                                           ((recipient_id, store), home)) if leg is None
            ]
            if missing:
                reason = _no_route_reason(district, config, mode, *missing[0])
            else:
                legs = (first, second, home)
        for departure, reliability, flags in departures:
            if reason or legs is None:
                options.append(impossible(mode, departure, reason or "no route"))
                continue
            first, second, home = legs
            to_recipient = [leg for leg in (first, second) if leg.km > 0]
            route = (store,) + tuple(f for leg in to_recipient for f in leg.route[1:])
            km = sum(leg.km for leg in to_recipient)
            hours = sum(leg.hours for leg in to_recipient)
            loop_km = km + home.km
            extra = ("cold chain: carried in a cooler box",) if medicine.cold_chain else ()
            options.append(
                finish(mode, departure, route, km, hours, mode.cost_usd_fixed + mode.cost_usd_per_km * loop_km,
                       reliability, flags + extra, loop_km=loop_km)
            )

    return options


def find_option(
    district: District, config: Config, option_id: str, quantity: int, medicine_id: str
) -> TransportOption | None:
    """Re-derive an option from its id (used by the plan checker)."""
    try:
        mode, pair, _departure = option_id.split(":")
        donor_id, recipient_id = pair.split(">")
    except ValueError:
        return None
    if donor_id not in district.facilities or recipient_id not in district.facilities:
        return None
    for option in list_transport_options(district, config, donor_id, recipient_id, medicine_id, quantity):
        if option.id == option_id:
            return option
    return None
