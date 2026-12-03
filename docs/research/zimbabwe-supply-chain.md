# Zimbabwe public-sector medicine supply chain to rural clinics: current state

Research for ticket `01-zimbabwe-supply-chain-current-state`. Researched 2026-12-03.
Purpose: make the demo's synthetic district, forecasting rules and transport model realistic. Nothing here should be read as a description of any real facility.

## Reliability note (read first)

- The most detailed primary source is the **ZAPS Standard Operating Procedures manual (MoHCC, updated May 2016)** [S1]. It is ten years old. Later sources [S3, S6, S7] confirm that ZAPS, quarterly ordering and NatPharm delivery are still the backbone, but **no newer edition of the SOP was found**, so the exact numbers (min/max, lead time) may have been revised since.
- The supply chain has been under heavy strain since 2025. NatPharm's managing director was reported as saying over 80% of its stock is donor-funded [S10, unverified snippet]. USAID funding was cut in early 2025 [S9, S10], and in February 2026 the US said it would wind down health aid altogether [S11]. In October 2026 the MoHCC permanent secretary put essential-medicine availability at "around 50 percent", against a 70% target [S8]. ZAPS was described as "mostly under direct donor funding support" [S3]. **Any 2016-era "the system runs every 90 days" assumption should be treated as the design, not what happens now.**
- Several news sources (Herald, AllAfrica) blocked automated fetching. Where a claim comes only through a republication or search snippet, that is flagged.

## 1. Who supplies clinics, and how often

**NatPharm** (National Pharmaceutical Company, a parastatal) is mandated to "procure, warehouse, and distribute medicines and medical supplies destined for consumption at public health facilities" [S3]. It supplies more than 1,700 public facilities [S6, S7] and operates regional branches (the SOP names Harare and Mutare, and refers to "inter-branch transfers") [S1, S2].

**The Zimbabwe Assisted Pull System (ZAPS)** is the main channel to primary care facilities [S1, S3]:

- It replaced four older parallel systems [S2]:
  - **DTTU** (Delivery Team Topping Up): a "rolling warehouse" that pushed family planning, HIV test kits and PMTCT ARVs to about 1,600 sites.
  - **ZIP/PHCP** (Zimbabwe Informed Push / Primary Health Care Package): pushed malaria and TB products and 26 other essential medicines.
  - **ZADS**: a pull system for ARVs.
  - **EMPS**: a requisition system for "all other essential medicines".
- It was piloted in Manicaland for 12 months, and MoHCC decided to "rollout the system to all provinces starting in 2016" [S1].
- It is **two-tiered: NatPharm, then the health facility**. "Health facilities place orders and are re-supplied every three months (every quarter)" [S1]. The PMI FY2024 profile still describes it as "assisted quarterly ordering, delivery, and reporting" [S3], and a 2026 report says facilities "mainly order on a quarterly cycle" [S7].
- It covers family planning, HIV test kits and ARVs, malaria medicines and RDTs, first-line TB medicines, therapeutic feeds, and "Essential medicines: medicines used at C level" (C = primary care level of the national list) [S1].

**How a ZAPS round works** [S1, Table 2]:

1. **Ordering team.** A district pharmacy manager (DPM/PM) and a driver visit every facility in the district. Large districts are split into ordering units of about 30 facilities.
   - Transport and per diem have to be requested from the District Medical Officer (DMO) at least a month ahead.
   - Facilities are told the schedule at least two weeks ahead.
   - All orders for a unit should be taken within **10 days**.
2. **Orders and the AutoOrder tool.** At each facility the team re-counts a random 10% of products and enters the data into a laptop tool, **AutoOrder**, which calculates order quantities.
   - Usable district surplus can be issued on the spot.
   - The team collects excess and short-dated stock.
3. **NatPharm processing.** NatPharm picks and packs within **5 days** of receiving the orders.
4. **Delivery.** NatPharm's delivery team (dispatch assistant and driver) delivers within **5 days**, "as per routing schedule".
5. **Paperwork.** The facility signs the NatPharm Tax Invoice.

**Hospitals** (district and mission) also order quarterly, under a pull system. NatPharm's stated target is delivery within 30 days, but deliveries "can take six to eight months". The stated emergency-order target is 72 hours, "depending on stock availability and order size" [S6]. That claim comes from a June 2025 Sunday Mail article, read through a Bulawayo24 republication.

**Community level:** facilities resupply village health workers (CHWs) from their own stock [S3].

## 2. How stock levels are set

ZAPS is a **"Forced Ordering Maximum/Minimum inventory control system"**: every facility must order at the end of each review period and "will be topped up to the maximum level during delivery" [S1].

**Parameters from the SOP** (Table 1 and Table 5a [S1]; the Table 1 layout was garbled in the text extraction, but Table 5a confirms the values):

| Parameter | Value |
|---|---|
| Lead time | 1 month |
| Review period | 3 months |
| Safety (buffer) stock | 2 months |
| Minimum stock (facility) | **4 months** |
| Maximum stock (facility) | **7 months** |
| Emergency order point (EOP) | **1 month** |

**Decision rules (monthly stock-status check)** [S1, §4.3]:

| Months of stock | Status | Action |
|---|---|---|
| Between 4 and 7 | Adequate | No action |
| Between 1 and 4 | Understocked | Discuss with the PM |
| 1 or less (at or below EOP) | Understocked, at EOP | Place an emergency order |
| More than 7 | Overstocked | Contact the district for redistribution |

**How the numbers are worked out** [S1]:

- **Physical count:** done at the end of every month ("on the 30th").
- **Stock cards:** record min, max and EOP *quantities*, which are AMC × months. They are updated every time an order is submitted.
- **New products:** wait until there are two months of dispensing data before setting min/max.
- **Seasonal items** (for example malaria): "consider 6 months of data".
- **AMC:** calculated by AutoOrder from consumption, adjusted for "days stocked out". Losses and adjustments are recorded separately.
- **Expiry:** stock expiring within 3 months is reported separately. It should be redistributed to a facility that can use it, and if that is not possible the order is increased.
- **Excess removal:** the PM may leave excess in place "if the excess is likely to be consumed in a two month period".

**Emergency orders** [S1, Job Aid 9]:

- Triggered when stock on hand is at or below 1 × AMC.
- Not placed if a ZAPS delivery will arrive before the facility stocks out.
- The facility phones the PM, who verifies the level.
- "If the PM has the stock at the district hospital, he/she supplies the health facility". Otherwise the PM sends a NatPharm Requisition/Issue Voucher (RIV) to NatPharm.

**Conflicting older figures:**

- A USAID document on the DTTU era (via a search snippet only; the PDF host was unreachable) gives **min 2 / max 4 months, EOP 1 month** [S12, unverified].
- A trade-press description says DTTU sites were "topped-up to a maximum stock level of six months" [S12b].
- The 2015 baseline evaluation used **3–6 months as "appropriately stocked"** for DTTU/ZIP [S2].
- Treat 4/7/1 (ZAPS) as current policy and the others as history.

**What actually happens:** the evaluation found only 19–27% of facilities "appropriately stocked". Overstocking ran from 18% to 51% of facilities [S2]. PMI describes "constant understocks in some facilities and overstocks in others" [S3]. Imbalance, not just absolute shortage, is a recognised problem, which matters for a lateral-transfer demo.

## 3. Information systems

| System | What it holds | Level | Status |
|---|---|---|---|
| **Stock card** (paper) | Per product: receipts, issues, losses and adjustments (types: E-expired, D-damaged, TI-transfer in, TO-transfer out, F-found, L-lost, S-stolen, EO-emergency order), balance, min/max/EOP quantities [S1] | Facility | Current |
| **Facility Worksheet / Facility Order Form** (paper, 4-part carbon) | Stock on hand, losses and adjustments, days stocked out, quantity expiring in 3 months, AMC, quantity to order. Copies go to NatPharm, central LMIS, the PM and the facility [S1] | Facility to NatPharm | Quarterly |
| **AutoOrder** (laptop, synced to NatPharm's Navision ERP) | Same data, plus computed AMC, max and order quantity [S1] | Ordering team | Current at least to 2016; probably superseded by eLMIS where rolled out |
| **Issue/Receipt Voucher** | Any stock movement between facilities, or between a facility and the district [S1] | Facility / district | Current |
| **eLMIS** (MoHCC) | Electronic stock and consumption reporting, with reporting moving from quarterly to **monthly** [S3] | Started at district hospitals in 2020; phased rollout to all public facilities "planned through 2024" [S3] | **Coverage of rural clinics is unknown.** No 2025–26 coverage figure was found. A UNDP/Global Fund 2024 report cites low system usage and power outages (search snippet only) [S13]. Government says eLMIS lets managers "view stock available at health facilities to aid decision-making in redistributions" (Herald, via search snippet) [S14] |
| **NatPharm serialised track-and-trace** | Batch, quantity, destination and vehicle per consignment. Barcoded manifests are scanned on receipt. Flags idle stock for redistribution [S7] | Warehouse to facility | Being tested ahead of a pilot (Sept 2026); to be integrated with eLMIS [S7] |
| **DHIS2** (HMIS) | Monthly aggregate *service* data, paper at facility level and entered at district level. Weekly IDSR disease data by SMS [S3] | District entry | Current. **No evidence that DHIS2 holds facility stock data**: treat it as a source of disease and demand signals, not stock |
| **VMAHS survey** | Quarterly independent facility survey (UNICEF/CCORE) of vital-medicine, antibiotic, vaccine and sundry availability [S15, S16, S17] | Sample of facilities | Ran from 2009 to at least 2022 [S17]. Not an operational system |

## 4. Lateral transfer (facility to facility)

**It is permitted and is built into the forms, but it is routed through the district rather than arranged clinic to clinic:**

- The LMIS defines adjustments to include "quantities transferred between facilities (borrowed/returned)". The stock card has TI and TO codes [S1].
- The Issue/Receipt Voucher exists "to record any stock transactions between facilities (for example the collection of excess or short dated stock from the facility by the district)" [S1].
- The **District Medical Office "retrieves and redistributes excess usable stock"**. Overstocked facilities "should contact the district for redistribution" [S1].
- During ordering rounds the team "picks up from the district, selected usable stock for redistribution", issues it to facilities that need it, and removes excess [S1].
- For emergencies, the PM supplies from district hospital stock if it is available [S1].
- **Inter-district and inter-provincial transfers** are facilitated by the **Provincial Pharmacist** [S1]. NatPharm handles inter-branch transfers [S1].
- The SOP has no explicit rule letting one clinic send stock directly to another clinic without the district. "Borrowed/returned" suggests informal borrowing happens and is meant to be recorded. **Inference:** the realistic authoriser for a clinic-to-clinic transfer is the **District Pharmacy Manager**, acting for the DMO.

## 5. Transport between facilities

**What actually exists:**

- **Scheduled NatPharm delivery trucks** run once per quarterly round, by routing schedule [S1].
  - NatPharm reports an "aging vehicle fleet, rising maintenance costs, and fuel shortages", which "hamper service, especially in remote areas" [S6].
  - In the old system "both systems rely on the same vehicles, so any delay in one delivery run affects the other" [S2].
  - One whole ZIP delivery run was skipped at the end of 2013, and availability fell to 73% [S2].
- **District vehicle for the ordering team** (pharmacy manager and driver), once a quarter, subject to DMO approval of transport and per diem a month ahead [S1]. This is the main vehicle that can carry redistributed stock.
- **Facility staff on public transport.** The 2015 costing explicitly budgets "Facility Emergency Order Public Transport to Pick up Commodities" and "Facility Public Transport to Pick Up Commodities" for EMPS orders [S2]. Clinic staff collecting emergency stock by bus or kombi is therefore a documented, normal pattern.
- **Roads and distance:**
  - In rural Chipinge, "the dirt road network makes some health facilities hard to reach, especially during the rainy season". Sample transport from the farthest clinics to the district hospital took "2 to 3 days", and sites more than 90 minutes' drive from the district capital were excluded from a pilot [S18].
  - Patients walk 15–20 km to clinics in Gokwe North [S19]. Ambulances are scarce, and ox-drawn scotch carts are used [S20].
  - These are news and NGO accounts, not systematic data.
- **Effect on stock-outs:** a peer-reviewed analysis of MoHCC 2018–20 stock-out data found stock-outs higher in areas with "poor road infrastructure", at clinics, in rural areas, at facilities with "a long time for drug delivery", and at facilities with previous stock-outs [S5].

**Reliability (synthesised):**

- In 2013–14, on-time (≤ 90-day) visits were generally above 80%, with bad quarters at 45% and 68% late [S2].
- By 2025 hospital orders could take 6–8 months against a 30-day target [S6].
- No current on-time delivery figure for clinics was found.

## 6. Which essential medicines stock out most at rural clinics

There is no recent public, product-level dataset for rural clinics. The evidence is a patchwork:

- **Antihypertensives and diabetes medicines (NCDs):**
  - "The commonest challenge... was antihypertensive medication stock-outs at the clinic" (Matabeleland South) [S21].
  - A 31% defaulter rate was linked to "recurrent stock-outs of antihypertensive medicines" [S22].
  - In Chipinge, NCD supply was "inadequate and inconsistent, with frequent stock outs", and patients bought medicines privately [S18].
  - In 2026 the permanent secretary named NCD commodities as short [S8].
  - **This is the most consistently reported rural gap.**
- **Malaria RDTs and ACTs (artemether-lumefantrine):**
  - In 2013 Q1–Q3, 13–35% of ZIP facilities were stocked out of mRDTs or AL at the delivery team's visit [S2, Appendix 2].
  - In 2025–26 village health workers report receiving no or few malaria test kits and drugs after the aid cuts [S23].
- **TB (RHZE):** facility stock-out rates were in the low single digits to mid-teens in 2013 [S2, Appendix 2].
- **ARVs:** 2013–14 stock-out rates for individual ZADS ARV regimens ran at 4–42% of sites by period [S2, Appendix 3]. A 2025 report warned of ARV depletion after USAID's exit [S9]. The minister cited "between six and 30 months" of ARV stock [S10].
- **Antibiotics and basics:**
  - VMAHS tracked amoxicillin, cotrimoxazole and other "selected antibiotics" and sundries [S16].
  - The government cited 88% of facilities with ≥ 80% of selected antibiotics in Q2 2022, a figure disputed by MPs, who cited a hospital with no paracetamol or bandages [S17].
  - A widow reported a clinic short of malaria drugs, and a family reported "no drugs" for labour induction (oxytocin/misoprostol-type products) [S10].
- **System-wide:** availability is around 50% (Oct 2026) [S8]. Before that, the Health Development Fund had targeted 80% availability "in all rural health facilities" by 2020 [S16].

## Open questions / flags

1. Whether the 4/7/1-month ZAPS parameters are still in force. A post-2016 SOP or eLMIS configuration would confirm this.
2. Current eLMIS coverage of rural health centres. The figure "1,643 of 3,200 sites" that appears in some search results is **Zambia**, not Zimbabwe; do not reuse it.
3. Whether ZAPS ordering rounds still run every quarter after the 2025–26 donor withdrawal. NatPharm's 2025 statement suggests long delays [S6].
4. Whether facilities can still use Results-Based Financing grants for local emergency purchases. This was historically funded through UNICEF/HDF [S16]; current status unknown.

## Sources

- **S1** MoHCC / NatPharm. *Standard Operating Procedures Manual for the Management of the Zimbabwe Assisted Pull System (ZAPS) for Health Commodities to Primary Health Care Facilities and Hospitals.* Updated May 2016. Reproduced in the I-TECH/UW HIT participant handbook: https://depts.washington.edu/edgh/zw/hit/web/project-resources/supply_chain_management_sop.pdf
- **S2** Rosen J.E., Bem J., Wolf K. *Evaluation of the Zimbabwe Assisted Pull System (ZAPS): Baseline Report.* USAID | DELIVER PROJECT (JSI), Feb 2015: https://files.simpler.grants.gov/opportunities/719d818b-c9a4-4746-a3e7-f9c471f33608/attachments/47982b80-9fd7-4170-a9ae-6a33116221df/zimbabwe_assisted_pull_system_baseline_report.pdf
- **S3** U.S. President's Malaria Initiative. *Zimbabwe Malaria Profile, FY 2024*: https://mesamalaria.org/wp-content/uploads/2025/04/ZIMZABWE-Malaria-Profile-PMI-FY-2024.pdf
- **S4** GHSC-PSM Zimbabwe country profile (programme scope only): https://ghsupplychain.org/country-profile/zimbabwe
- **S5** Chari A., Kamninga T.M. "Spatial disparities in drug stock-outs in Zimbabwe." *Oxford Open Economics* 4 (2025), doi:10.1093/ooec/odaf004. Abstract only: https://econpapers.repec.org/RePEc:oup:ooecxx:v:4:y:2025:i::p:odaf004.
- **S6** Sunday Mail, 22 June 2025 (quotes from MoHCC PS Maunganidze and NatPharm MD Madzikwa), republished by Bulawayo24: https://bulawayo24.com/news/national/254252
- **S7** "NatPharm rolls out digital medicine tracker", 14 Sept 2026: https://www.zimbabwesituation.com/news/natpharm-rolls-out-digital-medicine-tracker/
- **S8** New Zimbabwe via AllAfrica, "Funding Gap in Health Sector Triggers Medicines Shortages", 11 Oct 2026: https://allafrica.com/stories/202610120030.html
- **S9** UNAIDS feature, 17 Mar 2025: https://unaids.org/en/resources/presscentre/featurestories/2025/march/20250317_Zimbabwe_fs ; AllAfrica, Feb 2025: https://allafrica.com/stories/202502210016.html (search snippet only)
- **S10** Health Policy Watch, "Health crisis looms for Zimbabwe following US withdrawal of health aid": https://healthpolicy-watch.news/health-crisis-looms-for-zimbabwe-following-us-withdrawal-of-health-aid/ . The ">80% of NatPharm stock donor-funded" quote was seen in search results attributed to related Health Policy Watch coverage; it was not found on this page when fetched, so treat it as unverified.
- **S11** AP via News4Jax, "US to end health aid to Zimbabwe after funding talks collapse", 25 Feb 2026: https://www.news4jax.com/health/2026/02/25/us-to-end-health-aid-to-zimbabwe-after-funding-talks-collapse/
- **S12** USAID document PA00KSCK (DTTU description; host unreachable, search snippet only): https://pdf.usaid.gov/pdf_docs/PA00KSCK.pdf . **S12b** SupplyChainBrain, "Public health goals met through VMI distribution system": https://www.supplychainbrain.com/articles/23714-public-health-goals-met-through-vmi-distribution-system (snippet only)
- **S13** UNDP, Global Fund PMU 2024 Annual Report (Zimbabwe), snippet only: https://www.undp.org/sites/g/files/zskgke326/files/2025-07/zwe_gf_pmu_2024_annual_report.pdf
- **S14** The Herald, "App improves drug management" (blocked; snippet only): https://www.herald.co.zw/app-improves-drug-management/
- **S15** TARSC & CCORE, *Comparison of the CMP and VMAHS 2009–2010*, Aug 2011: https://www.tarsc.org/publications/documents/CMP%20and%20VMAHS%20rep2011.pdf
- **S16** GoZ / development partners, *Health Development Fund Programme Document 2016–2020*, Aug 2015: https://www.unicef.org/zimbabwe/media/1031/file/Health%20Development%20Fund.pdf
- **S17** AllAfrica, "Essential Medicines Available in Public Hospitals – Says Govt – MPs Dispute", June 2023 (fetch blocked; via search summary): https://allafrica.com/stories/202306060107.html
- **S18** Frieden M. et al. "Setting up a nurse-led model of care for management of hypertension and diabetes mellitus in a high HIV prevalence context in rural Zimbabwe." *BMC Health Serv Res* 20:486 (2020): https://pmc.ncbi.nlm.nih.gov/articles/PMC7268639/
- **S19** Gavi VaccinesWork, "In rural Zimbabwe, 20 kilometres make the difference between life and death": https://www.gavi.org/vaccineswork/rural-zimbabwe-20-kilometres-make-difference-between-life-and-death
- **S20** ReliefWeb, "Zimbabweans facing difficulties accessing health care": https://reliefweb.int/report/zimbabwe/zimbabweans-facing-difficulties-accessing-health-care (snippet only)
- **S21** Community-based participatory research on hypertension, Matabeleland South: https://pmc.ncbi.nlm.nih.gov/articles/PMC6407440/ (snippet only)
- **S22** KAP study on hypertension, rural southern Zimbabwe, *PLOS ONE*: https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0215500 (snippet only)
- **S23** Al Jazeera, "Aid cuts and climate change drive deadly malaria surge in Zimbabwe", 28 May 2026: https://aljazeera.com/news/2026/5/28/aid-cuts-and-climate-change-drive-deadly-malaria-surge-in-zimbabwe

## Implications for the demo

These are proposals for later grilling sessions, not facts. Each one is anchored to a source above.

**Network shape**

- One synthetic district with **1 district hospital** (it holds the district pharmacy store and the District Pharmacy Manager) and **about 25–30 rural health centres**, which is one ZAPS ordering unit [S1].
- A NatPharm regional branch sits **150–300 km** away.
- Clinic-to-hospital distances of **10–80 km**, mostly gravel. In the rainy season (Nov–Mar), travel time on the worst roads is multiplied by **1.5–2×** [S18].

**Resupply**

- **Routine resupply interval:** 90 days, a quarterly ZAPS round [S1, S3, S7].
- **Lead time:** order to delivery is nominally **~3 weeks**: 10 days of ordering, 5 days of picking and 5 days of delivery [S1]. For forecasting, **plan with 1 month** [S1].
- **Delivery slippage** (to model reality):

  | Outcome | Share of rounds |
  |---|---|
  | On time (≤ 90 days) | ~70% |
  | 90–120 days | ~20% |
  | Over 120 days or skipped | ~10% |

  These shares draw on 2013–14 performance [S2] and are skewed worse for 2025–26 strain [S6, S8].

**Stock rules (per product, per clinic)**

- AMC = consumption over the last 3 months ÷ 3, adjusted for days stocked out. Use 6 months for seasonal items such as malaria products [S1].
- **Min = 4 × AMC, Max = 7 × AMC, EOP = 1 × AMC** [S1].
- **Order quantity at review** = Max − stock on hand, taking account of quantity expiring within 3 months [S1].
- **Monthly check:**
  - At or below EOP → emergency order, unless the next delivery lands before stock runs out.
  - Above Max → flag as a redistribution donor [S1].
- **Excess rule:** don't pull surplus that will be consumed within 2 months [S1].
- **Optional "harsh mode":** shorten the effective Max to about 4 months to reflect 50% national availability [S8] and partial order fills.

**Emergency and lateral transfer**

- **Authoriser:** the District Pharmacy Manager, for both emergency supply from district stock and clinic-to-clinic transfer [S1].
- **Paperwork:** an Issue/Receipt Voucher; the stock card logs TO at the sender and TI at the receiver [S1].
- **Emergency order to NatPharm:** target 72 h; model as **3–14 days**, and treat it as often unfillable [S6].

**Transport modes for the agent to choose between**

| Mode | Frequency | Typical time | Reliability | Notes |
|---|---|---|---|---|
| NatPharm delivery truck | Quarterly, scheduled | n/a | See slippage table | Can't be summoned ad hoc [S1, S6] |
| District vehicle | ~1–2 trips/month (assumption) | Same or next day when available | ~60% (fuel and vehicle availability) | With the Pharmacy Manager on board [S1, S6] |
| Staff by public transport | Kombi/bus on main roads, roughly daily | Half day to 1 day each way | Reliable on main roads, poor off-road | Small volumes only; costs bus fare [S2] |
| Informal | Ad hoc | Ad hoc | Low | VHW bicycle or scotch cart for the last km [S19, S20]; flag as non-standard |

**Tracer medicines (about 12)**

Chosen from the ZAPS product classes [S1], the products evaluated in [S2], and reported shortages [S8, S10, S18, S21, S23]:

1. Artemether-lumefantrine 20/120 mg (AL), seasonal
2. Malaria RDT, seasonal
3. Amoxicillin 250 mg dispersible tablets (child pneumonia)
4. Cotrimoxazole 480 mg tablets
5. Paracetamol 500 mg tablets
6. ORS sachets plus zinc 20 mg (diarrhoea co-pack)
7. Oxytocin 10 IU injection (cold chain)
8. TLD: tenofovir/lamivudine/dolutegravir 300/300/50 mg (ARV)
9. HIV rapid test kit
10. RHZE 150/75/400/275 mg (TB first line)
11. Amlodipine 5 mg or hydrochlorothiazide 25 mg (hypertension): the most frequent real-world stock-out
12. Metformin 500 mg (diabetes)
13. Medroxyprogesterone (Depo-Provera) 150 mg injection (family planning), optional

TLD, oxytocin, amoxicillin dispersible, metformin and Depo-Provera were chosen as typical present-day primary care products. None of the sources lists them as named Zimbabwe tracers.

**Synthetic stock-out baselines**

- Seed about **10–30% of clinic-product pairs as below Min** at simulation start.
- Seed **5–15% at zero stock**, weighted toward NCD medicines and malaria products in rainy season [S2, S5, S18, S23].
- Seed **20–40% above Max** to create redistribution opportunities [S2, S3].
