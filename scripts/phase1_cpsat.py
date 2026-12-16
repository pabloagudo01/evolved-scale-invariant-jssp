#!/usr/bin/env python3
"""Phase 1.4 — CP-SAT warm-start on all 80 Taillard instances.

Budgets: 0.5 s and 2.0 s.  Variants per instance/budget:
  * frio (no hint)
  * hint_adimensional (verified active-GT schedule of Adimensional rule)
  * hint_best_classical_nondelay (verified Non-Delay schedule of the best
    classical rule under Non-Delay in Phase 1.1; here MWKR)

Model: standard CP-SAT interval model with AddNoOverlap, job precedences and
makespan minimisation; num_search_workers=1, random_seed=42.  Every returned
schedule is extracted and independently verified.  Reports win rate, mean
makespan improvement, mean BKS gap, and paired Wilcoxon tests.
"""
from __future__ import annotations

import csv
import json
import multiprocessing as mp
import os
import statistics
import sys
import time
from typing import Dict, List, Optional, Tuple

import common as C
from ortools.sat.python import cp_model

OUT = C.DATA
BUDGETS = [0.5, 2.0]
VARIANTS = ["frio", "hint_adimensional", "hint_best_classical_nondelay"]


def build_model(inst: Dict, hint_agenda=None, hint_cmax=None):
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
            mm, st, ct = hint_agenda[j][k]
            model.AddHint(var, int(round(st)))
        model.AddHint(makespan, int(round(hint_cmax)))
    return model, makespan, starts, horizon


def extract_agenda(inst: Dict, solver, starts) -> List:
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    jobs = inst["jobs"]
    agenda = [[None] * m for _ in range(n)]
    for j in range(n):
        for k in range(m):
            mm, d = int(jobs[j][k][0]), int(jobs[j][k][1])
            st = int(solver.Value(starts[(j, k)]))
            agenda[j][k] = (mm, float(st), float(st + d))
    return agenda


def solve_variant(inst: Dict, budget: float, variant: str, hints: Dict[str, Tuple[List, int]]) -> Dict:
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
    cmax = None
    bound = None
    verified = False
    verr = ""
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        obj = int(round(solver.ObjectiveValue()))
        bound = int(round(solver.BestObjectiveBound()))
        agenda = extract_agenda(inst, solver, starts)
        ok, recalc, msg = C.verify_schedule(inst, agenda, tol=1e-6)
        if not ok or abs(recalc - obj) > 1e-6:
            verr = f"Invalid CP-SAT schedule: {msg} ({recalc} vs {obj})"
            raise RuntimeError(f"{inst['nombre']} {budget} {variant}: {verr}")
        verified = True
        cmax = obj
    elif status != cp_model.INFEASIBLE:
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
    n, m = int(inst["n_jobs"]), int(inst["n_mach"])
    return [[(int(agenda[j][k][0]), float(round(agenda[j][k][1])), float(round(agenda[j][k][2])))
             for k in range(m)] for j in range(n)]


def process_instance(args):
    inst, hint_rule = args
    name = inst["nombre"]
    bks = int(inst["bks"])
    # Hint 1: Adimensional active schedule (canonical float-safe rule)
    c_ad, ag_ad = C.generate_schedule(inst, "Adimensional", canonical=True, return_agenda=True)
    ag_ad_i = integer_agenda(inst, ag_ad)
    ok_a, rec_a, msg_a = C.verify_schedule(inst, ag_ad_i)
    if not ok_a or abs(rec_a - int(round(c_ad))) > 1e-6:
        raise RuntimeError(f"Adimensional hint invalid {name}: {msg_a}")
    # Hint 2: best classical Non-Delay rule from Phase 1.1 (MWKR)
    c_mw, ag_mw = C.generate_schedule(inst, hint_rule, regime="non_delay", canonical=False,
                                      return_agenda=True)
    ag_mw_i = integer_agenda(inst, ag_mw)
    ok_m, rec_m, msg_m = C.verify_schedule(inst, ag_mw_i)
    if not ok_m or abs(rec_m - int(round(c_mw))) > 1e-6:
        raise RuntimeError(f"MWKR non-delay hint invalid {name}: {msg_m}")
    hints = {
        "hint_adimensional": (ag_ad_i, int(round(c_ad))),
        "hint_best_classical_nondelay": (ag_mw_i, int(round(c_mw))),
    }
    rows = []
    for budget in BUDGETS:
        for variant in VARIANTS:
            r = solve_variant(inst, budget, variant, hints)
            cmax = r["cmax"]
            r.update({
                "instance": name,
                "n_jobs": inst["n_jobs"], "n_mach": inst["n_mach"], "bks": bks,
                "adimensional_cmax": int(round(c_ad)),
                "best_classical_nondelay_rule": hint_rule,
                "best_classical_nondelay_cmax": int(round(c_mw)),
                "gap_bks_pct": (100.0 * (cmax - bks) / bks) if cmax is not None else None,
            })
            rows.append(r)
    return name, rows


def main() -> None:
    ok, _ = C.verify_checksums()
    if not ok:
        raise RuntimeError("JSPLIB checksum mismatch")
    # Best classical Non-Delay rule from Phase 1.1 summary
    p1 = json.load(open(os.path.join(OUT, "phase1_fair_summary.json"), encoding="utf-8"))
    hint_rule = p1["best_classical_nondelay"]["config"].split("|")[0]
    assert p1["best_classical_nondelay"]["config"].endswith("non_delay"), p1["best_classical_nondelay"]
    insts = [x for x in C.load_benchmarks() if x["familia"] == "TA"]
    assert len(insts) == 80, len(insts)
    print(f"CP-SAT Taillard: {len(insts)} instances x {len(BUDGETS)} budgets x {len(VARIANTS)} variants = "
          f"{len(insts)*len(BUDGETS)*len(VARIANTS)} runs; classical Non-Delay hint = {hint_rule}")
    t0 = time.time()
    tasks = [(inst, hint_rule) for inst in insts]
    ctx = mp.get_context("fork")
    with ctx.Pool(processes=min(8, os.cpu_count() or 4)) as pool:
        results = pool.map(process_instance, tasks, chunksize=1)
    wall = time.time() - t0
    rows = []
    for name, rs in results:
        rows.extend(rs)
        print(f"  {name}: " + ", ".join(
            f"{r['budget_s']:g}s/{r['variant'].replace('hint_', 'h_')[:8]}={r['cmax']}" for r in rs))
    order = {x["nombre"]: i for i, x in enumerate(insts)}
    var_order = {v: i for i, v in enumerate(VARIANTS)}
    rows.sort(key=lambda r: (order[r["instance"]], r["budget_s"], var_order[r["variant"]]))

    csv_path = os.path.join(OUT, "phase1_cpsat_taillard.csv")
    fields = ["instance", "n_jobs", "n_mach", "bks", "adimensional_cmax",
              "best_classical_nondelay_rule", "best_classical_nondelay_cmax",
              "budget_s", "variant", "status", "cmax", "bound", "gap_bks_pct",
              "wall_ms", "solver_time_s", "branches", "conflicts", "verified"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            rr = {k: r.get(k) for k in fields}
            rr["gap_bks_pct"] = "" if r["gap_bks_pct"] is None else f"{r['gap_bks_pct']:.6f}"
            rr["wall_ms"] = f"{r['wall_ms']:.3f}"
            rr["solver_time_s"] = f"{r['solver_time_s']:.4f}"
            w.writerow(rr)

    names = [x["nombre"] for x in insts]
    bks = {x["nombre"]: int(x["bks"]) for x in insts}
    by = {(r["instance"], r["budget_s"], r["variant"]): r for r in rows}
    summary = {
        "n_instances": len(insts), "budgets": BUDGETS, "variants": VARIANTS,
        "best_classical_nondelay_rule": hint_rule,
        "hint_gap_mean_pct": {
            "adimensional": statistics.fmean(100.0 * (by[(n, 0.5, "hint_adimensional")]["adimensional_cmax"] - bks[n]) / bks[n] for n in names),
            "best_classical_nondelay": statistics.fmean(
                100.0 * (by[(n, 0.5, "hint_best_classical_nondelay")]["best_classical_nondelay_cmax"] - bks[n]) / bks[n]
                for n in names),
        },
        "per_combination": {}, "comparisons": {}, "paired_tests": {},
        "wall_time_parallel_s": wall,
        "detalle": {n: {} for n in names},
    }
    for budget in BUDGETS:
        for variant in VARIANTS:
            rs = [by[(n, budget, variant)] for n in names]
            valid = [r for r in rs if r["cmax"] is not None]
            gaps = [100.0 * (r["cmax"] - r["bks"]) / r["bks"] for r in valid]
            summary["per_combination"][f"{budget:g}s_{variant}"] = {
                "n": len(rs), "n_with_solution": len(valid),
                "n_optimal": sum(1 for r in rs if r["status"] == "OPTIMAL"),
                "n_verified": sum(1 for r in rs if r["verified"]),
                "gap_mean_pct": statistics.fmean(gaps) if gaps else None,
                "gap_median_pct": statistics.median(gaps) if gaps else None,
                "gap_min_pct": min(gaps) if gaps else None,
                "gap_max_pct": max(gaps) if gaps else None,
                "wall_mean_ms": statistics.fmean(r["wall_ms"] for r in rs),
            }
        # comparisons vs cold
        for variant in ["hint_adimensional", "hint_best_classical_nondelay"]:
            wins = ties = losses = 0
            wins_both_valid = losses_both_valid = ties_both_valid = 0
            cold_no_sol_hint_yes = 0
            cold_yes_hint_no = 0
            both_no_sol = 0
            imp_abs, imp_pct, worsen_abs, worsen_pct, net_abs, net_pct = [], [], [], [], [], []
            pairs_a, pairs_b = [], []  # cold, hint on both feasible pairs
            for n in names:
                cf = by[(n, budget, "frio")]["cmax"]
                ch = by[(n, budget, variant)]["cmax"]
                if cf is not None and ch is not None:
                    pairs_a.append(float(cf)); pairs_b.append(float(ch))
                    delta = cf - ch
                    net_abs.append(delta)
                    net_pct.append(100.0 * delta / cf)
                    if ch < cf:
                        wins += 1
                        wins_both_valid += 1
                        imp_abs.append(delta)
                        imp_pct.append(100.0 * delta / cf)
                    elif ch > cf:
                        losses += 1
                        losses_both_valid += 1
                        worsen_abs.append(-delta)
                        worsen_pct.append(100.0 * (-delta) / cf)
                    else:
                        ties += 1
                        ties_both_valid += 1
                elif cf is None and ch is not None:
                    cold_no_sol_hint_yes += 1
                    wins += 1
                elif cf is not None and ch is None:
                    cold_yes_hint_no += 1
                    losses += 1
                else:
                    both_no_sol += 1
                    ties += 1
            tests = C.wilcoxon_paired(pairs_a, pairs_b)
            summary["comparisons"][f"{budget:g}s_{variant}_vs_frio"] = {
                "wins_hint": wins, "ties": ties, "losses_hint": losses,
                "wins_both_valid": wins_both_valid,
                "losses_both_valid": losses_both_valid,
                "ties_both_valid": ties_both_valid,
                "win_rate": wins / float(len(names)),
                "win_rate_both_valid": (wins_both_valid / float(len(pairs_a))) if pairs_a else 0.0,
                "win_rate_including_availability": wins / float(len(names)),
                "cold_no_solution_hint_yes": cold_no_sol_hint_yes,
                "cold_yes_hint_no_solution": cold_yes_hint_no,
                "both_no_solution": both_no_sol,
                "n_valid_pairs": len(pairs_a),
                "mean_improvement_abs_on_wins": statistics.fmean(imp_abs) if imp_abs else 0.0,
                "mean_improvement_pct_on_wins": statistics.fmean(imp_pct) if imp_pct else 0.0,
                "mean_worsening_abs_on_losses": statistics.fmean(worsen_abs) if worsen_abs else 0.0,
                "mean_worsening_pct_on_losses": statistics.fmean(worsen_pct) if worsen_pct else 0.0,
                "mean_net_delta_abs_valid_pairs": statistics.fmean(net_abs) if net_abs else 0.0,
                "mean_net_delta_pct_valid_pairs": statistics.fmean(net_pct) if net_pct else 0.0,
                "mean_abs_improvement_including_worsening_valid_pairs": (
                    statistics.fmean(cf - ch for cf, ch in zip(pairs_a, pairs_b)) if pairs_a else 0.0),
            }
            summary["paired_tests"][f"{budget:g}s_{variant}_vs_frio"] = tests
            summary["comparisons"][f"{budget:g}s_{variant}_vs_frio"]["wilcoxon_p"] = tests["p_value"]
            summary["comparisons"][f"{budget:g}s_{variant}_vs_frio"]["rank_biserial"] = tests["rank_biserial"]
        # hint_adimensional vs best classical hint
        a = [by[(n, budget, "hint_adimensional")]["cmax"] for n in names]
        b = [by[(n, budget, "hint_best_classical_nondelay")]["cmax"] for n in names]
        # handle None: count separately; test on both feasible pairs
        pa = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
        wins = sum(1 for x, y in zip(a, b) if x is not None and (y is None or x < y))
        ties = sum(1 for x, y in zip(a, b) if x == y)
        losses = sum(1 for x, y in zip(a, b) if y is not None and (x is None or x > y))
        t = C.wilcoxon_paired([x for x, _ in pa], [y for _, y in pa])
        summary["paired_tests"][f"{budget:g}s_hint_adimensional_vs_hint_classical"] = t
        summary["comparisons"][f"{budget:g}s_hint_adimensional_vs_hint_classical"] = {
            "wins_adimensional": wins, "ties": ties, "losses_adimensional": losses,
            "n_valid_pairs": len(pa), "wilcoxon_p": t["p_value"], "rank_biserial": t["rank_biserial"],
        }
    for n in names:
        for budget in BUDGETS:
            summary["detalle"][n][f"{budget:g}s"] = {
                v: {"cmax": by[(n, budget, v)]["cmax"], "status": by[(n, budget, v)]["status"]}
                for v in VARIANTS
            }
    with open(os.path.join(OUT, "phase1_cpsat_taillard.json"), "w", encoding="utf-8") as f:
        json.dump({"resumen": summary, "filas": rows}, f, indent=2, ensure_ascii=False)

    L = []
    L.append("# Phase 1.4 — CP-SAT warm-start on all 80 Taillard instances\n\n")
    L.append(f"CP-SAT interval model + `AddNoOverlap`, `num_search_workers=1`, seed 42. "
             f"{len(insts)} Taillard instances × budgets {BUDGETS} × {len(VARIANTS)} variants = "
             f"{len(insts)*len(BUDGETS)*len(VARIANTS)} runs; every returned schedule independently verified. "
             f"Best classical Non-Delay hint = `{hint_rule}` (from Phase 1.1). "
             f"Hint mean BKS gaps: Adimensional {summary['hint_gap_mean_pct']['adimensional']:.2f}%, "
             f"{hint_rule} Non-Delay {summary['hint_gap_mean_pct']['best_classical_nondelay']:.2f}%.\n\n")
    L.append("## Summary per budget and variant\n\n")
    L.append("| Budget | Variant | Solutions | Optimal | Verified | Gap mean (%) | Gap median (%) | Mean time (ms) |\n")
    L.append("|---:|---|---:|---:|---:|---:|---:|---:|\n")
    for budget in BUDGETS:
        for variant in VARIANTS:
            m = summary["per_combination"][f"{budget:g}s_{variant}"]
            L.append(f"| {budget:g} s | {variant} | {m['n_with_solution']}/{m['n']} | {m['n_optimal']} | "
                     f"{m['n_verified']} | {m['gap_mean_pct']:.2f} | {m['gap_median_pct']:.2f} | {m['wall_mean_ms']:.1f} |\n")
    L.append("\n## Warm-start vs cold (paired by instance)\n\n")
    L.append("| Budget | Comparison | Hint W/T/L | Win rate | Cold no-sol / hint sol | Mean gain on wins (Cmax, %) | Mean loss on losses (Cmax, %) | Mean net delta (cold−hint, valid pairs) | Wilcoxon p | Rank-biserial |\n")
    L.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|\n")
    for budget in BUDGETS:
        for variant in ["hint_adimensional", "hint_best_classical_nondelay"]:
            key = f"{budget:g}s_{variant}_vs_frio"
            c = summary["comparisons"][key]
            t = summary["paired_tests"][key]
            L.append(f"| {budget:g} s | {variant} vs cold | {c['wins_hint']}/{c['ties']}/{c['losses_hint']} | "
                     f"{100*c['win_rate']:.1f}% | {c['cold_no_solution_hint_yes']} | "
                     f"{c['mean_improvement_abs_on_wins']:.1f} ({c['mean_improvement_pct_on_wins']:.2f}%) | "
                     f"{c['mean_worsening_abs_on_losses']:.1f} ({c['mean_worsening_pct_on_losses']:.2f}%) | "
                     f"{c['mean_net_delta_abs_valid_pairs']:+.1f} ({c['mean_net_delta_pct_valid_pairs']:+.2f}%) | "
                     f"{t['p_value']:.3e} | {t['rank_biserial']:+.3f} |\n")
    L.append("\n## Adimensional hint vs best classical Non-Delay hint\n\n")
    L.append("| Budget | Adimensional W/T/L | Valid pairs | Wilcoxon p | Rank-biserial |\n|---:|---|---:|---:|---:|\n")
    for budget in BUDGETS:
        c = summary["comparisons"][f"{budget:g}s_hint_adimensional_vs_hint_classical"]
        t = summary["paired_tests"][f"{budget:g}s_hint_adimensional_vs_hint_classical"]
        L.append(f"| {budget:g} s | {c['wins_adimensional']}/{c['ties']}/{c['losses_adimensional']} | "
                 f"{c['n_valid_pairs']} | {t['p_value']:.3e} | {t['rank_biserial']:+.3f} |\n")
    L.append("\n*Definitions.* Wins/ties/losses compare makespan of hint variant vs cold at equal budget; "
             "instances where cold returns no feasible solution while the hint variant returns one are counted "
             "as wins and reported separately. Paired Wilcoxon signed-rank is two-sided on instances where both "
             "variants returned a feasible solution (`d = Cmax_cold − Cmax_hint`; positive rank-biserial favours the hint). "
             "Mean gain/loss are reported separately so that improvements and regressions are not masked.\n")
    L.append(f"\nParallel wall time: {wall:.1f} s.\n")
    with open(os.path.join(OUT, "phase1_cpsat_taillard.md"), "w", encoding="utf-8") as f:
        f.writelines(L)
    print("Wrote phase1_cpsat_taillard.csv/json/md; wall", round(wall, 1))
    for budget in BUDGETS:
        print(f"--- budget {budget}s ---")
        for variant in VARIANTS:
            m = summary["per_combination"][f"{budget:g}s_{variant}"]
            print(f"  {variant}: sol={m['n_with_solution']}/80 gap_mean={m['gap_mean_pct']:.2f}% "
                  f"gap_med={m['gap_median_pct']:.2f}% opt={m['n_optimal']}")
        for variant in ["hint_adimensional", "hint_best_classical_nondelay"]:
            key = f"{budget:g}s_{variant}_vs_frio"
            c = summary["comparisons"][key]; t = summary["paired_tests"][key]
            print(f"  {key}: W/T/L={c['wins_hint']}/{c['ties']}/{c['losses_hint']} "
                  f"cold_no_sol={c['cold_no_solution_hint_yes']} p={t['p_value']:.2e} "
                  f"rb={t['rank_biserial']:+.3f} net={c['mean_net_delta_abs_valid_pairs']:+.1f}")


if __name__ == "__main__":
    main()
