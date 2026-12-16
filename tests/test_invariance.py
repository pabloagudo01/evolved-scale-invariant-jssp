from __future__ import annotations

import copy

import pytest

import jssp.invariance as inv
from jssp.gt import generate_schedule
from jssp.instances import scale_instance


def test_truncated_instance_and_original_diagnostic(tiny_instance):
    trunc = inv.truncated_instance(tiny_instance, 0.5)
    assert trunc["jobs"] == [[[0, 1], [1, 1]], [[1, 1], [0, 1]]]
    ok = inv.original_diagnostic(trunc)
    assert ok["ok"] is True and ok["makespan"] == 2

    zero = {"n_jobs": 1, "n_mach": 1, "jobs": [[[0, 0.5]]]}
    bad = inv.original_diagnostic(zero)
    assert bad["ok"] is False
    assert bad["reason"] == "empty_conflict_set"
    assert bad["star_is_zero_duration"] is True
    assert bad["total_zero_duration_ops"] == 1


def test_normalized_agenda_diff_and_evaluate_scaled_rule(tiny_instance):
    c0, a0 = generate_schedule(tiny_instance, "Adimensional", canonical=True, return_agenda=True)
    scaled = scale_instance(tiny_instance, 4.0)
    r = inv.evaluate_scaled_rule(tiny_instance, scaled, "Adimensional", 4.0, (c0, a0))
    assert r["structural_valid"] and r["makespan_invariant"] and r["decision_invariant"]
    assert r["decision_diff_ops"] == 0
    assert r["error_rel"] <= 1e-7

    assert inv.normalized_agenda_diff(a0, a0, 1.0) == 0
    # Modify machine, start, and completion in separate copies to exercise all checks.
    a_m = copy.deepcopy(a0)
    m, s, c = a_m[0][0]
    a_m[0][0] = ((m + 1) % 2, s, c)
    assert inv.normalized_agenda_diff(a0, a_m, 1.0) == 1
    a_s = copy.deepcopy(a0)
    m, s, c = a_s[0][0]
    a_s[0][0] = (m, s + 1.0, c)
    assert inv.normalized_agenda_diff(a0, a_s, 1.0) == 1
    a_c = copy.deepcopy(a0)
    m, s, c = a_c[0][0]
    a_c[0][0] = (m, s, c + 1.0)
    assert inv.normalized_agenda_diff(a0, a_c, 1.0) == 1


def test_evaluate_scaled_rule_reports_invalid_schedule(monkeypatch, tiny_instance):
    c0, a0 = generate_schedule(tiny_instance, "Adimensional", canonical=True, return_agenda=True)
    monkeypatch.setattr(inv, "generate_schedule", lambda *a, **k: (c0, [[(0, 0.0, 0.0)]]))
    r = inv.evaluate_scaled_rule(tiny_instance, tiny_instance, "Adimensional", 1.0, (c0, a0))
    assert r["structural_valid"] is False
    assert r["structural_msg"] != "ok"
    assert r["makespan_invariant"] is True  # same makespan normalised
    assert r["decision_invariant"] is False
