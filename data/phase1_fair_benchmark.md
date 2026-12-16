# Phase 1 audit — fair comparison across GT regimes (138 JSPLIB instances)

All 138 JSPLIB instances verified by SHA-256. Every schedule was independently verified. Rules: SPT, LPT, MWKR, LWKR, MOR, LOR, WINQ, FIFO, ATC, Adimensional.

## Best regime per classical rule (mean gap, 138 instances)

| Rule | Best regime | Gap mean (%) | Gap median (%) | Adim active gap (%) | Δ pp (ours−base) | Wins/Ties/Losses (ours) | Wilcoxon p | Holm p | Rank-biserial |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| SPT | non_delay | 25.17 | 24.53 | 12.80 | -12.38 | 130/0/8 | 1.157e-23 | 5.196e-23 | 0.984 |
| LPT | non_delay | 38.93 | 38.91 | 12.80 | -26.14 | 138/0/0 | 2.155e-24 | 1.940e-23 | 1.000 |
| MWKR | non_delay | 17.85 | 18.33 | 12.80 | -5.05 | 116/2/20 | 3.301e-19 | 6.603e-19 | 0.885 |
| LWKR | non_delay | 41.76 | 40.57 | 12.80 | -28.96 | 138/0/0 | 2.156e-24 | 1.940e-23 | 1.000 |
| MOR | delta_0.25 | 18.26 | 19.11 | 12.80 | -5.46 | 115/7/16 | 2.309e-18 | 2.309e-18 | 0.880 |
| LOR | non_delay | 39.99 | 40.41 | 12.80 | -27.19 | 137/0/1 | 2.203e-24 | 1.940e-23 | 1.000 |
| WINQ | non_delay | 37.38 | 37.35 | 12.80 | -24.59 | 136/1/1 | 3.363e-24 | 2.018e-23 | 0.999 |
| FIFO | active | 23.88 | 24.20 | 12.80 | -11.09 | 132/2/4 | 1.188e-23 | 5.196e-23 | 0.991 |
| ATC | non_delay | 25.31 | 24.70 | 12.80 | -12.51 | 130/0/8 | 1.039e-23 | 5.196e-23 | 0.985 |

## All classical configurations (mean gap %)

| Rule | Active | Non-Delay | δ=0.25 | δ=0.50 | δ=0.75 | Adim Active | Adim Non-Delay | Adim δ=0.25 | Adim δ=0.50 | Adim δ=0.75 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SPT | 63.02 | 25.17 | 27.86 | 33.03 | 45.64 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| LPT | 49.50 | 38.93 | 40.35 | 42.32 | 46.30 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| MWKR | 24.46 | 17.85 | 18.03 | 19.20 | 21.64 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| LWKR | 73.26 | 41.76 | 44.75 | 51.55 | 61.59 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| MOR | 24.45 | 18.72 | 18.26 | 19.90 | 21.82 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| LOR | 68.25 | 39.99 | 42.01 | 48.50 | 57.50 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| WINQ | 60.02 | 37.38 | 41.43 | 44.08 | 50.39 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| FIFO | 23.88 | 23.88 | 23.88 | 23.88 | 23.88 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| ATC | 66.59 | 25.31 | 28.13 | 35.64 | 49.02 | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 |
| **Adimensional** | 12.80 | 13.03 | 12.25 | 12.60 | 12.75 | — | — | — | — | — |

## Reference tests

- Best classical overall: `MWKR|non_delay` (mean gap 17.85% vs Adimensional active 12.80%, Δ=-5.05 pp, p=3.301e-19, rank-biserial=0.885).
- Best classical Non-Delay: `MWKR|non_delay` (mean gap 17.85% vs Adimensional active 12.80%, Δ=-5.05 pp, p=3.301e-19, rank-biserial=0.885).

*Notes.* Wilcoxon signed-rank tests are paired on makespan across the 138 instances, two-sided. Holm-Bonferroni correction is applied across the nine classical rules' best regimes. The rank-biserial correlation uses d = Cmax(baseline) − Cmax(Adimensional); positive values favor Adimensional. Best-regime selection uses the same 138 instances and is therefore descriptive/exploratory.
