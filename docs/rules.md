# Calculation rules

These are the exact rules the domain core (`src/medaccess/core/`) implements. Every number the agent quotes comes from these rules, never from the LLM. Tunable values are in `config.toml`, and the names below are its keys. Terms are defined in `GLOSSARY.md`.

The rules come from the design decisions in [`spec.md`](spec.md) (forecasting, transport, demo run, tool surface). Details added while building are marked **(build detail)**.

All quantities are in packs. "Today" means the district's demo date.

## 1. Forecasting

For one clinic and one medicine:

1. **History window.** Take the last `amc_window_months` (3) months of history before the stock reading. Use `seasonal_amc_window_months` (6) for seasonal medicines (AL, malaria RDT).
2. **AMC.**
   - `AMC = Σ quantity ÷ Σ (days in month − days stocked out) × 30`, over the window.
   - If every day in the window was stocked out, AMC is 0.
3. **Daily rate** = `AMC ÷ 30`.
4. **Estimated stock today** = `max(0, reading quantity − daily rate × days since the reading)`. Keep it as a decimal; round only for display.
5. **Days until stock-out** = `estimated stock today ÷ daily rate`. This is infinite when the daily rate is 0.
6. **Projected stock-out date** = `today + floor(days until stock-out)`.
7. **Expected resupply date** = the clinic's scheduled NatPharm delivery + `delivery_delay_allowance_days` (14).
8. **Projected stock-out:** the projected stock-out date is earlier than the expected resupply date.
9. **Months of stock** = `estimated stock today ÷ AMC`.
10. **Stock status**, checked in this order:

    | Status | Condition |
    |---|---|
    | stocked out | estimated stock today is 0 |
    | at emergency order point | months of stock ≤ `emergency_order_point_months` (1) |
    | understocked | months of stock < `min_months` (4) |
    | overstocked | months of stock > `max_months` (7) |
    | adequate | anything else |

11. **Order of handling:** sort projected stock-outs by days until stock-out (fewest first), then VEN class (V before E before N), then facility id, then medicine id.

The District store has no consumption and no forecast. Its estimated stock today is its reading quantity.

## 2. Quantity needed

The quantity a recipient needs covers it until the expected resupply date plus `coverage_buffer_days` (14):

`quantity needed = ceil(daily rate × (days from today to expected resupply + coverage buffer) − estimated stock today)`, and never below 0.

**(build detail)** This doesn't depend on the arrival date, as long as the transfer arrives before the stock runs out. That's required anyway, so the quantity is computed once per projected stock-out.

## 3. Donors

For a medicine and a recipient, every other facility is a possible donor. A clinic that itself has a projected stock-out of that medicine is never a donor.

**District store:** all of its stock, net of reservations, counts as Surplus. It never lends through Borrowing.

**Clinic donor:**

1. **Max level** = `max_months × AMC`. **Min level** = `min_months × AMC`.
2. **Free short-dated stock** = `max(0, short-dated quantity − daily rate × days from today to the short-dated expiry)`. This is stock the donor can't use before it expires, so moving it costs the donor nothing.
3. **Surplus** = `floor(max(estimated stock today − max level, free short-dated stock, 0))`.
4. **Keep level** = `max(min level, daily rate × days from today to the donor's own expected resupply)`. The donor must still last until its own resupply.
5. **Borrowing** = `max(0, floor(estimated stock today − keep level) − Surplus)`.
6. **Reservations** from transfers approved earlier in the same run come off Surplus first, then Borrowing.

**Short-dated stock:** each donor reports its short-dated quantity and expiry date. If a transfer includes short-dated stock, the recipient must be able to use it before it expires: `recipient daily rate × days from arrival to expiry ≥ short-dated quantity sent`. Otherwise the plan is invalid. **(build detail)** The recipient is assumed to use the oldest stock first.

## 4. Transport

### Routes

- Roads are the segments in `road_segments.csv`. A route between two facilities is the shortest-distance path over the segments the mode may use.
- A mode may use the road types listed for it (`road_types` in `modes.csv`).
- In rainy months (`rainy_months`), **seasonal** segments are closed to motorised modes.
- **Footpaths** are used only by informal transport.
- **Staff on public transport** use only segments marked `kombi_route` in `road_segments.csv`. Kombis and buses don't serve every road; for example, there is none to a remote clinic.

### Travel time

- **Hours for one leg** = `Σ segment km ÷ mode speed`, plus `wait_hours_per_leg`.
- On gravel in the rainy season, a segment's time is multiplied by `gravel_rainy_multiplier` (1.5).
- **(build detail)** A travel day is 8 hours. Arrival date = `departure date + (ceil(total hours ÷ 8) − 1)` days, and never earlier than the departure date.

### Options per mode

The table lists, for each mode, who travels, the legs counted towards arrival, the departure date, and the cost.

| Mode | Who travels and legs | Departure | Cost |
|---|---|---|---|
| **Staff on public transport** | A worker from the recipient: recipient → donor → recipient. Arrival is when they get back. | Tomorrow | per-km fare × total km of both legs |
| **Informal** | A courier: donor → recipient. Only if the route is at most `informal_max_km` (15). | Tomorrow | fixed fee |
| **District vehicle (planned trip)** | store → donor → recipient → store. Arrival counts up to the recipient; the donor leg is skipped when the donor is the store. | Each planned trip from tomorrow onwards that isn't cancelled | per-km × the whole loop |
| **District vehicle (unplanned trip)** | Same route as a planned trip. Flagged as needing fuel and the District Medical Officer's approval. | The day after tomorrow | per-km × the whole loop |

**Reliability:**
- A planned trip uses that trip's reliability.
- An unplanned trip and the other modes use the reliability in `modes.csv`.

**Constraints**, which make an option *impossible* with the reason stated:
- **No route** for the mode. Say why, for example "seasonal track closed in the rains".
- **Informal distance limit** exceeded.
- **Cold chain:** a cold-chain medicine needs a mode that can carry a cooler box (the district vehicle only).
- **Capacity:** `quantity × weight per pack > max load`.

**Timing:**
- **Lead time** = arrival date − today, in days.
- **Arrives in time** = `lead time + safety_margin_days (2) < days until the recipient's stock-out`.

**Option ids** **(build detail)** look like `public_transport:market>mine_road:2027-01-16` (mode, donor, recipient, departure). Impossible options are listed with their reasons, so the agent can explain an Escalation.

## 5. Checking a Proposal

A Proposal is valid only if every rule below holds.

**Shape by type:**

| Type | Must have |
|---|---|
| `transfer_plan` | At least one transfer and no escalation |
| `escalation` | An escalation and no transfers |
| `partial_plus_escalation` | Both |

**Each transfer:**
- It uses a possible option for its donor, recipient, medicine and quantity.
- The option arrives in time.

**Quantities:**
- A donor's transfers in total don't exceed its Surplus + Borrowing.
- The tier is `borrowing` exactly when the donor's quantity goes over its Surplus.
- Short-dated stock follows the rule in section 3.

**Reliability:** if an option's reliability is below `backup_reliability_threshold` (0.70), the transfer names a backup: an option that is possible, arrives in time, and goes by another mode or on another date. If no such option exists for any donor, the plan is still valid, with the warning "no backup option exists".

**Coverage:**
- A `transfer_plan` covers the quantity needed in full.
- A `partial_plus_escalation` covers part of it.
- The escalation requests at least the quantity still missing.

The check reports whether the Proposal is valid, its errors, the quantity needed, the total transferred, the shortfall, and the days of stock it adds for the recipient.

## 6. Settled details

The independent hand-check (`tests/hand/baseline_working.md`) found these points unclear. Each is settled as below, and the core follows it.

**Dates and the history window**
1. The AMC window is the 3 (or 6) calendar months ending with the reading's month. For a reading on 31 December, that's October to December.
2. "Days in month" means calendar days. The 30 in the AMC formula is a constant.
3. Days between dates are whole calendar days. "Earlier than" is strict. Handling order uses unrounded days until stock-out; 2 decimals are for display only.

**Donors**
4. The District store has no AMC, so it has no Max, Min or keep level. Its Surplus is its reading quantity minus reservations, not reduced for days since the reading.
5. The keep level uses the donor's *expected* resupply date (scheduled + delay allowance).

**Transport**
6. The rainy gravel multiplier applies to every mode's driving time, not to waiting time.
7. Routes are chosen by shortest distance (km). Each leg is routed separately.
8. Public transport's arrival uses the hours of both legs. Its route lists the whole trip (recipient → donor → recipient).
9. Informal transport is allowed for routes of **at most** `informal_max_km`.
10. An impossible option has no timing or cost; only its mode, departure and reason mean anything.
11. "From tomorrow onwards" includes tomorrow. Trips that arrive too late are still listed, with "in time" false.
12. **km and loop km:**
    - `km` is the distance travelled up to arrival.
    - `loop_km` is the whole distance the trip covers, and the cost is based on it.
    - For the district vehicle, the return to the store counts in `loop_km` and cost, not in arrival time.
    - For public transport, both are the round trip.
13. An empty `max_load_kg` means no load limit.

**Edge cases**
14. When AMC is 0: months of stock are infinite, so the status is overstocked, unless stock is 0 (stocked out).
