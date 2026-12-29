# FSOR worked example

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25419899.svg)](https://doi.org/10.5281/zenodo.25419899)

All versions: [10.5281/zenodo.25419899](https://doi.org/10.5281/zenodo.25419899) (resolves to the latest release).
Release v1.1: [10.5281/zenodo.25768826](https://doi.org/10.5281/zenodo.25768826);
release v1.0: [10.5281/zenodo.25419900](https://doi.org/10.5281/zenodo.25419900).

Code and data for the worked example in *AI Infrastructure Sovereignty* (S. Cruzes,
manuscript submitted to Sustainable Computing: Informatics and Systems). The code solves the
Feasible Sovereign Operating Region (FSOR) model, a time-indexed mixed-integer linear program
for joint workload placement and optical routing, for one week and three European sites. It
compares a carbon-only, a network-aware, and an FSOR-constrained schedule.

## What it reproduces

| Output | In the paper |
|---|---|
| Emissions and constraint violations of the three schedules | Table 5 |
| Rolling 24-hour re-solve and solve times for larger instances | Section 7.6, "Solve time" |
| Per-hour placements of each schedule (`placements.csv`) | Figure 8b |
| Sensitivity scenarios: backup site, site outage, twin validation capacity | Section 7.6, "Sensitivity" |

Reference outputs from the runs reported in the paper are in `reference/`.

## Requirements

Python 3.11 or later and the packages in `requirements.txt`:

```
pip install -r requirements.txt
```

The reported results were produced with HiGHS 1.16.1 (`highspy`).

## Data

Hourly grid carbon intensity for Germany, France, and Great Britain, 13 to 19 July 2020, from
the ENTSO-E based traces published by Wiesner et al. with "Let's Wait Awhile: How Temporal
Workload Shifting Can Reduce Carbon Emissions in the Cloud" (Middleware 2021). The traces are
not redistributed here. Download them once from the authors' repository, pinned to a fixed
commit and checked by SHA-256:

```
python3 get_data.py
```

All other parameters (site capacities, PUE, routes, water intensity and permit, workloads) are
synthetic and defined in `PARAMS` at the top of `fsor_example.py`.

## Run

```
python3 fsor_example.py --placements-only   # the three weekly schedules, about 1 s
python3 fsor_example.py                     # everything, including the scale tests
```

The first command writes `placements.csv`. The second also writes `results.json`; the scale
tests use a 300 s time limit per instance, so the full run takes 15 to 20 minutes, and their
solve times depend on the hardware.

To run the sensitivity scenarios (about 10 s; writes `sensitivity.json`):

```
python3 sensitivity.py
```

To redraw the scenario figure from the placements:

```
python3 gen_fig_scenario.py fig_worked_example.svg placements.csv reference/results.json
```

## Expected results (one week, 1,260 workload-hours)

| | Carbon-only | Network-aware | FSOR |
|---|---|---|---|
| Emissions (tCO2eq) | 846.8 | 1,253.9 | 1,481.2 |
| Latency budget violated (workload-hours) | 504 | 0 | 0 |
| Jurisdiction violated (workload-hours) | 378 | 40 | 0 |
| Optical link overloaded (site-hours) | 238 | 0 | 0 |
| Water permit exceeded (days of 7) | 7 | 7 | 0 |

## Sensitivity scenarios

`sensitivity.py` imports `fsor_example.py` unchanged and varies only its inputs: it adds a
backup site near the demand region, removes 20 MW of the 24 MW IT headroom at DE for 12 hours
(slots 72 to 83, for example a cooling fault), and changes the number of migrations the twin
can validate per slot. The outage is represented by a reservation workload pinned to DE. An
unannounced outage becomes visible in the slot it starts; an announced one as soon as it enters
the 24-hour look-ahead. All runs use the rolling 24-hour re-solve.

| Scenario | Emissions (tCO2eq) | Migrations | Max per slot | Result |
|---|---|---|---|---|
| Reference (three sites) | 1,481.2 | 0 | 0 | as Table 5 |
| Backup site added | 1,481.2 | 0 | 0 | backup unused |
| Unannounced outage, 2 migrations per slot | 1,487.2 | 4 | 2 | limit binds at slots 72 and 84 |
| Unannounced outage, 1 migration per slot | | | | FSOR empty at slot 72 |
| Announced outage, 1 migration per slot | 1,487.7 | 4 | 1 | moves at slots 71, 72, 84, 85 |
| Unannounced outage, no backup site | | | | FSOR empty at slot 72 |

`fsor_example.py` is unchanged from release v1.0
(SHA-256 `127853e6396d924c3c6306c0a712772382a3ddc8b0fcb563f08fd1f0c72be0d8`).

## Use of AI tools

The formulation and this code were developed with Claude (Anthropic) from the author's
specification, as described in Section 7.6 of the paper. The author reviewed each constraint,
and the code re-tests every reported schedule against the full constraint set.

## License

Code: MIT (see `LICENSE`). The carbon-intensity traces belong to their authors and are not
covered by this license.
