"""CP-SAT model, warm-start helpers, and single-variant runner."""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

from ortools.sat.python import cp_model

from .gt import verify_schedule


def build_model(inst: Dict, hint_agenda=None, hint_cmax=None):
    """Build the interval CP-SAT model, optionally with an integer warm start."""
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    jobs = inst["jobs"]
    horizon = int(sum(int(d) for job in jobs for _, d in job))
    model = cp_model.CpModel()
    starts = {}
    ends = {}
    by_machine = [[] for _ in range(m)]
    for j in range(n):
        for k in range(m):
            mm, d = int(jobs[j][k][0]), int(jobs[j][k][1])
            s = model.NewIntVar(0, horizon, f"s_{j}_{k}")
            e = model.NewIntVar(0, horizon, f"e_{j}_{k}")
            iv = model.NewIntervalVar(s, d, e, f"iv_{j}_{k}")
            starts[(j, k)] = s
            ends[(j, k)] = e
            by_machine[mm].append(iv)
            if k > 0:
                model.Add(s >= ends[(j, k - 1)])
    for mm in range(m):
        model.AddNoOverlap(by_machine[mm])
    makespan = model.NewIntVar(0, horizon, "makespan")
    model.AddMaxEquality(makespan, [ends[(j, m - 1)] for j in range(n)])
    model.Minimize(makespan)
    if hint_agenda is not None:
        for (j, k), var in starts.items():
            _, st, _ = hint_agenda[j][k]
            model.AddHint(var, int(round(st)))
        model.AddHint(makespan, int(round(hint_cmax)))
    return model, makespan, starts, horizon


def extract_agenda(inst: Dict, solver, starts) -> List:
    """Extract a verified-format agenda from a solved CP-SAT model."""
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    jobs = inst["jobs"]
    agenda = [[None] * m for _ in range(n)]
    for j in range(n):
        for k in range(m):
            mm, d = int(jobs[j][k][0]), int(jobs[j][k][1])
            st = int(solver.Value(starts[(j, k)]))
            agenda[j][k] = (mm, float(st), float(st + d))
    return agenda


def solve_variant(inst: Dict, budget: float, variant: str,
                  hints: Dict[str, Tuple[List, int]]) -> Dict:
    """Solve one cold/hinted CP-SAT variant within a wall-time budget."""
    if variant == "frio":
        model, makespan, starts, horizon = build_model(inst)
    else:
        ag, cm = hints[variant]
        model, makespan, starts, horizon = build_model(inst, ag, cm)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(budget)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 42
    solver.parameters.log_search_progress = False
    t0 = time.perf_counter()
    status = solver.Solve(model)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    status_name = solver.StatusName(status)
    cmax: Optional[int] = None
    bound: Optional[int] = None
    verified = False
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        obj = int(round(solver.ObjectiveValue()))
        bound = int(round(solver.BestObjectiveBound()))
        agenda = extract_agenda(inst, solver, starts)
        ok, recalc, msg = verify_schedule(inst, agenda, tol=1e-6)
        if not ok or abs(recalc - obj) > 1e-6:
            raise RuntimeError(f"Invalid CP-SAT schedule: {msg} ({recalc} vs {obj})")
        verified = True
        cmax = obj
    elif status != cp_model.INFEASIBLE:  # pragma: no cover - unknown/aborted solver status
        try:
            bound = int(round(solver.BestObjectiveBound()))
        except Exception:
            bound = None
    return {
        "variant": variant,
        "budget_s": budget,
        "status": status_name,
        "cmax": cmax,
        "bound": bound,
        "wall_ms": wall_ms,
        "solver_time_s": solver.WallTime(),
        "branches": solver.NumBranches(),
        "conflicts": solver.NumConflicts(),
        "verified": verified,
    }


def integer_agenda(inst: Dict, agenda) -> List:
    """Round an agenda to integer start/completion times in original units."""
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    return [[(int(agenda[j][k][0]), float(round(agenda[j][k][1])), float(round(agenda[j][k][2])))
             for k in range(m)] for j in range(n)]
