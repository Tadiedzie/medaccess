# Medicine Access

Keeping essential medicines available at rural clinics in a district by moving surplus stock between facilities over the transport that actually exists, with a person approving every move.

## Language

**Stock-out**:
A facility holding zero usable units of a medicine.
_Avoid_: Shortage, running out

**Projected stock-out**:
A stock-out the forecast says will happen at a facility before its next scheduled resupply arrives.
_Avoid_: Predicted shortage, low stock

**District Pharmacy Manager**:
The district official who authorises moving medicines between facilities in the district. They are the agent's user and the only person who approves its proposals.
_Avoid_: The user, the district, admin, approver (as a standalone role name)

**Escalation**:
A request drafted by the agent for help from beyond the district (an emergency order to NatPharm plus a notice to the Provincial Pharmacist) when no transfer within the district can arrive before a projected stock-out. Like any proposal, it is approved by the District Pharmacy Manager before it is sent.
_Avoid_: Alert, escalating to the district

**Provincial Pharmacist**:
The provincial official who arranges stock transfers between districts.

**Transfer**:
Moving a stated quantity of one medicine from a donor facility to a recipient facility by one Transport option, approved by the District Pharmacy Manager.
_Avoid_: Delivery, shipment, redistribution (for a single move)

**Transfer plan**:
One or more Transfers that together cover one projected stock-out.

**Proposal**:
What the agent puts to the District Pharmacy Manager for one projected stock-out: a Transfer plan, an Escalation, or a partial Transfer plan plus an Escalation for the remainder. It is approved, rejected, or sent back for revision.
_Avoid_: Recommendation, suggestion

**Transport option**:
One concrete way to carry a Transfer: a mode (district vehicle, staff on public transport, or informal), a departure date and a route, with its lead time, capacity, cost and reliability.
_Avoid_: Vehicle, trip (unless that is meant)

**Stock reading**:
A facility's stock on hand for one medicine, as of a stated date (usually its last monthly report). It is never assumed to be live.
_Avoid_: Current stock, live stock

**District store**:
The medicine stock the District Pharmacy Manager holds at the district hospital. It is the hub that redistribution runs through, and the fallback source before an Escalation.
_Avoid_: District warehouse, hospital pharmacy

**AMC (average monthly consumption)**:
A facility's monthly usage of one medicine over the last 3 months (6 for seasonal products), adjusted for days it was stocked out.
_Avoid_: Usage rate, demand

**Min / Max**:
A facility's minimum and maximum stock levels for a medicine, as months of AMC (4 and 7 under ZAPS).

**Expected resupply date**:
The date a facility's next routine NatPharm delivery is expected to arrive: the scheduled date plus a delay allowance.
_Avoid_: Next delivery (when the delay allowance is meant)

**Stock status**:
The ZAPS classification of one facility's stock of one medicine: stocked out, at emergency order point, understocked, adequate, or overstocked.

**Surplus**:
Stock a donor holds above its Max. Moving it never puts the donor at risk.
_Avoid_: Excess (when borrowing is meant), spare stock

**Borrowing**:
Taking stock from an adequately stocked donor down to its Min, when surplus is not enough. Always flagged in the plan.

**Baseline district**:
The synthetic Demo District as generated: its facilities, medicines, history and transport, in a realistic, mildly stressed state.

**Scenario**:
A named, small set of changes on top of the baseline district (a demo date, changed stock readings, a cancelled trip) that sets up one situation for the agent to face.
_Avoid_: Test case, crisis (as the name of the mechanism)

**Lead time**:
How long a transfer takes from approval to the stock arriving at the receiving facility. A transfer "arrives in time" when its lead time is shorter than the days until the projected stock-out.
_Avoid_: Delivery time, ETA
