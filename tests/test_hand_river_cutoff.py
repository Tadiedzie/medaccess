"""The core against an independent calculation of the river-cutoff scenario.

tests/hand/river_cutoff_expected.json was produced by the separate checker
agent from docs/rules.md, the CSVs and scenarios/river-cutoff.toml only
(see tests/hand/river_cutoff_working.md and tests/hand/tools/).
"""

import json
from pathlib import Path

import pytest

from medaccess.config import load_config
from medaccess.core.donors import donor_capacity
from medaccess.core.forecast import project, ranked_shortages
from medaccess.core.transport import list_transport_options
from medaccess.scenario import load_world

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = json.loads((ROOT / "tests" / "hand" / "river_cutoff_expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def world():
    district, config, _ = load_world(load_config(ROOT), "river-cutoff")
    return district, config


def test_target_projection(world):
    district, config = world
    e = EXPECTED["target"]
    p = project(district, config, "river_crossing", "ors")
    assert p.amc == pytest.approx(e["amc"], abs=1e-3)
    assert p.estimated_stock_today == pytest.approx(e["estimated_stock_today"], abs=1e-3)
    assert p.days_until_stockout == pytest.approx(e["days_until_stockout"], abs=1e-3)
    assert p.projected_stockout_date.isoformat() == e["projected_stockout_date"]
    assert p.expected_resupply_date.isoformat() == e["expected_resupply_date"]
    assert p.status.value == e["status"]
    assert p.quantity_needed == e["quantity_needed"]


def test_projected_stockouts(world):
    district, config = world
    actual = [(p.facility_id, p.medicine_id, round(p.days_until_stockout, 2)) for p in ranked_shortages(district, config)]
    expected = [(s["facility"], s["medicine"], round(s["days_until_stockout"], 2)) for s in EXPECTED["projected_stockouts"]]
    assert actual == expected


@pytest.mark.parametrize("facility", sorted(EXPECTED["ors_donors_for_river_crossing"]))
def test_ors_donor_figures(world, facility):
    district, config = world
    e = EXPECTED["ors_donors_for_river_crossing"][facility]
    d = donor_capacity(district, config, facility, "ors")
    assert d.estimated_stock_today == pytest.approx(e["estimated_stock_today"], abs=1e-3)
    assert d.surplus == e["surplus"]
    assert d.borrowing == e["borrowing"]


# The checker's reason wording differs; these are the core's words for the same idea.
REASON_WORDS = {"no route": ("no ", "route"), "seasonal track closed": ("seasonal track closed",), "limit": ("limit",)}


@pytest.mark.parametrize("donor", ["valley", "store"])
def test_options_into_river_crossing(world, donor):
    district, config = world
    expected = EXPECTED[f"options_{donor}_to_river_crossing_ors_28"]
    actual = list_transport_options(district, config, donor, "river_crossing", "ors", 28)
    assert [(o.mode, o.departure.isoformat(), o.possible) for o in actual] == [
        (e["mode"], e["departure"], e["possible"]) for e in expected
    ]
    for o, e in zip(actual, expected):
        if o.possible:
            assert o.km == pytest.approx(e["km"], abs=0.01)
            assert o.hours == pytest.approx(e["hours"], abs=0.01)
            assert o.arrival.isoformat() == e["arrival"]
            assert o.lead_time_days == e["lead_time_days"]
            assert o.cost_usd == pytest.approx(e["cost_usd"], abs=0.01)
            assert o.in_time is e["in_time"]
        else:
            assert all(word in o.reason for word in REASON_WORDS[e["reason_contains"]]), o.reason
