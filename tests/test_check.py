"""The district checker (`medaccess check`, src/medaccess/check.py).

Each test copies Demo District, breaks it the way a spreadsheet program or a
tired person would, and checks that the report names the file, the row and
the column. Row numbers are the ones a spreadsheet shows: row 1 holds the
column names, so the first data row is row 2.
"""

import csv
import io
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from medaccess.check import COLUMNS, FOLDER, META, check_district
from medaccess.cli.main import app
from medaccess.config import load_config
from medaccess.core.forecast import ranked_shortages
from medaccess.core.transport import list_transport_options
from medaccess.load import FILES, load_district

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data" / "baseline"
CONFIG = load_config(ROOT)


@pytest.fixture
def folder(tmp_path):
    """A copy of Demo District that a test may break."""
    target = tmp_path / "district"
    shutil.copytree(BASELINE, target)
    return target


# --- helpers for editing a district folder -------------------------------------


def read(folder, name):
    with open(folder / name, newline="", encoding="utf-8") as fh:
        lines = list(csv.reader(fh))
    return lines[0], lines[1:]


def write(folder, name, header, rows):
    with open(folder / name, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def row_of(folder, name, /, **match):
    """The spreadsheet row number of the one row whose cells match."""
    header, rows = read(folder, name)
    found = [n for n, r in enumerate(rows, start=2) if all(r[header.index(c)] == v for c, v in match.items())]
    assert len(found) == 1, f"{name}: {len(found)} rows match {match}"
    return found[0]


def edit(folder, name, row, /, **cells):
    header, rows = read(folder, name)
    for column, value in cells.items():
        rows[row - 2][header.index(column)] = value
    write(folder, name, header, rows)


def remove(folder, name, /, **match):
    header, rows = read(folder, name)
    kept = [r for r in rows if not all(r[header.index(c)] == v for c, v in match.items())]
    assert len(kept) < len(rows), f"{name}: no row matches {match}"
    write(folder, name, header, kept)


def append(folder, name, *cells):
    header, rows = read(folder, name)
    write(folder, name, header, rows + [list(cells)])


def check(folder):
    return check_district(folder, CONFIG)


def find(report, severity, file, text, row=None, column=None):
    """The one problem of this kind; fails with the whole report if there isn't exactly one."""
    matches = [
        p for p in report.problems
        if p.severity == severity and p.file == file and text in p.message
        and (row is None or p.row == row) and (column is None or p.column == column)
    ]
    listing = "\n".join(f"{p.severity} {p.file} {p.where()}: {p.message}" for p in report.problems)
    assert len(matches) == 1, f"expected one {severity} in {file} containing {text!r}; the report was:\n{listing}"
    return matches[0]


# --- a clean district ------------------------------------------------------------


def test_demo_district_has_no_problems():
    report = check(BASELINE)
    assert report.problems == []
    assert report.ok
    s = report.summary
    assert (s.name, s.clinics, s.medicines, s.readings, s.projected_stockouts) == ("Demo District", 5, 10, 60, 1)


def test_columns_match_the_files_the_app_writes():
    assert set(COLUMNS) == set(FILES)
    for key, name in FILES.items():
        header, _ = read(BASELINE, name)
        assert tuple(header) == COLUMNS[key], name


def test_a_district_built_by_hand_passes_and_runs(tmp_path):
    """A different district (other ids, sizes and dates) typed in from scratch."""
    folder = tmp_path / "north-south"
    folder.mkdir()
    (folder / META).write_text('name = "North-South District"\ndemo_date = 2027-06-10\n', encoding="utf-8")
    write(folder, "facilities.csv", COLUMNS["facilities"], [
        ["depot", "Central Store", "store", "0", ""],
        ["north", "North Clinic", "clinic", "6000", ""],
        ["south", "South Clinic", "clinic", "7500", ""],
    ])
    write(folder, "medicines.csv", COLUMNS["medicines"], [
        ["cotrim", "Cotrimoxazole 480 mg", "tin of 1,000 tablets", "0.6", "V", "false", "false", ""],
        ["insulin", "Insulin (soluble) 100 IU/ml", "10 ml vial", "0.05", "E", "TRUE", "FALSE", ""],
    ])
    write(folder, "stock_readings.csv", COLUMNS["readings"], [
        ["depot", "cotrim", "2027-05-31", "0", "", ""],
        ["depot", "insulin", "2027-05-31", "0", "", ""],
        ["north", "cotrim", "2027-05-31", "20", "", ""],
        ["north", "insulin", "2027-05-31", "200", "", ""],
        ["south", "cotrim", "2027-05-31", "300", "", ""],
        ["south", "insulin", "2027-05-31", "200", "", ""],
    ])
    write(folder, "consumption.csv", COLUMNS["consumption"], [
        [clinic, medicine, month, quantity, "0"]
        for clinic in ("north", "south")
        for medicine in ("cotrim", "insulin")
        for month, quantity in (("2027-03", "31"), ("2027-04", "30"), ("2027-05", "31"))
    ])
    write(folder, "road_segments.csv", COLUMNS["segments"], [
        ["depot", "north", "20", "gravel", "true"],
        ["depot", "south", "15", "tarred", "true"],
    ])
    shutil.copy(BASELINE / "modes.csv", folder / "modes.csv")
    write(folder, "vehicle_trips.csv", COLUMNS["trips"], [["trip-1", "2027-06-14", "0.6", "false"]])
    write(folder, "natpharm_deliveries.csv", COLUMNS["deliveries"], [
        ["north", "2027-07-15"],
        ["south", "2027-07-15"],
    ])

    report = check(folder)
    assert report.problems == []
    assert report.summary.clinics == 2
    assert report.summary.projected_stockouts == 1

    # The domain core runs on it unchanged. North uses 1 tin a day: 20 on 31 May is 10 on
    # 10 June, gone on 20 June. Resupply is expected 29 July, so it needs 1 x (49 + 14) - 10 = 53.
    district = load_district(folder)
    (shortage,) = ranked_shortages(district, CONFIG)
    assert (shortage.facility_id, shortage.medicine_id, shortage.quantity_needed) == ("north", "cotrim", 53)
    options = list_transport_options(district, CONFIG, "south", "north", "cotrim", 53)
    assert any(o.possible and o.in_time for o in options)


# --- single cells ----------------------------------------------------------------

BAD_CELLS = [
    ("facilities.csv", "name", "", "empty"),
    ("facilities.csv", "kind", "Store", "not allowed"),
    ("facilities.csv", "catchment", "9,000", "not a whole number"),
    ("medicines.csv", "ven", "v", "not allowed"),
    ("medicines.csv", "cold_chain", "Y", "not true or false"),
    ("medicines.csv", "seasonal", "", "empty"),
    ("medicines.csv", "weight_kg_per_pack", "0", "more than 0"),
    ("medicines.csv", "weight_kg_per_pack", "0,03", "not a number"),
    ("stock_readings.csv", "facility_id", "market ", "space"),
    ("stock_readings.csv", "as_of", "31/12/2026", "not a date"),
    ("stock_readings.csv", "as_of", "2026-12-31 ", "space"),
    ("stock_readings.csv", "as_of", "", "empty"),
    ("stock_readings.csv", "quantity", "-5", "not a whole number"),
    ("stock_readings.csv", "quantity", "12.5", "not a whole number"),
    ("stock_readings.csv", "quantity", "", "empty"),
    ("stock_readings.csv", "short_dated_quantity", "few", "not a whole number"),
    ("stock_readings.csv", "short_dated_expiry", "Mar-27", "not a date"),
    ("consumption.csv", "month", "Jul-26", "not a month"),
    ("consumption.csv", "month", "2026-13", "not a real calendar month"),
    ("consumption.csv", "quantity", "about 15", "not a whole number"),
    ("consumption.csv", "days_stocked_out", "40", "more than the 31 days"),
    ("consumption.csv", "days_stocked_out", "", "empty"),
    ("road_segments.csv", "distance_km", "0", "more than 0"),
    ("road_segments.csv", "distance_km", "12 km", "not a number"),
    ("road_segments.csv", "road_type", "tar", "not allowed"),
    ("road_segments.csv", "kombi_route", "maybe", "not true or false"),
    ("modes.csv", "motorised", "motor", "not true or false"),
    ("modes.csv", "road_types", "gravel, tarred", "semicolons"),
    ("modes.csv", "speed_kmh", "0", "more than 0"),
    ("modes.csv", "max_load_kg", "-1", "more than 0"),
    ("modes.csv", "max_load_kg", "0", "more than 0"),
    ("modes.csv", "cost_usd_per_km", "-0.5", "0 or more"),
    ("modes.csv", "reliability", "90", "percentage"),
    ("vehicle_trips.csv", "date", "19 Jan 2027", "not a date"),
    ("vehicle_trips.csv", "reliability", "60%", "percentage"),
    ("vehicle_trips.csv", "cancelled", "", "empty"),
    ("natpharm_deliveries.csv", "scheduled_date", "2027-02-30", "not a real calendar date"),
    ("natpharm_deliveries.csv", "scheduled_date", "22/02/2027", "not a date"),
]


@pytest.mark.parametrize("name,column,value,text", BAD_CELLS, ids=[f"{n}:{c}={v!r}" for n, c, v, _ in BAD_CELLS])
def test_a_bad_cell_is_reported_with_its_row_and_column(folder, name, column, value, text):
    edit(folder, name, 2, **{column: value})
    report = check(folder)
    find(report, "error", name, text, row=2, column=column)
    assert not report.ok
    assert report.summary is None


def test_one_bad_cell_gives_one_error(folder):
    """A problem is reported where it is, not again in every file that depends on it."""
    edit(folder, "stock_readings.csv", 2, as_of="31/12/2026")
    assert len(check(folder).errors) == 1


def test_every_problem_is_reported_in_one_go(folder):
    edit(folder, "facilities.csv", row_of(folder, "facilities.csv", id="hilltop"), catchment="4 000")
    edit(folder, "medicines.csv", row_of(folder, "medicines.csv", id="oxy"), cold_chain="cold")
    edit(folder, "stock_readings.csv", 9, quantity="lots")
    edit(folder, "consumption.csv", 30, month="Aug-26")
    edit(folder, "modes.csv", 2, reliability="50%")
    (folder / META).write_text('name = "Demo District"\ndemo_date = "2027-01-15"\n', encoding="utf-8")
    report = check(folder)
    assert len(report.errors) == 6
    assert {p.file for p in report.errors} == {
        META, "facilities.csv", "medicines.csv", "stock_readings.csv", "consumption.csv", "modes.csv",
    }


# --- ids that have to match across files -----------------------------------------


def test_an_unknown_facility_id_suggests_the_close_one(folder):
    row = row_of(folder, "stock_readings.csv", facility_id="mine_road", medicine_id="amlo")
    edit(folder, "stock_readings.csv", row, facility_id="mine-road")
    report = check(folder)
    problem = find(report, "error", "stock_readings.csv", "not an id in facilities.csv", row=row, column="facility_id")
    assert "Did you mean 'mine_road'?" in problem.message
    # ...and Mine Road is now missing that reading.
    find(report, "error", "stock_readings.csv", "mine_road has no stock reading for: amlo")


@pytest.mark.parametrize(
    "name,column",
    [
        ("stock_readings.csv", "medicine_id"),
        ("consumption.csv", "facility_id"),
        ("consumption.csv", "medicine_id"),
        ("road_segments.csv", "a"),
        ("road_segments.csv", "b"),
        ("natpharm_deliveries.csv", "facility_id"),
    ],
)
def test_an_unknown_id_is_an_error(folder, name, column):
    edit(folder, name, 2, **{column: "nowhere"})
    find(check(folder), "error", name, "is not an id in", row=2, column=column)


def test_a_facility_id_must_not_contain_option_id_characters(folder):
    edit(folder, "facilities.csv", row_of(folder, "facilities.csv", id="hilltop"), id="hill:top")
    find(check(folder), "error", "facilities.csv", "contains ':' or '>'", column="id")


@pytest.mark.parametrize(
    "name,cells,text",
    [
        ("facilities.csv", ("market", "Market Clinic Annex", "clinic", "100", ""), "already used in row 3"),
        ("medicines.csv", ("al", "AL again", "pack", "0.03", "V", "false", "true", ""), "already used in row 2"),
        ("stock_readings.csv", ("market", "al", "2026-12-31", "7", "0", ""), "second stock reading for market / al"),
        ("consumption.csv", ("market", "al", "2026-07", "4", "0"), "second row for market / al in 2026-07"),
        ("modes.csv", ("informal", "Bicycle", "false", "gravel", "8", "0.5", "10", "5", "0", "0.6", "false", ""),
         "already used in row 4"),
        ("vehicle_trips.csv", ("trip-2027-01-19", "2027-03-02", "0.6", "false"), "already used in row 2"),
        ("natpharm_deliveries.csv", ("market", "2027-05-24"), "already has a delivery in row 2"),
    ],
)
def test_a_duplicate_is_an_error(folder, name, cells, text):
    append(folder, name, *cells)
    _, rows = read(folder, name)
    find(check(folder), "error", name, text, row=len(rows) + 1)


def test_there_must_be_exactly_one_district_store(folder):
    edit(folder, "facilities.csv", row_of(folder, "facilities.csv", id="market"), kind="store")
    find(check(folder), "error", "facilities.csv", "exactly one facility of kind 'store'", column="kind")


def test_there_must_be_a_clinic(folder):
    header, rows = read(folder, "facilities.csv")
    write(folder, "facilities.csv", header, [r for r in rows if r[header.index("kind")] == "store"])
    find(check(folder), "error", "facilities.csv", "no facility of kind 'clinic'")


# --- stock readings ----------------------------------------------------------------


def test_every_facility_needs_a_reading_for_every_medicine(folder):
    remove(folder, "stock_readings.csv", facility_id="store", medicine_id="oxy")
    remove(folder, "stock_readings.csv", facility_id="valley", medicine_id="tld")
    remove(folder, "stock_readings.csv", facility_id="valley", medicine_id="rhze")
    report = check(folder)
    find(report, "error", "stock_readings.csv", "store has no stock reading for: oxy")
    find(report, "error", "stock_readings.csv", "valley has no stock reading for: tld, rhze")
    assert len(report.errors) == 2


def test_short_dated_stock_is_part_of_the_quantity(folder):
    edit(folder, "stock_readings.csv", 2, quantity="100", short_dated_quantity="150", short_dated_expiry="2027-03-01")
    find(check(folder), "error", "stock_readings.csv", "150 is more than the quantity (100)", row=2)


def test_short_dated_stock_needs_an_expiry_date(folder):
    edit(folder, "stock_readings.csv", 2, short_dated_quantity="50")
    find(check(folder), "error", "stock_readings.csv", "short_dated_quantity is 50", row=2, column="short_dated_expiry")


@pytest.mark.parametrize(
    "cells,text",
    [
        ({"short_dated_expiry": "2027-03-01"}, "short_dated_quantity is 0"),
        ({"short_dated_quantity": "50", "short_dated_expiry": "2026-11-30"}, "before the reading date"),
        ({"short_dated_quantity": "50", "short_dated_expiry": "2027-09-30"}, "more than 90 days after the demo date"),
    ],
)
def test_odd_short_dated_entries_are_warnings(folder, cells, text):
    edit(folder, "stock_readings.csv", 2, **cells)
    report = check(folder)
    find(report, "warning", "stock_readings.csv", text, row=2, column="short_dated_expiry")
    assert report.ok


def test_a_valid_short_dated_entry_is_fine(folder):
    edit(folder, "stock_readings.csv", 2, short_dated_quantity="50", short_dated_expiry="2027-03-01")
    assert check(folder).problems == []


def test_readings_dated_after_the_demo_date_are_one_error(folder):
    (folder / META).write_text('name = "Demo District"\ndemo_date = 2026-12-15\n', encoding="utf-8")
    report = check(folder)
    problem = find(report, "error", "stock_readings.csv", "60 stock reading(s) are dated after the demo date", column="as_of")
    assert "Set demo_date" in problem.message
    assert len(report.errors) == 1


def test_old_readings_are_a_warning_per_facility(folder):
    row = row_of(folder, "stock_readings.csv", facility_id="hilltop", medicine_id="para")
    edit(folder, "stock_readings.csv", row, as_of="2026-10-31")
    report = check(folder)
    find(report, "warning", "stock_readings.csv", "1 stock reading(s) for hilltop are more than 60 days old")
    assert report.ok


# --- consumption history -------------------------------------------------------------


def months(folder, facility, medicine):
    header, rows = read(folder, "consumption.csv")
    return [r[2] for r in rows if (r[0], r[1]) == (facility, medicine)]


def test_demo_history_is_six_months_to_december(folder):
    assert months(folder, "hilltop", "amox") == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]


def test_no_history_means_no_forecast(folder):
    remove(folder, "consumption.csv", facility_id="hilltop", medicine_id="amox")
    report = check(folder)
    problem = find(report, "warning", "consumption.csv", "hilltop has no usable consumption history for: amox")
    assert "never project a stock-out" in problem.message
    assert report.ok


def test_stocked_out_for_the_whole_window_means_no_forecast(folder):
    for month, days in (("2026-10", "31"), ("2026-11", "30"), ("2026-12", "31")):
        row = row_of(folder, "consumption.csv", facility_id="hilltop", medicine_id="amox", month=month)
        edit(folder, "consumption.csv", row, quantity="0", days_stocked_out=days)
    find(check(folder), "warning", "consumption.csv", "hilltop has no usable consumption history for: amox")


def test_a_short_history_is_a_warning(folder):
    remove(folder, "consumption.csv", facility_id="hilltop", medicine_id="al", month="2026-07")  # seasonal: 6 months
    for month in ("2026-07", "2026-08", "2026-09", "2026-10"):
        remove(folder, "consumption.csv", facility_id="hilltop", medicine_id="amox", month=month)
    find(check(folder), "warning", "consumption.csv", "fewer months of history than the AMC uses for: al (5 of 6), amox (2 of 3)")


def test_a_missing_month_is_a_warning(folder):
    remove(folder, "consumption.csv", facility_id="hilltop", medicine_id="amox", month="2026-11")
    find(check(folder), "warning", "consumption.csv", "hilltop has a month missing in the history of: amox")


def test_a_history_that_stops_early_is_a_warning(folder):
    for month in ("2026-11", "2026-12"):
        remove(folder, "consumption.csv", facility_id="hilltop", medicine_id="amox", month=month)
    find(check(folder), "warning", "consumption.csv", "well before its stock reading for: amox (latest 2026-10)")


def test_a_part_month_in_the_history_is_a_warning(folder):
    row = row_of(folder, "stock_readings.csv", facility_id="hilltop", medicine_id="amox")
    edit(folder, "stock_readings.csv", row, as_of="2026-12-20")
    find(check(folder), "warning", "consumption.csv", "which had not ended, for: amox")


def test_months_after_the_reading_are_a_warning(folder):
    row = row_of(folder, "stock_readings.csv", facility_id="hilltop", medicine_id="amox")
    edit(folder, "stock_readings.csv", row, as_of="2026-11-30")
    find(check(folder), "warning", "consumption.csv", "1 row(s) are for months after the stock reading", column="month")


def test_consumption_rows_for_the_store_are_a_warning(folder):
    append(folder, "consumption.csv", "store", "amox", "2026-12", "5", "0")
    find(check(folder), "warning", "consumption.csv", "The store does not consume stock")


# --- roads, modes, trips, deliveries ---------------------------------------------------


def test_a_segment_must_join_two_facilities(folder):
    edit(folder, "road_segments.csv", 2, b="store")
    find(check(folder), "error", "road_segments.csv", "to itself", row=2, column="b")


def test_a_clinic_with_no_road_to_the_store_is_a_warning(folder):
    remove(folder, "road_segments.csv", a="store", b="hilltop")
    find(check(folder), "warning", "road_segments.csv", "joins these clinics to the District store: hilltop")


def test_a_repeated_segment_is_a_warning(folder):
    append(folder, "road_segments.csv", "market", "store", "15", "tarred", "true")
    find(check(folder), "warning", "road_segments.csv", "already a tarred segment between market and store in row 2")


def test_a_kombi_route_the_kombi_mode_cannot_use_is_a_warning(folder):
    row = row_of(folder, "road_segments.csv", a="valley", b="river_crossing")
    edit(folder, "road_segments.csv", row, kombi_route="true")
    find(check(folder), "warning", "road_segments.csv", "can't use footpath roads", row=row, column="kombi_route")


def test_an_unknown_mode_is_a_warning(folder):
    append(folder, "modes.csv", "boat", "Ferry boat", "true", "seasonal", "10", "1", "50", "2", "0", "0.7", "false", "")
    find(check(folder), "warning", "modes.csv", "'boat' is not a mode the app knows", row=5, column="id")


def test_a_missing_mode_is_a_warning(folder):
    remove(folder, "modes.csv", id="informal")
    find(check(folder), "warning", "modes.csv", "no row for: informal")


def test_no_cold_chain_transport_is_a_warning(folder):
    edit(folder, "modes.csv", row_of(folder, "modes.csv", id="district_vehicle"), cold_chain_capable="false")
    find(check(folder), "warning", "modes.csv", "no mode can carry cold-chain medicines (oxy)")


def test_two_trips_on_one_day_are_a_warning(folder):
    edit(folder, "vehicle_trips.csv", 3, date="2027-01-19")
    find(check(folder), "warning", "vehicle_trips.csv", "already a trip on 2027-01-19 in row 2", row=3)


def test_a_trip_on_the_unplanned_trip_day_is_a_warning(folder):
    edit(folder, "vehicle_trips.csv", 2, date="2027-01-17")  # the demo date is 15 January
    find(check(folder), "warning", "vehicle_trips.csv", "also offers an unplanned trip", row=2, column="date")


def test_no_coming_trips_is_a_warning(folder):
    for row, day in ((2, "2026-12-08"), (3, "2026-12-22"), (4, "2027-01-05")):
        edit(folder, "vehicle_trips.csv", row, date=day)
    find(check(folder), "warning", "vehicle_trips.csv", "no trip is planned after the demo date")


def test_no_trips_at_all_is_fine(folder):
    write(folder, "vehicle_trips.csv", COLUMNS["trips"], [])
    assert check(folder).problems == []


def test_a_clinic_with_no_delivery_is_a_warning(folder):
    remove(folder, "natpharm_deliveries.csv", facility_id="valley")
    problem = find(check(folder), "warning", "natpharm_deliveries.csv", "no scheduled delivery: valley")
    assert "never project a stock-out" in problem.message


def test_a_delivery_date_in_the_past_is_a_warning(folder):
    edit(folder, "natpharm_deliveries.csv", 2, scheduled_date="2027-01-04")
    problem = find(check(folder), "warning", "natpharm_deliveries.csv", "before the demo date", row=2)
    assert "by 2027-01-18" in problem.message  # the 14-day delay allowance from config.toml


def test_a_delivery_for_the_store_is_a_warning(folder):
    append(folder, "natpharm_deliveries.csv", "store", "2027-02-22")
    find(check(folder), "warning", "natpharm_deliveries.csv", "for the District store")


# --- district.toml -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,column,message",
    [
        ('name = "Demo District"\ndemo_date = "2027-01-15"\n', "demo_date", "inside quotes"),
        ('name = "Demo District"\ndemo_date = 2027-01-15T08:00:00\n', "demo_date", "without a time"),
        ('name = "Demo District"\n', "demo_date", "line is missing"),
        ("demo_date = 2027-01-15\n", "name", "needs a name"),
        ("name = Demo District\ndemo_date = 2027-01-15\n", None, "can't be read"),
        ("﻿name = \"Demo District\"\ndemo_date = 2027-01-15\n", None, "byte-order mark"),
    ],
    ids=["quoted-date", "date-with-time", "no-date", "no-name", "not-toml", "byte-order-mark"],
)
def test_district_toml_problems(folder, text, column, message):
    (folder / META).write_text(text, encoding="utf-8")
    report = check(folder)
    find(report, "error", META, message, column=column)
    assert not report.ok


def test_an_extra_line_in_district_toml_is_a_warning(folder):
    (folder / META).write_text('name = "Demo District"\ndemo_date = 2027-01-15\nprovince = "X"\n', encoding="utf-8")
    report = check(folder)
    find(report, "warning", META, "does not use this line", column="province")
    assert report.ok


# --- the shape of the files ---------------------------------------------------------------


def test_a_missing_folder(tmp_path):
    report = check(tmp_path / "nowhere")
    find(report, "error", FOLDER, "there is no folder")


def test_a_missing_file_is_named_and_the_rest_is_still_checked(folder):
    (folder / "vehicle_trips.csv").unlink()
    edit(folder, "modes.csv", 2, speed_kmh="fast")
    report = check(folder)
    find(report, "error", "vehicle_trips.csv", "the file is missing")
    find(report, "error", "modes.csv", "not a number", row=2)


def test_an_empty_file(folder):
    (folder / "medicines.csv").write_text("", encoding="utf-8")
    problem = find(check(folder), "error", "medicines.csv", "the file is empty")
    assert "weight_kg_per_pack" in problem.message  # it lists the column names to add


def test_only_column_names_means_every_reading_is_missing(folder):
    write(folder, "stock_readings.csv", COLUMNS["readings"], [])
    report = check(folder)
    assert len([p for p in report.errors if "has no stock reading for" in p.message]) == 6


def test_semicolon_separated_columns(folder):
    path = folder / "facilities.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(",", ";"), encoding="utf-8")
    report = check(folder)
    find(report, "error", "facilities.csv", "separated by semicolons", row=1)
    assert len(report.errors) == 1  # the other files aren't blamed for ids they can't look up


def test_a_file_that_is_not_utf8(folder):
    path = folder / "facilities.csv"
    path.write_bytes(path.read_bytes().replace(b"Market Clinic", "Clínica Market".encode("cp1252")))
    find(check(folder), "error", "facilities.csv", "not saved as UTF-8")


def test_a_miswritten_column_name_is_reported_and_its_cells_still_checked(folder):
    header, rows = read(folder, "stock_readings.csv")
    header[header.index("facility_id")] = "Facility_ID "
    rows[0][3] = "many"
    write(folder, "stock_readings.csv", header, rows)
    report = check(folder)
    find(report, "error", "stock_readings.csv", "must be exactly 'facility_id'", row=1, column="facility_id")
    find(report, "error", "stock_readings.csv", "not a whole number", row=2, column="quantity")
    assert len(report.errors) == 2


def test_a_missing_column_is_one_error(folder):
    header, rows = read(folder, "stock_readings.csv")
    drop = header.index("short_dated_expiry")
    write(folder, "stock_readings.csv", header[:drop], [r[:drop] for r in rows])
    report = check(folder)
    find(report, "error", "stock_readings.csv", "the column is missing", row=1, column="short_dated_expiry")
    assert len(report.errors) == 1


def test_an_extra_column_is_a_warning(folder):
    header, rows = read(folder, "facilities.csv")
    write(folder, "facilities.csv", header + ["phone"], [r + ["none"] for r in rows])
    report = check(folder)
    find(report, "warning", "facilities.csv", "does not use this column", row=1, column="phone")
    assert report.ok and report.summary is not None


def test_a_blank_row_is_an_error(folder):
    with open(folder / "facilities.csv", "a", encoding="utf-8", newline="") as fh:
        fh.write(",,,,\n")
    find(check(folder), "error", "facilities.csv", "the row is blank", row=8)


def test_an_unquoted_comma_in_a_name_is_an_error(folder):
    path = folder / "facilities.csv"
    path.write_text(
        path.read_text(encoding="utf-8").replace("market,Market Clinic,", "market,Market Clinic, town,"), encoding="utf-8"
    )
    problem = find(check(folder), "error", "facilities.csv", "the row has 6 cells but row 1 has 5", row=3)
    assert "double quotes" in problem.message


def test_empty_lines_and_padding_columns_are_fine(folder):
    """Spreadsheet programs leave empty lines at the end and pad rows with empty cells."""
    for name in FILES.values():
        path = folder / name
        lines = path.read_text(encoding="utf-8").splitlines()
        path.write_text("\n".join(line + ",," for line in lines) + "\n\n\n", encoding="utf-8")
    report = check(folder)
    assert report.problems == []
    assert report.summary.projected_stockouts == 1


def test_a_byte_order_mark_from_a_spreadsheet_program_is_fine(folder):
    """Excel's "CSV UTF-8" starts each file with a byte-order mark; the app reads it too."""
    for name in FILES.values():
        path = folder / name
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    report = check(folder)
    assert report.problems == []
    assert load_district(folder).readings == load_district(BASELINE).readings


# --- what "no errors" promises ---------------------------------------------------------------


def test_warnings_do_not_stop_the_app(folder):
    remove(folder, "natpharm_deliveries.csv", facility_id="valley")
    remove(folder, "modes.csv", id="informal")
    report = check(folder)
    assert len(report.warnings) == 2 and not report.errors
    assert report.ok
    assert report.summary is not None
    assert ranked_shortages(load_district(folder), CONFIG)  # the app runs on it


def test_problems_come_out_in_file_order_then_row_order(folder):
    edit(folder, "natpharm_deliveries.csv", 2, scheduled_date="soon")
    edit(folder, "stock_readings.csv", 40, quantity="x")
    edit(folder, "stock_readings.csv", 5, quantity="x")
    edit(folder, "facilities.csv", 4, catchment="x")
    report = check(folder)
    assert [(p.file, p.row) for p in report.problems] == [
        ("facilities.csv", 4), ("stock_readings.csv", 5), ("stock_readings.csv", 40), ("natpharm_deliveries.csv", 2),
    ]


# --- the command -------------------------------------------------------------------------------


def test_cli_check_passes_on_demo_district(monkeypatch):
    monkeypatch.chdir(ROOT)
    result = CliRunner().invoke(app, ["check"])
    assert result.exit_code == 0, result.output
    assert "No problems found." in result.output
    assert "Demo District" in result.output


def test_cli_check_fails_on_a_broken_folder(monkeypatch, folder):
    monkeypatch.chdir(ROOT)
    edit(folder, "stock_readings.csv", 2, as_of="31/12/2026")
    remove(folder, "natpharm_deliveries.csv", facility_id="valley")
    result = CliRunner().invoke(app, ["check", str(folder)])
    assert result.exit_code == 1
    output = " ".join(result.output.split())
    assert "stock_readings.csv" in output and "row 2, as_of" in output
    assert "1 error and 1 warning" in output


def test_cli_check_says_how_to_use_another_folder(monkeypatch, folder):
    monkeypatch.chdir(ROOT)
    result = CliRunner().invoke(app, ["check", str(folder)])
    assert result.exit_code == 0, result.output
    assert "baseline_dir" in " ".join(result.output.split())


# --- the guide ----------------------------------------------------------------------------------


def test_the_guide_describes_every_file_and_column():
    guide = (ROOT / "docs" / "your-district.md").read_text(encoding="utf-8")
    assert f"`{META}`" in guide
    for key, name in FILES.items():
        section = guide.split(f"### `{name}`")[1].split("\n## ")[0].split("\n### ")[0]
        for column in COLUMNS[key]:
            assert f"| `{column}` |" in section, f"{name}: the guide has no row for the column {column}"


def test_the_readme_points_to_the_guide():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "(docs/your-district.md)" in readme
