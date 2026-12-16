"""Deterministic Giffler-Thompson schedule generator and schedule verifier."""
from __future__ import annotations

import math
from typing import Callable, Dict, Optional, Tuple

from .rules import build_context, get_rule


def generate_schedule(inst: Dict, rule: str | Callable, regime: str = "active",
                      delta: Optional[float] = None, canonical: bool = False,
                      return_agenda: bool = False):
    """Generate a schedule with Active, Non-Delay or delta-parameterised GT.

    ``regime`` is one of ``active``, ``non_delay`` or ``delta`` (with
    ``delta`` in [0, 1]).  The conflict-set threshold is

        T = EST_min + delta * (ECT* - EST_min),

    where EST_min is the minimum earliest start among candidate operations on
    the critical machine; delta=0 reproduces pure non-delay and delta=1 the
    active Giffler-Thompson conflict set (Bierwirth & Mattfeld, 1999).
    """
    fn = get_rule(rule) if isinstance(rule, str) else rule
    if regime == "active":
        rule_delta = 1.0
    elif regime == "non_delay":
        rule_delta = 0.0
    elif regime == "delta":
        rule_delta = float(delta if delta is not None else 0.5)
        if not (0.0 <= rule_delta <= 1.0):
            raise ValueError("delta must be in [0,1]")
    else:
        raise ValueError(regime)

    nj, nm = int(inst["n_jobs"]), int(inst["n_mach"])
    jobs_raw = inst["jobs"]
    if canonical:
        mean_raw = sum(float(d) for job in jobs_raw for _, d in job) / float(nj * nm)
        jobs = [[(int(m), round(float(d) / mean_raw, 9)) for m, d in job] for job in jobs_raw]
    else:
        mean_raw = 1.0
        jobs = [[(int(m), float(d)) for m, d in job] for job in jobs_raw]

    next_op = [0] * nj
    job_ready = [0.0] * nj
    mach_ready = [0.0] * nm
    job_total = [sum(float(d) for _, d in job) for job in jobs]
    rem_work = job_total[:]
    total_work = sum(job_total)
    mean_p = total_work / float(nj * nm)
    horizon = max(max(job_total) if job_total else 1.0, total_work / float(nm), 1e-300)
    due_date = horizon
    machine_total = [0.0] * nm
    rem_machine_work = [0.0] * nm
    for job in jobs:
        for m, d in job:
            machine_total[m] += d
            rem_machine_work[m] += d
    mean_p_mach = [x / float(nj) for x in machine_total]
    agenda = [[(0, 0.0, 0.0) for _ in range(nm)] for _ in range(nj)] if return_agenda else None
    pending = nj * nm
    tol = 1e-12

    while pending:
        avail = []
        for j in range(nj):
            k = next_op[j]
            if k < nm:
                m, d = jobs[j][k]
                est = job_ready[j] if job_ready[j] >= mach_ready[m] else mach_ready[m]
                avail.append((est, j, m, d, k))
        star = min(avail, key=lambda x: (x[0] + x[3], x[0], x[1]))
        mstar = star[2]
        ectstar = star[0] + star[3]
        base_conf = [x for x in avail if x[2] == mstar and (x[0] < ectstar or x == star)]
        est_min = min(x[0] for x in base_conf)
        threshold = est_min + rule_delta * (ectstar - est_min)
        conflictos = [x for x in base_conf if x[0] <= threshold + tol]
        mejor = None
        mejor_key = (-math.inf, 0)
        for est, j, m, d, k in conflictos:
            mnext = int(jobs[j][k + 1][0]) if k + 1 < nm else None
            c = build_context(est, j, m, d, k, nj, nm, job_ready, mach_ready, rem_work,
                              job_total, mean_p, mean_p_mach, horizon, rem_machine_work,
                              mnext, due_date)
            val = fn(c)
            if not math.isfinite(val):
                raise ValueError("Non-finite priority")
            key = (float(val), -j)
            if key > mejor_key:
                mejor_key = key
                mejor = (est, j, m, d, k)
        est, j, m, d, k = mejor
        ct = est + d
        if agenda is not None:
            agenda[j][k] = (m, est, ct)
        mach_ready[m] = ct
        job_ready[j] = ct
        rem_work[j] -= d
        rem_machine_work[m] -= d
        next_op[j] += 1
        pending -= 1

    cmax_norm = max(job_ready) if job_ready else 0.0
    cmax = cmax_norm * mean_raw
    if agenda is not None and canonical:
        agenda = [[(m, st * mean_raw, ct * mean_raw) for (m, st, ct) in row] for row in agenda]
    if abs(cmax - round(cmax)) <= 1e-9 * max(1.0, abs(cmax)):
        cmax_out = int(round(cmax))
    else:
        cmax_out = cmax
    return cmax_out, agenda


def verify_schedule(inst: Dict, agenda, tol: float = 1e-6) -> Tuple[bool, float, str]:
    """Independently check machine overlap, precedence, durations, and makespan."""
    nj, nm = int(inst["n_jobs"]), int(inst["n_mach"])
    jobs = inst["jobs"]
    if agenda is None or len(agenda) != nj:
        return False, 0.0, "missing/wrong rows"
    by_m = {m: [] for m in range(nm)}
    cmax = 0.0
    for j in range(nj):
        if len(agenda[j]) != len(jobs[j]):
            return False, 0.0, "wrong ops count"
        prev = 0.0
        for k, (m, st, ct) in enumerate(agenda[j]):
            m_real, d_real = int(jobs[j][k][0]), float(jobs[j][k][1])
            if int(m) != m_real:
                return False, 0.0, "wrong machine"
            if abs((ct - st) - d_real) > tol * max(1.0, abs(d_real)):
                return False, 0.0, "duration mismatch"
            if st < prev - tol * max(1.0, abs(prev)) or st < -tol:
                return False, 0.0, "precedence violation"
            prev = ct
            cmax = max(cmax, ct)
            by_m[m].append((st, ct, j, k))
    for m in range(nm):
        ops = sorted(by_m[m])
        for a, b in zip(ops, ops[1:]):
            if b[0] < a[1] - tol * max(1.0, abs(a[1])):
                return False, 0.0, f"machine overlap {m}"
    return True, cmax, "ok"
