"""M1: the seeded generator and the CSV format."""

from pathlib import Path

from medaccess.config import load_config
from medaccess.generate import generate_baseline
from medaccess.load import FILES, load_district, save_district

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data" / "baseline"
ALL_FILES = [*FILES.values(), "district.toml"]


def test_generator_is_deterministic(tmp_path):
    save_district(generate_baseline(), tmp_path / "a")
    save_district(generate_baseline(), tmp_path / "b")
    for name in ALL_FILES:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name


def test_committed_baseline_matches_generator(tmp_path):
    save_district(generate_baseline(), tmp_path)
    for name in ALL_FILES:
        assert (tmp_path / name).read_bytes() == (BASELINE / name).read_bytes(), (
            f"{name} differs from the generator; run `medaccess generate` and commit"
        )


def test_round_trip_preserves_the_district(tmp_path):
    original = generate_baseline()
    save_district(original, tmp_path)
    loaded = load_district(tmp_path)
    assert loaded.demo_date == original.demo_date
    assert loaded.facilities == original.facilities
    assert loaded.medicines == original.medicines
    assert loaded.readings == original.readings
    assert loaded.consumption == original.consumption
    assert loaded.segments == original.segments
    assert loaded.modes == original.modes
    assert loaded.vehicle_trips == original.vehicle_trips
    assert loaded.deliveries == original.deliveries


def test_demo_district_shape():
    district = load_district(BASELINE)
    assert district.store().id == "store"
    assert {c.id for c in district.clinics()} == {"market", "mine_road", "hilltop", "valley", "river_crossing"}
    assert len(district.medicines) == 10
    assert [m.id for m in district.medicines.values() if m.cold_chain] == ["oxy"]
    # Every facility has a dated reading for every medicine.
    assert len(district.readings) == 6 * 10
    # 6 months of monthly history for every clinic and medicine; none for the store.
    for clinic in district.clinics():
        for medicine_id in district.medicines:
            assert len(district.history(clinic.id, medicine_id)) == 6
    assert not district.history("store", "amlo")
    # River Crossing is on a seasonal track, with a footpath to Valley.
    road_types = {frozenset((s.a, s.b)): s.road_type for s in district.segments}
    assert road_types[frozenset(("store", "river_crossing"))] == "seasonal"
    assert road_types[frozenset(("valley", "river_crossing"))] == "footpath"
    # Every value that isn't from the research is labelled illustrative.
    assert all(m.source == "illustrative" for m in district.medicines.values())


def test_config_loads():
    config = load_config(ROOT)
    assert config.stock_rules.min_months == 4
    assert config.stock_rules.max_months == 7
    assert config.agent.model == "claude-opus-5-5"
