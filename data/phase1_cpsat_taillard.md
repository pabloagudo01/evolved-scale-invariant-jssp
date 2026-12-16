# Phase 1.4 — CP-SAT warm-start on all 80 Taillard instances

CP-SAT interval model + `AddNoOverlap`, `num_search_workers=1`, seed 42. 80 Taillard instances × budgets [0.5, 2.0] × 3 variants = 480 runs; every returned schedule independently verified. Best classical Non-Delay hint = `MWKR` (from Phase 1.1). Hint mean BKS gaps: Adimensional 14.51%, MWKR Non-Delay 19.57%.

## Summary per budget and variant

| Budget | Variant | Solutions | Optimal | Verified | Gap mean (%) | Gap median (%) | Mean time (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 0.5 s | frio | 70/80 | 0 | 70 | 19.47 | 19.63 | 502.9 |
| 0.5 s | hint_adimensional | 80/80 | 0 | 80 | 13.55 | 14.17 | 499.7 |
| 0.5 s | hint_best_classical_nondelay | 80/80 | 0 | 80 | 18.02 | 17.69 | 500.5 |
| 2 s | frio | 80/80 | 0 | 80 | 15.87 | 15.97 | 2002.0 |
| 2 s | hint_adimensional | 80/80 | 0 | 80 | 12.54 | 11.97 | 2001.3 |
| 2 s | hint_best_classical_nondelay | 80/80 | 0 | 80 | 15.96 | 15.83 | 2000.0 |

## Warm-start vs cold (paired by instance)

| Budget | Comparison | Hint W/T/L | Win rate | Cold no-sol / hint sol | Mean gain on wins (Cmax, %) | Mean loss on losses (Cmax, %) | Mean net delta (cold−hint, valid pairs) | Wilcoxon p | Rank-biserial |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| 0.5 s | hint_adimensional vs cold | 69/0/11 | 86.2% | 10 | 116.2 (4.81%) | 33.9 (1.68%) | +92.6 (+3.79%) | 1.363e-10 | +0.883 |
| 0.5 s | hint_best_classical_nondelay vs cold | 49/6/25 | 61.3% | 10 | 20.1 (1.01%) | 29.9 (1.52%) | +0.5 (+0.02%) | 4.721e-01 | +0.103 |
| 2 s | hint_adimensional vs cold | 63/0/17 | 78.8% | 0 | 121.3 (4.10%) | 37.3 (2.19%) | +87.6 (+2.76%) | 1.188e-09 | +0.783 |
| 2 s | hint_best_classical_nondelay vs cold | 34/7/39 | 42.5% | 0 | 31.3 (1.45%) | 30.8 (1.51%) | -1.7 (-0.12%) | 5.183e-01 | -0.087 |

## Adimensional hint vs best classical Non-Delay hint

| Budget | Adimensional W/T/L | Valid pairs | Wilcoxon p | Rank-biserial |
|---:|---|---:|---:|---:|
| 0.5 s | 69/1/10 | 80 | 2.168e-13 | -0.950 |
| 2 s | 70/0/10 | 80 | 2.329e-11 | -0.860 |

*Definitions.* Wins/ties/losses compare makespan of hint variant vs cold at equal budget; instances where cold returns no feasible solution while the hint variant returns one are counted as wins and reported separately. Paired Wilcoxon signed-rank is two-sided on instances where both variants returned a feasible solution (`d = Cmax_cold − Cmax_hint`; positive rank-biserial favours the hint). Mean gain/loss are reported separately so that improvements and regressions are not masked.

Parallel wall time: 77.3 s.
