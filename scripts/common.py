"""Compatibility facade: repo paths + core functions from :mod:`jssp`."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from jssp import (  # noqa: E402,F401
    CLASSICAL_RULES,
    generate_schedule,
    get_rule,
    holm_bonferroni,
    load_benchmarks,
    load_internal,
    parse_instance,
    scale_instance,
    verify_checksums,
    verify_schedule,
    wilcoxon_paired,
)

FINAL = str(ROOT)
DATA = str(ROOT / "data")
BENCH_DIR = str(ROOT / "data" / "benchmarks")
META_PATH = str(ROOT / "data" / "benchmarks_meta.json")
INTERNAL = str(ROOT / "data" / "internal")
