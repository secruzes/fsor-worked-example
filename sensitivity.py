"""Sensitivity scenarios for the FSOR worked example.

This script does not modify fsor_example.py. It imports the released model unchanged and
varies only its inputs (PARAMS and the workload list):

  * a backup site near the demand region (an added entry in PARAMS["sites"]);
  * a temporary loss of IT capacity at DE (for example, a cooling fault that lowers
    min(E, Q)), represented by a reservation workload pinned to DE for the outage;
  * the twin's validation capacity M_t (PARAMS["max_moves_per_slot"]).

An unannounced outage becomes visible to the controller in the slot it starts; an
announced one is visible as soon as it enters the 24-hour look-ahead.

Run: python3 sensitivity.py      (needs the traces in data/, see get_data.py)
Output: sensitivity.json
"""
import copy
import json
import sys
from collections import Counter

import fsor_example as fe

OUT_START, OUT_END = 72, 84          # outage slots (day 4, 00:00-12:00)
OUT_MW = 20.0                        # IT capacity lost at DE during the outage (of 24 MW)
BACKUP = {"trace": "ger_ci.csv", "it_cap": 8.0, "pue": 1.40, "route_km": 150, "eu": True,
          "link_gbps": 400, "water": (0.2, 0.0), "permit_m3_day": None}
BASE_PARAMS = copy.deepcopy(fe.PARAMS)


def reservation():
    # Pinned (training class), EU only, and with a traffic demand that only the DE route
    # can carry, so the reservation can sit only at DE. It takes OUT_MW of DE's headroom.
    return dict(name="outage", cls="training", mw=OUT_MW, gbps=1000, eu_only=True,
                start=OUT_START, end=OUT_END, hours=None)


def run(backup, outage, announced, max_moves, horizon=24):
    fe.PARAMS.clear(); fe.PARAMS.update(copy.deepcopy(BASE_PARAMS))
    if backup:
        fe.PARAMS["sites"]["DE2"] = dict(BACKUP)
    fe.PARAMS["max_moves_per_slot"] = max_moves
    ci = fe.load_ci()
    sites = list(fe.PARAMS["sites"])
    W0 = fe.workloads()
    W1 = W0 + [reservation()] if outage else W0
    n_real = len(W0)
    place, times, empty_at = {}, [], None
    for t0 in range(fe.T):
        W = W1 if (outage and (announced or t0 >= OUT_START)) else W0
        fixed = {k: v for k, v in place.items() if k[1] < t0}
        p, el, st = fe.build_and_solve(W, ci, sites, t0, min(fe.T, t0 + horizon), "fsor", fixed=fixed)
        times.append(el)
        if not st.startswith("Optimal"):
            empty_at = t0
            break
        for (wi, t), s in p.items():
            if t == t0:
                place[wi, t] = s
    real = {k: v for k, v in place.items() if k[0] < n_real}
    res = dict(backup_site=backup, outage=outage, announced=announced, max_moves_per_slot=max_moves)
    if empty_at is not None:
        res.update(fsor_empty_at_slot=empty_at)
        return res
    ev = fe.evaluate(W0, ci, real, sites)
    moves = Counter()
    for wi, w in enumerate(W0):
        if w["cls"] != "inference":
            continue
        for t in range(1, fe.T):
            if real.get((wi, t)) != real.get((wi, t - 1)):
                moves[t] += 1
    res.update(emissions_t=ev["emissions_t"],
               violations=sum(v for k, v in ev.items() if k != "emissions_t"),
               migrations=sum(moves.values()),
               max_migrations_in_a_slot=max(moves.values()) if moves else 0,
               migration_slots=sorted(moves),
               inference_hours_at_backup=sum(1 for (wi, t), s in real.items()
                                             if W0[wi]["cls"] == "inference" and s == "DE2"),
               solve_max_s=round(max(times), 3))
    return res


if __name__ == "__main__":
    scenarios = [
        ("reference", dict(backup=False, outage=False, announced=False, max_moves=2)),
        ("backup_site", dict(backup=True, outage=False, announced=False, max_moves=2)),
        ("unannounced_M2", dict(backup=True, outage=True, announced=False, max_moves=2)),
        ("unannounced_M1", dict(backup=True, outage=True, announced=False, max_moves=1)),
        ("announced_M1", dict(backup=True, outage=True, announced=True, max_moves=1)),
        ("unannounced_no_backup", dict(backup=False, outage=True, announced=False, max_moves=2)),
    ]
    out = {}
    for name, kw in scenarios:
        out[name] = run(**kw)
        print(name, out[name], file=sys.stderr)
    fe.PARAMS.clear(); fe.PARAMS.update(copy.deepcopy(BASE_PARAMS))
    with open("sensitivity.json", "w") as f:
        json.dump(out, f, indent=2)
