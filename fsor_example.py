"""Worked example for the FSOR joint placement and routing MILP (SUSCOM revision).

Carbon intensity: hourly means of the ENTSO-E based traces published with
Wiesner et al., "Let's Wait Awhile", Middleware 2021 (github.com/dos-group/lets-wait-awhile),
week of 13-19 July 2020, for Germany (DE), France (FR) and Great Britain (GB).
All other parameters are synthetic and documented in PARAMS below.

The example is a reduced instance of the FSOR model in the paper: one optical path per
site (path choice coincides with site choice; link capacity is a per-route limit), cooling
capacity equal to IT headroom, no operator carbon budget (B = infinity), training pinned
to its site, and the migration limit applied to inference services.

scale_test() builds synthetic instances; its batch release windows scale with the horizon,
so instances at different horizons differ in their batch workloads as well as in length.

Run: python3 get_data.py                     (downloads the three traces into data/, once)
     python3 fsor_example.py                  (everything, including the scale tests)
     python3 fsor_example.py --placements-only   (the three weekly schedules and placements.csv only)

Outputs: results.json (totals) and placements.csv (one row per workload-hour per policy,
the data behind the placement panel of the scenario figure).
"""
import json
import math
import sys
import time
from pathlib import Path

import highspy
import pandas as pd

HERE = Path(__file__).resolve().parent
T = 168  # hourly slots, one week
DT = 1.0  # h

PARAMS = {
    "sites": {
        # it_cap: IT power headroom (MW); pue; route_km: fibre route length from the
        # Frankfurt demand region; eu: inside the EU jurisdiction perimeter;
        # link_gbps: optical capacity available to this operator on the route;
        # water: (base m3/MWh, peak extra m3/MWh) for the diurnal water-intensity profile;
        # permit_m3_day: daily water withdrawal permit volume (None = not binding)
        "DE": {"trace": "ger_ci.csv", "it_cap": 24.0, "pue": 1.25, "route_km": 20, "eu": True,
               "link_gbps": 1600, "water": (0.2, 0.0), "permit_m3_day": None},
        "FR": {"trace": "fr_ci.csv", "it_cap": 20.0, "pue": 1.30, "route_km": 650, "eu": True,
               "link_gbps": 400, "water": (1.2, 1.0), "permit_m3_day": 500.0},
        "GB": {"trace": "gb_ci.csv", "it_cap": 20.0, "pue": 1.20, "route_km": 900, "eu": False,
               "link_gbps": 400, "water": (0.5, 0.0), "permit_m3_day": None},
    },
    "fibre_us_per_km": 5.0,  # one-way propagation delay
    "node_rtt_ms": 0.3,      # fixed switching and transponder delay, round trip
    "rtt_budget_ms": {"inference": 5.0, "training": None, "batch": None},
    "inference": {"count": 3, "mw": 4.0, "gbps": 100},
    "training": {"count": 2, "mw": 8.0, "gbps": 150, "eu_only": [True, False]},
    "batch": {"per_day": 6, "mw": 2.0, "gbps": 50, "hours": 10, "window_h": 24,
              "eu_only_share": 0.5},
    "max_moves_per_slot": 2,       # migrations the twin can validate per slot
    "move_penalty_t": 0.05,        # tCO2eq-equivalent penalty per migration
}


def load_ci():
    missing = [p["trace"] for p in PARAMS["sites"].values() if not (HERE / "data" / p["trace"]).exists()]
    if missing:
        sys.exit(f"Missing traces in data/: {', '.join(missing)}. Run: python3 get_data.py")
    ci = {}
    for s, p in PARAMS["sites"].items():
        d = pd.read_csv(HERE / "data" / p["trace"], parse_dates=["Time"]).set_index("Time")
        w = d.loc["2020-07-13":"2020-07-19"].resample("1h").mean()["Carbon Intensity"]
        ci[s] = [float(v) for v in w.values[:T]]
    return ci


def water_intensity(site, t):
    base, peak = PARAMS["sites"][site]["water"]
    h = t % 24
    return base + peak * max(0.0, math.sin(2 * math.pi * (h - 9) / 24))  # peaks mid-afternoon


def rtt_ms(site):
    p = PARAMS["sites"][site]
    return 2 * p["route_km"] * PARAMS["fibre_us_per_km"] / 1000 + PARAMS["node_rtt_ms"]


def workloads():
    W = []
    for i in range(PARAMS["inference"]["count"]):
        W.append(dict(name=f"inf{i}", cls="inference", mw=PARAMS["inference"]["mw"],
                      gbps=PARAMS["inference"]["gbps"], eu_only=True, start=0, end=T, hours=None))
    for i in range(PARAMS["training"]["count"]):
        W.append(dict(name=f"train{i}", cls="training", mw=PARAMS["training"]["mw"],
                      gbps=PARAMS["training"]["gbps"], eu_only=PARAMS["training"]["eu_only"][i],
                      start=0, end=T, hours=None))
    b = PARAMS["batch"]
    for d in range(T // 24):
        for j in range(b["per_day"]):
            W.append(dict(name=f"batch{d}_{j}", cls="batch", mw=b["mw"], gbps=b["gbps"],
                          eu_only=(j < b["per_day"] * b["eu_only_share"]),
                          start=24 * d, end=24 * d + b["window_h"], hours=b["hours"]))
    return W


def build_and_solve(W, ci, sites, t0, t1, level, fixed=None, time_limit=60.0, verbose=False, gap=1e-4, info=None):
    """level: 'carbon' (power + deadlines only), 'network' (+latency, link capacity),
    'fsor' (+jurisdiction, water permit volume, migration limit).
    fixed: dict {(w_index, t): site} for slots before t0 (rolling horizon history)."""
    import numpy as np
    INF = highspy.kHighsInf
    slots = range(t0, t1)
    col_lb, col_ub, col_cost, col_int = [], [], [], []

    def new_col(lb, ub, cost, integer):
        col_lb.append(lb); col_ub.append(ub); col_cost.append(cost); col_int.append(integer)
        return len(col_lb) - 1

    rows_lb, rows_ub, rows_idx, rows_val = [], [], [], []

    def add_row(idx, val, lb, ub):
        if idx:
            rows_idx.append(idx); rows_val.append(val); rows_lb.append(lb); rows_ub.append(ub)

    x = {}
    by_ts = {}
    for wi, w in enumerate(W):
        bud = PARAMS["rtt_budget_ms"][w["cls"]]
        for t in slots:
            if not (w["start"] <= t < w["end"]):
                continue
            for s in sites:
                ub = 1.0
                if level in ("network", "fsor") and bud is not None and rtt_ms(s) > bud:
                    ub = 0.0
                if level == "fsor" and w["eu_only"] and not PARAMS["sites"][s]["eu"]:
                    ub = 0.0
                cost = ci[s][t] * PARAMS["sites"][s]["pue"] * w["mw"] * DT / 1000.0
                x[wi, t, s] = new_col(0.0, ub, cost, True)
                by_ts.setdefault((t, s), []).append(wi)
    for wi, w in enumerate(W):
        live_t = [t for t in slots if w["start"] <= t < w["end"]]
        for t in live_t:
            idx = [x[wi, t, s] for s in sites]
            if w["cls"] == "batch":
                add_row(idx, [1.0] * len(idx), 0.0, 1.0)
            else:
                add_row(idx, [1.0] * len(idx), 1.0, 1.0)
        if w["cls"] == "batch":
            done = 0
            if fixed:
                done = sum(1 for (fw, ft), s in fixed.items() if fw == wi and s is not None)
            rem = w["hours"] - done
            rem = max(0, rem - max(0, w["end"] - t1))
            idx = [x[wi, t, s] for t in live_t for s in sites]
            if idx and rem > 0:
                add_row(idx, [1.0] * len(idx), float(rem), INF)
        if w["cls"] == "training":
            for t in live_t:
                if t + 1 in live_t:
                    for s in sites:
                        add_row([x[wi, t + 1, s], x[wi, t, s]], [1.0, -1.0], 0.0, 0.0)
            if fixed and (wi, t0 - 1) in fixed and live_t:
                add_row([x[wi, t0, fixed[wi, t0 - 1]]], [1.0], 1.0, 1.0)
    for (t, s), wis in by_ts.items():
        idx = [x[wi, t, s] for wi in wis]
        add_row(idx, [W[wi]["mw"] for wi in wis], -INF, PARAMS["sites"][s]["it_cap"])
        if level in ("network", "fsor"):
            add_row(idx, [W[wi]["gbps"] for wi in wis], -INF, PARAMS["sites"][s]["link_gbps"])
    if level == "fsor":
        for s in sites:
            cap = PARAMS["sites"][s]["permit_m3_day"]
            if cap is None:
                continue
            for d in range(t0 // 24, (t1 - 1) // 24 + 1):
                used = 0.0
                if fixed:
                    for (fw, ft), fs in fixed.items():
                        if fs == s and ft // 24 == d:
                            used += W[fw]["mw"] * DT * water_intensity(s, ft)
                idx, val = [], []
                for t in slots:
                    if t // 24 != d:
                        continue
                    for wi in by_ts.get((t, s), []):
                        idx.append(x[wi, t, s]); val.append(W[wi]["mw"] * DT * water_intensity(s, t))
                add_row(idx, val, -INF, cap - used)
    moves_by_t = {}
    for wi, w in enumerate(W):
        if w["cls"] != "inference":
            continue
        for t in slots:
            m = None
            for s in sites:
                if (wi, t, s) not in x:
                    continue
                if t > t0 and (wi, t - 1, s) in x:
                    prev_col, prev_val = x[wi, t - 1, s], None
                elif fixed and (wi, t - 1) in fixed:
                    prev_col, prev_val = None, (1.0 if fixed[wi, t - 1] == s else 0.0)
                else:
                    continue
                if m is None:
                    m = new_col(0.0, 1.0, PARAMS["move_penalty_t"], False)
                    moves_by_t.setdefault(t, []).append(m)
                # m - x_t + x_{t-1} >= 0
                if prev_col is not None:
                    add_row([m, x[wi, t, s], prev_col], [1.0, -1.0, 1.0], 0.0, INF)
                else:
                    add_row([m, x[wi, t, s]], [1.0, -1.0], -prev_val, INF)
    if level == "fsor":
        for t, ms in moves_by_t.items():
            add_row(ms, [1.0] * len(ms), -INF, PARAMS["max_moves_per_slot"])
    t_build = time.perf_counter()
    h = highspy.Highs()
    h.setOptionValue("output_flag", verbose)
    h.setOptionValue("time_limit", time_limit)
    h.setOptionValue("mip_rel_gap", gap)
    n = len(col_lb)
    h.addVars(n, np.array(col_lb), np.array(col_ub))
    h.changeColsCost(n, np.arange(n, dtype=np.int32), np.array(col_cost))
    ints = np.array([i for i, b in enumerate(col_int) if b], dtype=np.int32)
    h.changeColsIntegrality(len(ints), ints, np.array([highspy.HighsVarType.kInteger] * len(ints)))
    starts = np.cumsum([0] + [len(r) for r in rows_idx[:-1]]).astype(np.int32)
    flat_idx = np.array([i for r in rows_idx for i in r], dtype=np.int32)
    flat_val = np.array([v for r in rows_val for v in r], dtype=np.float64)
    h.addRows(len(rows_lb), np.array(rows_lb), np.array(rows_ub), len(flat_idx), starts, flat_idx, flat_val)
    h.changeObjectiveSense(highspy.ObjSense.kMinimize)
    t_start = time.perf_counter()
    h.run()
    elapsed = time.perf_counter() - t_start
    status = h.modelStatusToString(h.getModelStatus())
    if info is not None:
        hi = h.getInfo()
        info.update(mip_gap=hi.mip_gap, primal_status=hi.primal_solution_status,
                    n_binaries=len(x), n_rows=len(rows_lb))
    sol = h.getSolution().col_value
    place = {}
    for (wi, t, s), c in x.items():
        if sol[c] > 0.5:
            place[wi, t] = s
    return place, elapsed, status


def evaluate(W, ci, place, sites):
    """Check a placement against the full FSOR constraint set and report emissions."""
    em = 0.0
    lat = jur = 0
    link_over = set()
    water = {s: {} for s in sites}
    for (wi, t), s in place.items():
        w = W[wi]
        em += ci[s][t] * PARAMS["sites"][s]["pue"] * w["mw"] * DT / 1000.0
        bud = PARAMS["rtt_budget_ms"][w["cls"]]
        if bud is not None and rtt_ms(s) > bud:
            lat += 1
        if w["eu_only"] and not PARAMS["sites"][s]["eu"]:
            jur += 1
        water[s][t // 24] = water[s].get(t // 24, 0.0) + w["mw"] * DT * water_intensity(s, t)
    for t in range(T):
        for s in sites:
            g = sum(W[wi]["gbps"] for (wi, tt), ss in place.items() if tt == t and ss == s)
            if g > PARAMS["sites"][s]["link_gbps"] + 1e-6:
                link_over.add((t, s))
    water_excess = 0.0
    water_days = 0
    for s in sites:
        cap = PARAMS["sites"][s]["permit_m3_day"]
        if cap is None:
            continue
        for d, v in water[s].items():
            if v > cap + 1e-6:
                water_excess += v - cap
                water_days += 1
    return dict(emissions_t=round(em, 1), latency_violation_wh=lat, jurisdiction_violation_wh=jur,
                link_overload_slot_sites=len(link_over), water_permit_days_exceeded=water_days,
                water_excess_m3=round(water_excess, 0))


def rolling(W, ci, sites, level, horizon=24):
    place, times = {}, []
    for t0 in range(T):
        fixed = {k: v for k, v in place.items() if k[1] < t0}
        p, el, st = build_and_solve(W, ci, sites, t0, min(T, t0 + horizon), level, fixed=fixed)
        if not st.startswith("Optimal"):
            print("slot", t0, st, file=sys.stderr)
        times.append(el)
        for (wi, t), s in p.items():
            if t == t0:
                place[wi, t] = s
    return place, times


def scale_test(n_sites, n_work, horizon=24, seed=1):
    """Synthetic instance to check solve time against the control interval.
    Sites reuse the three traces with random scaling; workloads mix the three classes."""
    import random
    rnd = random.Random(seed)
    base = load_ci()
    names = list(base)
    saved = PARAMS["sites"]
    sites_p, ci = {}, {}
    for i in range(n_sites):
        src = names[i % 3]
        name = f"S{i}"
        sites_p[name] = dict(saved[src])
        sites_p[name].update(it_cap=rnd.uniform(15, 40), route_km=rnd.choice([20, 200, 500, 900, 1500]),
                             eu=rnd.random() < 0.7, link_gbps=rnd.choice([400, 800, 1600]),
                             permit_m3_day=rnd.choice([None, None, 600.0]))
        f = rnd.uniform(0.7, 1.3)
        ci[name] = [v * f for v in base[src]]
    PARAMS["sites"] = sites_p
    W = []
    for k in range(n_work):
        r = rnd.random()
        if r < 0.3:
            W.append(dict(name=f"i{k}", cls="inference", mw=rnd.uniform(0.5, 2), gbps=rnd.choice([10, 25, 50]),
                          eu_only=rnd.random() < 0.5, start=0, end=T, hours=None))
        elif r < 0.4:
            W.append(dict(name=f"t{k}", cls="training", mw=rnd.uniform(2, 6), gbps=50,
                          eu_only=rnd.random() < 0.5, start=0, end=T, hours=None))
        else:
            st = rnd.randrange(0, horizon // 2)
            W.append(dict(name=f"b{k}", cls="batch", mw=rnd.uniform(0.2, 1.5), gbps=10,
                          eu_only=rnd.random() < 0.5, start=st, end=st + horizon // 2 + 6,
                          hours=rnd.randint(2, 8)))
    try:
        info = {}
        p, el, st = build_and_solve(W, ci, list(sites_p), 0, horizon, "fsor", time_limit=300,
                                    gap=0.01, info=info)
    finally:
        PARAMS["sites"] = saved
    return dict(sites=n_sites, workloads=n_work, horizon_slots=horizon, status=st, solve_s=round(el, 2),
                gap=round(info["mip_gap"], 4), feasible_found=info["primal_status"] == 2,
                binaries=info["n_binaries"], rows=info["n_rows"])


def export_placements(W, ci, res, path):
    """Write one row per workload-hour for each policy: the data behind the placement panel."""
    import csv
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["policy", "workload", "class", "eu_only", "slot", "site", "rtt_ok", "jurisdiction_ok",
                     "water_m3"])
        for level, place in res.items():
            for (wi, t), s in sorted(place.items()):
                w = W[wi]
                bud = PARAMS["rtt_budget_ms"][w["cls"]]
                wr.writerow([level, w["name"], w["cls"], int(w["eu_only"]), t, s,
                             int(bud is None or rtt_ms(s) <= bud),
                             int(not w["eu_only"] or PARAMS["sites"][s]["eu"]),
                             round(w["mw"] * DT * water_intensity(s, t), 3)])


def main():
    ci = load_ci()
    sites = list(PARAMS["sites"])
    W = workloads()
    out = {"rtt_ms": {s: round(rtt_ms(s), 2) for s in sites},
           "mean_ci": {s: round(sum(ci[s]) / T, 0) for s in sites},
           "n_workloads": len(W)}
    res = {}
    for level in ("carbon", "network", "fsor"):
        place, el, st = build_and_solve(W, ci, sites, 0, T, level, time_limit=300)
        res[level] = place
        out[level] = dict(status=st, solve_s=round(el, 2), **evaluate(W, ci, place, sites))
    export_placements(W, ci, res, HERE / "placements.csv")
    if "--placements-only" in sys.argv:
        return
    # placement differences: FSOR workload-hours that the other schedule assigns to a
    # different site, or does not run in that slot
    for level in ("carbon", "network"):
        d = sum(1 for k, s in res["fsor"].items() if res[level].get(k) != s)
        out[level]["differs_from_fsor_wh"] = d
        out[level]["differs_from_fsor_pct"] = round(100.0 * d / len(res["fsor"]), 1)
    out["total_workload_hours_fsor"] = len(res["fsor"])
    # rolling-horizon re-solve, as the controller would run it
    place, times = rolling(W, ci, sites, "fsor")
    times.sort()
    out["rolling_fsor"] = dict(**evaluate(W, ci, place, sites),
                               solve_median_s=round(times[len(times) // 2], 3),
                               solve_p95_s=round(times[int(0.95 * len(times))], 3),
                               solve_max_s=round(times[-1], 3))
    out["scale"] = [scale_test(n, m, horizon=h)
                    for n, m, h in ((10, 200, 6), (20, 500, 6), (10, 200, 24),
                                    (20, 500, 12), (40, 1000, 6))]
    print(json.dumps(out, indent=2))
    (HERE / "results.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
