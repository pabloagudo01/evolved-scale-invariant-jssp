# Phase 1.4 — CP-SAT warm-start on all 80 Taillard instances

CP-SAT interval model + `AddNoOverlap`, `num_search_workers=1`, seed 42. 80 Taillard instances × budgets [0.5, 2.0] × 3 variants = 480 runs; every returned schedule independently verified. Best classical Non-Delay hint = `MWKR` (from Phase 1.1). Hint mean BKS gaps: Adimensional 14.51%, MWKR Non-Delay 19.57%.

## Summary per budget and variant

| Budget | Variant | Solutions | Optimal | Verified | Gap mean (%) | Gap median (%) | Mean time (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0.5 s | frio | 59/80 | 0 | 59 | 21.35 | 21.73 | 497.4 |
| 0.5 s | hint_adimensional | 78/80 | 0 | 78 | 14.42 | 15.13 | 500.3 |
| 0.5 s | hint_best_classical_nondelay | 77/80 | 0 | 77 | 19.36 | 19.85 | 499.9 |
| 2 s | frio | 70/80 | 0 | 70 | 19.28 | 19.15 | 2001.6 |
| 2 s | hint_adimensional | 80/80 | 0 | 80 | 13.71 | 14.57 | 1997.4 |
| 2 s | hint_best_classical_nondelay | 80/80 | 0 | 80 | 18.01 | 17.76 | 2000.7 |

## Warm-start vs cold (paired by instance)

| Budget | Comparison | Hint W/T/L | Win rate | Cold no-sol / hint sol | Mean gain on wins (Cmax, %) | Mean loss on losses (Cmax, %) | Mean net delta (cold−hint, valid pairs) | Wilcoxon p | Rank-biserial |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0.5 s | hint_adimensional vs cold | 69/2/9 | 86.2% | 19 | 116.9 (5.40%) | 36.0 (1.66%) | +93.5 (+4.33%) | 3.415e-09 | +0.885 |
| 0.5 s | hint_best_classical_nondelay vs cold | 56/8/16 | 70.0% | 18 | 16.3 (0.91%) | 18.7 (0.72%) | +5.5 (+0.39%) | 5.545e-03 | +0.434 |
| 2 s | hint_adimensional vs cold | 69/0/11 | 86.2% | 10 | 112.0 (4.59%) | 43.8 (2.42%) | +87.5 (+3.49%) | 1.134e-09 | +0.837 |
| 2 s | hint_best_classical_nondelay vs cold | 46/5/29 | 57.5% | 10 | 21.5 (1.07%) | 31.4 (1.65%) | -1.9 (-0.13%) | 8.960e-01 | -0.019 |

## Adimensional hint vs best classical Non-Delay hint

| Budget | Adimensional W/T/L | Valid pairs | Wilcoxon p | Rank-biserial |
|---:|---|---:|---:|---:|
| 0.5 s | 70/0/10 | 75 | 4.341e-12 | -0.920 |
| 2 s | 69/1/10 | 80 | 1.217e-12 | -0.920 |

*Definitions.* Wins/ties/losses compare makespan of hint variant vs cold at equal budget; instances where cold returns no feasible solution while the hint variant returns one are counted as wins and reported separately. Paired Wilcoxon signed-rank is two-sided on instances where both variants returned a feasible solution (`d = Cmax_cold − Cmax_hint`; positive rank-biserial favours the hint). Mean gain/loss are reported separately so that improvements and regressions are not masked.

Parallel wall time: 81.3 s.
