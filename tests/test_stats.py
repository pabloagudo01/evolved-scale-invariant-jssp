from __future__ import annotations

import scipy.stats

from jssp.stats import holm_bonferroni, wilcoxon_paired


def test_wilcoxon_paired_basic_and_zero():
    a = [10, 20, 30, 40, 50, 60]
    b = [11, 22, 31, 45, 55, 61]
    r = wilcoxon_paired(a, b)
    assert r["n"] == 6 and r["n_nonzero"] == 6
    assert r["p_value"] < 0.05
    assert r["rank_biserial"] == -1.0
    assert r["mean_diff"] < 0 and r["median_diff"] < 0
    zero = wilcoxon_paired([1, 2], [1, 2])
    assert zero["n_nonzero"] == 0 and zero["p_value"] == 1.0
    assert zero["rank_biserial"] == 0.0


def test_wilcoxon_paired_ties_and_scipy_error(monkeypatch):
    # Equal absolute differences exercise average-rank tie handling.
    r = wilcoxon_paired([5, 3, 8, 2, 4], [4, 4, 6, 4, 4])
    assert r["n_nonzero"] == 4
    assert -1.0 <= r["rank_biserial"] <= 1.0
    assert 0.0 <= r["p_value"] <= 1.0

    def boom(*args, **kwargs):
        raise ValueError("forced")

    monkeypatch.setattr(scipy.stats, "wilcoxon", boom)
    r = wilcoxon_paired([1, 2, 3], [0, 0, 0])
    assert r["p_value"] == 1.0 and r["statistic"] == 0.0


def test_holm_bonferroni():
    adj = holm_bonferroni([0.01, 0.04, 0.03])
    assert [round(x, 10) for x in adj] == [0.03, 0.06, 0.06]
    assert holm_bonferroni([0.6, 0.9]) == [1.0, 1.0]
    assert holm_bonferroni([]) == []
