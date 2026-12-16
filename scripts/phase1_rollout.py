#!/usr/bin/env python3
"""Phase 1.3 — Rollout/Pilot Search and Beam-Rollout on 120 LA+TA instances.

B in {1,2,4,8}.  B=1 is pure Rollout/Pilot Search; B>1 is Beam-Rollout with
the Adimensional rule as completion policy.  All 120 schedules are verified
independently.  Results are compared with the Adimensional base rule (B=1 of
the previous local Beam Search) and with the previous local Beam Search
(B=1,4,16,64) stored in data/beam_resumen.json.
"""
from __future__ import annotations

import csv
import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor

import common as C
import rollout_solver as rs

OUT = C.DATA
BS = [1, 2, 4, 8]


def _worker(inst):
    rows = []
    res = {}
    for B in BS:
        t0 = time.perf_counter()
        r = rs.resolver_rollout(inst, B=B, return_agenda=True)
        ok, cmax_rec, msg = C.verify_schedule(inst, r["agenda"], tol=1e-5)
        ms = (time.perf_counter() - t0) * 1000.0
        if not ok or abs(cmax_rec - float(r["makespan"])) > 2e-5 * max(1.0, abs(float(r["makespan"]))):
            raise RuntimeError(f"Invalid schedule {inst['nombre']} B={B}: {msg} ({cmax_rec} vs {r['makespan']})")
        cmax = int(round(float(r["makespan"])))
        gap = 100.0 * (cmax - inst["bks"]) / inst["bks"]
        res[B] = {"makespan": cmax, "gap_pct": gap, "ms": ms}
        rows.append({
            "instancia": inst["nombre"], "familia": inst["familia"],
            "n_jobs": inst["n_jobs"], "n_mach": inst["n_mach"], "bks": inst["bks"],
            "B": B, "makespan": cmax, "gap_pct": gap, "tiempo_ms": ms, "valido": True,
        })
    return inst["nombre"], res, rows


def main() -> None:
    ok, _ = C.verify_checksums()
    if not ok:
        raise RuntimeError("JSPLIB checksum mismatch")
    insts = [x for x in C.load_benchmarks() if x["familia"] in ("LA", "TA")]
    rs.core()  # compile before timing / workers
    print(f"Rollout/Beam-Rollout: {len(insts)} LA+TA instances x B={BS}")
    rows = []
    resultados = {}
    t_all = time.perf_counter()
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as ex:
        for i, (name, res, rs_rows) in enumerate(ex.map(_worker, insts), 1):
            resultados[name] = res
            rows.extend(rs_rows)
            if i % 10 == 0 or i == len(insts):
                print(f"  {i}/{len(insts)} {name}: " +
                      ", ".join(f"B{B}={res[B]['makespan']}({res[B]['ms']:.0f}ms)" for B in BS))
    wall = time.perf_counter() - t_all
    rows.sort(key=lambda r: (r["instancia"], r["B"]))
    csv_path = os.path.join(OUT, "phase1_rollout.csv")
    fields = ["instancia", "familia", "n_jobs", "n_mach", "bks", "B", "makespan",
              "gap_pct", "tiempo_ms", "valido"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            rr = dict(r)
            rr["gap_pct"] = f"{r['gap_pct']:.6f}"
            rr["tiempo_ms"] = f"{r['tiempo_ms']:.4f}"
            w.writerow(rr)

    summary = {"n_instances": len(insts), "BS": BS, "por_B": {}, "por_familia": {}, "detalle": resultados}
    for B in BS:
        vals = [resultados[x["nombre"]][B] for x in insts]
        gaps = [v["gap_pct"] for v in vals]
        times = [v["ms"] for v in vals]
        wins = sum(1 for x in insts if resultados[x["nombre"]][B]["makespan"] < resultados[x["nombre"]][1]["makespan"])
        ties = sum(1 for x in insts if resultados[x["nombre"]][B]["makespan"] == resultados[x["nombre"]][1]["makespan"])
        losses = len(insts) - wins - ties
        imps = [100.0 * (resultados[x["nombre"]][1]["makespan"] - resultados[x["nombre"]][B]["makespan"]) /
                resultados[x["nombre"]][1]["makespan"] for x in insts
                if resultados[x["nombre"]][B]["makespan"] < resultados[x["nombre"]][1]["makespan"]]
        summary["por_B"][str(B)] = {
            "gap_medio_pct": statistics.fmean(gaps),
            "gap_mediano_pct": statistics.median(gaps),
            "gap_min_pct": min(gaps), "gap_max_pct": max(gaps),
            "n_mejor_que_B1": wins, "n_empate_B1": ties, "n_peor_que_B1": losses,
            "mejora_media_en_mejoradas_pct": statistics.fmean(imps) if imps else 0.0,
            "mejora_maxima_pct": max(imps) if imps else 0.0,
            "tiempo_medio_ms": statistics.fmean(times),
            "tiempo_mediano_ms": statistics.median(times),
            "tiempo_total_s": sum(times) / 1000.0,
        }
        for fam in ("LA", "TA"):
            sub = [resultados[x["nombre"]][B] for x in insts if x["familia"] == fam]
            gf = [v["gap_pct"] for v in sub]
            tf = [v["ms"] for v in sub]
            summary["por_familia"][f"{fam}_B{B}"] = {
                "n": len(sub), "gap_medio_pct": statistics.fmean(gf),
                "gap_mediano_pct": statistics.median(gf),
                "tiempo_medio_ms": statistics.fmean(tf),
            }

    # Paired Wilcoxon tests vs B=1 and vs local beam
    names = [x["nombre"] for x in insts]
    tests = {}
    for B in BS[1:]:
        a = [resultados[n][str(B) if str(B) in resultados[n] else B]["makespan"] for n in names]
        b = [resultados[n][1]["makespan"] for n in names]
        t = C.wilcoxon_paired(a, b)
        t["comparison"] = f"B={B} vs B=1 (d = Cmax_B - Cmax_1; negative favours larger B)"
        tests[f"B{B}_vs_B1"] = t

    # Local priority beam comparison stored in data/beam_resumen.json
    beam_path = os.path.join(OUT, "beam_resumen.json")
    prev_beam = json.load(open(beam_path, encoding="utf-8")) if os.path.exists(beam_path) else None
    if prev_beam:
        summary["previous_local_beam_gap_medio_pct"] = {
            str(B): prev_beam["por_B"][str(B)]["gap_medio_pct"] for B in prev_beam["anchos"]
        }
        summary["previous_local_beam_tiempo_medio_ms"] = {
            str(B): prev_beam["por_B"][str(B)]["tiempo_medio_ms"] for B in prev_beam["anchos"]
        }
        # Improvement of each Rollout B over best previous local beam (B=64) and same B
        tests_prev = {}
        for B in BS:
            our = [resultados[n][B]["makespan"] for n in names]
            for prevB in prev_beam["anchos"]:
                if str(prevB) not in prev_beam["por_B"]:
                    continue
                # reconstruct prev beam makespan from detalle in CSV/resumen
                prev_det = prev_beam.get("detalle", {})
                if not prev_det:
                    continue
                base = [int(round(float(prev_det[n][str(prevB)]["makespan"]))) for n in names]
                wins = sum(1 for x, y in zip(our, base) if x < y)
                ties = sum(1 for x, y in zip(our, base) if x == y)
                losses = len(names) - wins - ties
                tests_prev[f"rollout_B{B}_vs_localbeam_B{prevB}"] = {
                    "wins_rollout": wins, "ties": ties, "losses_rollout": losses,
                    "gap_mean_rollout_pct": statistics.fmean(resultados[n][B]["gap_pct"] for n in names),
                    "gap_mean_localbeam_pct": statistics.fmean(100.0 * (int(round(float(prev_det[n][str(prevB)]["makespan"]))) - next(x["bks"] for x in insts if x["nombre"] == n)) / next(x["bks"] for x in insts if x["nombre"] == n) for n in names),
                }
        summary["tests_vs_previous_local_beam"] = tests_prev
    summary["tests"] = tests
    summary["wall_time_parallel_s"] = wall

    with open(os.path.join(OUT, "phase1_rollout.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    L = []
    L.append("# Phase 1.3 — Rollout/Pilot Search and Beam-Rollout (120 LA+TA instances)\n\n")
    L.append("Completion (rollout/pilot) policy: Adimensional rule. Each child of the GT conflict set is completed greedily "
             "with this rule; the best complete rollout is the incumbent. B=1 is pure Rollout/Pilot Search; B>1 keeps the "
             "B partial states with lowest rollout makespan, preserving the B=1 trajectory by elitism. "
             "All 120 schedules verified independently; JSPLIB SHA-256 verified.\n\n")
    L.append("| B | Gap mean (%) | Gap median (%) | vs B=1 W/T/L | Mean time (ms) | Median time (ms) | Total (s) | LA gap (%) | TA gap (%) |\n")
    L.append("|---:|---:|---:|---|---:|---:|---:|---:|---:|\n")
    for B in BS:
        m = summary["por_B"][str(B)]
        L.append(f"| {B} | {m['gap_medio_pct']:.2f} | {m['gap_mediano_pct']:.2f} | "
                 f"{m['n_mejor_que_B1']}/{m['n_empate_B1']}/{m['n_peor_que_B1']} | "
                 f"{m['tiempo_medio_ms']:.1f} | {m['tiempo_mediano_ms']:.1f} | {m['tiempo_total_s']:.1f} | "
                 f"{summary['por_familia'][f'LA_B{B}']['gap_medio_pct']:.2f} | "
                 f"{summary['por_familia'][f'TA_B{B}']['gap_medio_pct']:.2f} |\n")
    L.append("\n## Paired Wilcoxon tests (Cmax)\n\n")
    for k, t in tests.items():
        L.append(f"- {k}: median diff {t['median_diff']:+.1f}, p={t['p_value']:.3e}, rank-biserial={t['rank_biserial']:.3f}.\n")
    if prev_beam:
        L.append("\n## Comparison with previous local Beam Search\n\n")
        L.append("| Method | Gap mean (%) | Mean time (ms) |\n|---|---:|---:|\n")
        for B in prev_beam["anchos"]:
            m = prev_beam["por_B"][str(B)]
            L.append(f"| Local Beam (priority-ranked), B={B} | {m['gap_medio_pct']:.2f} | {m['tiempo_medio_ms']:.1f} |\n")
        for B in BS:
            m = summary["por_B"][str(B)]
            L.append(f"| Rollout/Beam-Rollout, B={B} | {m['gap_medio_pct']:.2f} | {m['tiempo_medio_ms']:.1f} |\n")
        if summary.get("tests_vs_previous_local_beam"):
            L.append("\nPairwise wins of Rollout methods over the previous local Beam:\n\n")
            for k, v in summary["tests_vs_previous_local_beam"].items():
                L.append(f"- {k}: {v['wins_rollout']}/{v['ties']}/{v['losses_rollout']} (W/T/L rollout).\n")
    L.append(f"\nTotal wall time of the parallel benchmark: {wall:.1f} s (8 workers).\n")
    with open(os.path.join(OUT, "phase1_rollout.md"), "w", encoding="utf-8") as f:
        f.writelines(L)
    print("Wrote phase1_rollout.csv/json/md; wall", round(wall, 1), "s")
    for B in BS:
        m = summary["por_B"][str(B)]
        print(f"B={B}: gap_mean={m['gap_medio_pct']:.2f}% median={m['gap_mediano_pct']:.2f}% "
              f"W/T/L vs B1={m['n_mejor_que_B1']}/{m['n_empate_B1']}/{m['n_peor_que_B1']} "
              f"t_mean={m['tiempo_medio_ms']:.1f}ms total={m['tiempo_total_s']:.1f}s")


if __name__ == "__main__":
    main()
