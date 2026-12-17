# Scale-Invariant Evolutionary Dispatching for the Job Shop Scheduling Problem

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Tests: 28 passed, 100% coverage](https://img.shields.io/badge/tests-28%20passed%20%7C%20100%25%20coverage-brightgreen.svg)](#tests)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25322237.svg)](https://doi.org/10.5281/zenodo.25322237)
[![ORCID](https://img.shields.io/badge/ORCID-0009--0008--0104--6947-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0009-0008-0104-6947)

This repository is the complete, reproducible artefact for the paper
**"Scale-Invariant Evolutionary Dispatching for the Job Shop Scheduling Problem:
Population Audit, Fair Regime Benchmark, Rollout Search, and CP-SAT Warm-Starting"**
([`paper/main.pdf`](paper/main.pdf), LaTeX source in [`paper/main.tex`](paper/main.tex)).

It audits a priority rule previously obtained by genetic programming, proves and
verifies its invariance to uniform rescaling of processing times, benchmarks it
fairly across five Giffler-Thompson schedule-generation regimes, and evaluates it
as a rollout completion policy and as a CP-SAT warm start.

---

## At a glance

| Question | Answer (reproducible evidence) |
|---|---|
| Is the 39-node evolved record minimal? | No. A 25-node gem (`35622c06e385cb3d`) matches its makespan on all 50 hidden instances; a 10-node jewel captures 71% of its fitness. |
| Is the evolved priority scale-invariant? | Yes, in exact arithmetic: proved formally there, and verified empirically on 131/131 internal instances at five scales and 120/120 random rescalings in $[10^{-3}, 10^{3}]$. Finite-precision limits are explicitly scoped in the paper and below. The historical "113 invalid schedules" were 113 crashes: integer truncation to zero duration created an empty strict GT conflict set. |
| Does the rule beat classical dispatching rules? | Yes. On 138 SHA-256-verified JSPLIB instances the adimensional rule has a **12.80%** mean gap in Active regime (12.25% at $\delta=0.25$). The best classical configuration (MWKR, Non-Delay) has 17.85%: paired Wilcoxon $p=3.30\times10^{-19}$, Holm $p=6.60\times10^{-19}$, rank-biserial $+0.885$, W/T/L 116/2/20. |
| Does scaling improve it? | Yes. Rollout/Pilot ($B=1$) cuts the LA+TA gap from 12.80% to **6.68%**; Beam-Rollout $B=8$ reaches **5.48%** ($p=7.67\times10^{-14}$ vs $B=1$). CP-SAT warm starts reduce the 80-Taillard mean gap from 19.47% to **13.55%** at 0.5 s and from 15.87% to **12.54%** at 2.0 s; an MWKR hint is not significant. |

![Regime-aware fair benchmark](figures/fig1_regimes.png)

*Figure 1 of the paper: (A) the adimensional rule stays between 12.25% and 13.03% across GT regimes while the best classical rule varies from 17.85% to 23.88%; (B) every classical rule is credited with its best regime and still remains above the evolved rule.*

## The rule

For candidate operation $o$ of job $j$ on machine $m$, with duration $p_o$, remaining job work $W_j$ (including $o$), idle time $\delta_o=\mathrm{EST}_o-r_m$, global mean duration $\bar p$, and machine mean duration $\bar p_m$, the adimensional priority (higher is better) is

$$
\pi(o) = -\left[\frac{p_o}{W_j} + \left(0.2498 + \frac{\delta_o}{\bar p_m}\right)\frac{\delta_o}{\bar p}\right].
$$

Every term is a ratio of times, so in exact arithmetic multiplying all durations by $\lambda>0$ leaves every priority and GT comparison unchanged. The implementation canonicalises durations as $d'_o=\mathrm{round}(d_o/\bar d, 9)$ before simulating and returns times in original units. The theorem is stated for exact arithmetic; the finite-precision implementation adds 9-decimal canonicalisation, an additive $10^{-12}$ conflict-threshold tolerance, a guarded division, and integer snapping of returned makespans. It is verified on the internal audits above, but pathological mixed-magnitude inputs, rounding boundaries, or arbitrary rescalings outside that tested domain can break invariance or structural validity.

## Key results

### Fair benchmark on 138 JSPLIB instances

Mean optimality gap (%) against JSPLIB BKS; best regime per classical rule is paired against the adimensional rule in Active regime.

| Rule | Best regime | Gap (%) | $\Delta$pp | W/T/L | $p_{\text{Holm}}$ | RB |
|---|---:|---:|---:|---:|---:|---:|
| SPT | Non-Delay | 25.17 | −12.38 | 130/0/8 | $5.20\times10^{-23}$ | 0.984 |
| LPT | Non-Delay | 38.93 | −26.14 | 138/0/0 | $1.94\times10^{-23}$ | 1.000 |
| MWKR | Non-Delay | 17.85 | −5.05 | 116/2/20 | $6.60\times10^{-19}$ | 0.885 |
| LWKR | Non-Delay | 41.76 | −28.96 | 138/0/0 | $1.94\times10^{-23}$ | 1.000 |
| MOR | $\delta=0.25$ | 18.26 | −5.46 | 115/7/16 | $2.31\times10^{-18}$ | 0.880 |
| LOR | Non-Delay | 39.99 | −27.19 | 137/0/1 | $1.94\times10^{-23}$ | 1.000 |
| WINQ | Non-Delay | 37.38 | −24.59 | 136/1/1 | $2.02\times10^{-23}$ | 0.999 |
| FIFO | Active | 23.88 | −11.09 | 132/2/4 | $5.20\times10^{-23}$ | 0.991 |
| ATC | Non-Delay | 25.31 | −12.51 | 130/0/8 | $5.20\times10^{-23}$ | 0.985 |
| **Adimensional** | Active | **12.80** | — | — | — | — |

Best-regime selection uses the same 138 instances and is therefore descriptive/exploratory; even so, all nine Holm-corrected differences are significant. All 6,900 schedules were independently verified. Per-instance outputs are in [`data/phase1_fair_benchmark.csv`](data/phase1_fair_benchmark.csv).

### Scale invariance

| $\lambda$ | Legacy generated | Legacy crashed | Legacy valid (true scaled instance) | Legacy invariant | Float-safe (adimensional / #21) valid & invariant |
|---:|---:|---:|---:|---:|---:|
| 0.01 | 18/131 | 113/131 | 0/18 | 0/131 | 131/131 |
| 0.1 | 48/131 | 83/131 | 0/48 | 0/131 | 131/131 |
| 1 | 131/131 | 0/131 | 131/131 | 131/131 | 131/131 |
| 10 | 131/131 | 0/131 | 131/131 | 129/131 | 131/131 |
| 100 | 131/131 | 0/131 | 131/131 | 130/131 | 131/131 |

Maximum relative makespan error of the float-safe rules: $3.96\times10^{-10}$; random stress test (120 rescalings in $[10^{-3},10^{3}]$): 120/120 valid and decision-invariant. See [`data/scale_invariance.json`](data/scale_invariance.json) and [`paper/main.tex`](paper/main.tex) for definitions and the formal proof.

### Rollout search and CP-SAT warm-starting

| Method | Instances | Mean gap (%) | Details |
|---|---:|---:|---|
| Adimensional greedy (Active) | 138 | 12.80 | reference |
| Rollout/Pilot $B=1$ | 120 LA+TA | 6.68 | 411 ms mean (8 parallel workers) |
| Beam-Rollout $B=2$ | 120 LA+TA | 6.33 | 33/87/0 vs $B=1$ |
| Beam-Rollout $B=4$ | 120 LA+TA | 5.96 | 58/62/0 vs $B=1$ |
| Beam-Rollout $B=8$ | 120 LA+TA | 5.48 | 74/46/0 vs $B=1$, $p=7.67\times10^{-14}$ |
| CP-SAT cold, 0.5 s | 80 Taillard | 19.47 | 70/80 feasible |
| CP-SAT + adimensional hint, 0.5 s | 80 Taillard | 13.55 | 80/80 feasible; 69/0/11 vs cold |
| CP-SAT + MWKR hint, 0.5 s | 80 Taillard | 18.02 | 80/80 feasible; not significant vs cold |
| CP-SAT cold, 2.0 s | 80 Taillard | 15.87 | 80/80 feasible |
| CP-SAT + adimensional hint, 2.0 s | 80 Taillard | 12.54 | 63/0/17 vs cold, $p=1.19\times10^{-9}$ |
| CP-SAT + MWKR hint, 2.0 s | 80 Taillard | 15.96 | 34/7/39 vs cold, not significant |

All CP-SAT runs that returned a solution ended with status `FEASIBLE`; the 10 cold-start runs at 0.5 s that returned no solution ended with `UNKNOWN`. No run proved optimality (`OPTIMAL`) within the budget. Formal details, limitations, and the full set of tables are in the paper.

**Wall-clock caveat.** CP-SAT budgets are wall-clock seconds and the 8-way parallel run is sensitive to host load. The table reports the paper's run on an idle 8-core Apple M2. During the final audit, the full pipeline was rerun under heavy external host contention (load average 28–68): all rollout gaps were identical at every $B$, and the adimensional hint still beat cold CP-SAT (0.5 s: 69/2/9 wins/ties/losses, $p=3.41\times10^{-9}$, RB +0.885; 2 s: 69/0/11, $p=1.13\times10^{-9}$, RB +0.837) and the MWKR hint ($p=4.34\times10^{-12}$ and $1.22\times10^{-12}$). However, cold CP-SAT returned fewer 0.5 s solutions (59/80 vs 70/80), absolute gaps were 1–4 pp higher, MWKR at 0.5 s became nominally significant ($p=0.0055$, RB +0.434) while remaining far weaker, and wall-clock timings increased roughly threefold. The rerun log and outputs are archived in [`data/rerun_under_load/`](data/rerun_under_load/). Exact wall-clock-budgeted CP-SAT values and timings should therefore be read as run- and load-dependent, while the qualitative ordering is robust.

## Installation

Requires Python 3.10+ and a C++17 compiler (`g++` or `clang++`) for the embedded rollout core; CP-SAT is provided by `ortools`.

```bash
python -m pip install -r requirements.txt
# or, for an editable package with the same dependencies:
python -m pip install -e .
```

## Single-command reproduction

```bash
python scripts/reproduce.py
```

This verifies the 138 SHA-256 benchmark digests, reruns the four validation phases (fair regime benchmark, scale-invariance audit, rollout/beam-rollout, CP-SAT warm-start), regenerates the paper figures, runs the numerical audit (`scripts/audit_numbers.py`), and runs the test suite. For a fast sanity check (checksums + numerical audit + tests only, a few seconds):

```bash
python scripts/reproduce.py --quick
```

Individual stages can also be run directly, e.g. `python scripts/phase1_fair.py` or `python scripts/phase1_cpsat.py`. On an idle 8-core Apple M2 the full pipeline takes roughly 3–4 minutes (about 41 s fair benchmark, 30 s invariance audit, 2 min rollout, 1.3 min CP-SAT); under host contention wall-clock times can be roughly three times longer. See the wall-clock caveat above for CP-SAT variability. The C++ rollout binary is compiled once into a temporary cache directory, never committed.

## Tests

```bash
python -m pytest -q
```

The suite contains 28 tests and enforces **100% line coverage** of the `src/jssp` package (configuration in [`pyproject.toml`](pyproject.toml); see [`CITATION.cff`](CITATION.cff) for version 1.0.2). Tests cover instance parsing and SHA-256 verification, all priority rules, all GT regimes, all schedule-verification failure modes, paired statistics and Holm correction, scale-invariance diagnostics, rollout replay and error guards, and CP-SAT model/solve branches.

## Repository layout

```text
.
├── README.md
├── LICENSE                  # MIT
├── CITATION.cff
├── pyproject.toml
├── requirements.txt
├── src/jssp/
│   ├── instances.py         # parsing, metadata, SHA-256, scaling, internal sets
│   ├── rules.py             # classical + evolved priority rules and features
│   ├── gt.py                # Giffler-Thompson generator and verifier
│   ├── invariance.py        # scale diagnostic + legacy failure replay
│   ├── rollout.py           # embedded C++17 Rollout/Pilot and Beam-Rollout
│   ├── cpsat.py             # CP-SAT model, hints, and variant runner
│   └── stats.py             # paired Wilcoxon + Holm-Bonferroni
├── scripts/
│   ├── reproduce.py         # single entry point for the full pipeline
│   ├── audit_numbers.py     # numerical/formula audit of paper, README, and data
│   ├── phase1_fair.py       # 138 x 10 x 5 fair regime benchmark
│   ├── phase1_invariance.py # corrected invariance audit + legacy diagnosis
│   ├── phase1_rollout.py    # 120 LA+TA x B in {1,2,4,8}
│   ├── phase1_cpsat.py      # 80 Taillard x 2 budgets x 3 variants
│   └── make_figures.py      # vector PDF + 300 dpi PNG figures
├── data/
│   ├── benchmarks/          # 138 JSPLIB instances (SHA-256 verified)
│   ├── internal/            # 131 internal train/dev/hidden instances
│   ├── benchmarks_meta.json # per-instance family, BKS, LB, digest
│   ├── checksums_sha256.txt
│   ├── evaluacion_poblacion_oculta.json   # 2,983-program hidden-suite audit
│   ├── pareto_frontera.csv                # quality-complexity Pareto frontier
│   ├── especialistas_regimen.json         # failure analysis and motif mining
│   ├── micro_evolucion_resultado.json     # horizon-free micro-evolution result
│   ├── phase1_fair_benchmark.{csv,json,md}
│   ├── scale_invariance.json
│   ├── phase1_rollout.{csv,json,md}
│   ├── phase1_cpsat_taillard.{csv,json,md}
│   └── rerun_under_load/     # audit rerun under host contention
├── legacy/algoritmo_ganador_original.py  # read-only legacy wrapper for diagnosis
├── figures/                 # fig1..fig4 in PDF and PNG
├── paper/                   # main.pdf, main.tex, figures/
└── tests/                   # 28 pytest tests, 100% coverage
```

## Data and provenance

- **Benchmarks:** 138 instances from JSPLIB (FT 3, LA 40, TA 80, ORB 10, ABZ 5), sourced from the JSPLIB collection of T. Weise (https://github.com/thomasWeise/jsspInstancesAndResults) and the JSPLIB instance mirror. All 138 files are checked against `data/benchmarks_meta.json`; 115 have proven optima and 23 use a best-known solution as reference. The manifest `data/checksums_sha256.txt` has SHA-256 `2fa45f00375b48ec4ad9988b876260ae02dbb6028ad37d3a9e5bf4ff2642e519`.
- **Internal instances:** the original 53 train / 28 development / 50 hidden instances used for the population audit and legacy diagnosis are included under `data/internal/`. The population-audit source files (`evaluacion_poblacion_oculta.json`, `pareto_frontera.csv`, `especialistas_regimen.json`) and the horizon-free micro-evolution output (`micro_evolucion_resultado.json`) are included under `data/` so every number in Section 3 of the paper can be checked.
- **Legacy code:** `legacy/algoritmo_ganador_original.py` is kept verbatim solely to reproduce and diagnose the historical integer-truncation failure; it is not used by the new methods.

## Citation

Authored by **Pablo Agudo Moreno** (Independent Researcher; [ORCID 0009-0008-0104-6947](https://orcid.org/0009-0008-0104-6947)). Metadata is provided in [`CITATION.cff`](CITATION.cff).

Archived on Zenodo: version DOI [10.5281/zenodo.25322237](https://doi.org/10.5281/zenodo.25322237) for `v1.0.2`; concept DOI [10.5281/zenodo.25322236](https://doi.org/10.5281/zenodo.25322236) for all versions.

```bibtex
@software{agudomoreno2026jssp,
  author  = {Agudo Moreno, Pablo},
  title   = {Scale-Invariant Evolutionary Dispatching for the Job Shop Scheduling Problem: Population Audit, Fair Regime Benchmark, Rollout Search, and CP-SAT Warm-Starting},
  year    = {2026},
  version = {1.0.2},
  doi     = {10.5281/zenodo.25322237},
  orcid   = {0009-0008-0104-6947},
  url     = {https://github.com/pabloagudo01/evolved-scale-invariant-jssp},
  license = {MIT}
}
```

## License

Code and derived data are released under the [MIT License](LICENSE). Source JSPLIB benchmark instances retain their original provenance and are redistributed for reproducibility with attribution.
