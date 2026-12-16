from __future__ import annotations

import copy

import pytest

from jssp.gt import generate_schedule, verify_schedule
from jssp.instances import scale_instance


def test_generate_schedule_regimes_and_canonical(tiny_instance):
    for regime, delta in [("active", None), ("non_delay", None), ("delta", 0.25)]:
        cmax, agenda = generate_schedule(
            tiny_instance, "MWKR", regime=regime, delta=delta,
            canonical=(regime == "delta"), return_agenda=True)
        ok, rec, msg = verify_schedule(tiny_instance, agenda)
        assert ok, msg
        assert rec == pytest.approx(cmax)
    # delta=None defaults to 0.5
    c_def, _ = generate_schedule(tiny_instance, "SPT", regime="delta", return_agenda=False)
    c_half, _ = generate_schedule(tiny_instance, "SPT", regime="delta", delta=0.5, return_agenda=False)
    assert c_def == c_half
    assert isinstance(c_def, int)


def test_generate_schedule_callable_tie_break_and_nonfinite(tiny_instance):
    c1, a1 = generate_schedule(tiny_instance, lambda c: 0.0, return_agenda=True)
    c2, a2 = generate_schedule(tiny_instance, lambda c: 0.0, return_agenda=True)
    assert c1 == c2 and a1 == a2
    assert verify_schedule(tiny_instance, a1)[0]
    with pytest.raises(ValueError, match="Non-finite"):
        generate_schedule(tiny_instance, lambda c: float("nan"))


def test_generate_schedule_invalid_arguments(tiny_instance):
    with pytest.raises(ValueError, match="delta"):
        generate_schedule(tiny_instance, "SPT", regime="delta", delta=1.5)
    with pytest.raises(ValueError, match="delta"):
        generate_schedule(tiny_instance, "SPT", regime="delta", delta=-0.1)
    with pytest.raises(ValueError):
        generate_schedule(tiny_instance, "SPT", regime="bogus")


def test_canonical_scale_invariance(tiny_instance):
    c0, a0 = generate_schedule(tiny_instance, "Adimensional", canonical=True, return_agenda=True)
    for lam in (0.01, 2.5, 100.0):
        scaled = scale_instance(tiny_instance, lam)
        c1, a1 = generate_schedule(scaled, "Adimensional", canonical=True, return_agenda=True)
        assert c1 == pytest.approx(c0 * lam, rel=1e-8)
        for row0, row1 in zip(a0, a1):
            for (m0, s0, t0), (m1, s1, t1) in zip(row0, row1):
                assert m0 == m1
                assert s1 / lam == pytest.approx(s0, abs=1e-6)
                assert t1 / lam == pytest.approx(t0, abs=1e-6)


def test_verify_schedule_all_failure_modes(tiny_instance, single_machine_instance):
    cmax, agenda = generate_schedule(tiny_instance, "SPT", return_agenda=True)
    ok, rec, msg = verify_schedule(tiny_instance, agenda)
    assert ok and rec == pytest.approx(cmax) and msg == "ok"

    ok, _, msg = verify_schedule(tiny_instance, None)
    assert not ok and msg == "missing/wrong rows"
    ok, _, msg = verify_schedule(tiny_instance, [])
    assert not ok and msg == "missing/wrong rows"

    bad = copy.deepcopy(agenda)
    bad[0] = bad[0][:1]
    ok, _, msg = verify_schedule(tiny_instance, bad)
    assert not ok and msg == "wrong ops count"

    bad = copy.deepcopy(agenda)
    m, st, ct = bad[0][0]
    bad[0][0] = ((m + 1) % 2, st, ct)
    ok, _, msg = verify_schedule(tiny_instance, bad)
    assert not ok and msg == "wrong machine"

    bad = copy.deepcopy(agenda)
    m, st, ct = bad[0][0]
    bad[0][0] = (m, st, ct + 10.0)
    ok, _, msg = verify_schedule(tiny_instance, bad)
    assert not ok and msg == "duration mismatch"

    bad = copy.deepcopy(agenda)
    m, st, ct = bad[0][1]
    dur = ct - st
    bad[0][1] = (m, 0.0, dur)
    ok, _, msg = verify_schedule(tiny_instance, bad)
    assert not ok and msg == "precedence violation"

    bad = copy.deepcopy(agenda)
    m, st, ct = bad[0][0]
    bad[0][0] = (m, -1.0, -1.0 + (ct - st))
    ok, _, msg = verify_schedule(tiny_instance, bad)
    assert not ok and msg == "precedence violation"

    overlap = [[(0, 0.0, 1.0)], [(0, 0.5, 1.5)]]
    ok, _, msg = verify_schedule(single_machine_instance, overlap)
    assert not ok and msg == "machine overlap 0"
