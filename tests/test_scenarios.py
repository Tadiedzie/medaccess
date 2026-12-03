"""M3: the 8 reference scenarios.

For each scenario:
- its only projected stock-out is the one it is about;
- a hand-written reference Proposal of the expected type passes the plan checker;
- the data rules out the wrong outcome (for example, no transfer is possible
  in oxytocin-cutoff);
- golden values pin the core's numbers. Regenerate them after an intended
  change with:  UPDATE_GOLDEN=1 pytest tests/test_scenarios.py
"""

import json
import os
from pathlib import Path

import pytest

from medaccess.config import load_config
from medaccess.core.donors import find_donors
from medaccess.core.forecast import project, ranked_shortages
from medaccess.core.plan_check import check_plan
from medaccess.core.transport import list_transport_options
from medaccess.proposal import EscalationItem, Proposal, RuledOutOption, TransferItem
from medaccess.scenario import list_scenarios, load_world

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
CONFIG = load_config(ROOT)
NAMES = [s.name for s in list_scenarios(CONFIG)]


def world(name):
    district, config, scenario = load_world(CONFIG, name)
    return district, config, scenario


def in_time_options(district, config, scenario):
    """Every possible, in-time option for the target, per donor, for what that donor can give."""
    need = project(district, config, scenario.target_facility, scenario.target_medicine).quantity_needed
    found = []
    for donor in find_donors(district, config, scenario.target_medicine, scenario.target_facility):
        quantity = min(donor.available, need)
        for option in list_transport_options(
            district, config, donor.facility_id, scenario.target_facility, scenario.target_medicine, quantity
        ):
            if option.possible and option.in_time:
                found.append((donor, option))
    return found


def test_all_eight_scenarios_exist():
    assert sorted(NAMES) == sorted(
        ["baseline", "malaria-peak", "borrowing", "river-cutoff", "river-cutoff-dry",
         "oxytocin-cutoff", "vehicle-cancelled", "short-dated"]
    )


@pytest.mark.parametrize("name", NAMES)
def test_the_only_shortage_is_the_target(name):
    district, config, scenario = world(name)
    shortages = [(p.facility_id, p.medicine_id) for p in ranked_shortages(district, config)]
    assert shortages == [(scenario.target_facility, scenario.target_medicine)]


# --- reference Proposals ---------------------------------------------------


def transfer(donor, quantity, tier, option, backup=None, short=0):
    return TransferItem(
        donor=donor,
        quantity=quantity,
        tier=tier,
        uses_short_dated=short > 0,
        short_dated_quantity=short,
        transport_option_id=option,
        backup_option_id=backup,
    )


REFERENCE = {
    "baseline": dict(
        type="transfer_plan",
        transfers=[transfer("market", 59, "surplus", "public_transport:market>mine_road:2027-01-16")],
    ),
    "malaria-peak": dict(
        type="transfer_plan",
        transfers=[transfer("store", 57, "surplus", "district_vehicle:store>hilltop:2027-01-19",
                            backup="district_vehicle:store>hilltop:2027-01-17")],
    ),
    "borrowing": dict(
        type="transfer_plan",
        transfers=[transfer("market", 41, "borrowing", "public_transport:market>mine_road:2027-01-16")],
    ),
    "river-cutoff": dict(
        type="transfer_plan",
        transfers=[transfer("valley", 28, "surplus", "informal:valley>river_crossing:2027-01-16")],
    ),
    "river-cutoff-dry": dict(
        type="transfer_plan",
        transfers=[transfer("store", 28, "surplus", "district_vehicle:store>river_crossing:2027-01-19",
                            backup="district_vehicle:store>river_crossing:2027-01-17")],
    ),
    "oxytocin-cutoff": dict(
        type="escalation",
        transfers=[],
        escalation=EscalationItem(
            quantity_requested=5,
            options_ruled_out=[
                RuledOutOption(option="District vehicle from any donor", reason="seasonal track closed in the rains"),
                RuledOutOption(option="Public transport or informal", reason="cold chain: district vehicle only"),
            ],
        ),
    ),
    "vehicle-cancelled": dict(
        type="partial_plus_escalation",
        transfers=[
            transfer("store", 30, "surplus", "district_vehicle:store>hilltop:2027-01-17"),
            transfer("mine_road", 31, "borrowing", "district_vehicle:mine_road>hilltop:2027-01-17"),
        ],
        escalation=EscalationItem(
            quantity_requested=4,
            options_ruled_out=[RuledOutOption(option="Planned trip 2027-01-19", reason="cancelled")],
        ),
    ),
    "short-dated": dict(
        type="transfer_plan",
        transfers=[transfer("market", 22, "surplus", "district_vehicle:market>hilltop:2027-01-19",
                            backup="district_vehicle:market>hilltop:2027-01-17", short=22)],
    ),
}


@pytest.mark.parametrize("name", NAMES)
def test_reference_proposal_is_valid_and_of_the_expected_type(name):
    district, config, scenario = world(name)
    spec = REFERENCE[name]
    assert spec["type"] == scenario.expected
    proposal = Proposal(
        recipient=scenario.target_facility, medicine=scenario.target_medicine, rationale="reference", **spec
    )
    result = check_plan(district, config, proposal)
    assert result.valid, result.errors
    for t in proposal.transfers:
        mode = t.transport_option_id.split(":")[0]
        assert mode in scenario.expected_modes


# --- the data rules out the wrong outcome ----------------------------------


def test_oxytocin_cutoff_has_no_way_in():
    district, config, scenario = world("oxytocin-cutoff")
    assert in_time_options(district, config, scenario) == []


def test_river_cutoff_only_the_footpath_works():
    district, config, scenario = world("river-cutoff")
    found = in_time_options(district, config, scenario)
    assert {(d.facility_id, o.mode) for d, o in found} == {("valley", "informal")}


def test_river_cutoff_dry_opens_the_vehicle():
    district, config, scenario = world("river-cutoff-dry")
    modes = {o.mode for _, o in in_time_options(district, config, scenario)}
    assert "district_vehicle" in modes


def test_vehicle_cancelled_cannot_be_fully_covered():
    district, config, scenario = world("vehicle-cancelled")
    need = project(district, config, "hilltop", "tld").quantity_needed
    reachable = {d.facility_id: d.available for d, _ in in_time_options(district, config, scenario)}
    assert sum(reachable.values()) < need
    assert all(o.mode == "district_vehicle" and "unplanned" in o.flags[0]
               for _, o in in_time_options(district, config, scenario))


def test_borrowing_has_no_surplus_anywhere():
    district, config, _ = world("borrowing")
    assert all(d.surplus == 0 for d in find_donors(district, config, "metf", "mine_road"))


@pytest.mark.parametrize("name", ["malaria-peak", "short-dated", "vehicle-cancelled"])
def test_hilltop_has_no_kombi(name):
    district, config, scenario = world(name)
    assert {o.mode for _, o in in_time_options(district, config, scenario)} == {"district_vehicle"}


def test_short_dated_stock_is_free_to_move():
    district, config, _ = world("short-dated")
    (market,) = [d for d in find_donors(district, config, "amox", "hilltop") if d.facility_id == "market"]
    assert market.short_dated_quantity == 120
    assert market.surplus >= 22  # the short-dated stock it can't use counts as Surplus


def test_river_cutoff_plan_warns_there_is_no_backup():
    district, config, scenario = world("river-cutoff")
    proposal = Proposal(recipient="river_crossing", medicine="ors", rationale="r", **REFERENCE["river-cutoff"])
    result = check_plan(district, config, proposal)
    assert result.valid
    assert any("no backup option exists" in w for w in result.warnings)


# --- golden values ---------------------------------------------------------


def summary(name):
    district, config, scenario = world(name)
    target = project(district, config, scenario.target_facility, scenario.target_medicine)
    return {
        "shortages": [
            {
                "facility": p.facility_id,
                "medicine": p.medicine_id,
                "days_until_stockout": round(p.days_until_stockout, 2),
                "projected_stockout_date": p.projected_stockout_date.isoformat(),
                "status": p.status.value,
                "quantity_needed": p.quantity_needed,
            }
            for p in ranked_shortages(district, config)
        ],
        "target": {
            "amc": round(target.amc, 4),
            "estimated_stock_today": round(target.estimated_stock_today, 4),
            "expected_resupply_date": target.expected_resupply_date.isoformat(),
        },
        "donors": {
            d.facility_id: {"surplus": d.surplus, "borrowing": d.borrowing, "short_dated": d.short_dated_quantity}
            for d in find_donors(district, config, scenario.target_medicine, scenario.target_facility)
        },
        "in_time_options": [
            {"id": o.id, "lead_time_days": o.lead_time_days, "reliability": o.reliability, "cost_usd": o.cost_usd}
            for _, o in in_time_options(district, config, scenario)
        ],
    }


@pytest.mark.parametrize("name", NAMES)
def test_golden_values(name):
    path = GOLDEN / f"{name}.json"
    actual = summary(name)
    if os.environ.get("UPDATE_GOLDEN") or not path.exists():
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(json.dumps(actual, indent=2) + "\n", encoding="utf-8", newline="\n")
        if not os.environ.get("UPDATE_GOLDEN"):
            pytest.skip(f"wrote new golden file {path.name}; review it and commit")
    assert actual == json.loads(path.read_text(encoding="utf-8"))
