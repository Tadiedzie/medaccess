"""The core against an independent calculation of the baseline.

tests/hand/baseline_expected.json was produced by a separate checker agent
from docs/rules.md and the CSVs only, without reading the domain core
(see tests/hand/baseline_working.md and tests/hand/tools/independent_calc.py).
"""

import json
from pathlib import Path

import pytest

from medaccess.config import load_config
from medaccess.core.donors import donor_capacity
from medaccess.core.forecast import project, ranked_shortages
from medaccess.core.transport import list_transport_options
from medaccess.load import load_district

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = json.loads((ROOT / "tests" / "hand" / "baseline_expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def world():
    config = load_config(ROOT)
    return load_district(ROOT / "data" / "baseline"), config


def test_mine_road_amlodipine_projection(world):
    district, config = world
    e = EXPECTED["mine_road_amlo"]
    p = project(district, config, "mine_road", "amlo")
    assert p.amc == pytest.approx(e["amc"], abs=1e-3)
    assert p.daily_rate == pytest.approx(e["daily_rate"], abs=1e-3)
    assert p.days_since_reading == e["days_since_reading"]
    assert p.estimated_stock_today == pytest.approx(e["estimated_stock_today"], abs=1e-3)
    assert p.days_until_stockout == pytest.approx(e["days_until_stockout"], abs=1e-3)
    assert p.projected_stockout_date.isoformat() == e["projected_stockout_date"]
    assert p.expected_resupply_date.isoformat() == e["expected_resupply_date"]
    assert p.is_projected_stockout is e["is_projected_stockout"]
    assert p.months_of_stock == pytest.approx(e["months_of_stock"], abs=1e-3)
    assert p.status.value == e["status"]
    assert p.quantity_needed == e["quantity_needed"]


def test_projected_stockouts_in_handling_order(world):
    district, config = world
    actual = [
        {
            "facility": p.facility_id,
            "medicine": p.medicine_id,
            "days_until_stockout": round(p.days_until_stockout, 2),
            "projected_stockout_date": p.projected_stockout_date.isoformat(),
            "status": p.status.value,
        }
        for p in ranked_shortages(district, config)
    ]
    expected = [{**s, "days_until_stockout": round(s["days_until_stockout"], 2)} for s in EXPECTED["projected_stockouts"]]
    assert actual == expected


@pytest.mark.parametrize("facility", sorted(EXPECTED["amlo_donors_for_mine_road"]))
def test_amlodipine_donor_figures(world, facility):
    district, config = world
    e = EXPECTED["amlo_donors_for_mine_road"][facility]
    d = donor_capacity(district, config, facility, "amlo")
    assert d.estimated_stock_today == pytest.approx(e["estimated_stock_today"], abs=1e-3)
    for field in ("max_level", "min_level", "keep_level"):
        if e[field] is None:
            assert getattr(d, field) is None
        else:
            assert getattr(d, field) == pytest.approx(e[field], abs=1e-3)
    assert d.surplus == e["surplus"]
    assert d.borrowing == e["borrowing"]


def test_transport_options_market_to_mine_road(world):
    district, config = world
    options = list_transport_options(district, config, "market", "mine_road", "amlo", 40)
    expected = EXPECTED["options_market_to_mine_road_amlo_40"]
    assert len(options) == len(expected)
    for o, e in zip(options, expected):
        assert (o.mode, o.departure.isoformat(), o.possible) == (e["mode"], e["departure"], e["possible"])
        if not o.possible:
            continue
        assert o.km == pytest.approx(e["km"], abs=0.01)
        assert o.loop_km == pytest.approx(e["loop_km"], abs=0.01)
        assert o.hours == pytest.approx(e["hours"], abs=0.01)
        assert o.arrival.isoformat() == e["arrival"]
        assert o.lead_time_days == e["lead_time_days"]
        assert o.cost_usd == pytest.approx(e["cost_usd"], abs=0.01)
        assert o.reliability == pytest.approx(e["reliability"])
        assert o.in_time is e["in_time"]
