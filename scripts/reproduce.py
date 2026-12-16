#!/usr/bin/env python3
"""Single-command reproduction pipeline for the released experiments.

Default: verify checksums, rerun the four validation phases, regenerate all
figures, and run the pytest suite.  Use --quick to only verify checksums and
run the tests, or selectively skip expensive stages.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_step(label: str, cmd: list[str]) -> None:
    print(f"\n=== {label} ===", flush=True)
    t0 = time.time()
    subprocess.run(cmd, cwd=ROOT, check=True)
    print(f"--- {label}: {time.time() - t0:.1f} s ---", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true", help="checksums + numerical audit + tests only")
    ap.add_argument("--skip-fair", action="store_true")
    ap.add_argument("--skip-invariance", action="store_true")
    ap.add_argument("--skip-rollout", action="store_true")
    ap.add_argument("--skip-cpsat", action="store_true")
    ap.add_argument("--skip-figures", action="store_true")
    ap.add_argument("--skip-audit", action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()
    py = sys.executable

    check_code = (
        "import sys; sys.path.insert(0, 'src'); "
        "from jssp import verify_checksums; "
        "ok, d = verify_checksums(); "
        "print(f'JSPLIB SHA-256: {sum(x[\"ok\"] for x in d)}/{len(d)} verified'); "
        "raise SystemExit(0 if ok else 1)"
    )
    run_step("verify JSPLIB checksums", [py, "-c", check_code])
    if not args.quick:
        if not args.skip_fair:
            run_step("Phase 1.1 fair regime benchmark", [py, "scripts/phase1_fair.py"])
        if not args.skip_invariance:
            run_step("Phase 1.2 scale invariance", [py, "scripts/phase1_invariance.py"])
        if not args.skip_rollout:
            run_step("Phase 1.3 rollout/beam-rollout", [py, "scripts/phase1_rollout.py"])
        if not args.skip_cpsat:
            run_step("Phase 1.4 CP-SAT warm-start", [py, "scripts/phase1_cpsat.py"])
        if not args.skip_figures:
            run_step("Regenerate figures", [py, "scripts/make_figures.py"])
    if not args.skip_audit:
        run_step("Numerical audit", [py, "scripts/audit_numbers.py"])
    if not args.skip_tests:
        run_step("pytest suite", [py, "-m", "pytest", "-q"])


if __name__ == "__main__":
    main()
