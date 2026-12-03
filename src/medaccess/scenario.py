"""Scenarios: small override files on top of the baseline district.

A scenario TOML may set:

    name = "river-cutoff"
    description = "..."
    target = { facility = "river_crossing", medicine = "ors" }   # the shortage it is about
    expected = "transfer_plan"   # transfer_plan | escalation | partial_plus_escalation
    expected_modes = ["informal"]  # modes an acceptable plan may use
    season = "dry"               # optional: treat the demo date as dry season
    cancelled_trips = ["trip-2027-01-19"]

    [[stock]]                    # replace stock readings (same as_of date)
    facility = "river_crossing"
    medicine = "ors"
    quantity = 5
    short_dated_quantity = 0     # optional
    short_dated_expiry = 2027-03-31  # optional
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from .config import Config
from .load import load_district
from .model import District


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    target_facility: str | None = None
    target_medicine: str | None = None
    expected: str | None = None
    expected_modes: tuple[str, ...] = ()
    season: str | None = None
    raw: dict = field(default_factory=dict, compare=False, repr=False)


def scenario_files(config: Config) -> list[Path]:
    return sorted(config.path(config.data.scenarios_dir).glob("*.toml"))


def read_scenario(path: Path) -> Scenario:
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    target = raw.get("target", {})
    return Scenario(
        name=raw.get("name", path.stem),
        description=raw.get("description", ""),
        target_facility=target.get("facility"),
        target_medicine=target.get("medicine"),
        expected=raw.get("expected"),
        expected_modes=tuple(raw.get("expected_modes", ())),
        season=raw.get("season"),
        raw=raw,
    )


def list_scenarios(config: Config) -> list[Scenario]:
    return [read_scenario(p) for p in scenario_files(config)]


def find_scenario(config: Config, name: str) -> Scenario:
    for scenario in list_scenarios(config):
        if scenario.name == name:
            return scenario
    names = ", ".join(s.name for s in list_scenarios(config))
    raise KeyError(f"unknown scenario '{name}'. Available: {names}")


def apply_scenario(district: District, scenario: Scenario) -> District:
    raw = scenario.raw
    readings = dict(district.readings)
    for item in raw.get("stock", []):
        key = (item["facility"], item["medicine"])
        if key not in readings:
            raise KeyError(f"scenario {scenario.name}: no reading for {key}")
        readings[key] = replace(
            readings[key],
            quantity=int(item["quantity"]),
            short_dated_quantity=int(item.get("short_dated_quantity", 0)),
            short_dated_expiry=item.get("short_dated_expiry"),
        )
    cancelled = set(raw.get("cancelled_trips", []))
    unknown = cancelled - {t.id for t in district.vehicle_trips}
    if unknown:
        raise KeyError(f"scenario {scenario.name}: unknown trips {sorted(unknown)}")
    trips = [replace(t, cancelled=t.cancelled or t.id in cancelled) for t in district.vehicle_trips]
    return replace(district, readings=readings, vehicle_trips=trips, reservations=[])


def scenario_config(config: Config, scenario: Scenario | None) -> Config:
    """A scenario may switch the season; everything else comes from config.toml."""
    if scenario is None or scenario.season is None:
        return config
    if scenario.season == "dry":
        return config.model_copy(update={"season": config.season.model_copy(update={"rainy_months": []})})
    if scenario.season == "rainy":
        return config
    raise ValueError(f"scenario {scenario.name}: season must be 'dry' or 'rainy'")


def load_world(config: Config, scenario_name: str | None) -> tuple[District, Config, Scenario | None]:
    """The baseline district with a scenario applied, and the config it runs under."""
    district = load_district(config.path(config.data.baseline_dir))
    if scenario_name is None:
        return district, config, None
    scenario = find_scenario(config, scenario_name)
    return apply_scenario(district, scenario), scenario_config(config, scenario), scenario
