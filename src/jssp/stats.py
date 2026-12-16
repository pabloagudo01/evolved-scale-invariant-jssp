"""Paired non-parametric tests and multiple-testing correction."""
from __future__ import annotations

import statistics
from typing import Dict, List


def wilcoxon_paired(a: List[float], b: List[float], alternative: str = "two-sided") -> Dict:
    """Paired two-sided Wilcoxon signed-rank test plus rank-biserial effect size.

    Differences are defined as d = a - b.  The rank-biserial correlation is
    computed on the nonzero differences; its sign follows the sign of d.
    """
    from scipy.stats import wilcoxon

    n = len(a)
    d = [float(x) - float(y) for x, y in zip(a, b)]
    nonzero = [x for x in d if abs(x) > 1e-12]
    if not nonzero:
        return {"n": n, "n_nonzero": 0, "statistic": 0.0, "p_value": 1.0,
                "rank_biserial": 0.0, "median_diff": 0.0, "mean_diff": 0.0}
    try:
        res = wilcoxon(d, zero_method="wilcox", alternative=alternative, correction=False)
        stat, p = float(res.statistic), float(res.pvalue)
    except ValueError:
        # All nonzero differences were removed by the Wilcoxon implementation.
        stat, p = 0.0, 1.0
    abs_sorted = sorted(nonzero, key=abs)
    ranks = {}
    i = 0
    while i < len(abs_sorted):
        j = i
        while j + 1 < len(abs_sorted) and abs(abs_sorted[j + 1]) == abs(abs_sorted[i]):
            j += 1
        avg_rank = (i + 1 + j + 1) / 2.0
        for k in range(i, j + 1):
            ranks[abs_sorted[k]] = avg_rank
        i = j + 1
    w_pos = sum(ranks[x] for x in nonzero if x > 0)
    w_neg = sum(ranks[x] for x in nonzero if x < 0)
    rb = (w_pos - w_neg) / (w_pos + w_neg) if (w_pos + w_neg) > 0 else 0.0
    return {
        "n": n, "n_nonzero": len(nonzero), "statistic": stat, "p_value": p,
        "rank_biserial": rb,
        "median_diff": statistics.median(d),
        "mean_diff": statistics.fmean(d),
    }


def holm_bonferroni(pvals: List[float]) -> List[float]:
    """Holm-Bonferroni step-down adjusted p-values."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvals[idx])
        running = max(running, val)
        adj[idx] = running
    return adj
