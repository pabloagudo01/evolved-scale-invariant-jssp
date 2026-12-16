"""Priority rules and state features for Giffler-Thompson scheduling."""
from __future__ import annotations

import math
from typing import Callable, Dict


def _div(a: float, b: float) -> float:
    return a / b if abs(b) > 1e-6 else 0.0


def prioridad_adimensional(c: Dict[str, float]) -> float:
    """Scale-invariant three-term priority rule (higher is better)."""
    return -(_div(c["p"], c["work"]) + (0.2498 + c["idle_machine"]) * c["idle_global"])


def prioridad_record21(c: Dict[str, float]) -> float:
    """Float-safe form of the 39-node evolved record #21."""
    return -(_div(c["p"], c["work"]) + 12.0 * c["midle"] + (0.246 if c["midle"] > 0.0 else 0.0))


CLASSICAL_RULES = ["SPT", "LPT", "MWKR", "LWKR", "MOR", "LOR", "WINQ", "FIFO", "ATC"]


def get_rule(name: str) -> Callable[[Dict[str, float]], float]:
    """Return the priority function for a classical or evolved rule name."""
    if name == "SPT":
        return lambda c: -c["p"]
    if name == "LPT":
        return lambda c: c["p"]
    if name == "MWKR":
        return lambda c: c["work"]
    if name == "LWKR":
        return lambda c: -c["work"]
    if name == "MOR":
        return lambda c: c["ops"]
    if name == "LOR":
        return lambda c: -c["ops"]
    if name == "WINQ":
        return lambda c: -c["next_queue_work"]
    if name == "FIFO":
        return lambda c: -c["jready_global"]
    if name == "ATC":
        return lambda c: (1.0 / max(c["p"], 1e-12)) * math.exp(-c["due_slack"] / 2.0)
    if name == "Adimensional":
        return prioridad_adimensional
    if name == "Evolucionado_21":
        return prioridad_record21
    raise KeyError(name)


def build_context(est, j, m, d, k, nj, nm, job_ready, mach_ready, rem_work,
                  job_total, mean_p, mean_p_mach, horizon, rem_machine_work,
                  mnext, due_date) -> Dict[str, float]:
    """Build the common feature dictionary used by every priority rule."""
    mrstar = mach_ready[m]
    idle = est - mrstar
    queue_next = rem_machine_work[mnext] if mnext is not None else 0.0
    return {
        "p": d / mean_p,
        "work": rem_work[j] / mean_p,
        "ops": (nm - k) / float(nm),
        "idx": k / float(nm),
        "frac": rem_work[j] / job_total[j] if job_total[j] > 0.0 else 0.0,
        "jtotal": job_total[j] / mean_p,
        "est": est / horizon,
        "jready": job_ready[j] / horizon,
        "mready": mrstar / horizon,
        "midle": idle / horizon,
        "jwait": (est - job_ready[j]) / horizon,
        "idle_global": idle / mean_p,
        "idle_machine": idle / mean_p_mach[m] if mean_p_mach[m] > 0.0 else 0.0,
        "idle_p": idle / d if d > 0.0 else 0.0,
        "jwait_global": (est - job_ready[j]) / mean_p,
        "jready_global": job_ready[j] / mean_p,
        "mready_global": mrstar / mean_p,
        "next_queue_work": queue_next / mean_p,
        "due_slack": max(0.0, due_date - est - d) / mean_p,
        "mean_p": mean_p,
        "d": d,
    }
