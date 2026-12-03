# medaccess design spec

This spec was worked out as a series of decisions before any code was written: a "Wayfinder map" of 12 questions, resolved one at a time with the project owner. It records what was decided and why. The calculation rules are in [`rules.md`](rules.md) and the vocabulary is in [`../GLOSSARY.md`](../GLOSSARY.md).

**Destination:** a public demo in which a stranger runs the agent on a synthetic one-district dataset, watches it detect a projected stock-out, and sees it propose a realistic transfer plan, or an Escalation, that a person approves.

**Principle:** keep the demo small, but take no shortcut that would block a real district of 25–30 clinics. The clinic count comes from the data, not the code.

## 1. Grounding: how Zimbabwe's rural clinics get medicines

Research on the public-sector supply chain ([`research/zimbabwe-supply-chain.md`](research/zimbabwe-supply-chain.md)) found:
- **Supply:** NatPharm resupplies clinics quarterly through ZAPS, using forced min/max ordering (min 4, max 7, emergency order point 1 month of AMC).
- **Systems:** paper stock cards are counted monthly; eLMIS only partly covers clinics.
- **Redistribution** goes through the District Pharmacy Manager.
- **Transport:** the district vehicle and staff on public transport are how stock really moves.
- **Gaps:** chronic-disease and malaria medicines are the common shortages.

The research is used as it stands.

## 2. Point of view and approval

- **The agent takes a district-wide view.** Its user is the **District Pharmacy Manager**, the only approver. Donor clinics are named and informed; they don't sign off.
- **An Escalation goes beyond the district:** an emergency order to NatPharm plus a notice to the Provincial Pharmacist, approved like any plan.
- **Stock readings are always dated.** The agent never assumes live stock.
- **The District store** at the district hospital is a hub. It holds stock and sends it out; it doesn't consume stock.

## 3. Stack

- **Python** with the Anthropic SDK's **Tool Runner**, running locally. Managed Agents was considered and not chosen: every tool is local, and someone else should need only an API key.
- **Model:** Claude Opus 5.5 by default at effort `high`, switchable in config or on the command line.
- **Layout:** a deterministic domain core, a thin agent layer and a CLI.
- **Data and display:** CSV data, `rich` for display.
- **Record and replay**, as a safety net for live presentations.

## 4. Transport

- **Three modes the agent can propose:**
  - The **district vehicle**, on planned trip dates or a flagged unplanned trip. Route: store → donor → recipient → store.
  - **Staff on public transport:** a worker from the recipient makes a round trip, on kombi routes only.
  - **Informal** (bicycle, motorbike, scotch cart): flagged non-standard, at most 15 km.
- **Not things the agent can book:** NatPharm's routine delivery is the clinic's resupply date, and its emergency order is part of an Escalation.
- **Lead time and timing:** lead time = days until departure + travel time. Planning is deterministic. A transfer arrives in time only with a 2-day safety margin.
- **Reliability, capacity and cost** are shown on every option. A backup is required below 70% reliability when an independent one exists.
- **Constraints:** cold chain (oxytocin) goes by district vehicle only, and expiry is respected.
- **Rainy season** (November to March): gravel roads are slower and seasonal tracks are closed to vehicles.

## 5. Forecasting and donors

- **Consumption:** ZAPS AMC over 3 months (6 for seasonal products), adjusted for days stocked out.
- **Projected stock-out:** stock runs out before the expected resupply (the scheduled delivery plus a 14-day delay allowance).
- **Quantity needed:** enough to last until resupply plus a 14-day buffer.
- **Donors:** **Surplus** (stock above Max) first; **Borrowing** (down to Min) only when needed, and always flagged. Short-dated stock moves first.
- **Order:** most urgent first, ties broken by VEN class.
- **Display:** ZAPS stock statuses open the demo.

## 6. The dataset

- **Demo District:** a fictional district with the District store and five landmark-named clinics, each playing a role:

  | Clinic | Role |
  |---|---|
  | Market Clinic | The natural donor |
  | Mine Road Clinic | Chronic-disease gaps |
  | Hilltop Clinic | Remote, high malaria |
  | Valley Clinic | Neighbour of River Crossing |
  | River Crossing Clinic | Cut off in the rains, except by the footpath from Valley |

- **Medicines:** 10 tracer medicines with illustrative VEN classes.
- **History:** 6 months of monthly records.
- **Generation:** a seeded generator, with its output committed. The baseline date is mid-January.
- **Scenarios** are override files on top of the baseline.

## 7. The demo run

- **One run per scenario,** with no day clock yet.
- **Screens:**
  1. The status table.
  2. The ranked projected stock-outs.
  3. For each one: the agent's tool steps, a **Proposal** panel, and a decision.
- **A Proposal** is a transfer plan, an Escalation, or a partial transfer plus an Escalation.
- **Decisions:** the District Pharmacy Manager can approve, reject with a reason, or **revise** in plain language.
- **After approval:** stock is reserved, the decision is logged, and draft documents are written. Nothing is sent.
- **Record and replay** advance on Enter. One CLI does everything: `medaccess`.

## 8. The agent's tools

- **One conversation per projected stock-out.**
- **Five tools** backed by the core:
  - `project_stock`
  - `find_donors`
  - `list_transport_options`, which includes impossible options with reasons
  - `check_plan`
  - `submit_proposal`
- **The Proposal refers to option ids,** never retyped numbers.
- **Documents are rendered from templates.** The system prompt sets the preference order:
  1. Surplus
  2. Borrowing
  3. Partial transfer plus Escalation
  4. Escalation alone

  It also prefers standard transport over informal.

## 9. Proving it works

- **8 reference scenarios,** each with one shortage and an expected Proposal type:
  - `baseline`
  - `malaria-peak`
  - `borrowing`
  - `river-cutoff`
  - `river-cutoff-dry`
  - `oxytocin-cutoff`
  - `vehicle-cancelled`
  - `short-dated`
- **Core tests:**
  - Exact-number tests on the core. Two scenarios are checked against numbers an independent agent derived from `rules.md` alone.
  - Golden values for the rest.
  - Tests that prove the data rules out the wrong outcome.
- **Agent checks:** structural only (`pytest -m agent`).

## 10. Public setup

- **Installation:** `pip install -e`, and `medaccess status` works without a key.
- **Recordings** of the scenarios are shipped, so anyone can replay the agent with no key.
- **Docs:** a README with three quickstart paths, and an `AGENTS.md` for coding agents.
- **License and CI:** MIT, with CI on the core tests.

## Out of scope (for now)

- Live integrations (eLMIS, DHIS2, NatPharm) and actually sending messages.
- Patient data, and more than one district.
- A day-by-day simulation clock, joint optimisation across shortages, a full 25–30-clinic dataset, the hospital as a facility that consumes stock, controlled-drug rules, and tracking individual batches.
