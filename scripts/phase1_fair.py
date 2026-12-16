#!/usr/bin/env python3
"""Phase 1 audit: fair comparison of classical dispatch rules under three
schedule-generation regimes (Active, Non-Delay, delta-active) on 138 JSPLIB
instances, with paired Wilcoxon + Holm-Bonferroni tests.
"""
from __future__ import annotations

import csv
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor

import common as C

OUT = C.DATA
RULES = ["SPT", "LPT", "MWKR", "LWKR", "MOR", "LOR", "WINQ", "FIFO", "ATC"]
REGIMES = [
    ("active", None),
    ("non_delay", None),
    ("delta", 0.25),
    ("delta", 0.5),
    ("delta", 0.75),
]


def regime_label(regime: str, delta) -> str:
    if regime == "delta":
        return f"delta_{delta:.2f}"
    return regime


def _worker(inst):
    rows = []
    configs = [(r, reg, d, f"{r}|{regime_label(reg, d)}") for r in RULES for reg, d in REGIMES]
    configs += [("Adimensional", reg, d, f"Adimensional|{regime_label(reg, d)}") for reg, d in REGIMES]
    for rule, regime, delta, cfg in configs:
        t0 = time.perf_counter()
        cmax, agenda = C.generate_schedule(
            inst, rule, regime=regime, delta=delta, canonical=False, return_agenda=True
        )
        ms = (time.perf_counter() - t0) * 1000.0
        ok, cr, msg = C.verify_schedule(inst, agenda)
        if not ok or abs(cr - cmax) > 1e-5 * max(1.0, abs(cmax)):
            raise RuntimeError(f"Invalid schedule {inst['nombre']} {cfg}: {msg}")
        rows.append({
            "instancia": inst["nombre"], "familia": inst["familia"],
            "n_jobs": inst["n_jobs"], "n_mach": inst["n_mach"], "bks": inst["bks"],
            "rule": rule, "regime": regime_label(regime, delta),
            "cmax": float(cmax), "gap_pct": 100.0 * (float(cmax) - inst["bks"]) / inst["bks"],
            "tiempo_ms": ms, "valido": True,
        })
    return inst["nombre"], rows


def main() -> None:
    ok, details = C.verify_checksums()
    if not ok:
        raise RuntimeError("JSPLIB checksum mismatch")
    with open(os.path.join(OUT, "checksum_verification.json"), "w", encoding="utf-8") as f:
        json.dump({"all_ok": ok, "n": len(details), "detalles": details}, f, indent=2)

    insts = C.load_benchmarks()
    print(f"Fair GT benchmark: {len(insts)} instances x {10 * 5} rule/regime configs")
    rows = []
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as ex:
        for name, rs in ex.map(_worker, insts, chunksize=2):
            rows.extend(rs)
    rows.sort(key=lambda r: (r["instancia"], r["rule"], r["regime"]))

    csv_path = os.path.join(OUT, "phase1_fair_benchmark.csv")
    fields = ["instancia", "familia", "n_jobs", "n_mach", "bks", "rule", "regime",
              "cmax", "gap_pct", "tiempo_ms", "valido"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            rr = dict(r)
            rr["gap_pct"] = f"{r['gap_pct']:.6f}"
            rr["tiempo_ms"] = f"{r['tiempo_ms']:.4f}"
            rr["cmax"] = f"{r['cmax']:.6f}"
            w.writerow(rr)

    # Aggregation by configuration
    summary_cfg = {}
    keys = sorted({(r["rule"], r["regime"]) for r in rows})
    for rule, regime in keys:
        sub = [r for r in rows if r["rule"] == rule and r["regime"] == regime]
        gaps = [r["gap_pct"] for r in sub]
        times = [r["tiempo_ms"] for r in sub]
        per_fam = {}
        for fam in ["FT", "LA", "TA", "ORB", "ABZ"]:
            g = [r["gap_pct"] for r in sub if r["familia"] == fam]
            per_fam[fam] = statistics.fmean(g) if g else None
        summary_cfg[f"{rule}|{regime}"] = {
            "rule": rule, "regime": regime,
            "gap_mean_pct": statistics.fmean(gaps),
            "gap_median_pct": statistics.median(gaps),
            "gap_min_pct": min(gaps), "gap_max_pct": max(gaps),
            "time_mean_ms": statistics.fmean(times),
            "per_family_gap_mean_pct": per_fam,
        }

    # Best regime per classical rule (selected by mean gap over 138 instances)
    best_per_rule = {}
    for rule in RULES:
        cand = [(cfg, v) for cfg, v in summary_cfg.items() if v["rule"] == rule]
        cfg, v = min(cand, key=lambda x: x[1]["gap_mean_pct"])
        best_per_rule[rule] = {"config": cfg, "regime": v["regime"], "gap_mean_pct": v["gap_mean_pct"]}

    # Paired tests: Adimensional Active vs each classical rule's best regime
    by_key = {}
    for r in rows:
        by_key[(r["instancia"], r["rule"], r["regime"])] = r

    def paired_test(rule, regime, ref_rule="Adimensional", ref_regime="active"):
        names = [x["nombre"] for x in insts]
        a = [by_key[(n, rule, regime)]["cmax"] for n in names]  # baseline
        b = [by_key[(n, ref_rule, ref_regime)]["cmax"] for n in names]  # ours
        gaps_a = [by_key[(n, rule, regime)]["gap_pct"] for n in names]
        gaps_b = [by_key[(n, ref_rule, ref_regime)]["gap_pct"] for n in names]
        t = C.wilcoxon_paired(a, b)
        # win/tie/loss in Cmax for ours (lower better)
        wins = sum(1 for x, y in zip(a, b) if y < x - 1e-9)
        ties = sum(1 for x, y in zip(a, b) if abs(y - x) <= 1e-9)
        losses = sum(1 for x, y in zip(a, b) if y > x + 1e-9)
        t.update({
            "baseline": f"{rule}|{regime}", "reference": f"{ref_rule}|{ref_regime}",
            "gap_mean_baseline": statistics.fmean(gaps_a),
            "gap_mean_reference": statistics.fmean(gaps_b),
            "gap_diff_pp": statistics.fmean(gaps_b) - statistics.fmean(gaps_a),
            "wins_reference": wins, "ties": ties, "losses_reference": losses,
        })
        return t

    tests_best = {}
    for rule in RULES:
        reg = best_per_rule[rule]["regime"]
        tests_best[rule] = paired_test(rule, reg)
    p = [tests_best[r]["p_value"] for r in RULES]
    padj = C.holm_bonferroni(p)
    for r, pa in zip(RULES, padj):
        tests_best[r]["p_value_holm"] = pa
        tests_best[r]["significant_0.05"] = bool(pa < 0.05)

    tests_active = {}
    for rule in RULES:
        tests_active[rule] = paired_test(rule, "active")
    padj_a = C.holm_bonferroni([tests_active[r]["p_value"] for r in RULES])
    for r, pa in zip(RULES, padj_a):
        tests_active[r]["p_value_holm"] = pa
        tests_active[r]["significant_0.05"] = bool(pa < 0.05)

    # Best classical configuration overall
    best_cfg = min(
        [(cfg, v) for cfg, v in summary_cfg.items() if v["rule"] in RULES],
        key=lambda x: x[1]["gap_mean_pct"],
    )
    best_rule, best_regime = best_cfg[1]["rule"], best_cfg[1]["regime"]
    test_best_overall = paired_test(best_rule, best_regime)
    test_best_overall["p_value_holm"] = test_best_overall["p_value"]

    # Non-delay specific comparison
    best_nd_cfg = min(
        [(cfg, v) for cfg, v in summary_cfg.items() if v["rule"] in RULES and v["regime"] == "non_delay"],
        key=lambda x: x[1]["gap_mean_pct"],
    )
    best_nd_rule = best_nd_cfg[1]["rule"]
    test_best_nd = paired_test(best_nd_rule, "non_delay")

    out = {
        "n_instances": len(insts), "n_rules_classical": len(RULES),
        "regimes": ["active", "non_delay", "delta_0.25", "delta_0.50", "delta_0.75"],
        "summary_by_config": summary_cfg,
        "best_regime_per_classical_rule": best_per_rule,
        "best_classical_overall": {"config": best_cfg[0], **best_cfg[1]},
        "best_classical_nondelay": {"config": best_nd_cfg[0], **best_nd_cfg[1]},
        "tests_vs_best_regime_holm9": tests_best,
        "tests_vs_active_holm9": tests_active,
        "test_vs_best_classical_overall": test_best_overall,
        "test_vs_best_classical_nondelay": test_best_nd,
        "wilcoxon_definition": "two-sided paired Wilcoxon signed-rank on Cmax (a=baseline, b=Adimensional); positive rank_biserial means Adimensional tends to lower Cmax",
    }
    with open(os.path.join(OUT, "phase1_fair_summary.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    # Markdown report
    L = []
    L.append("# Phase 1 audit — fair comparison across GT regimes (138 JSPLIB instances)\n\n")
    L.append(f"All {len(insts)} JSPLIB instances verified by SHA-256. "
             "Every schedule was independently verified. Rules: "
             + ", ".join(RULES) + ", Adimensional.\n\n")
    L.append("## Best regime per classical rule (mean gap, 138 instances)\n\n")
    L.append("| Rule | Best regime | Gap mean (%) | Gap median (%) | Adim active gap (%) | Δ pp (ours−base) | Wins/Ties/Losses (ours) | Wilcoxon p | Holm p | Rank-biserial |\n")
    L.append("|---|---|---:|---:|---:|---:|---|---:|---:|---:|\n")
    for rule in RULES:
        b = tests_best[rule]
        v = summary_cfg[best_per_rule[rule]["config"]]
        L.append(f"| {rule} | {b['baseline'].split('|')[1]} | {v['gap_mean_pct']:.2f} | {v['gap_median_pct']:.2f} | "
                 f"{b['gap_mean_reference']:.2f} | {b['gap_diff_pp']:+.2f} | {b['wins_reference']}/{b['ties']}/{b['losses_reference']} | "
                 f"{b['p_value']:.3e} | {b['p_value_holm']:.3e} | {b['rank_biserial']:.3f} |\n")
    L.append("\n## All classical configurations (mean gap %)\n\n")
    L.append("| Rule | Active | Non-Delay | δ=0.25 | δ=0.50 | δ=0.75 | Adim Active | Adim Non-Delay | Adim δ=0.25 | Adim δ=0.50 | Adim δ=0.75 |\n")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n")
    regs = ["active", "non_delay", "delta_0.25", "delta_0.50", "delta_0.75"]
    for rule in RULES:
        vals = [f"{summary_cfg[f'{rule}|{reg}']['gap_mean_pct']:.2f}" for reg in regs]
        avals = [f"{summary_cfg[f'Adimensional|{reg}']['gap_mean_pct']:.2f}" for reg in regs]
        L.append(f"| {rule} | " + " | ".join(vals) + " | " + " | ".join(avals) + " |\n")
    ad = {reg: summary_cfg[f"Adimensional|{reg}"]["gap_mean_pct"] for reg in regs}
    L.append("| **Adimensional** | " + " | ".join(f"{ad[r]:.2f}" for r in regs) + " | — | — | — | — | — |\n")
    L.append("\n## Reference tests\n\n")
    L.append(f"- Best classical overall: `{test_best_overall['baseline']}` (mean gap {test_best_overall['gap_mean_baseline']:.2f}% vs "
             f"Adimensional active {test_best_overall['gap_mean_reference']:.2f}%, Δ={test_best_overall['gap_diff_pp']:+.2f} pp, "
             f"p={test_best_overall['p_value']:.3e}, rank-biserial={test_best_overall['rank_biserial']:.3f}).\n")
    L.append(f"- Best classical Non-Delay: `{test_best_nd['baseline']}` (mean gap {test_best_nd['gap_mean_baseline']:.2f}% vs "
             f"Adimensional active {test_best_nd['gap_mean_reference']:.2f}%, Δ={test_best_nd['gap_diff_pp']:+.2f} pp, "
             f"p={test_best_nd['p_value']:.3e}, rank-biserial={test_best_nd['rank_biserial']:.3f}).\n")
    L.append("\n*Notes.* Wilcoxon signed-rank tests are paired on makespan across the 138 instances, two-sided. "
             "Holm-Bonferroni correction is applied across the nine classical rules' best regimes. "
             "The rank-biserial correlation uses d = Cmax(baseline) − Cmax(Adimensional); positive values favor Adimensional. "
             "Best-regime selection uses the same 138 instances and is therefore descriptive/exploratory.\n")
    with open(os.path.join(OUT, "phase1_fair_benchmark.md"), "w", encoding="utf-8") as f:
        f.write("".join(L))
    print("Wrote phase1_fair_benchmark.csv/.md and phase1_fair_summary.json")
    for rule in RULES:
        b = tests_best[rule]
        print(f"  {rule:4s} best={b['baseline']:22s} p={b['p_value']:.2e} holm={b['p_value_holm']:.2e} rb={b['rank_biserial']:.3f}")
    print("  Adim gaps by regime:", {r: round(ad[r], 2) for r in regs})


if __name__ == "__main__":
    main()
