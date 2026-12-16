# Phase 1.3 — Rollout/Pilot Search and Beam-Rollout (120 LA+TA instances)

Completion (rollout/pilot) policy: Adimensional rule. Each child of the GT conflict set is completed greedily with this rule; the best complete rollout is the incumbent. B=1 is pure Rollout/Pilot Search; B>1 keeps the B partial states with lowest rollout makespan, preserving the B=1 trajectory by elitism. All 120 schedules verified independently; JSPLIB SHA-256 verified.

| B | Gap mean (%) | Gap median (%) | vs B=1 W/T/L | Mean time (ms) | Median time (ms) | Total (s) | LA gap (%) | TA gap (%) |
|---:|---:|---:|---|---:|---:|---:|---:|---:|
| 1 | 6.68 | 7.70 | 0/120/0 | 411.3 | 21.8 | 49.4 | 3.90 | 8.07 |
| 2 | 6.33 | 7.23 | 33/87/0 | 765.7 | 30.7 | 91.9 | 3.59 | 7.70 |
| 4 | 5.96 | 6.45 | 58/62/0 | 1529.5 | 45.2 | 183.5 | 2.96 | 7.46 |
| 8 | 5.48 | 5.86 | 74/46/0 | 3055.7 | 84.7 | 366.7 | 2.21 | 7.12 |

## Paired Wilcoxon tests (Cmax)

- B2_vs_B1: median diff +0.0, p=5.322e-07, rank-biserial=-1.000.
- B4_vs_B1: median diff +0.0, p=3.466e-11, rank-biserial=-1.000.
- B8_vs_B1: median diff -9.0, p=7.671e-14, rank-biserial=-1.000.

## Comparison with previous local Beam Search

| Method | Gap mean (%) | Mean time (ms) |
|---|---:|---:|
| Local Beam (priority-ranked), B=1 | 12.58 | 12.6 |
| Local Beam (priority-ranked), B=4 | 12.35 | 21.7 |
| Local Beam (priority-ranked), B=16 | 12.19 | 71.2 |
| Local Beam (priority-ranked), B=64 | 12.08 | 297.2 |
| Rollout/Beam-Rollout, B=1 | 6.68 | 411.3 |
| Rollout/Beam-Rollout, B=2 | 6.33 | 765.7 |
| Rollout/Beam-Rollout, B=4 | 5.96 | 1529.5 |
| Rollout/Beam-Rollout, B=8 | 5.48 | 3055.7 |

Pairwise wins of Rollout methods over the previous local Beam:

- rollout_B1_vs_localbeam_B1: 114/6/0 (W/T/L rollout).
- rollout_B1_vs_localbeam_B4: 113/7/0 (W/T/L rollout).
- rollout_B1_vs_localbeam_B16: 114/6/0 (W/T/L rollout).
- rollout_B1_vs_localbeam_B64: 112/7/1 (W/T/L rollout).
- rollout_B2_vs_localbeam_B1: 114/6/0 (W/T/L rollout).
- rollout_B2_vs_localbeam_B4: 113/7/0 (W/T/L rollout).
- rollout_B2_vs_localbeam_B16: 114/6/0 (W/T/L rollout).
- rollout_B2_vs_localbeam_B64: 113/7/0 (W/T/L rollout).
- rollout_B4_vs_localbeam_B1: 114/6/0 (W/T/L rollout).
- rollout_B4_vs_localbeam_B4: 113/7/0 (W/T/L rollout).
- rollout_B4_vs_localbeam_B16: 114/6/0 (W/T/L rollout).
- rollout_B4_vs_localbeam_B64: 113/7/0 (W/T/L rollout).
- rollout_B8_vs_localbeam_B1: 114/6/0 (W/T/L rollout).
- rollout_B8_vs_localbeam_B4: 113/7/0 (W/T/L rollout).
- rollout_B8_vs_localbeam_B16: 114/6/0 (W/T/L rollout).
- rollout_B8_vs_localbeam_B64: 113/7/0 (W/T/L rollout).

Total wall time of the parallel benchmark: 115.4 s (8 workers).
