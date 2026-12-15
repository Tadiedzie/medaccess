# medaccess

[![tests](https://github.com/Tadiedzie/medaccess/actions/workflows/tests.yml/badge.svg)](https://github.com/Tadiedzie/medaccess/actions/workflows/tests.yml)

**A medicine access agent for rural clinics.** It reads stock across a district, projects which medicines will run out before the next resupply, finds stock other facilities can spare, checks the transport that actually exists, and proposes a transfer, or an escalation beyond the district, for the District Pharmacy Manager to approve.

> **All data is synthetic.** "Demo District" and its clinics are fictional; no real facility is described, and no patient data is used. Numbers marked `illustrative` in the data are plausible round figures, not official values.

## Why

In rural Zimbabwe, one clinic often runs out of an essential medicine while another nearby holds more than it can use. Even when that's known, moving stock is hard. NatPharm resupplies clinics about once a quarter, often late. The district vehicle runs a couple of times a month when there's fuel. Some clinics are cut off by the rains. medaccess works within those limits: every number comes from the same min/max rules clinics already use (the ZAPS system), and **a person approves every plan before anything is sent**.

## Quickstart

Needs Python 3.11 or newer.

```bash
git clone https://github.com/Tadiedzie/medaccess.git
cd medaccess
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

On Windows, clone into a short folder path (for example `C:\code\medaccess`). Windows limits file paths to 260 characters by default, and a very deep folder can make `pip install` fail.

**1. No API key: see the district and watch a recorded agent run**

```bash
medaccess status                              # stock status table, no AI
medaccess status --scenario river-cutoff      # the rains cut a clinic off
medaccess check                               # checks the district's data files, no AI
medaccess replay recordings/oxytocin-cutoff.json
```

`replay` plays back a real recorded run, screen by screen, pausing for Enter. It makes no API calls.

**2. With an API key: run the agent yourself**

```bash
export ANTHROPIC_API_KEY=sk-ant-...           # Windows PowerShell: $env:ANTHROPIC_API_KEY = "sk-ant-..."
medaccess run --scenario baseline
```

For each projected stock-out you see the agent's tool steps, then its proposal. You can then **a**pprove it, **r**eject it with a reason, or ask for a re**v**ision in plain words (for example "don't borrow from Valley, they have a measles campaign"). Approved plans produce draft documents under `runs/`. Nothing is sent anywhere.

Options:
- `--model claude-sonnet-5-5` and `--effort medium` change the model and effort (defaults are in `config.toml`).
- `--record my-run.json` saves the run for `replay`.

**3. Tests**

```bash
pytest              # the domain core and the whole flow; no key needed
pytest -m agent     # the real model on all 8 scenarios (costs a few cents)
```

## Scenarios

Each scenario is a small override of the baseline district (`scenarios/*.toml`). Run `medaccess scenarios` to list them.

| Scenario | What happens | Expected proposal |
|---|---|---|
| `baseline` | Mine Road runs short of amlodipine; Market Clinic has Surplus on the kombi route | Transfer by staff on public transport |
| `malaria-peak` | Rainy-season malaria: Hilltop is low on AL, and has no kombi service | Transfer by district vehicle |
| `borrowing` | Mine Road is short of metformin and nobody is above Max | Transfer with flagged Borrowing |
| `river-cutoff` | The rains close River Crossing's track; it runs short of ORS | Informal transport on the footpath from Valley |
| `river-cutoff-dry` | The same shortage in the dry season | District vehicle instead |
| `oxytocin-cutoff` | Oxytocin (cold chain) at the cut-off clinic | Escalation: nothing can get there |
| `vehicle-cancelled` | Hilltop short of TLD; the planned vehicle trip is cancelled | Partial transfer plus Escalation |
| `short-dated` | Market holds amoxicillin it can't use before expiry | Moves the short-dated stock first |

## Use your own district

Demo District is a folder of spreadsheet files (CSV). To run medaccess on your own clinics, copy that folder, fill in your own rows, and check them:

```bash
medaccess check districts/my-district
```

The checker lists every problem with its file, row and column, in plain words. It catches what spreadsheet programs do to data, such as a date saved as `31/12/2026`, and what would quietly weaken a forecast, such as a clinic with no usage history.

**[`docs/your-district.md`](docs/your-district.md) is the full guide**: the steps, what goes in every column, and what to update each month. No patient data is needed.

## How it works

```
 data/baseline/*.csv ──► domain core (src/medaccess/core) ──► 5 tools ──► Claude (Tool Runner)
 scenarios/*.toml        forecast · donors · transport          │              │
 config.toml             plan checker (every rule)  ◄───────────┘              ▼
                                                              Proposal ──► District Pharmacy Manager
                                                                           approve / reject / revise
                                                                                  │
                                                              draft vouchers, emergency orders (runs/)
```

- **The domain core is deterministic.** It holds the forecasting, donor, transport and plan-checking rules, written out in [`docs/rules.md`](docs/rules.md). Every number the agent quotes comes from it.
  - **Forecasting:** ZAPS average monthly consumption, projected stock-outs against the expected resupply date, and stock statuses.
  - **Donors:** Surplus (stock above Max) first, then Borrowing (down to Min), short-dated stock, and reservations within a run.
  - **Transport:** routes over real roads, rainy-season closures, kombi routes, cold chain, load limits, lead times and reliability.
- **The agent** (Claude, through the Anthropic SDK's Tool Runner) gets one focused conversation per shortage and five tools:
  - `project_stock`
  - `find_donors`
  - `list_transport_options`, which also lists options that won't work, with the reason
  - `check_plan`
  - `submit_proposal`

  It refers to transport options by id, so it can't invent a date or a cost. `submit_proposal` runs the plan checker and sends any errors back for the agent to fix.
- **The CLI** (`rich` and `typer`) shows the status table, the agent's steps and each proposal, and asks the District Pharmacy Manager to decide.
- **The district checker** (`medaccess check`) sits beside the core and changes none of its rules. It reads the same files and reports what the rules would make of them.

Terms such as AMC, Surplus, Borrowing, Transport option and Escalation are defined in [`GLOSSARY.md`](GLOSSARY.md). The design decisions are in [`docs/spec.md`](docs/spec.md).

## Grounding

The rules and the shape of the district follow research on Zimbabwe's public-sector supply chain to rural clinics: [`docs/research/zimbabwe-supply-chain.md`](docs/research/zimbabwe-supply-chain.md). In short:
- Clinics are resupplied quarterly through ZAPS, with min 4 / max 7 / emergency order point 1 month of stock.
- Moving stock between facilities goes through the District Pharmacy Manager.
- The district vehicle and staff on public transport are how stock really moves.
- Medicines for high blood pressure and diabetes, and malaria products in the rains, are the common gaps.

## Limitations and roadmap

This is a demo on synthetic data. Not yet built:
- A day-by-day simulation clock, with trips that fail at random. (Today, a failed trip is written as a scenario.)
- A generated full district of 25–30 clinics. The model and generator already work for any number of clinics.
- Planning across several shortages at once. Today they are handled one at a time, most urgent first.
- Combining two pickups into one vehicle trip. Each transfer is costed as its own trip.
- The district hospital as a facility that uses up stock, a seasonal uplift for malaria forecasts, and tracking individual batches.
- Live integrations (eLMIS, DHIS2) and actually sending documents.
- Reading an `.xlsx` workbook directly, and more than three modes of transport. The other limits on your own data are listed in [`docs/your-district.md`](docs/your-district.md#what-this-version-cant-do-yet).

## License

MIT. See [LICENSE](LICENSE).
