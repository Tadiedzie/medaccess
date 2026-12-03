"""Independent calculation of expected numbers, written by a separate checker
agent from docs/rules.md, config.toml and the data files only, without reading
the domain core.

Usage: python independent_calc.py <output.json>   (baseline expected numbers)
The engine (District, forecast, donors, options) is also used by
independent_calc_scenario.py.
"""
import calendar
import csv
import heapq
import json
import math
import os
import sys
import tomllib
from datetime import date, timedelta

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
D = os.path.join(R, "data", "baseline")
CFG = tomllib.load(open(os.path.join(R, "config.toml"), "rb"))
SR, PL, SE = CFG["stock_rules"], CFG["planning"], CFG["season"]


def r4(x):
    return None if x is None else round(x, 4)


def rd(f):
    return list(csv.DictReader(open(os.path.join(D, f), encoding="utf-8")))


class District:
    def __init__(self, scenario=None):
        dist = tomllib.load(open(os.path.join(D, "district.toml"), "rb"))
        self.today = dist["demo_date"]
        self.facs = {r["id"]: r for r in rd("facilities.csv")}
        self.meds = {r["id"]: r for r in rd("medicines.csv")}
        self.reads = {(r["facility_id"], r["medicine_id"]): dict(r) for r in rd("stock_readings.csv")}
        self.cons = {}
        for r in rd("consumption.csv"):
            self.cons.setdefault((r["facility_id"], r["medicine_id"]), {})[r["month"]] = r
        self.deliv = {r["facility_id"]: date.fromisoformat(r["scheduled_date"]) for r in rd("natpharm_deliveries.csv")}
        self.modes = {r["id"]: r for r in rd("modes.csv")}
        self.segs = rd("road_segments.csv")
        self.trips = rd("vehicle_trips.csv")
        if scenario:
            # Each [[stock]] entry replaces quantity (and short-dated fields), keeping as_of.
            for s in scenario.get("stock", []):
                r = self.reads[(s["facility"], s["medicine"])]
                r["quantity"] = str(s["quantity"])
                r["short_dated_quantity"] = str(s.get("short_dated_quantity", 0))
                exp = s.get("short_dated_expiry", "")
                r["short_dated_expiry"] = exp.isoformat() if isinstance(exp, date) else str(exp)
            if "demo_date" in scenario:
                self.today = scenario["demo_date"]
        self.rainy = self.today.month in SE["rainy_months"]
        self.clinics = [f for f, v in self.facs.items() if v["kind"] == "clinic"]
        self.F = {(f, m): self.forecast(f, m) for f in self.clinics for m in self.meds}

    # ---------- forecasting (rules §1, §2) ----------
    def forecast(self, f, m):
        r = self.reads[(f, m)]
        asof = date.fromisoformat(r["as_of"])
        q = float(r["quantity"])
        n = SR["seasonal_amc_window_months"] if self.meds[m]["seasonal"] == "true" else SR["amc_window_months"]
        y, mo = asof.year, asof.month
        win = []
        for _ in range(n):
            win.append((y, mo))
            mo -= 1
            if mo == 0:
                y, mo = y - 1, 12
        win.reverse()
        sq = sd = 0
        rows = []
        for (y, mo) in win:
            key = f"{y:04d}-{mo:02d}"
            c = self.cons[(f, m)][key]
            dim = calendar.monthrange(y, mo)[1]
            sq += float(c["quantity"])
            sd += dim - int(c["days_stocked_out"])
            rows.append((key, int(c["quantity"]), dim, int(c["days_stocked_out"])))
        amc = 0.0 if sd == 0 else sq / sd * 30
        dr = amc / 30
        dsr = (self.today - asof).days
        est = max(0.0, q - dr * dsr)
        dus = math.inf if dr == 0 else est / dr
        psd = None if dus == math.inf else self.today + timedelta(days=math.floor(dus))
        res = self.deliv[f] + timedelta(days=PL["delivery_delay_allowance_days"])
        proj = psd is not None and psd < res
        mos = math.inf if amc == 0 else est / amc
        if est == 0:
            st = "stocked_out"
        elif mos <= SR["emergency_order_point_months"]:
            st = "at_emergency_order_point"
        elif mos < SR["min_months"]:
            st = "understocked"
        elif mos > SR["max_months"]:
            st = "overstocked"
        else:
            st = "adequate"
        qn = max(0, math.ceil(dr * ((res - self.today).days + PL["coverage_buffer_days"]) - est))
        return dict(window=rows, amc=amc, daily_rate=dr, days_since_reading=dsr, est=est, dus=dus, psd=psd,
                    res=res, proj=proj, mos=mos, status=st, qn=qn)

    def target_block(self, f, m):
        v = self.F[(f, m)]
        return dict(amc=r4(v["amc"]), daily_rate=r4(v["daily_rate"]), days_since_reading=v["days_since_reading"],
                    estimated_stock_today=r4(v["est"]), days_until_stockout=r4(v["dus"]),
                    projected_stockout_date=v["psd"].isoformat(), expected_resupply_date=v["res"].isoformat(),
                    is_projected_stockout=v["proj"], months_of_stock=r4(v["mos"]), status=v["status"],
                    quantity_needed=v["qn"])

    def projected_stockouts(self):
        ven = {"V": 0, "E": 1, "N": 2}
        ps = sorted((self.F[k]["dus"], ven[self.meds[k[1]]["ven"]], k[0], k[1]) for k in self.F if self.F[k]["proj"])
        return [dict(facility=f, medicine=m, days_until_stockout=round(d, 2),
                     projected_stockout_date=self.F[(f, m)]["psd"].isoformat(), status=self.F[(f, m)]["status"])
                for d, _, f, m in ps]

    # ---------- donors (rules §3) ----------
    def donors(self, med, recipient):
        out = {}
        for f in self.facs:
            if f == recipient:
                continue
            r = self.reads[(f, med)]
            if self.facs[f]["kind"] == "store":
                q = float(r["quantity"])
                out[f] = dict(estimated_stock_today=q, max_level=None, min_level=None, surplus=int(q),
                              keep_level=None, borrowing=0)
                continue
            v = self.F[(f, med)]
            if v["proj"]:
                continue
            mx, mn = SR["max_months"] * v["amc"], SR["min_months"] * v["amc"]
            sdq = float(r["short_dated_quantity"] or 0)
            free = 0.0
            if sdq > 0:
                exp = date.fromisoformat(r["short_dated_expiry"])
                free = max(0.0, sdq - v["daily_rate"] * (exp - self.today).days)
            sur = math.floor(max(v["est"] - mx, free, 0))
            keep = max(mn, v["daily_rate"] * (v["res"] - self.today).days)
            bor = max(0, math.floor(v["est"] - keep) - sur)
            out[f] = dict(estimated_stock_today=r4(v["est"]), max_level=r4(mx), min_level=r4(mn), surplus=sur,
                          keep_level=r4(keep), borrowing=bor)
        return out

    # ---------- transport (rules §4) ----------
    def graph(self, mode, ignore_season=False, ignore_kombi=False):
        md = self.modes[mode]
        allowed = set(md["road_types"].split(";"))
        g = {}
        for s in self.segs:
            t = s["road_type"]
            if t not in allowed:
                continue
            if self.rainy and not ignore_season and t == "seasonal" and md["motorised"] == "true":
                continue
            if mode == "public_transport" and not ignore_kombi and s.get("kombi_route", "true") != "true":
                continue
            g.setdefault(s["a"], []).append((s["b"], float(s["distance_km"]), t))
            g.setdefault(s["b"], []).append((s["a"], float(s["distance_km"]), t))
        return g

    def path(self, mode, a, b, **kw):
        if a == b:
            return 0.0, [a], []
        g = self.graph(mode, **kw)
        pq = [(0.0, a, [a], [])]
        seen = set()
        while pq:
            d, n, p, ss = heapq.heappop(pq)
            if n == b:
                return d, p, ss
            if n in seen:
                continue
            seen.add(n)
            for nb, km, t in g.get(n, []):
                if nb not in seen:
                    heapq.heappush(pq, (d + km, nb, p + [nb], ss + [(km, t)]))
        return None

    def no_route_reason(self, mode, a, b):
        if self.path(mode, a, b, ignore_season=True) is not None:
            return "seasonal track closed in the rains"
        if mode == "public_transport" and self.path(mode, a, b, ignore_kombi=True) is not None:
            return "no kombi route"
        if mode == "public_transport" and self.path(mode, a, b, ignore_season=True, ignore_kombi=True) is not None:
            return "no kombi route (and seasonal track closed in the rains)"
        return "no route: no road this mode can use"

    def leg_hours(self, mode, ss):
        sp = float(self.modes[mode]["speed_kmh"])
        h = 0.0
        for km, t in ss:
            x = km / sp
            if self.rainy and t == "gravel":
                x *= SE["gravel_rainy_multiplier"]
            h += x
        return h + float(self.modes[mode]["wait_hours_per_leg"])

    @staticmethod
    def arrival(dep, hrs):
        return dep + timedelta(days=max(0, math.ceil(hrs / 8) - 1))

    def options(self, donor, rec, med, qty):
        dus = self.F[(rec, med)]["dus"]
        tom = self.today + timedelta(days=1)
        wt = qty * float(self.meds[med]["weight_kg_per_pack"])
        cold = self.meds[med]["cold_chain"] == "true"
        opts = []

        def mk(mode, dep, legs_arr, legs_loop, cost_fn, rel, extra_check=None, trip=None):
            md = self.modes[mode]
            reasons = []
            pa = []
            for a, b in legs_loop:
                p = self.path(mode, a, b)
                if p is None:
                    reasons.append(self.no_route_reason(mode, a, b))
                    break
                pa.append(p)
            if not reasons and extra_check:
                msg = extra_check(pa)
                if msg:
                    reasons.append(msg)
            if cold and md["cold_chain_capable"] != "true":
                reasons.append("cold chain: needs a cooler box (district vehicle only)")
            if md["max_load_kg"] != "" and wt > float(md["max_load_kg"]):
                reasons.append(f"capacity: {wt:g} kg over max load {md['max_load_kg']} kg")
            o = dict(mode=mode)
            if trip:
                o["trip"] = trip
            o["departure"] = dep.isoformat()
            if reasons:
                o.update(possible=False, reason=reasons[0], reasons=reasons, route=None, km=None, loop_km=None,
                         hours=None, arrival=None, lead_time_days=None, cost_usd=None, reliability=rel, in_time=None)
                return o
            route = pa[0][1] + [n for p in pa[1:] for n in p[1][1:]]
            km = sum(p[0] for p in pa[:legs_arr])
            loop = sum(p[0] for p in pa)
            hrs = sum(self.leg_hours(mode, p[2]) for p in pa[:legs_arr])
            arr = self.arrival(dep, hrs)
            lt = (arr - self.today).days
            o.update(possible=True, reason=None, route=route, km=km, loop_km=loop, hours=r4(hrs),
                     arrival=arr.isoformat(), lead_time_days=lt, cost_usd=r4(cost_fn(loop)), reliability=rel,
                     in_time=lt + PL["safety_margin_days"] < dus)
            return o

        pt = self.modes["public_transport"]
        opts.append(mk("public_transport", tom, 2, [(rec, donor), (donor, rec)],
                       lambda k: k * float(pt["cost_usd_per_km"]), float(pt["reliability"])))
        inf = self.modes["informal"]

        def lim(pa):
            k = pa[0][0]
            if k > PL["informal_max_km"]:
                return f"route is {k:g} km, over the informal limit of {PL['informal_max_km']} km"
            return None
        opts.append(mk("informal", tom, 1, [(donor, rec)], lambda k: float(inf["cost_usd_fixed"]),
                       float(inf["reliability"]), extra_check=lim))
        dv = self.modes["district_vehicle"]
        if donor == "store":
            legs = [("store", rec), (rec, "store")]
        else:
            legs = [("store", donor), (donor, rec), (rec, "store")]
        n_arr = len(legs) - 1
        deps = [(date.fromisoformat(t["date"]), float(t["reliability"]), t["id"]) for t in self.trips
                if t["cancelled"] == "false" and date.fromisoformat(t["date"]) >= tom]
        deps.sort()
        deps.append((self.today + timedelta(days=2), float(dv["reliability"]), "unplanned"))
        for dep, rel, tid in deps:
            opts.append(mk("district_vehicle", dep, n_arr, legs, lambda k: k * float(dv["cost_usd_per_km"]), rel,
                           trip=tid))
        return opts


def baseline(out_path):
    d = District()
    out = {
        "mine_road_amlo": d.target_block("mine_road", "amlo"),
        "projected_stockouts": d.projected_stockouts(),
        "amlo_donors_for_mine_road": d.donors("amlo", "mine_road"),
        "options_market_to_mine_road_amlo_40": d.options("market", "mine_road", "amlo", 40),
    }
    s = json.dumps(out, indent=2)
    open(out_path, "w", encoding="utf-8", newline="\n").write(s + "\n")
    return d, out


if __name__ == "__main__":
    d, out = baseline(sys.argv[1])
    print(json.dumps(out, indent=2))
