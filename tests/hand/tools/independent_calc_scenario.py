"""Independent expected numbers for the river-cutoff scenario (baseline plus the
overrides in scenarios/river-cutoff.toml), from docs/rules.md and the data only.

Usage: python independent_calc_scenario.py <output.json>
"""
import json
import os
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from independent_calc import R, District  # noqa: E402

KEYS = ["seasonal track closed", "kombi", "limit", "cold chain", "capacity", "no route"]


def with_reason_key(opts):
    for o in opts:
        o["reason_contains"] = None
        if o["reason"]:
            o["reason_contains"] = next(k for k in KEYS if k in o["reason"])
    return opts


def main(out_path):
    sc = tomllib.load(open(os.path.join(R, "scenarios", "river-cutoff.toml"), "rb"))
    d = District(sc)
    t = sc["target"]
    out = {
        "target": d.target_block(t["facility"], t["medicine"]),
        "projected_stockouts": d.projected_stockouts(),
        "ors_donors_for_river_crossing": d.donors("ors", "river_crossing"),
        "options_valley_to_river_crossing_ors_28": with_reason_key(d.options("valley", "river_crossing", "ors", 28)),
        "options_store_to_river_crossing_ors_28": with_reason_key(d.options("store", "river_crossing", "ors", 28)),
    }
    s = json.dumps(out, indent=2)
    open(out_path, "w", encoding="utf-8", newline="\n").write(s + "\n")
    return d, out


if __name__ == "__main__":
    d, out = main(sys.argv[1])
    print(json.dumps(out, indent=2))
    v = d.F[("river_crossing", "ors")]
    print("window", v["window"])
    for k in sorted(d.F):
        x = d.F[k]
        if x["proj"] or x["status"] in ("at_emergency_order_point", "stocked_out") or k[1] == "ors":
            print(k, round(x["amc"], 4), round(x["est"], 4), round(x["dus"], 2), x["psd"], x["res"], x["proj"], x["status"])
