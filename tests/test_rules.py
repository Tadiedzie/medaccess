"""Rule-level tests for transport constraints and the plan checker (docs/rules.md §4-5)."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from medaccess.config import load_config
from medaccess.core.plan_check import check_plan
from medaccess.core.transport import list_transport_options
from medaccess.load import load_district
from medaccess.proposal import EscalationItem, Proposal, RuledOutOption, TransferItem

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def world():
    return load_district(ROOT / "data" / "baseline"), load_config(ROOT)


def by_mode(options, mode):
    return [o for o in options if o.mode == mode]


# --- transport -------------------------------------------------------------


def test_rains_close_the_seasonal_track_to_vehicles(world):
    district, config = world
    options = list_transport_options(district, config, "store", "river_crossing", "ors", 10)
    for option in by_mode(options, "district_vehicle"):
        assert not option.possible
        assert "seasonal track closed in the rains" in option.reason


def test_dry_season_opens_the_seasonal_track(world):
    district, config = world
    dry = replace(district, demo_date=date(2027, 6, 15))
    options = list_transport_options(dry, config, "store", "river_crossing", "ors", 10)
    assert any(o.possible for o in by_mode(options, "district_vehicle"))


def test_footpath_is_informal_only_and_within_the_limit(world):
    district, config = world
    options = list_transport_options(district, config, "valley", "river_crossing", "ors", 10)
    (informal,) = by_mode(options, "informal")
    assert informal.possible
    assert informal.route == ("valley", "river_crossing")
    assert informal.km == 8
    (public,) = by_mode(options, "public_transport")
    assert not public.possible  # kombis don't use footpaths or seasonal tracks


def test_cold_chain_rules_out_everything_but_the_vehicle(world):
    district, config = world
    options = list_transport_options(district, config, "market", "mine_road", "oxy", 5)
    for option in options:
        if option.mode != "district_vehicle":
            assert not option.possible
            assert option.reason.startswith("cold chain")
    assert any(o.possible for o in by_mode(options, "district_vehicle"))


def test_capacity_limits_public_transport(world):
    district, config = world
    # 59 packs of paracetamol at 0.7 kg = 41.3 kg, over the 20 kg limit.
    (public,) = by_mode(list_transport_options(district, config, "market", "mine_road", "para", 59), "public_transport")
    assert not public.possible
    assert public.reason.startswith("over capacity")


def test_option_ids_are_stable(world):
    district, config = world
    ids = [o.id for o in list_transport_options(district, config, "market", "mine_road", "amlo", 59)]
    assert "public_transport:market>mine_road:2027-01-16" in ids
    assert "district_vehicle:market>mine_road:2027-01-19" in ids


# --- plan checker ----------------------------------------------------------

GOOD = TransferItem(
    donor="market",
    quantity=59,
    tier="surplus",
    uses_short_dated=False,
    transport_option_id="public_transport:market>mine_road:2027-01-16",
)


def proposal(**changes) -> Proposal:
    base = dict(type="transfer_plan", recipient="mine_road", medicine="amlo", transfers=[GOOD], rationale="test")
    base.update(changes)
    return Proposal(**base)


def test_baseline_plan_is_valid(world):
    district, config = world
    result = check_plan(district, config, proposal())
    assert result.valid, result.errors
    assert result.quantity_needed == 59
    assert result.shortfall == 0


def test_wrong_tier_is_rejected(world):
    district, config = world
    result = check_plan(district, config, proposal(transfers=[GOOD.model_copy(update={"tier": "borrowing"})]))
    assert not result.valid
    assert any("should be marked 'surplus'" in e for e in result.errors)


def test_taking_more_than_surplus_must_be_borrowing(world):
    district, config = world
    item = GOOD.model_copy(update={"quantity": 120, "transport_option_id": "district_vehicle:market>mine_road:2027-01-19",
                                   "backup_option_id": "public_transport:market>mine_road:2027-01-16"})
    result = check_plan(district, config, proposal(transfers=[item]))
    assert any("should be marked 'borrowing'" in e for e in result.errors)


def test_unreliable_option_needs_a_backup(world):
    district, config = world
    item = GOOD.model_copy(update={"transport_option_id": "district_vehicle:market>mine_road:2027-01-19"})
    result = check_plan(district, config, proposal(transfers=[item]))
    assert any("name a backup" in e for e in result.errors)
    with_backup = item.model_copy(update={"backup_option_id": "public_transport:market>mine_road:2027-01-16"})
    assert check_plan(district, config, proposal(transfers=[with_backup])).valid


def test_late_option_is_rejected(world):
    district, config = world
    item = GOOD.model_copy(update={"transport_option_id": "district_vehicle:market>mine_road:2027-02-02",
                                   "backup_option_id": "public_transport:market>mine_road:2027-01-16"})
    result = check_plan(district, config, proposal(transfers=[item]))
    assert any("not in time" in e for e in result.errors)


def test_unknown_option_is_rejected(world):
    district, config = world
    item = GOOD.model_copy(update={"transport_option_id": "teleport:market>mine_road:2027-01-16"})
    assert not check_plan(district, config, proposal(transfers=[item])).valid


def test_partial_cover_must_escalate_the_rest(world):
    district, config = world
    item = GOOD.model_copy(update={"quantity": 30})
    assert not check_plan(district, config, proposal(transfers=[item])).valid
    partial = proposal(
        type="partial_plus_escalation",
        transfers=[item],
        escalation=EscalationItem(quantity_requested=29, options_ruled_out=[]),
    )
    result = check_plan(district, config, partial)
    assert result.valid, result.errors
    assert result.shortfall == 29


def test_escalation_must_explain_what_was_ruled_out(world):
    district, config = world
    bare = proposal(type="escalation", transfers=[], escalation=EscalationItem(quantity_requested=59, options_ruled_out=[]))
    assert not check_plan(district, config, bare).valid
    explained = proposal(
        type="escalation",
        transfers=[],
        escalation=EscalationItem(
            quantity_requested=59,
            options_ruled_out=[RuledOutOption(option="Market Clinic", reason="example")],
        ),
    )
    assert check_plan(district, config, explained).valid


def test_reservations_reduce_what_a_donor_can_give(world):
    from medaccess.model import Reservation

    district, config = world
    district.reservations.append(Reservation("market", "amlo", 80))
    result = check_plan(district, config, proposal())
    assert not result.valid  # 90 Surplus - 80 reserved = 10 left, so 59 must be borrowing
    assert any("should be marked 'borrowing'" in e for e in result.errors)
