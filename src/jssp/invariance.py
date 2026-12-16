"""Scale-invariance evaluator and legacy-failure diagnostics."""
from __future__ import annotations

import math
from typing import Dict, Tuple

from .gt import generate_schedule, verify_schedule


def truncated_instance(inst: Dict, lam: float) -> Dict:
    """Replicate the legacy wrapper that truncates scaled durations with int()."""
    return {
        "nombre": inst.get("nombre", ""),
        "n_jobs": int(inst["n_jobs"]),
        "n_mach": int(inst["n_mach"]),
        "jobs": [[[int(m), int(float(d) * lam)] for m, d in job] for job in inst["jobs"]],
    }


def original_diagnostic(inst_scaled: Dict, lam: float = 1.0) -> Dict:
    """Replay the legacy integer-truncating algorithm and report its failure cause."""
    del lam
    jobs = inst_scaled["jobs"]
    nj, nm = int(inst_scaled["n_jobs"]), int(inst_scaled["n_mach"])
    next_op = [0] * nj
    job_ready = [0] * nj
    mach_ready = [0] * nm
    int_jobs = [[(int(m), int(d)) for m, d in job] for job in jobs]
    job_total = [sum(d for _, d in job) for job in int_jobs]
    rem_work = job_total[:]
    total_work = sum(job_total)
    scale = total_work / float(nj * nm)
    horizon = float(max(max(job_total) if job_total else 1, total_work / float(nm), 1))
    pending = nj * nm
    steps = 0
    while pending:
        avail = []
        for j in range(nj):
            k = next_op[j]
            if k < nm:
                m, d = int_jobs[j][k]
                est = job_ready[j] if job_ready[j] >= mach_ready[m] else mach_ready[m]
                avail.append((est, j, m, d, k))
        star = min(avail, key=lambda x: (x[0] + x[3], x[0], x[1]))
        mstar = star[2]
        ectstar = star[0] + star[3]
        conflictos = [x for x in avail if x[2] == mstar and x[0] < ectstar]
        if not conflictos:
            n_zero = sum(1 for job in int_jobs for _, d in job if d == 0)
            return {
                "ok": False, "reason": "empty_conflict_set",
                "step": steps, "pending": pending,
                "star_duration_truncated": float(star[3]),
                "star_is_zero_duration": int(star[3]) == 0,
                "total_zero_duration_ops": n_zero,
                "n_zero_duration_ops_total_instance": n_zero,
            }
        mr_star = mach_ready[mstar]
        mejor = None
        mejor_clave = (float("-inf"), 0)
        for est, j, m, d, k in conflictos:
            kk = next_op[j]
            c = {
                "p": d / scale, "work": rem_work[j] / scale,
                "ops": (nm - kk) / float(nm), "idx": kk / float(nm),
                "jtotal": job_total[j] / scale, "est": est / horizon,
                "jready": job_ready[j] / horizon, "mready": mr_star / horizon,
                "midle": (est - mr_star) / horizon,
                "jwait": (est - job_ready[j]) / horizon,
                "frac": rem_work[j] / float(job_total[j]) if job_total[j] else 0.0,
            }
            p_ratio = c["p"] / c["work"] if abs(c["work"]) > 1e-6 else 0.0
            val = -p_ratio - 12.0 * c["midle"] - (0.246 if c["midle"] > 0.0 else 0.0)
            if not math.isfinite(val):  # pragma: no cover - defensive
                return {"ok": False, "reason": "nonfinite_priority", "step": steps}
            clave = (float(val), -j)
            if clave > mejor_clave:
                mejor_clave = clave
                mejor = (est, j, m, d, k)
        est, j, m, d, k = mejor
        ct = est + d
        mach_ready[m] = ct
        job_ready[j] = ct
        rem_work[j] -= d
        next_op[j] += 1
        pending -= 1
        steps += 1
    return {"ok": True, "reason": "ok", "makespan": int(max(job_ready) if job_ready else 0)}


def normalized_agenda_diff(ag_base, ag_scaled, lam: float, tol: float = 1e-5) -> int:
    """Count operations whose normalised (machine, start, completion) differs."""
    diff = 0
    for ja, jb in zip(ag_base, ag_scaled):
        for (ma, sa, ca), (mb, sb, cb) in zip(ja, jb):
            esc = max(1.0, abs(sa), abs(ca))
            if int(ma) != int(mb) or abs(sb / lam - sa) > tol * esc or abs(cb / lam - ca) > tol * esc:
                diff += 1
    return diff


def evaluate_scaled_rule(inst_base: Dict, inst_scaled: Dict, rule: str, lam: float,
                         base: Tuple[float, list]) -> Dict:
    """Evaluate structural validity and decision invariance of one float-safe rule."""
    c0, a0 = base
    c1, a1 = generate_schedule(inst_scaled, rule, canonical=True, return_agenda=True)
    ok, recalc, msg = verify_schedule(inst_scaled, a1)
    err = abs(float(c1) / lam - float(c0)) / max(1.0, abs(float(c0)))
    diff = normalized_agenda_diff(a0, a1, lam)
    return {
        "structural_valid": bool(ok and abs(recalc - float(c1)) <= 1e-5 * max(1.0, abs(float(c1)))),
        "structural_msg": msg,
        "makespan_norm": float(c1) / lam,
        "makespan_base": float(c0),
        "error_rel": err,
        "makespan_invariant": bool(err <= 1e-7),
        "decision_diff_ops": diff,
        "decision_invariant": bool(diff == 0),
    }
