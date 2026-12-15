# Use your own district

medaccess ships with a fictional Demo District. This guide shows how to replace it with your own: which spreadsheet files to fill in, what goes in each column, and how to check your files before the app reads them.

A district is a folder holding eight spreadsheet files saved as CSV, plus one small settings file. You can fill them in with Excel, LibreOffice or Google Sheets.

Before you start:

- **No patient data is needed.** The app works from stock counts, monthly usage, roads and transport. Don't put patient names or records in any file.
- **A person still approves every plan.** The app writes draft documents and sends nothing.
- **This is a demo, not a certified tool.** Check its numbers against your own stock cards before you act on them.

## The steps

1. **Copy the example.** Copy the folder `data/baseline` to `districts/my-district` (any name works). Git ignores everything under `districts/`, so your data can't be committed by accident.

   ```bash
   mkdir districts
   cp -r data/baseline districts/my-district        # Windows PowerShell: Copy-Item -Recurse data\baseline districts\my-district
   ```

2. **Replace the example rows with your own**, one file at a time. The tables under [The files](#the-files) say what each column holds. Keep row 1 (the column names) exactly as it is.

3. **Check your files.**

   ```bash
   medaccess check districts/my-district
   ```

   It lists every problem with its file, row and column. Fix the errors and check again until it says there are none. See [The checker](#the-checker).

4. **Point the app at your folder.** In `config.toml`, change one line:

   ```toml
   [data]
   baseline_dir = "districts/my-district"
   ```

5. **Look at your district, then run the agent.**

   ```bash
   medaccess status      # your stock status and projected stock-outs, no AI
   medaccess run         # the agent proposes a plan for each one; you approve, reject or revise
   ```

While `config.toml` points at your folder:

- **Don't run `medaccess generate`.** It rewrites the folder `baseline_dir` points at with Demo District and would overwrite your files.
- **`pytest` will fail.** The tests are written for Demo District. Set `baseline_dir` back to `data/baseline` before you run them.
- **Use `medaccess status` and `medaccess run` without `--scenario`.** The scenarios in `scenarios/` change Demo District's clinics, so all but `baseline` stop with an error on yours. `medaccess run` uses `baseline`, which changes nothing: it is your data as you entered it.

## Rules for every file

Spreadsheet programs change what you type. Most problems the checker finds come from the first two rules here.

| Rule | Right | Wrong |
|---|---|---|
| Format date and month columns as **Text** before you type in them | `2026-12-31`, `2026-07` | `31/12/2026`, `Jul-26` |
| Numbers are digits only, with a full stop for decimals | `1200`, `0.35` | `1,200`, `0,35`, `12 km` |
| Yes/no columns hold `true` or `false` | `true` | `Y`, `x`, an empty cell |
| Save each sheet as **CSV UTF-8**, comma-separated, under its exact file name | `stock_readings.csv` | `Stock readings.xlsx` |
| Row 1 holds the column names, exactly as in the example | `facility_id` | `Facility ID` |
| No spaces before or after an id or a date | `market` | `market ` |

Two more things to know:

- **Ids** are short names you choose, such as `mine_road` or `amox`. Use lower-case letters, digits and underscores. The same id must be spelled the same way in every file.
- **Every quantity is in packs.** A pack is whatever you write in the medicine's `pack_description`, for example "bottle of 100 tablets". Count stock and usage in that same unit everywhere.

## The files

| File | One row for each | When it changes |
|---|---|---|
| [`district.toml`](#districttoml) | (two lines, not a table) | Every time you run the app |
| [`facilities.csv`](#facilitiescsv) | Facility: the District store and each clinic | When a clinic opens or closes |
| [`medicines.csv`](#medicinescsv) | Medicine you track | When the list changes |
| [`stock_readings.csv`](#stock_readingscsv) | Facility and medicine | Every month |
| [`consumption.csv`](#consumptioncsv) | Clinic, medicine and month | Every month (add rows) |
| [`road_segments.csv`](#road_segmentscsv) | Road or path between two facilities | When a road changes |
| [`modes.csv`](#modescsv) | Way of moving stock | When costs or speeds change |
| [`vehicle_trips.csv`](#vehicle_tripscsv) | Planned district-vehicle trip | Every month |
| [`natpharm_deliveries.csv`](#natpharm_deliveriescsv) | Clinic | After each delivery round |

### `district.toml`

A text file with two lines. Edit it in a text editor such as Notepad, not a spreadsheet.

```toml
name = "My District"
demo_date = 2027-01-15
```

| Line | What to write |
|---|---|
| `name` | The district's name, in double quotes. |
| `demo_date` | **The day the app treats as today.** Set it to the day you run the app. Write the date without quotes. |

Everything is worked out from `demo_date`: how much stock is left since the last count, which trips are still to come, and whether it is the rainy season.

### `facilities.csv`

| Column | What to write | Example |
|---|---|---|
| `id` | A short id for the facility. Don't use `:` or `>`. | `mine_road` |
| `name` | The name people use. | `Mine Road Clinic` |
| `kind` | `store` for the District store, `clinic` for every clinic. There must be exactly one `store`. | `clinic` |
| `catchment` | The number of people the facility serves, as a whole number. Write `0` for the store. The calculations don't use it today. | `8000` |
| `source` | A note on where the figures come from. It may be empty. | `2026 district report` |

### `medicines.csv`

| Column | What to write | Example |
|---|---|---|
| `id` | A short id for the medicine. | `amlo` |
| `name` | The medicine, with its strength. | `Amlodipine 5 mg` |
| `pack_description` | What one pack is. Every quantity is counted in this unit. | `bottle of 100 tablets` |
| `weight_kg_per_pack` | The weight of one pack in kilograms, more than 0. It is checked against what a mode of transport can carry. | `0.05` |
| `ven` | `V` (vital), `E` (essential) or `N` (necessary), in capitals. When two shortages are equally urgent, V is handled first. | `E` |
| `cold_chain` | `true` if it must stay cold, such as oxytocin. It can then travel only by a mode marked `cold_chain_capable`. | `false` |
| `seasonal` | `true` if usage follows the seasons, such as malaria medicines and tests. Its average is then taken over 6 months, not 3. | `false` |
| `source` | A note on where the figures come from. It may be empty. | |

### `stock_readings.csv`

The monthly stock count. **Every facility needs one row for every medicine, including the District store.** Write quantity `0` where a facility holds none. A district of 20 clinics and 10 medicines has 21 × 10 = 210 rows.

| Column | What to write | Example |
|---|---|---|
| `facility_id` | An id from `facilities.csv`. | `mine_road` |
| `medicine_id` | An id from `medicines.csv`. | `amlo` |
| `as_of` | The date of the count. | `2026-12-31` |
| `quantity` | Packs on hand on that date, including any short-dated packs. | `29` |
| `short_dated_quantity` | How many of those packs expire within 90 days. Leave it empty or `0` if none do. | `50` |
| `short_dated_expiry` | The date those packs expire. Leave it empty if there are none. | `2027-03-31` |

Short-dated stock matters because the app offers it to other clinics first, while someone can still use it.

### `consumption.csv`

Monthly usage, for clinics only. The app turns it into the AMC (average monthly consumption), which drives every forecast.

For each clinic and medicine, enter **the last 3 complete months before the stock count** (6 months for a medicine marked `seasonal`). More months do no harm; the app takes the newest ones.

| Column | What to write | Example |
|---|---|---|
| `facility_id` | A clinic's id. Rows for the store are ignored. | `mine_road` |
| `medicine_id` | An id from `medicines.csv`. | `amlo` |
| `month` | The month, as year and month. | `2026-11` |
| `quantity` | Packs used (dispensed) in that month. | `27` |
| `days_stocked_out` | Days in that month with none on the shelf. Write `0` if there were none. | `6` |

`days_stocked_out` keeps a stock-out from hiding the real need. A clinic that used 27 packs in a month but had none for 6 days would have used more, and the AMC allows for that.

If a clinic has no usage rows for a medicine, its AMC is 0 and the app never projects a stock-out there. That is right for a medicine the clinic doesn't use, and wrong for one whose rows you forgot. The checker lists these so you can tell which it is.

### `road_segments.csv`

Each row is one direct road or path between two facilities. You don't need a row for every pair: the app joins segments into routes and picks the shortest.

| Column | What to write | Example |
|---|---|---|
| `a` | The facility id at one end. | `store` |
| `b` | The facility id at the other end. The direction doesn't matter. | `mine_road` |
| `distance_km` | The length in kilometres, more than 0. | `35` |
| `road_type` | `tarred`, `gravel`, `seasonal` or `footpath`. | `gravel` |
| `kombi_route` | `true` if kombis or buses run along it. | `true` |

The road type decides who can use the segment:

- **`seasonal`**: a track that closes to motor vehicles in the rainy months.
- **`footpath`**: only informal transport (bicycle, motorbike, scotch cart) can use it.
- **`gravel`**: open all year, but slower in the rains.

Every clinic should connect to the District store, directly or through other facilities. The district vehicle starts and ends there.

### `modes.csv`

The ways stock can move. **The app knows exactly three**, by id: `district_vehicle`, `public_transport` (a staff member on a kombi or bus) and `informal`. Keep the example's three rows and change the numbers to match your district. Delete a row if your district doesn't have that mode. Rows with any other id are ignored.

| Column | What to write | Example |
|---|---|---|
| `id` | `district_vehicle`, `public_transport` or `informal`. | `public_transport` |
| `name` | The name shown in plans. | `Staff on public transport` |
| `motorised` | `true` for motor vehicles. They can't use `seasonal` segments in the rains. | `true` |
| `road_types` | The road types it can use, joined by semicolons with no spaces. | `gravel;tarred` |
| `speed_kmh` | Average speed in km per hour, more than 0. | `35` |
| `wait_hours_per_leg` | Hours of waiting and loading added to each leg of a trip. | `1.5` |
| `max_load_kg` | The most it can carry, in kilograms. Leave it empty for no limit. | `20` |
| `cost_usd_fixed` | A fixed cost per trip in US dollars. | `0` |
| `cost_usd_per_km` | Cost per kilometre in US dollars. | `0.06` |
| `reliability` | How often the trip happens as planned, from 0 to 1. Write `0.9` for 90%, not `90`. For `district_vehicle` this is for an unplanned trip. | `0.9` |
| `cold_chain_capable` | `true` if it can carry a cooler box. | `false` |
| `source` | A note on where the figures come from. It may be empty. | |

How each mode travels is fixed by the rules in [`rules.md`](rules.md) §4. Staff on public transport go from the receiving clinic to the donor and back, along kombi routes only. Informal transport covers short trips only (15 km, set by `informal_max_km` in `config.toml`). The district vehicle drives a loop from the store.

### `vehicle_trips.csv`

The district vehicle's planned trips. The app also offers one unplanned trip, two days after `demo_date`, so this file may hold only its row of column names.

| Column | What to write | Example |
|---|---|---|
| `id` | A unique id for the trip. | `trip-2027-01-19` |
| `date` | The day of the trip. | `2027-01-19` |
| `reliability` | How likely the trip is to happen, from 0 to 1. | `0.6` |
| `cancelled` | `true` if it has been called off, otherwise `false`. | `false` |

### `natpharm_deliveries.csv`

Each clinic's next routine delivery. The app adds a delay allowance (14 days, set in `config.toml`) to get the expected resupply date. A projected stock-out is a medicine that runs out before that date.

| Column | What to write | Example |
|---|---|---|
| `facility_id` | A clinic's id. | `mine_road` |
| `scheduled_date` | The date its next delivery is scheduled. | `2027-02-22` |

A clinic with no row here has no expected resupply date, so the app never projects a stock-out for it.

## The checker

```bash
medaccess check districts/my-district     # a folder you name
medaccess check                           # the folder config.toml points at
```

The checker reads the same files as the app and uses no AI. The app stops at the first cell it can't read; the checker carries on and lists everything. Row numbers are the ones your spreadsheet shows: row 1 holds the column names, so the first row of data is row 2.

```
stock_readings.csv
  error row 2, as_of: '31/12/2026' is not a date the app can read. Write dates
        as YEAR-MONTH-DAY, like 2026-12-31. Spreadsheet programs often change
        dates when they save; format the column as Text first.
  error row 20, facility_id: 'mine-road' is not an id in facilities.csv. Did
        you mean 'mine_road'?

natpharm_deliveries.csv
  warning facility_id: these clinics have no scheduled delivery: valley.
          Without an expected resupply date the app will never project a
          stock-out for them.

2 errors and 1 warning. Fix the errors, then check again.
```

It reports two kinds of problem:

- An **error** is something the app would crash on or get wrong. Fix every error before you run the app. When there are none, the checker loads the folder the way the app does, as a last test, and tells you what it sees: the number of clinics, medicines and projected stock-outs.
- A **warning** is something the app accepts but ignores, or that weakens its forecast. The app runs with warnings. Read each one and decide whether it is a mistake.

**Errors:**

- A file or a column is missing, or a column name is written differently.
- The file isn't comma-separated or isn't saved as UTF-8.
- A row is blank, or has the wrong number of cells (usually a comma inside a name that isn't in double quotes).
- A cell that must be filled in is empty, or holds a date, month, number or true/false value the app can't read.
- An id isn't in `facilities.csv` or `medicines.csv`, or is used twice.
- There isn't exactly one District store, or there is no clinic.
- A facility has no stock reading for a medicine, or has two.
- A stock reading is dated after `demo_date`.
- Short-dated stock is more than the quantity, or has no expiry date.
- A reliability is written as a percentage, or a speed or weight is 0.

**Warnings:**

- A clinic and medicine with no usable consumption history (AMC of 0), too few months, a month missing, a history that stops well before the stock count, or a month that hadn't ended when the stock was counted.
- A clinic with no scheduled delivery, or a delivery date that has passed.
- A stock reading more than 60 days old.
- An expiry date with no short-dated quantity, one already past, or one more than 90 days away.
- A clinic with no road or path to the District store.
- A mode the app doesn't know, one of its three modes missing, or no mode that can carry cold-chain medicines.
- Two vehicle trips on one day, no trip planned after `demo_date`, or a trip on the day of the unplanned trip.
- A column or a line the app doesn't use.

The command ends with exit code 1 when there are errors and 0 when there are none, so a script can call it before a run.

## Each month

After the clinics' stock reports are entered:

1. **`stock_readings.csv`**: replace each row's `as_of` and `quantity` with the new count, and update the short-dated columns.
2. **`consumption.csv`**: add one row for each clinic and medicine for the month that just ended. You can leave the old rows in.
3. **`district.toml`**: set `demo_date` to today.
4. **`vehicle_trips.csv`**: add the coming trips and mark cancelled ones.
5. **`natpharm_deliveries.csv`**: after a delivery round arrives, write the date of the next one.
6. Run `medaccess check`, then `medaccess status`, then `medaccess run`.

## Your district's rules

The stock rules are in `config.toml`, not in the data files. Change them there if your district differs: the Min and Max months of stock, the months that count as rainy, the delivery delay allowance, and the distance limit for informal transport. [`rules.md`](rules.md) shows where each setting is used.

## What this version can't do yet

- **It reads CSV files only.** Save each sheet as CSV; it can't open an `.xlsx` workbook.
- **Three modes of transport.** You can change their numbers, but not add a fourth.
- **One District store.** A district with two stores doesn't fit.
- **The screen always says "synthetic data · no real facility"** under the district's name. That label is written for Demo District and doesn't change yet when you load your own data.
- **`demo_date` is set by hand.** The app doesn't read the computer's clock.
- **`medaccess run` needs an Anthropic API key**, as it does for Demo District. `medaccess check` and `medaccess status` don't.
- **Nothing is sent.** Approved plans become draft documents under `runs/`. There is no link to eLMIS or DHIS2.
