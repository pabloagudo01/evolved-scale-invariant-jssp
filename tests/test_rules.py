from __future__ import annotations

import math

import pytest

from jssp.rules import (
    CLASSICAL_RULES,
    _div,
    build_context,
    get_rule,
    prioridad_adimensional,
    prioridad_record21,
)


def test_div_and_evolved_priorities():
    assert _div(6.0, 2.0) == 3.0
    assert _div(1.0, 1e-9) == 0.0
    c = {"p": 1.0, "work": 2.0, "idle_machine": 0.5, "idle_global": 0.4,
         "midle": 0.1}
    assert prioridad_adimensional(c) == pytest.approx(-(0.5 + (0.2498 + 0.5) * 0.4))
    assert prioridad_record21(c) == pytest.approx(-(0.5 + 1.2 + 0.246))
    c0 = dict(c, midle=0.0)
    assert prioridad_record21(c0) == pytest.approx(-0.5)


def test_all_rules_and_unknown():
    assert len(CLASSICAL_RULES) == 9
    base = {
        "p": 2.0, "work": 4.0, "ops": 0.5, "next_queue_work": 3.0,
        "jready_global": 1.5, "due_slack": 2.0, "idle_machine": 0.2,
        "idle_global": 0.3, "midle": 0.1,
    }
    expected_signs = {
        "SPT": -2.0, "LPT": 2.0, "MWKR": 4.0, "LWKR": -4.0,
        "MOR": 0.5, "LOR": -0.5, "WINQ": -3.0, "FIFO": -1.5,
    }
    for name, val in expected_signs.items():
        assert get_rule(name)(base) == val
    assert get_rule("ATC")(base) == pytest.approx(0.5 * math.exp(-1.0))
    assert get_rule("Adimensional") is prioridad_adimensional
    assert get_rule("Evolucionado_21") is prioridad_record21
    with pytest.raises(KeyError):
        get_rule("UNKNOWN")


def test_build_context_normal_and_zero_branches():
    args = (2.0, 0, 1, 4.0, 1, 2, 2, 3.0, 5.0, 9.0, 10.0, 2.0, 5.0, 11.0, 12.0, 0, 7.0)
    # Reorder to the function signature: est,j,m,d,k,nj,nm,job_ready,mach_ready,
    # rem_work,job_total,mean_p,mean_p_mach,horizon,rem_machine_work,mnext,due_date
    ctx = build_context(
        est=2.0, j=0, m=1, d=4.0, k=1, nj=2, nm=2,
        job_ready=[2, 0], mach_ready=[0, 1], rem_work=[9.0, 5.0],
        job_total=[10.0, 10.0], mean_p=2.0, mean_p_mach=[0.0, 5.0],
        horizon=12.0, rem_machine_work=[7.0, 3.0], mnext=0, due_date=7.0,
    )
    assert ctx["p"] == 2.0
    assert ctx["work"] == 4.5
    assert ctx["ops"] == 0.5
    assert ctx["idle_global"] == 0.5
    assert ctx["idle_machine"] == 0.2
    assert ctx["next_queue_work"] == 3.5
    assert ctx["due_slack"] == 0.5
    assert ctx["frac"] == 0.9

    ctx0 = build_context(
        est=0.0, j=0, m=0, d=0.0, k=0, nj=1, nm=1,
        job_ready=[0], mach_ready=[0], rem_work=[0.0], job_total=[0.0],
        mean_p=1.0, mean_p_mach=[0.0], horizon=1.0,
        rem_machine_work=[0.0], mnext=None, due_date=1.0,
    )
    assert ctx0["frac"] == 0.0
    assert ctx0["idle_machine"] == 0.0
    assert ctx0["idle_p"] == 0.0
    assert ctx0["next_queue_work"] == 0.0
