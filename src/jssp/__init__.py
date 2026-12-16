"""Scale-invariant evolutionary dispatching for the job shop scheduling problem."""
from __future__ import annotations

from .gt import generate_schedule, verify_schedule
from .instances import (
    data_root,
    load_benchmarks,
    load_internal,
    parse_instance,
    scale_instance,
    verify_checksums,
)
from .rules import (
    CLASSICAL_RULES,
    get_rule,
    prioridad_adimensional,
    prioridad_record21,
)
from .stats import holm_bonferroni, wilcoxon_paired

__version__ = "1.0.0"

__all__ = [
    "CLASSICAL_RULES",
    "__version__",
    "data_root",
    "generate_schedule",
    "get_rule",
    "holm_bonferroni",
    "load_benchmarks",
    "load_internal",
    "parse_instance",
    "prioridad_adimensional",
    "prioridad_record21",
    "scale_instance",
    "verify_checksums",
    "verify_schedule",
    "wilcoxon_paired",
]
