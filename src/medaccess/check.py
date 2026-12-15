"""Check a district folder before the app reads it (`medaccess check`).

A district is a folder of spreadsheet files (CSV) plus `district.toml`; see
`docs/your-district.md`. The loader (`load.py`) stops at the first cell it
can't read. This checker reads the same files and reports every problem it
finds, with the file, the spreadsheet row and the column, in plain words.

It sits beside the domain core and changes no rule. It only reads the data
and says what the rules in `docs/rules.md` would make of it.

- An **error** is something the app would crash on or get wrong.
- A **warning** is something the app accepts but ignores, or that makes its
  forecast weaker. A district with only warnings can be run.
"""

from __future__ import annotations

import calendar
import csv
import difflib
import io
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Literal

from .config import Config
from .core.forecast import ranked_shortages
from .load import FILES, load_district

Severity = Literal["error", "warning"]

META = "district.toml"
FOLDER = ""  # the `file` of a problem that is about the folder as a whole

# The exact column names of each file, in the order `save_district` writes them.
COLUMNS: dict[str, tuple[str, ...]] = {
    "facilities": ("id", "name", "kind", "catchment", "source"),
    "medicines": (
        "id", "name", "pack_description", "weight_kg_per_pack", "ven", "cold_chain", "seasonal", "source",
    ),
    "readings": (
        "facility_id", "medicine_id", "as_of", "quantity", "short_dated_quantity", "short_dated_expiry",
    ),
    "consumption": ("facility_id", "medicine_id", "month", "quantity", "days_stocked_out"),
    "segments": ("a", "b", "distance_km", "road_type", "kombi_route"),
    "modes": (
        "id", "name", "motorised", "road_types", "speed_kmh", "wait_hours_per_leg", "max_load_kg",
        "cost_usd_fixed", "cost_usd_per_km", "reliability", "cold_chain_capable", "source",
    ),
    "trips": ("id", "date", "reliability", "cancelled"),
    "deliveries": ("facility_id", "scheduled_date"),
}

FACILITY_KINDS = ("store", "clinic")
VEN_CLASSES = ("V", "E", "N")
ROAD_TYPES = ("tarred", "gravel", "seasonal", "footpath")
# The transport rules know these three mode ids and no others (docs/rules.md §4).
KNOWN_MODES = ("district_vehicle", "public_transport", "informal")
TRUE_WORDS = {"true", "yes", "1"}
FALSE_WORDS = {"false", "no", "0"}

# A stock reading older than this on the demo date gets a warning.
STALE_READING_DAYS = 60

_FILE_ORDER = [FOLDER, META, *FILES.values()]

_DATE_HELP = (
    "Write dates as YEAR-MONTH-DAY, like 2026-12-31. Spreadsheet programs often change dates "
    "when they save; format the column as Text first."
)
_MONTH_HELP = (
    "Write months as YEAR-MONTH, like 2026-07. Spreadsheet programs often change this to "
    "'Jul-26'; format the column as Text first."
)


@dataclass(frozen=True)
class Problem:
    severity: Severity
    file: str  # "" when the problem is about the folder as a whole
    row: int | None  # the row number a spreadsheet shows (the column names are row 1)
    column: str | None
    message: str

    def where(self) -> str:
        parts = []
        if self.row is not None:
            parts.append(f"row {self.row}")
        if self.column:
            parts.append(self.column)
        return ", ".join(parts)


@dataclass(frozen=True)
class Summary:
    """What the app sees once the folder loads."""

    name: str
    demo_date: date
    clinics: int
    medicines: int
    readings: int
    projected_stockouts: int


@dataclass
class Report:
    folder: Path
    problems: list[Problem] = field(default_factory=list)
    summary: Summary | None = None  # set only when there are no errors

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.severity == "error"]

    @property
    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if p.severity == "warning"]

    @property
    def ok(self) -> bool:
        """True when the app can run on this folder (there may still be warnings)."""
        return not self.errors

    def add(self, severity: Severity, file: str, row: int | None, column: str | None, message: str) -> None:
        self.problems.append(Problem(severity, file, row, column, message))


# --- reading a sheet ---------------------------------------------------------


@dataclass(frozen=True)
class _Row:
    number: int
    cells: dict[str, str]


class _Sheet:
    """One CSV file: its rows, and cell readers that record what is wrong."""

    def __init__(self, report: Report, file: str, columns: set[str], rows: list[_Row]) -> None:
        self.report = report
        self.file = file
        self.columns = columns
        self.rows = rows

    def has(self, *columns: str) -> bool:
        return all(c in self.columns for c in columns)

    def error(self, row: _Row | None, column: str | None, message: str) -> None:
        self.report.add("error", self.file, row.number if row else None, column, message)

    def warning(self, row: _Row | None, column: str | None, message: str) -> None:
        self.report.add("warning", self.file, row.number if row else None, column, message)

    def blank(self, row: _Row, column: str) -> bool:
        """True when the cell is empty (or its column is missing, which is reported once per file)."""
        return row.cells.get(column, "") == ""

    def _exact(self, row: _Row, column: str, empty: str) -> str | None:
        """The cell's text, which must be filled in and have no spaces around it."""
        value = row.cells.get(column)
        if value is None:
            return None
        if value == "":
            self.error(row, column, empty)
            return None
        clean = value.strip()
        if not clean:
            self.error(row, column, "the cell holds only spaces. Clear it or fill it in.")
            return None
        if clean != value:
            self.error(row, column, f"{value!r} has a space before or after it. Remove the space.")
        return clean

    def text(self, row: _Row, column: str) -> str | None:
        return self._exact(row, column, "the cell is empty.")

    def ident(self, row: _Row, column: str) -> str | None:
        return self._exact(row, column, "the cell is empty. Every row needs an id here.")

    def choice(self, row: _Row, column: str, allowed: tuple[str, ...]) -> str | None:
        quoted = [f"'{a}'" for a in allowed]
        options = f"{', '.join(quoted[:-1])} or {quoted[-1]}"
        value = self._exact(row, column, f"the cell is empty. Write {options}.")
        if value is None:
            return None
        if value not in allowed:
            self.error(row, column, f"{value!r} is not allowed here. Write {options}, exactly like that.")
            return None
        return value

    def whole(self, row: _Row, column: str, *, blank_is: int | None = None) -> int | None:
        value = row.cells.get(column)
        if value is None:
            return None
        if value == "" and blank_is is not None:
            return blank_is
        if not value.strip():
            self.error(row, column, "the cell is empty. Write a whole number (0 if there is none).")
            return None
        if not re.fullmatch(r"\d+", value.strip()):
            self.error(
                row, column,
                f"{value!r} is not a whole number. Write digits only, like 1200: "
                "no commas, spaces, decimals or minus sign.",
            )
            return None
        return int(value)

    def number(
        self,
        row: _Row,
        column: str,
        *,
        more_than: float | None = None,
        at_least: float | None = None,
        at_most: float | None = None,
    ) -> float | None:
        value = row.cells.get(column)
        if value is None:
            return None
        if not value.strip():
            self.error(row, column, "the cell is empty. Write a number.")
            return None
        if not re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
            self.error(
                row, column,
                f"{value!r} is not a number. Write it like 0.35: digits with a full stop for decimals, "
                "and no units or commas.",
            )
            return None
        number = float(value)
        if more_than is not None and not number > more_than:
            self.error(row, column, f"{value.strip()} is too low. It must be more than {more_than:g}.")
            return None
        if at_least is not None and number < at_least:
            self.error(row, column, f"{value.strip()} is too low. It must be {at_least:g} or more.")
            return None
        if at_most is not None and number > at_most:
            self.error(row, column, f"{value.strip()} is too high. It must be {at_most:g} or less.")
            return None
        return number

    def share(self, row: _Row, column: str) -> float | None:
        """A reliability: a share between 0 and 1, not a percentage."""
        value = row.cells.get(column, "").strip()
        if re.fullmatch(r"\d+(\.\d+)?%?", value) and (value.endswith("%") or float(value.rstrip("%")) > 1):
            self.error(
                row, column,
                f"{value!r} looks like a percentage. Write reliability as a share between 0 and 1: "
                "0.9 for 90%.",
            )
            return None
        return self.number(row, column, at_least=0, at_most=1)

    def flag(self, row: _Row, column: str) -> bool | None:
        value = row.cells.get(column)
        if value is None:
            return None
        word = value.strip().lower()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
        if not word:
            self.error(row, column, "the cell is empty. Write true or false.")
        else:
            self.error(row, column, f"{value!r} is not true or false. The app would read it as false.")
        return None

    def day(self, row: _Row, column: str) -> date | None:
        value = self._exact(row, column, f"the cell is empty. {_DATE_HELP}")
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            self.error(row, column, f"{value!r} is not a date the app can read. {_DATE_HELP}")
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            self.error(row, column, f"{value!r} is not a real calendar date.")
            return None

    def month(self, row: _Row, column: str) -> date | None:
        """A month as YEAR-MONTH (a full date is read as its month, as the loader does)."""
        value = self._exact(row, column, f"the cell is empty. {_MONTH_HELP}")
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", value):
            self.error(row, column, f"{value!r} is not a month the app can read. {_MONTH_HELP}")
            return None
        try:
            return date.fromisoformat(value if len(value) == 10 else value + "-01").replace(day=1)
        except ValueError:
            self.error(row, column, f"{value!r} is not a real calendar month.")
            return None


def _read_sheet(folder: Path, key: str, report: Report) -> _Sheet | None:
    """Read one CSV file. Returns None when the file can't be read as a table at all."""
    name = FILES[key]
    expected = COLUMNS[key]
    path = folder / name

    def error(row: int | None, column: str | None, message: str) -> None:
        report.add("error", name, row, column, message)

    if not path.is_file():
        error(None, None, "the file is missing. Save the sheet as a CSV file with exactly this name.")
        return None
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        error(None, None, "the file is not saved as UTF-8. When you save, choose the file type 'CSV UTF-8'.")
        return None
    try:
        lines = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        error(None, None, f"the file can't be read as CSV ({exc}).")
        return None
    if not lines or not any(cell.strip() for cell in lines[0]):
        error(None, None, f"the file is empty. Row 1 must hold the column names: {', '.join(expected)}.")
        return None

    header = lines[0]
    if len(header) == 1:
        for separator, word in ((";", "semicolons"), ("\t", "tabs")):
            if separator in header[0]:
                error(1, None, f"the columns are separated by {word}, not commas. Save it as a comma-separated CSV.")
                return None

    positions: dict[str, int] = {}
    unnamed: list[int] = []
    for position, raw in enumerate(header):
        clean = raw.strip()
        if not clean:
            unnamed.append(position)
            continue
        column = clean.lower() if clean.lower() in expected else clean
        if column in expected and raw != column:
            error(1, column, f"the column name is written {raw!r}. It must be exactly {column!r}: lower case, no spaces.")
        elif column not in expected:
            report.add("warning", name, 1, column, "the app does not use this column. It is ignored.")
        if column in positions:
            error(1, column, "the column appears twice. Keep one.")
            continue
        positions[column] = position
    for column in expected:
        if column not in positions:
            error(1, column, "the column is missing. Add it, even if some of its cells stay empty.")

    rows: list[_Row] = []
    stray_cells = False
    for number, cells in enumerate(lines[1:], start=2):
        if not cells:
            continue  # a completely empty line; the app skips these too
        if not any(cell.strip() for cell in cells):
            error(number, None, "the row is blank. Delete it.")
            continue
        extra = cells[len(header):]
        if len(cells) < len(header) or any(cell.strip() for cell in extra):
            error(
                number, None,
                f"the row has {len(cells)} cells but row 1 has {len(header)} column names. "
                "A name with a comma in it must be inside double quotes.",
            )
            continue
        stray_cells = stray_cells or any(cells[p].strip() for p in unnamed)
        rows.append(_Row(number, {column: cells[p] for column, p in positions.items()}))
    if stray_cells:
        report.add("warning", name, 1, None, "some cells sit under a column with no name. They are ignored.")
    return _Sheet(report, name, set(positions), rows)


# --- helpers -------------------------------------------------------------------


def _listing(items: Iterable[str], limit: int = 6) -> str:
    items = list(items)
    if len(items) <= limit:
        return ", ".join(items)
    return f"{', '.join(items[:limit])} and {len(items) - limit} more"


def _row_listing(rows: list[_Row]) -> str:
    return ("row " if len(rows) == 1 else "rows ") + _listing(str(r.number) for r in rows)


def _ref(sheet: _Sheet, row: _Row, column: str, known: dict | None, file: str) -> str | None:
    """An id that must exist in another file. None when it is missing or unknown."""
    value = sheet.ident(row, column)
    if value is None or known is None:
        return value
    if value not in known:
        close = difflib.get_close_matches(value, list(known), n=1)
        hint = f" Did you mean {close[0]!r}?" if close else ""
        sheet.error(row, column, f"{value!r} is not an id in {file}.{hint}")
        return None
    return value


def _month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def _month_label(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _days_in_month(index: int) -> int:
    return calendar.monthrange(index // 12, index % 12 + 1)[1]


# --- district.toml ---------------------------------------------------------------


def _check_meta(folder: Path, report: Report) -> date | None:
    """Check district.toml. Returns the demo date when it is usable."""

    def error(column: str | None, message: str) -> None:
        report.add("error", META, None, column, message)

    path = folder / META
    if not path.is_file():
        error(None, 'the file is missing. It holds two lines: name = "..." and demo_date = 2027-01-15.')
        return None
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        error(None, "the file starts with a byte-order mark the app can't read. Save it as plain UTF-8 (without BOM).")
        return None
    try:
        meta = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        error(None, f"the file can't be read ({exc}). It holds two lines: name = \"...\" and demo_date = 2027-01-15.")
        return None

    for key in meta:
        if key not in ("name", "demo_date"):
            report.add("warning", META, None, key, "the app does not use this line. It is ignored.")

    name = meta.get("name")
    if not isinstance(name, str) or not name.strip():
        error("name", 'the district needs a name in double quotes, like name = "My District".')

    demo_date = meta.get("demo_date")
    if demo_date is None:
        error("demo_date", "the line is missing. Add demo_date = YEAR-MONTH-DAY: the day the app treats as today.")
        return None
    if isinstance(demo_date, str):
        error("demo_date", f"the date is inside quotes. Write it without quotes: demo_date = {demo_date}")
        return None
    if isinstance(demo_date, datetime) or not isinstance(demo_date, date):
        error("demo_date", "this must be a plain date without a time, like demo_date = 2027-01-15.")
        return None
    return demo_date


# --- one check per file ----------------------------------------------------------


def _check_facilities(sheet: _Sheet | None) -> dict[str, str] | None:
    """Returns facility id -> kind, or None when the ids can't be trusted."""
    if sheet is None:
        return None
    kinds: dict[str, str] = {}
    seen: dict[str, int] = {}
    for row in sheet.rows:
        facility_id = sheet.ident(row, "id")
        if facility_id is not None:
            if ":" in facility_id or ">" in facility_id:
                sheet.error(
                    row, "id",
                    f"{facility_id!r} contains ':' or '>'. The app uses those inside transport option ids. "
                    "Use letters, digits and underscores.",
                )
            if facility_id in seen:
                sheet.error(row, "id", f"{facility_id!r} is already used in row {seen[facility_id]}. Every facility needs its own id.")
            else:
                seen[facility_id] = row.number
        sheet.text(row, "name")
        kind = sheet.choice(row, "kind", FACILITY_KINDS)
        sheet.whole(row, "catchment")
        if facility_id is not None:
            kinds.setdefault(facility_id, kind or "")
    if not sheet.has("id", "kind"):
        return None
    stores = [f for f, kind in kinds.items() if kind == "store"]
    if len(stores) != 1:
        sheet.error(
            None, "kind",
            f"there must be exactly one facility of kind 'store' (the District store). Found {len(stores)}.",
        )
    if not any(kind == "clinic" for kind in kinds.values()):
        sheet.error(None, "kind", "there is no facility of kind 'clinic'. The app forecasts stock for clinics.")
    return kinds


def _check_medicines(sheet: _Sheet | None) -> dict[str, dict[str, bool | None]] | None:
    """Returns medicine id -> its cold_chain and seasonal flags, or None when the ids can't be trusted."""
    if sheet is None:
        return None
    medicines: dict[str, dict[str, bool | None]] = {}
    seen: dict[str, int] = {}
    for row in sheet.rows:
        medicine_id = sheet.ident(row, "id")
        if medicine_id is not None:
            if medicine_id in seen:
                sheet.error(row, "id", f"{medicine_id!r} is already used in row {seen[medicine_id]}. Every medicine needs its own id.")
            else:
                seen[medicine_id] = row.number
        sheet.text(row, "name")
        sheet.text(row, "pack_description")
        sheet.number(row, "weight_kg_per_pack", more_than=0)
        sheet.choice(row, "ven", VEN_CLASSES)
        cold_chain = sheet.flag(row, "cold_chain")
        seasonal = sheet.flag(row, "seasonal")
        if medicine_id is not None:
            medicines.setdefault(medicine_id, {"cold_chain": cold_chain, "seasonal": seasonal})
    if not sheet.has("id"):
        return None
    if not medicines:
        sheet.error(None, None, "there are no medicines. Add one row for each medicine the district tracks.")
    return medicines


def _check_readings(
    sheet: _Sheet | None,
    facilities: dict[str, str] | None,
    medicines: dict | None,
    demo_date: date | None,
    config: Config,
) -> dict[tuple[str, str], date]:
    """Returns (facility id, medicine id) -> the date of its stock reading."""
    as_of_by_pair: dict[tuple[str, str], date] = {}
    if sheet is None:
        return as_of_by_pair
    seen: dict[tuple[str, str], int] = {}
    after_demo: list[_Row] = []
    stale: dict[str, list[date]] = {}
    for row in sheet.rows:
        facility_id = _ref(sheet, row, "facility_id", facilities, FILES["facilities"])
        medicine_id = _ref(sheet, row, "medicine_id", medicines, FILES["medicines"])
        as_of = sheet.day(row, "as_of")
        quantity = sheet.whole(row, "quantity")
        short = sheet.whole(row, "short_dated_quantity", blank_is=0)
        has_expiry = not sheet.blank(row, "short_dated_expiry")
        expiry = sheet.day(row, "short_dated_expiry") if has_expiry else None

        if facility_id is not None and medicine_id is not None:
            pair = (facility_id, medicine_id)
            if pair in seen:
                sheet.error(
                    row, None,
                    f"this is a second stock reading for {facility_id} / {medicine_id} (the first is in row {seen[pair]}). "
                    "Keep one row: the latest count.",
                )
            else:
                seen[pair] = row.number
                if as_of is not None:
                    as_of_by_pair[pair] = as_of

        if quantity is not None and short is not None and short > quantity:
            sheet.error(
                row, "short_dated_quantity",
                f"{short} is more than the quantity ({quantity}). Short-dated stock is part of the quantity, not extra.",
            )
        if short and not has_expiry and sheet.has("short_dated_expiry"):
            sheet.error(
                row, "short_dated_expiry",
                f"the cell is empty but short_dated_quantity is {short}. Add the date that stock expires.",
            )
        if expiry is not None and short == 0:
            sheet.warning(row, "short_dated_expiry", "there is an expiry date but short_dated_quantity is 0. The date is ignored.")
        if expiry is not None and short and as_of is not None and expiry < as_of:
            sheet.warning(
                row, "short_dated_expiry",
                f"{expiry} is before the reading date ({as_of}). Stock that has already expired should not be counted.",
            )
        window = config.planning.short_dated_window_days
        if expiry is not None and short and demo_date is not None and (expiry - demo_date).days > window:
            sheet.warning(
                row, "short_dated_expiry",
                f"{expiry} is more than {window} days after the demo date, so this stock is not short-dated yet. "
                "Leave short_dated_quantity at 0 until it is.",
            )

        if as_of is not None and demo_date is not None:
            if as_of > demo_date:
                after_demo.append(row)
            elif (demo_date - as_of).days > STALE_READING_DAYS:
                stale.setdefault(facility_id or "an unknown facility", []).append(as_of)

    if after_demo and demo_date is not None:
        sheet.error(
            after_demo[0], "as_of",
            f"{len(after_demo)} stock reading(s) are dated after the demo date ({demo_date}) in {META}: "
            f"{_row_listing(after_demo)}. Set demo_date to the day you run the app.",
        )
    for facility_id, dates in stale.items():
        sheet.warning(
            None, "as_of",
            f"{len(dates)} stock reading(s) for {facility_id} are more than {STALE_READING_DAYS} days old on the demo date "
            f"(the oldest is from {min(dates)}). The forecast gets weaker as readings age.",
        )

    if facilities is not None and medicines is not None and sheet.has("facility_id", "medicine_id"):
        for facility_id in facilities:
            missing = [m for m in medicines if (facility_id, m) not in seen]
            if missing:
                sheet.error(
                    None, None,
                    f"{facility_id} has no stock reading for: {_listing(missing)}. Every facility needs one row "
                    "for every medicine. Write quantity 0 if it holds none.",
                )
    return as_of_by_pair


def _check_consumption(
    sheet: _Sheet | None,
    facilities: dict[str, str] | None,
    medicines: dict | None,
    as_of_by_pair: dict[tuple[str, str], date],
    config: Config,
) -> None:
    if sheet is None:
        return
    # (facility, medicine) -> month index -> days stocked out in that month
    history: dict[tuple[str, str], dict[int, int]] = {}
    seen: dict[tuple[str, str, int], int] = {}
    store_rows: list[_Row] = []
    for row in sheet.rows:
        facility_id = _ref(sheet, row, "facility_id", facilities, FILES["facilities"])
        medicine_id = _ref(sheet, row, "medicine_id", medicines, FILES["medicines"])
        month = sheet.month(row, "month")
        sheet.whole(row, "quantity")
        days_out = sheet.whole(row, "days_stocked_out")
        if month is not None and days_out is not None:
            days = _days_in_month(_month_index(month))
            if days_out > days:
                sheet.error(row, "days_stocked_out", f"{days_out} is more than the {days} days in {month:%Y-%m}.")
                days_out = None
        if facility_id is None or medicine_id is None or month is None:
            continue
        if facilities is not None and facilities.get(facility_id) == "store":
            store_rows.append(row)
        key = (facility_id, medicine_id, _month_index(month))
        if key in seen:
            sheet.error(
                row, None,
                f"this is a second row for {facility_id} / {medicine_id} in {month:%Y-%m} (the first is in row {seen[key]}). "
                "Keep one row for each month.",
            )
            continue
        seen[key] = row.number
        if days_out is not None:
            history.setdefault((facility_id, medicine_id), {})[_month_index(month)] = days_out

    if store_rows:
        sheet.warning(
            store_rows[0], "facility_id",
            f"{len(store_rows)} row(s) are for the District store ({_row_listing(store_rows)}). "
            "The store does not consume stock, so they are ignored.",
        )
    if facilities is None or medicines is None or not sheet.has(*COLUMNS["consumption"]):
        return

    # What the AMC rule (docs/rules.md §1) will make of each clinic's history.
    later_rows = 0
    for facility_id, kind in facilities.items():
        if kind != "clinic":
            continue
        no_amc: list[str] = []
        short: list[str] = []
        gaps: list[str] = []
        old: list[str] = []
        part_month: list[str] = []
        for medicine_id, flags in medicines.items():
            as_of = as_of_by_pair.get((facility_id, medicine_id))
            if as_of is None:
                continue  # the missing or unreadable reading is already reported
            window = (
                config.stock_rules.seasonal_amc_window_months if flags["seasonal"]
                else config.stock_rules.amc_window_months
            )
            months = history.get((facility_id, medicine_id), {})
            reading_month = _month_index(as_of)
            later_rows += sum(1 for m in months if m > reading_month)
            used = sorted(m for m in months if m <= reading_month)[-window:]
            if not used or sum(_days_in_month(m) - months[m] for m in used) <= 0:
                no_amc.append(medicine_id)
                continue
            if len(used) < window:
                short.append(f"{medicine_id} ({len(used)} of {window})")
            if used[-1] - used[0] != len(used) - 1:
                gaps.append(medicine_id)
            if reading_month - used[-1] >= 2:
                old.append(f"{medicine_id} (latest {_month_label(used[-1])})")
            if used[-1] == reading_month and as_of.day < _days_in_month(reading_month):
                part_month.append(medicine_id)
        if no_amc:
            sheet.warning(
                None, None,
                f"{facility_id} has no usable consumption history for: {_listing(no_amc)}. Their AMC is 0, so the app "
                "will never project a stock-out for them. Add the last months, unless the clinic does not use them.",
            )
        if short:
            sheet.warning(
                None, None,
                f"{facility_id} has fewer months of history than the AMC uses for: {_listing(short)}. "
                "The AMC is worked out from the months there are.",
            )
        if gaps:
            sheet.warning(
                None, None,
                f"{facility_id} has a month missing in the history of: {_listing(gaps)}. The AMC takes the last "
                "rows it finds, so it reaches back to older months.",
            )
        if old:
            sheet.warning(
                None, None,
                f"{facility_id}'s newest consumption month is well before its stock reading for: {_listing(old)}. "
                "The AMC is based on old usage.",
            )
        if part_month:
            sheet.warning(
                None, None,
                f"{facility_id}'s history includes the month of the stock reading, which had not ended, for: "
                f"{_listing(part_month)}. The AMC counts it as a full month, so usage looks lower than it is. "
                "Leave that month out until it is complete.",
            )
    if later_rows:
        sheet.warning(None, "month", f"{later_rows} row(s) are for months after the stock reading. The AMC ignores them.")


def _check_segments(sheet: _Sheet | None, facilities: dict[str, str] | None) -> list[tuple[_Row, str, bool]]:
    """Returns (row, road type, kombi route) for each usable segment."""
    segments: list[tuple[_Row, str, bool]] = []
    if sheet is None:
        return segments
    links: dict[str, set[str]] = {}
    seen: dict[tuple[frozenset[str], str], int] = {}
    for row in sheet.rows:
        a = _ref(sheet, row, "a", facilities, FILES["facilities"])
        b = _ref(sheet, row, "b", facilities, FILES["facilities"])
        sheet.number(row, "distance_km", more_than=0)
        road_type = sheet.choice(row, "road_type", ROAD_TYPES)
        kombi = sheet.flag(row, "kombi_route")
        if a is not None and b is not None:
            if a == b:
                sheet.error(row, "b", f"the segment goes from {a!r} to itself. A segment joins two different facilities.")
                continue
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
            if road_type is not None:
                key = (frozenset((a, b)), road_type)
                if key in seen:
                    sheet.warning(
                        row, None,
                        f"there is already a {road_type} segment between {a} and {b} in row {seen[key]}. "
                        "The app uses the shorter one.",
                    )
                else:
                    seen[key] = row.number
        if road_type is not None and kombi is not None:
            segments.append((row, road_type, kombi))

    if facilities is not None and sheet.has("a", "b"):
        stores = [f for f, kind in facilities.items() if kind == "store"]
        if len(stores) == 1:
            reached = {stores[0]}
            frontier = [stores[0]]
            while frontier:
                for neighbour in links.get(frontier.pop(), ()):
                    if neighbour not in reached:
                        reached.add(neighbour)
                        frontier.append(neighbour)
            cut_off = [f for f, kind in facilities.items() if kind == "clinic" and f not in reached]
            if cut_off:
                sheet.warning(
                    None, None,
                    f"no road or path joins these clinics to the District store: {_listing(cut_off)}. "
                    "The district vehicle can never reach them.",
                )
    return segments


def _check_modes(sheet: _Sheet | None) -> dict[str, dict] | None:
    """Returns mode id -> its road types and cold-chain flag, or None when the file is unusable."""
    if sheet is None:
        return None
    modes: dict[str, dict] = {}
    seen: dict[str, int] = {}
    for row in sheet.rows:
        mode_id = sheet.ident(row, "id")
        if mode_id is not None:
            if mode_id in seen:
                sheet.error(row, "id", f"{mode_id!r} is already used in row {seen[mode_id]}.")
            else:
                seen[mode_id] = row.number
            if mode_id not in KNOWN_MODES:
                sheet.warning(
                    row, "id",
                    f"{mode_id!r} is not a mode the app knows, so this row is ignored. "
                    f"The three it knows are: {', '.join(KNOWN_MODES)}.",
                )
        sheet.text(row, "name")
        sheet.flag(row, "motorised")
        road_types: set[str] | None = None
        listed = sheet.text(row, "road_types")
        if listed is not None:
            parts = listed.split(";")
            wrong = [p for p in parts if p not in ROAD_TYPES]
            if wrong:
                sheet.error(
                    row, "road_types",
                    f"{listed!r} is not a list of road types. Join them with semicolons and no spaces, "
                    f"like gravel;tarred. The road types are: {', '.join(ROAD_TYPES)}.",
                )
            else:
                road_types = set(parts)
        sheet.number(row, "speed_kmh", more_than=0)
        sheet.number(row, "wait_hours_per_leg", at_least=0)
        if not sheet.blank(row, "max_load_kg"):
            sheet.number(row, "max_load_kg", more_than=0)
        sheet.number(row, "cost_usd_fixed", at_least=0)
        sheet.number(row, "cost_usd_per_km", at_least=0)
        sheet.share(row, "reliability")
        cold = sheet.flag(row, "cold_chain_capable")
        if mode_id is not None:
            modes.setdefault(mode_id, {"road_types": road_types, "cold_chain_capable": cold})
    if not sheet.has("id"):
        return None
    absent = [m for m in KNOWN_MODES if m not in modes]
    if absent:
        sheet.warning(
            None, "id",
            f"there is no row for: {', '.join(absent)}. The app will not offer that way of moving stock. "
            "That is fine if the district really does not have it.",
        )
    return modes


def _check_trips(sheet: _Sheet | None, demo_date: date | None) -> None:
    if sheet is None:
        return
    seen: dict[str, int] = {}
    by_date: dict[date, int] = {}
    upcoming = 0
    for row in sheet.rows:
        trip_id = sheet.ident(row, "id")
        if trip_id is not None:
            if trip_id in seen:
                sheet.error(row, "id", f"{trip_id!r} is already used in row {seen[trip_id]}.")
            else:
                seen[trip_id] = row.number
        day = sheet.day(row, "date")
        sheet.share(row, "reliability")
        cancelled = sheet.flag(row, "cancelled")
        if day is None:
            continue
        if day in by_date:
            sheet.warning(
                row, "date",
                f"there is already a trip on {day} in row {by_date[day]}. The app can't tell two trips "
                "on the same day apart. Keep one.",
            )
        else:
            by_date[day] = row.number
        if demo_date is not None and not cancelled:
            if day > demo_date:
                upcoming += 1
            if day == demo_date + timedelta(days=2):
                sheet.warning(
                    row, "date",
                    f"{day} is two days after the demo date, the day the app also offers an unplanned trip. "
                    "The two get the same option id, so the app can't tell them apart. Move the trip a day if you can.",
                )
    if sheet.rows and demo_date is not None and not upcoming and sheet.has("date", "cancelled"):
        sheet.warning(
            None, "date",
            f"no trip is planned after the demo date ({demo_date}). The app will offer only an unplanned trip. "
            "Add the coming trips.",
        )


def _check_deliveries(
    sheet: _Sheet | None, facilities: dict[str, str] | None, demo_date: date | None, config: Config
) -> None:
    if sheet is None:
        return
    seen: dict[str, int] = {}
    for row in sheet.rows:
        facility_id = _ref(sheet, row, "facility_id", facilities, FILES["facilities"])
        scheduled = sheet.day(row, "scheduled_date")
        if facility_id is None:
            continue
        if facility_id in seen:
            sheet.error(
                row, "facility_id",
                f"{facility_id!r} already has a delivery in row {seen[facility_id]}. Keep one row: its next delivery.",
            )
            continue
        seen[facility_id] = row.number
        if facilities is not None and facilities.get(facility_id) == "store":
            sheet.warning(row, "facility_id", "this row is for the District store. The app has no forecast for the store, so it is ignored.")
        elif scheduled is not None and demo_date is not None and scheduled < demo_date:
            expected = scheduled + timedelta(days=config.planning.delivery_delay_allowance_days)
            sheet.warning(
                row, "scheduled_date",
                f"{scheduled} is before the demo date ({demo_date}). The app still expects this delivery by {expected}. "
                "If it has arrived, write the date of the next one.",
            )
    if facilities is not None and sheet.has("facility_id"):
        missing = [f for f, kind in facilities.items() if kind == "clinic" and f not in seen]
        if missing:
            sheet.warning(
                None, "facility_id",
                f"these clinics have no scheduled delivery: {_listing(missing)}. Without an expected resupply date "
                "the app will never project a stock-out for them.",
            )


def _check_transport_fit(
    report: Report,
    medicines: dict | None,
    modes: dict[str, dict] | None,
    segments: list[tuple[_Row, str, bool]],
) -> None:
    """Checks across the transport files: can what the district describes actually be used?"""
    if modes is None:
        return
    known = {m: info for m, info in modes.items() if m in KNOWN_MODES}
    if medicines and known and not any(info["cold_chain_capable"] for info in known.values()):
        cold = [m for m, flags in medicines.items() if flags["cold_chain"]]
        if cold:
            report.add(
                "warning", FILES["modes"], None, "cold_chain_capable",
                f"no mode can carry cold-chain medicines ({_listing(cold)}). A shortage of them can only be "
                "an Escalation.",
            )
    kombi_roads = (known.get("public_transport") or {}).get("road_types")
    if kombi_roads is not None:
        for row, road_type, kombi in segments:
            if kombi and road_type not in kombi_roads:
                report.add(
                    "warning", FILES["segments"], row.number, "kombi_route",
                    f"this {road_type} segment is marked as a kombi route, but public_transport in "
                    f"{FILES['modes']} can't use {road_type} roads. The mark is ignored.",
                )


def _check_loads(folder: Path, config: Config, report: Report) -> None:
    """Last step: load the folder the way the app does and run the forecast."""
    try:
        district = load_district(folder)
        district.store()
        shortages = ranked_shortages(district, config)
    except Exception as exc:  # anything the checks above did not foresee
        report.add(
            "error", FOLDER, None, None,
            f"the app could not load this folder ({type(exc).__name__}: {exc}). "
            "Compare your files with data/baseline, which loads.",
        )
        return
    report.summary = Summary(
        name=district.name,
        demo_date=district.demo_date,
        clinics=len(district.clinics()),
        medicines=len(district.medicines),
        readings=len(district.readings),
        projected_stockouts=len(shortages),
    )


def check_district(folder: Path, config: Config | None = None) -> Report:
    """Check every file in a district folder and report all the problems found."""
    config = config or Config()
    report = Report(folder)
    if not folder.is_dir():
        report.add("error", FOLDER, None, None, f"there is no folder at {folder}.")
        return report

    demo_date = _check_meta(folder, report)
    sheets = {key: _read_sheet(folder, key, report) for key in FILES}
    facilities = _check_facilities(sheets["facilities"])
    medicines = _check_medicines(sheets["medicines"])
    as_of_by_pair = _check_readings(sheets["readings"], facilities, medicines, demo_date, config)
    _check_consumption(sheets["consumption"], facilities, medicines, as_of_by_pair, config)
    segments = _check_segments(sheets["segments"], facilities)
    modes = _check_modes(sheets["modes"])
    _check_trips(sheets["trips"], demo_date)
    _check_deliveries(sheets["deliveries"], facilities, demo_date, config)
    _check_transport_fit(report, medicines, modes, segments)

    if report.ok:
        _check_loads(folder, config, report)
    report.problems.sort(key=lambda p: (_FILE_ORDER.index(p.file), p.row or 0))
    return report
