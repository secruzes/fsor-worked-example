# FSOR worked example

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25419900.svg)](https://doi.org/10.5281/zenodo.25419900)

Archived release v1.0: [10.5281/zenodo.25419900](https://doi.org/10.5281/zenodo.25419900)
(all versions: [10.5281/zenodo.25419899](https://doi.org/10.5281/zenodo.25419899)).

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

## Use of AI tools

The formulation and this code were developed with Claude (Anthropic) from the author's
specification, as described in Section 7.6 of the paper. The author reviewed each constraint,
and the code re-tests every reported schedule against the full constraint set.

## License

Code: MIT (see `LICENSE`). The carbon-intensity traces belong to their authors and are not
covered by this license.
