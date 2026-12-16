from __future__ import annotations

from types import SimpleNamespace

import pytest
from ortools.sat.python import cp_model

import jssp.cpsat as CS
from jssp.gt import generate_schedule, verify_schedule


def test_integer_agenda_rounds():
    inst = {"n_jobs": 1, "n_mach": 2, "jobs": [[[0, 1], [1, 1]]]}
    ag = [[(0, 0.2, 1.4), (1, 1.6, 2.2)]]
    assert CS.integer_agenda(inst, ag) == [[(0, 0.0, 1.0), (1, 2.0, 2.0)]]


def test_build_model_cold_and_hint_and_solve(tiny_instance):
    model, makespan, starts, horizon = CS.build_model(tiny_instance)
    assert horizon == 9 and len(starts) == 4 and makespan is not None

    cold = CS.solve_variant(tiny_instance, budget=1.0, variant="frio", hints={})
    assert cold["status"] in ("OPTIMAL", "FEASIBLE")
    assert cold["verified"] is True
    assert cold["cmax"] == 5
    assert cold["bound"] is not None

    c_hint, ag_hint = generate_schedule(tiny_instance, "Adimensional", return_agenda=True)
    ag_int = CS.integer_agenda(tiny_instance, ag_hint)
    hints = {"hint_adimensional": (ag_int, int(round(c_hint)))}
    hinted = CS.solve_variant(tiny_instance, budget=1.0,
                              variant="hint_adimensional", hints=hints)
    assert hinted["verified"] is True
    assert hinted["cmax"] == 5


def test_extract_agenda():
    inst = {"n_jobs": 1, "n_mach": 1, "jobs": [[[0, 3]]]}
    class FakeSolver:
        def Value(self, var):
            return 4
    model, _, starts, _ = CS.build_model(inst)
    ag = CS.extract_agenda(inst, FakeSolver(), starts)
    assert ag == [[(0, 4.0, 7.0)]]
    assert verify_schedule(inst, ag)[0]


def test_invalid_schedule_raises(monkeypatch, tiny_instance):
    monkeypatch.setattr(CS, "verify_schedule", lambda *a, **k: (False, 0.0, "bad"))
    with pytest.raises(RuntimeError, match="Invalid CP-SAT schedule"):
        CS.solve_variant(tiny_instance, budget=1.0, variant="frio", hints={})


def _fake_solver(monkeypatch, status, bound_value=None, bound_raises=False):
    class FakeSolver:
        def __init__(self):
            self.parameters = SimpleNamespace()

        def Solve(self, model):
            return status

        def StatusName(self, st):
            return "INFEASIBLE" if st == cp_model.INFEASIBLE else "UNKNOWN"

        def BestObjectiveBound(self):
            if bound_raises:
                raise RuntimeError("no bound")
            return bound_value

        def WallTime(self):
            return 0.0

        def NumBranches(self):
            return 0

        def NumConflicts(self):
            return 0

    monkeypatch.setattr(CS.cp_model, "CpSolver", FakeSolver)


def test_infeasible_and_unknown_status_branches(monkeypatch, tiny_instance):
    _fake_solver(monkeypatch, cp_model.INFEASIBLE)
    r = CS.solve_variant(tiny_instance, budget=0.5, variant="frio", hints={})
    assert r["status"] == "INFEASIBLE"
    assert r["cmax"] is None and r["bound"] is None and r["verified"] is False

    _fake_solver(monkeypatch, cp_model.UNKNOWN, bound_value=7)
    r = CS.solve_variant(tiny_instance, budget=0.5, variant="frio", hints={})
    assert r["status"] == "UNKNOWN" and r["bound"] == 7

    _fake_solver(monkeypatch, cp_model.UNKNOWN, bound_raises=True)
    r = CS.solve_variant(tiny_instance, budget=0.5, variant="frio", hints={})
    assert r["status"] == "UNKNOWN" and r["bound"] is None
