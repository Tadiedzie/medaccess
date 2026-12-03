# Baseline: hand working

Worked out from `docs/rules.md`, `config.toml` and `data/baseline/` only, without reading `src/` or `tests/`. The numbers match `baseline_expected.json`, which an independent stdlib script produced.

Today (demo date, `district.toml`) = **2027-01-15**. January is a rainy month (`rainy_months = [11, 12, 1, 2, 3]`).

## 1. Mine Road Clinic / amlodipine

Reading: 29 packs as of 2026-12-31, with no short-dated stock. Amlodipine is not seasonal, so the window is `amc_window_months` = 3.

**Window:** the 3 calendar months ending with the reading's month (the reading is on 31 Dec, so December is complete):

| Month | Quantity | Days in month | Days stocked out | Days in stock |
|---|---|---|---|---|
| 2026-10 | 33 | 31 | 0 | 31 |
| 2026-11 | 27 | 30 | 6 | 24 |
| 2026-12 | 33 | 31 | 0 | 31 |
| **Total** | **93** | | | **86** |

- AMC = 93 / 86 x 30 = **32.4419** packs/month
- Daily rate = 32.4419 / 30 = **1.08140** packs/day
- Days since the reading = 2027-01-15 - 2026-12-31 = **15**
- Estimated stock today = max(0, 29 - 1.08140 x 15) = 29 - 16.2209 = **12.7791**
- Days until stock-out = 12.7791 / 1.08140 = **11.8172**
- Projected stock-out date = 2027-01-15 + floor(11.8172) = 2027-01-15 + 11 = **2027-01-26**
- Expected resupply = 2027-02-22 + 14 = **2027-03-08**
- Projected stock-out? 2027-01-26 < 2027-03-08, so **yes**
- Months of stock = 12.7791 / 32.4419 = **0.3939**
- Status: est > 0, and 0.3939 <= 1, so **at_emergency_order_point**
- Quantity needed: days from today to resupply = 2027-01-15 to 2027-03-08 = 16 + 28 + 8 = 52; plus the 14-day buffer = 66.
  1.08140 x 66 = 71.3721; 71.3721 - 12.7791 = 58.5930; ceil = **59**

## 2. Projected stock-outs

I forecast all 50 clinic/medicine pairs (the store is excluded). Only **one** is a projected stock-out: mine_road / amlo (11.82 days, 2027-01-26, at_emergency_order_point). The next-nearest is mine_road / metf, with stock-out 2027-03-17. That is 61.67 days away but later than its resupply on 2027-03-08, so it is understocked, not a projected stock-out.

## 3. Amlodipine donors for mine_road (short-dated stock is 0 everywhere, so free short-dated stock is 0)

Each clinic's own expected resupply is 2027-03-08 (52 days away). For every clinic donor, 52 x daily rate < min level, so keep level = min level.

| Donor | Est. today | Max (7xAMC) | Min (4xAMC) | Surplus | Keep | Borrowing |
|---|---|---|---|---|---|---|
| store | 0 | n/a | n/a | 0 | n/a | 0 |
| market | 343.9022 | 253.3696 | 144.7826 | floor(90.53) = 90 | 144.7826 | floor(199.12) - 90 = 109 |
| hilltop | 64.8478 | 114.1304 | 65.2174 | 0 | 65.2174 | 0 (below keep) |
| valley | 99.0543 | 139.2391 | 79.5652 | 0 | 79.5652 | floor(19.49) = 19 |
| river_crossing | 47.9674 | 84.4565 | 48.2609 | 0 | 48.2609 | 0 (below keep) |

Market AMC uses Oct–Dec: 37 + 35 + 39 = 111 packs over 92 days, so AMC = 36.1957. Est = 362 - 1.20652 x 15 = 343.9022.

(Updated after the baseline data was regenerated. The amlo readings changed: market went from 306 to 362, hilltop from 72 to 73, and valley from 110 to 109. The Mine Road figures above did not change. Following rules §6.10, an impossible option now has null timing and cost. Following §6.12, the district vehicle's `km` is 52, up to arrival, and its `loop_km` is 87.)

## 4. Public transport, 40 packs of amlo, market to mine_road

- Who travels: a worker from mine_road, going mine_road → market → mine_road. Departure is tomorrow, **2027-01-16**.
- Route per leg (public transport may use gravel and tarred roads; shortest distance):
  - direct mine_road–market: 40 km, gravel
  - via store: 35 km gravel + 12 km tarred = 47 km
  - The direct road is shorter, so each leg is **40 km gravel** and the total is **80 km**.
- Hours per leg = 40 / 35 x 1.5 (gravel, rainy) + 1.5 wait = 1.7143 + 1.5 = 3.2143. Two legs = **6.4286 h**.
- Arrival = 2027-01-16 + (ceil(6.4286 / 8) - 1) = 2027-01-16 + 0 = **2027-01-16**
- Lead time = 2027-01-16 - 2027-01-15 = **1 day**
- Cost = 0.06 x 80 = **$4.80**
- Capacity: 40 x 0.05 kg = 2 kg <= 20 kg, which is OK. Amlodipine is not cold-chain.
- Reliability = **0.9** (`modes.csv`)
- In time? 1 + 2 = 3 < 11.8172, so **yes**

The other modes, briefly:
- **Informal:** the shortest route market → mine_road is 40 km (gravel). That is over 15 km, so it is **impossible**. (Hours if it were possible: 40 / 8 x 1.5 + 0.5 = 8.0.)
- **District vehicle:** the loop is store → market (12 km tarred) → mine_road (40 km gravel) → store (35 km gravel) = 87 km, costing 87 x 0.35 = $30.45. Hours to the recipient = (12 / 40 + 0.5) + (40 / 40 x 1.5 + 0.5) = 0.8 + 2.0 = 2.8, so it arrives the same day.
  - Trip 2027-01-19 (reliability 0.6): lead time 4, in time
  - Trip 2027-02-02: lead time 18, not in time
  - Trip 2027-02-16: lead time 32, not in time
  - Unplanned trip 2027-01-17 (reliability 0.5): lead time 2, in time

## Ambiguities in docs/rules.md and how I resolved them

1. **"Months of history before the stock reading" (§1.1).** The reading is dated 2026-12-31, the last day of December. I took the window as the 3 (or 6) calendar months **ending with the reading's month** (Oct–Dec), because December's consumption is fully before or on the reading date. A stricter "months wholly before the reading's month" reading would give Sep–Nov. For mine_road/amlo that window gives 32 + 33 + 27 = 92 packs over 85 days, so AMC = 32.4706. The projected stock-out set does not change.
2. **"Days in month" (§1.2).** I took this as calendar days (31/30/31), and the 30 in the formula as a fixed constant.
3. **"Earlier than" (§1.8)** is strict (<). No baseline case falls on the boundary.
4. **Days between dates** (days since the reading, days to resupply, lead time) are whole calendar-day differences (date - date).
5. **Handling order (§1.11)** sorts on the unrounded days until stock-out. The 2-decimal figure is for display only.
6. **District store as donor (§3).** It has no AMC, so max level, min level and keep level are undefined. I wrote `null` for them. Surplus = reading quantity (0 for amlo), and it is **not** reduced for the 15 days since the reading, because the store has no consumption. Borrowing is 0.
7. **Keep level "the donor's own expected resupply" (§3.4).** I used the expected date (scheduled + 14-day allowance), not the scheduled date. Either way min level dominates here.
8. **Gravel multiplier (§4).** It applies to every mode, informal included, because the rule does not limit it to motorised modes. It multiplies the segment driving time only, not `wait_hours_per_leg`.
9. **Route choice.** "Shortest-distance path" chooses by km, not by hours, even though gravel is slowed in the rains. Each leg is routed separately.
10. **Public transport route and arrival.** Arrival uses the total hours of both legs, starting from the departure date. The "route" in the JSON lists the whole trip travelled (mine_road, market, mine_road), not just donor → recipient.
11. **Informal limit.** `docs/rules.md` says "at most 15 km" (<= 15), but the comment in `config.toml` says "under this" (< 15). I followed rules.md. It is irrelevant here, because the route is 40 km.
12. **Fields for an impossible option.** I still filled in route, km, hours, arrival, lead time and in_time for the impossible informal option as if it ran. They should not be treated as meaningful.
13. **"Each planned trip from tomorrow onwards"** includes a trip dated tomorrow (>=). I listed trips that arrive too late too, with `in_time: false`, because they are still options.
14. **District vehicle arrival** counts only the legs store → donor → recipient. The return to the store adds to the km and cost but not to the hours. The vehicle's `max_load_kg` is empty, which I read as no capacity limit.
15. **Unplanned trip reliability** is 0.5 (`modes.csv` district_vehicle). It departs today + 2 = 2027-01-17.
16. **Donor exclusion.** The recipient itself is not listed. No other clinic has a projected amlo stock-out, so none is excluded.
17. **Months of stock / status when AMC = 0.** This would be undefined (I would use infinity, giving overstocked unless the stock is 0). It does not occur in baseline.
