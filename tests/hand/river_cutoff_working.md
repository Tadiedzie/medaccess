# River-cutoff scenario: hand working

Worked out from `docs/rules.md` (including §6), `config.toml`, `data/baseline/` and `scenarios/river-cutoff.toml` only. The numbers match `river_cutoff_expected.json`, which `tests/hand/tools/independent_calc_scenario.py` produced.

Today = **2027-01-15**, which is in the rainy season. The scenario overrides three readings, each keeping its `as_of` date of 2026-12-31. The short-dated fields are reset to 0 and empty, because the scenario gives none.

| Facility / medicine | Baseline | Scenario |
|---|---|---|
| river_crossing / ors | 66 | 12 |
| valley / ors | 131 | 230 |
| mine_road / amlo | 29 | 160 |

## Target: River Crossing / ORS

ORS is not seasonal, so the window has 3 months.

| Month | Quantity | Days in month | Days stocked out | Days in stock |
|---|---|---|---|---|
| 2026-10 | 15 | 31 | 0 | 31 |
| 2026-11 | 16 | 30 | 0 | 30 |
| 2026-12 | 14 | 31 | 0 | 31 |
| **Total** | **45** | | | **92** |

- AMC = 45 / 92 x 30 = **14.6739**
- Daily rate = 14.6739 / 30 = **0.48913**
- Days since the reading = **15**
- Estimated stock today = max(0, 12 - 0.48913 x 15) = 12 - 7.3370 = **4.6630**
- Days until stock-out = 4.6630 / 0.48913 = **9.5333**
- Projected stock-out date = 2027-01-15 + 9 = **2027-01-24**
- Expected resupply = 2027-02-22 + 14 = **2027-03-08**
- 2027-01-24 < 2027-03-08, so this is a **projected stock-out**
- Months of stock = 4.6630 / 14.6739 = **0.3178**, which is <= 1, so the status is **at_emergency_order_point**
- Quantity needed = ceil(0.48913 x (52 + 14) - 4.6630) = ceil(32.2826 - 4.6630) = ceil(27.6196) = **28**

## Projected stock-outs

There is exactly **one**: river_crossing / ors (9.53 days, 2027-01-24, at_emergency_order_point). Raising mine_road / amlo to 160 removes the baseline's projected stock-out. Its estimate is 160 - 16.22 = 143.78, which lasts about 133 days.

## ORS donors for River Crossing

| Donor | Est. today | Max | Min | Surplus | Keep | Borrowing |
|---|---|---|---|---|---|---|
| store | 86 | n/a | n/a | 86 | n/a | 0 |
| market | 351.9891 | 308.1522 | 176.0870 | 43 | 176.0870 | 132 |
| mine_road | 179.1087 | 278.4783 | 159.1304 | 0 | 159.1304 | 19 |
| hilltop | 84.4022 | 148.3696 | 84.7826 | 0 | 84.7826 | 0 |
| valley | 218.0978 | 166.6304 | 95.2174 | 51 | 95.2174 | 71 |

Valley's figures in full:
- AMC = (26 + 24 + 23) / 92 x 30 = 23.8043, so the daily rate is 0.79348.
- Estimated stock today = 230 - 11.9022 = 218.0978.
- Max level = 7 x 23.8043 = 166.6304, so Surplus = floor(51.4674) = 51.
- Keep level = max(4 x 23.8043 = 95.2174, 0.79348 x 52 = 41.26) = 95.2174.
- Borrowing = floor(218.0978 - 95.2174) - 51 = 122 - 51 = 71.

## Valley → River Crossing, informal, 28 packs

- Informal transport may use footpath, gravel, seasonal and tarred roads. It is not motorised, so the seasonal track stays open to it.
- Candidate routes from valley to river_crossing:
  - footpath: **8 km**
  - valley → store → river_crossing: 22 + 28 = 50 km
- The shortest is the **8 km footpath**: route valley → river_crossing.
- 8 <= 15 (`informal_max_km`), so it is within the limit.
- Capacity: 28 x 0.05 kg = 1.4 kg <= 10 kg, which is OK. ORS is not cold-chain.
- Hours = 8 / 8 (footpath, no rainy multiplier) + 0.5 wait = **1.5 h**
- Departure is tomorrow, 2027-01-16. Arrival = 2027-01-16 + (ceil(1.5 / 8) - 1) = **2027-01-16**
- Lead time = **1 day**. In time? 1 + 2 = 3 < 9.5333, so **yes**
- Cost = fixed fee **$5.00**. km = loop_km = 8.
- Reliability = **0.6**, which is below 0.70. No other possible, in-time option exists from any donor (see below), so under the new backup rule a missing backup is a **warning, not an error**.

## Other options (all impossible)

- **Public transport (valley or store):** river_crossing's only roads are the seasonal track to the store and the footpath to valley. Both have `kombi_route = false`, and neither road type (seasonal, footpath) is in public transport's `road_types`. So there is **no route**.
- **District vehicle (valley or store, every trip and the unplanned one):**
  - The vehicle can't use the footpath.
  - The seasonal track store–river_crossing is closed to motorised modes in the rains.
  - So: "seasonal track closed in the rains". The vehicle could reach it on that track in the dry season.
- **Informal from the store:** the shortest route is the seasonal track at 28 km (via valley it is 30). 28 > 15, so it is over the informal **limit**.
- **Other donors, checked by hand:**
  - market: informal shortest is 12 + 22 + 8 = 42 km.
  - mine_road: 35 + 22 + 8 = 65 km.
  - hilltop: 60 + 22 + 8 = 90 km.
  - All three are over 15, and public transport and the district vehicle have no route. So Valley's informal option is the only possible one.

## New ambiguities

1. **The kombi rule and the new backup rule are not in `docs/rules.md` yet.** When I read it, §4 did not mention `kombi_route`, and §5 still says a reliability under 0.70 always needs a backup. I used the coordinator's description:
   - public transport may only use segments with `kombi_route = true`;
   - a backup is required only when another possible, in-time option exists, otherwise it is a warning.
2. **Which reason applies when several explain "no route".** For public transport to River Crossing, the segments fail on two counts: road type (seasonal and footpath are not public transport types) and kombi (false). The rules give no precedence. I report "no route: no road this mode can use", with `reason_contains` = "no route", because public transport has no route even if kombi is ignored. If the core reports "kombi" instead, that is also defensible. My check order is: would the route exist outside the rains, so "seasonal track closed"; then would it exist ignoring kombi, so "kombi"; otherwise "no route".
3. **What "every option" lists for an impossible district vehicle.** I list each planned trip and the unplanned trip separately, each impossible with the same reason. The core might instead collapse them into one impossible district-vehicle option.
4. **Reliability on impossible options.** §6.10 says only the mode, departure and reason mean anything. I still filled in the mode's or trip's reliability; ignore it.
5. **Scenario short-dated fields.** When a `[[stock]]` entry gives no short-dated fields, I reset them to 0 and empty rather than keeping the baseline's (all 0 anyway).
6. **Which options count for the backup rule's "another possible, in-time option exists".** It is unclear whether this means for the same donor, or any donor for the same recipient. Here no other option exists either way.
7. **Donor list.** The recipient is left out. No other clinic has a projected ORS stock-out, so no donor is excluded.
