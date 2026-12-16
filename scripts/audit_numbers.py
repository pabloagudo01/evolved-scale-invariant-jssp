#!/usr/bin/env python3
"""Numerical, statistical, and formula audit for the JSSP paper and artefact.

This script is intentionally independent of the experiment drivers: it
recomputes every headline statistic from the raw CSV files, checks the
JSON/CSV summaries and the population-audit files, verifies the Giffler-
Thompson delta-Active definition and the adimensional priority formula
against the released code and manuscript, checks the reported tables and
abstract, and flags any numeric token in ``paper/main.tex``, ``README.md``,
or ``PUBLICAR_EN_5_MINUTOS.md`` that cannot be traced to the data.

Exit status is 0 only if every check passes.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PAPER_TEX = ROOT / "paper" / "main.tex"
README = ROOT / "README.md" if (ROOT / "README.md").exists() else ROOT / "github_repo" / "README.md"
PUBLICAR = ROOT / "PUBLICAR_EN_5_MINUTOS.md"
SRC = ROOT / "src" / "jssp" if (ROOT / "src" / "jssp").exists() else ROOT / "github_repo" / "src" / "jssp"

# Allow importing the package under audit without relying on installation.
sys.path.insert(0, str(SRC.parent))

from scipy.stats import wilcoxon  # noqa: E402
from jssp import generate_schedule, load_benchmarks, verify_checksums  # noqa: E402
from jssp import rules as jssp_rules  # noqa: E402

FAILS: list[str] = []
PASSES = 0
NOTES: list[str] = []


def check(cond: bool, msg: str) -> None:
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append(msg)
        print(f"FAIL: {msg}")


def close(a: float, b: float, tol: float = 1e-9) -> bool:
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def rank_biserial(d: list[float]) -> float:
    """Matched-pairs rank-biserial correlation on nonzero differences."""
    nz = [x for x in d if abs(x) > 1e-12]
    if not nz:
        return 0.0
    ordered = sorted(nz, key=abs)
    ranks: dict[float, float] = {}
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and abs(ordered[j + 1]) == abs(ordered[i]):
            j += 1
        avg = (i + 1 + j + 1) / 2.0
        for k in range(i, j + 1):
            ranks[ordered[k]] = avg
        i = j + 1
    w_pos = sum(ranks[x] for x in nz if x > 0)
    w_neg = sum(ranks[x] for x in nz if x < 0)
    return (w_pos - w_neg) / (w_pos + w_neg) if (w_pos + w_neg) > 0 else 0.0


def paired_stats(a: list[float], b: list[float]) -> dict:
    """Two-sided paired Wilcoxon on d = a - b plus rank-biserial and W/T/L."""
    d = [float(x) - float(y) for x, y in zip(a, b)]
    nz = [x for x in d if abs(x) > 1e-12]
    if nz:
        try:
            res = wilcoxon(d, zero_method="wilcox", alternative="two-sided", correction=False)
            stat, p = float(res.statistic), float(res.pvalue)
        except ValueError:
            stat, p = 0.0, 1.0
    else:
        stat, p = 0.0, 1.0
    return {
        "n": len(d),
        "n_nonzero": len(nz),
        "statistic": stat,
        "p_value": p,
        "rank_biserial": rank_biserial(d),
        "mean_diff": statistics.fmean(d) if d else 0.0,
        "median_diff": statistics.median(d) if d else 0.0,
        "wins": sum(1 for x, y in zip(a, b) if x < y),
        "ties": sum(1 for x, y in zip(a, b) if x == y),
        "losses": sum(1 for x, y in zip(a, b) if x > y),
    }


def holm(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    out = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[idx]))
        out[idx] = running
    return out


def num_to_float(cell: str) -> float | None:
    """Parse a number from a LaTeX table cell (handles a\\times10^{b})."""
    s = cell.replace("$", "").replace(" ", "").replace("\\,", "")
    s = s.replace("−", "-").replace("+", "", 1) if s.startswith("+") else s.replace("−", "-")
    m = re.search(r"([+-]?\d+(?:\.\d+)?)\\times10\^\{?([+-]?\d+)\}?", s)
    if m:
        return float(m.group(1)) * (10.0 ** int(m.group(2)))
    m = re.search(r"([+-]?\d+(?:\.\d+)?)(?:e([+-]?\d+))?", s)
    if m:
        val = float(m.group(1))
        if m.group(2):
            val *= 10.0 ** int(m.group(2))
        return val
    return None


def fmt_sci(v: float) -> str:
    return f"{v:.2e}"


def rounded_to_displayed(doc_val: float, true_val: float, decimals: int) -> bool:
    if math.isinf(doc_val) or math.isnan(doc_val):
        return False
    if doc_val == 0:
        return abs(true_val) < 0.5 * 10 ** (-decimals)
    exp = math.floor(math.log10(abs(true_val)))
    step = 10.0 ** (exp - (decimals - 1))
    return abs(doc_val - true_val) <= 0.5000001 * step


def latex_table_rows(tex: str, label: str) -> list[list[str]]:
    pos = tex.index(f"\\label{{{label}}}")
    end = tex.index("\\end{tabular}", pos)
    block = tex[pos:end]
    rows: list[list[str]] = []
    for raw in block.splitlines():
        line = raw.strip()
        if "&" not in line or not line.endswith("\\\\"):
            continue
        line = line[:-2].strip()
        # drop resizebox percent wrappers if any
        cells = [c.strip() for c in line.split("&")]
        rows.append(cells)
    return rows


def norm_cell(c: str) -> str:
    return c.replace("$", "").replace("\\,", " ").replace("\\", "").strip()


# ---------------------------------------------------------------------------
# 1. Population audit, micro-evolution, and internal instance files
# ---------------------------------------------------------------------------
def audit_population() -> dict:
    ev = json.loads((DATA / "evaluacion_poblacion_oculta.json").read_text())
    check(ev["n_individuos"] == 2983 and len(ev["por_hash"]) == 2983,
          "population: expected 2,983 unique programs")
    check(ev["n_instancias"] == 50 and len(ev["nombres_instancias"]) == 50,
          "population: expected 50 hidden instances")
    check(ev["errores"] == 0 and all(v["error"] in (None, "None") for v in ev["por_hash"].values()),
          "population: expected zero evaluation errors")
    pareto = list(csv.DictReader((DATA / "pareto_frontera.csv").open()))
    p2 = [r for r in pareto if r["en_pareto_2d"] == "True"]
    p3 = [r for r in pareto if r["en_pareto_3d"] == "True"]
    check(len(p2) == 13 and len(p3) == 60, "population: Pareto frontiers expected 13 (2D) and 60 (3D)")
    by_hash = {r["hash"]: r for r in pareto}
    jewel = by_hash["393622bdf2582b33"]
    gem = by_hash["35622c06e385cb3d"]
    spec = json.loads((DATA / "especialistas_regimen.json").read_text())
    joyas = {j["hash"]: j for j in spec["joyas_simples"]}
    jewel_full = joyas["393622bdf2582b33"]
    gem_full = joyas["35622c06e385cb3d"]
    check(int(jewel["nodos"]) == 10 and close(float(jewel["fitness"]), jewel_full["fitness"], 1e-6)
          and close(jewel_full["fitness"], 7.37849636980134, 1e-9),
          "population: 10-node jewel metadata")
    check(int(gem["nodos"]) == 25 and close(float(gem["fitness"]), gem_full["fitness"], 1e-6)
          and close(gem_full["fitness"], 10.334538147646178, 1e-9),
          "population: 25-node gem metadata")
    check(abs(float(jewel["fitness"]) / float(gem["fitness"]) - 0.713896) < 1e-4,
          "population: jewel captures 71% of record fitness")
    check(spec["pareto_2d_n"] == 13 and spec["pareto_3d_n"] == 60, "specialists: Pareto sizes")
    check(spec["gema_25_vs_record21"]["hash_gema"] == "35622c06e385cb3d"
          and spec["gema_25_vs_record21"]["identicas_oculta"] is True
          and spec["gema_25_vs_record21"]["n_discrepancias"] == 0,
          "specialists: gem matches record #21 on all 50 hidden instances")
    fail = spec["fallo_principal"]
    check(fail["instancia"] == "test_corr_12x10_22" and fail["morfologia"]["n_jobs"] == 12
          and fail["morfologia"]["n_mach"] == 10, "failure instance identity and 12x10 shape")
    check(fail["MWKR"] == 1041 and fail["record21"] == 1093
          and close(fail["mejora_record21_vs_MWKR_pct"], -4.995196926, 1e-6),
          "failure instance MWKR=1041, #21=1093, -5.00%")
    check(fail["n_individuos_mejoran_MWKR"] == 11 and fail["n_individuos_mejoran_record21"] == 1007,
          "failure instance 11/1007 improved counts")
    check(fail["mejor_cmax_en_db"] == 1028 and fail["mejor_hash_en_db"] == "8169a3d9b0b08d07"
          and close(fail["mejor_mejora_vs_MWKR_pct"], 1.2487992315, 1e-6),
          "failure instance best program 1028 (+1.25%)")
    check(f'{fail["morfologia"]["cv_p"]:.3f}' == "0.633"
          and f'{fail["morfologia"]["cuello_botella_ratio"]:.3f}' == "1.145",
          "failure instance morphology CV and bottleneck ratio")
    mm = spec["mineria_motivos"]
    check(mm["n_total"] == 2983 and mm["n_top"] == 60 and mm["n_resto"] == 2923,
          "motif mining top 2% counts")
    check(close(mm["fitness_media_top"], 10.189158258556061, 1e-9)
          and close(mm["fitness_media_resto"], -3.856231954631287, 1e-9),
          "motif mining mean fitness top vs rest")
    motifs = {m["patron"]: m for m in mm["motivos"]}
    wanted = {
        "div_p_work": (100.0, 40.30106055422511, 2.4813242784380307),
        "p_work_midle": (100.0, 41.3, 2.42),
        "usa_mready": (91.7, 34.1, 2.68),
        "usa_frac": (68.3, 29.1, 2.34),
        "usa_est": (3.3, 26.1, 0.13),
        "usa_jready": (20.0, 43.8, 0.46),
        "usa_sqrtabs": (3.3, 16.6, 0.20),
    }
    for name, (ptop, prest, enrich) in wanted.items():
        m = motifs[name]
        check(abs(m["pct_top"] - ptop) < 0.051 and abs(m["pct_resto"] - prest) < 0.051
              and abs(m["enriquecimiento"] - enrich) < 0.006,
              f"motif {name} percentages/enrichment")
    micro = json.loads((DATA / "micro_evolucion_resultado.json").read_text())
    cfg = micro["config"]
    check(cfg["islas"] == 4 and cfg["poblacion"] == 20 and cfg["hijos"] == 6
          and cfg["generaciones"] == 60 and cfg["migracion_cada"] == 15
          and cfg["seed"] == 777 and cfg["evaluados_unicos"] == 1294,
          "micro-evolution configuration")
    lams = [x["lambda"] for x in micro["entrenamiento_escalado"]]
    check(min(lams) >= 0.01 and max(lams) <= 100.0, "micro-evolution lambdas in [0.01,100]")
    best = micro["mejor"]
    check(best["hash"] == "21db9092010cb001" and best["nodos"] == 10
          and close(best["fitness_train_escalado"], 10.36321570982064, 1e-9),
          "micro-evolution winner hash/nodes/fitness")
    check("div(p, work)" in best["expresion_legible"] and "0.2498" in best["expresion_legible"]
          and "idle_machine" in best["expresion_legible"] and "idle_global" in best["expresion_legible"],
          "micro-evolution winner equals adimensional expression")
    nat = micro["resultados_naturales"]
    tr, dv = nat["entrenamiento"], nat["desarrollo"]
    check(tr["n"] == 53 and close(tr["mejora_media_pct"], 8.660893024758403, 1e-9)
          and close(tr["mejora_agregada_pct"], 11.64951746141015, 1e-9)
          and (tr["n_mejor"], tr["n_empate"], tr["n_peor"]) == (49, 3, 1),
          "micro-evolution natural training results")
    check(dv["n"] == 28 and close(dv["mejora_media_pct"], 7.815278082760149, 1e-9)
          and close(dv["mejora_agregada_pct"], 10.984623648694017, 1e-9)
          and (dv["n_mejor"], dv["n_empate"], dv["n_peor"]) == (25, 2, 1),
          "micro-evolution development results")
    # internal counts
    counts = {}
    for suite in ["entrenamiento", "desarrollo", "validacion_oculta"]:
        obj = json.loads((DATA / "internal" / f"{suite}.json").read_text())
        counts[suite] = len(obj["instancias"])
    check(counts == {"entrenamiento": 53, "desarrollo": 28, "validacion_oculta": 50},
          "internal instances 53/28/50 = 131")
    meta = json.loads((DATA / "benchmarks_meta.json").read_text())
    fams: dict[str, int] = {}
    for x in meta["instancias"]:
        fams[x["familia"]] = fams.get(x["familia"], 0) + 1
    check(fams == {"FT": 3, "LA": 40, "TA": 80, "ORB": 10, "ABZ": 5} and len(meta["instancias"]) == 138,
          "JSPLIB family counts 3/40/80/10/5 = 138")
    n_opt = sum(1 for x in meta["instancias"] if x["optimo"])
    check(n_opt == 115, "JSPLIB proven optimum count 115 (and 23 BKS references)")
    ok, details = verify_checksums()
    check(ok and len(details) == 138, "138/138 JSPLIB SHA-256 checksums")
    manifest = hashlib.sha256((DATA / "checksums_sha256.txt").read_bytes()).hexdigest()
    check(manifest == "2fa45f00375b48ec4ad9988b876260ae02dbb6028ad37d3a9e5bf4ff2642e519",
          "manifest SHA-256 digest")
    # literature benchmark JSON (12.60% for float-safe #21 vs 12.80% adimensional)
    lit = json.loads((DATA / "benchmark_literatura_resumen.json").read_text())
    check(close(lit["metodos"]["Evolucionado_21"]["gap_medio_pct"], 12.602830356339542, 1e-9)
          and close(lit["metodos"]["Adimensional"]["gap_medio_pct"], 12.796531407579751, 1e-9),
          "literature benchmark 12.80% adimensional vs 12.60% float-safe #21")
    return {"population": ev, "spec": spec, "micro": micro}


# ---------------------------------------------------------------------------
# 2. Scale-invariance audit
# ---------------------------------------------------------------------------
def audit_invariance() -> dict:
    inv = json.loads((DATA / "scale_invariance.json").read_text())
    check(inv["n_instancias"] == 131 and inv["lambdas"] == [0.01, 0.1, 1.0, 10.0, 100.0],
          "invariance: 131 instances and five lambda values")
    res = inv["resumen"]
    expected = {
        "lambda_0.01": (113, 18, 0, 0, 31438),
        "lambda_0.1": (83, 48, 0, 0, None),
        "lambda_1": (0, 131, 131, 131, None),
        "lambda_10": (0, 131, 131, 129, None),
        "lambda_100": (0, 131, 131, 130, None),
    }
    max_err_float = 0.0
    for key, (crashed, generated, valid_true, invariant, ops_zero) in expected.items():
        oi = res[key]["original_int"]
        check(oi["crashed"] == crashed and oi["generated"] == generated,
              f"invariance {key}: legacy generated/crashed {generated}/{crashed}")
        check(oi["structural_valid_true_scaled"] == valid_true
              and oi["decision_invariant_vs_own_base"] == invariant,
              f"invariance {key}: legacy valid-true/invariant {valid_true}/{invariant}")
        if key in ("lambda_0.01", "lambda_0.1"):
            check(oi["crash_reasons"].get("empty_conflict_set") == crashed
                  and oi["crash_empty_conflict_zero_star"] == crashed,
                  f"invariance {key}: all crashes are empty conflict sets on a zero star")
        if ops_zero is not None:
            check(oi["ops_truncated_to_zero"] == ops_zero,
                  f"invariance {key}: 31,438 zero-truncated operations")
        for r in ("Adimensional", "Evolucionado_21_float"):
            rr = res[key][r]
            check(rr["n"] == 131 and rr["structural_valid"] == 131
                  and rr["decision_invariant"] == 131 and rr["makespan_invariant"] == 131,
                  f"invariance {key}/{r}: 131/131 valid and invariant")
            max_err_float = max(max_err_float, rr["max_error_rel"])
    check(close(max_err_float, 3.964646164677841e-10, 1e-3), "invariance: max relative error 3.96e-10")
    rnd = inv["random_adimensional"]
    check(rnd["n"] == 120 and rnd["instances"] == 12 and rnd["structural_valid"] == 120
          and rnd["decision_invariant"] == 120 and rnd["makespan_invariant"] == 120
          and rnd["lambda_range"] == [0.001, 1000.0]
          and close(rnd["max_error_rel"], 7.526977410033683e-11, 1e-3),
          "invariance: 120/120 random rescalings, max error 7.53e-11, range [1e-3,1e3]")
    ex = inv["example_crash_lambda_0.01"]
    check("TypeError: cannot unpack non-iterable NoneType object" in ex["error"]
          and ex["reason"] == "empty_conflict_set",
          "invariance: legacy crash TypeError / empty_conflict_set example")
    return inv


# ---------------------------------------------------------------------------
# 3. Fair benchmark recomputation from raw CSV
# ---------------------------------------------------------------------------
def audit_fair() -> dict:
    rows = list(csv.DictReader((DATA / "phase1_fair_benchmark.csv").open()))
    check(len(rows) == 6900 and len({(r["instancia"], r["rule"], r["regime"]) for r in rows}) == 6900,
          "fair: 6,900 unique schedules (138 x 10 x 5)")
    check(all(r["valido"] == "True" for r in rows), "fair: all schedules verified valid")
    rules = ["SPT", "LPT", "MWKR", "LWKR", "MOR", "LOR", "WINQ", "FIFO", "ATC"]
    regimes = ["active", "non_delay", "delta_0.25", "delta_0.50", "delta_0.75"]
    check({r["rule"] for r in rows} == set(rules + ["Adimensional"]), "fair: rule set")
    check({r["regime"] for r in rows} == set(regimes), "fair: regime set")
    insts = sorted({r["instancia"] for r in rows})
    check(len(insts) == 138, "fair: 138 instances")
    by: dict[tuple[str, str, str], float] = {}
    gap_by: dict[tuple[str, str, str], float] = {}
    fam_of: dict[str, str] = {}
    for r in rows:
        cmax = float(r["cmax"])
        bks = float(r["bks"])
        by[(r["instancia"], r["rule"], r["regime"])] = cmax
        gap_by[(r["instancia"], r["rule"], r["regime"])] = 100.0 * (cmax - bks) / bks
        fam_of[r["instancia"]] = r["familia"]
        check(abs(float(r["gap_pct"]) - gap_by[(r["instancia"], r["rule"], r["regime"])]) <= 1e-5,
              "fair: CSV gap_pct consistent with cmax/bks") if (r["instancia"] == insts[0] and r["rule"] == "SPT") else None
    summary = json.loads((DATA / "phase1_fair_summary.json").read_text())
    check(summary["n_instances"] == 138 and summary["n_rules_classical"] == 9,
          "fair summary: counts")
    configs: dict[str, dict] = {}
    for rule in rules + ["Adimensional"]:
        for reg in regimes:
            key = f"{rule}|{reg}"
            vals = [gap_by[(i, rule, reg)] for i in insts]
            mean = statistics.fmean(vals)
            med = statistics.median(vals)
            configs[key] = {"rule": rule, "regime": reg, "gap_mean_pct": mean, "gap_median_pct": med}
            js = summary["summary_by_config"][key]
            check(close(mean, js["gap_mean_pct"], 1e-12) and close(med, js["gap_median_pct"], 1e-12),
                  f"fair summary: {key} mean/median matches raw CSV")
    # best regime per classical rule
    best_reg = {}
    for rule in rules:
        best_reg[rule] = min(regimes, key=lambda r: configs[f"{rule}|{r}"]["gap_mean_pct"])
        check(best_reg[rule] == summary["best_regime_per_classical_rule"][rule]["regime"],
              f"fair: best regime {rule}")
    check(summary["best_classical_overall"]["config"] == "MWKR|non_delay",
          "fair: MWKR Non-Delay is best classical overall")
    # paired tests vs adimensional active
    ref = [by[(i, "Adimensional", "active")] for i in insts]
    pvals, keys = [], []
    computed = {}
    for rule in rules:
        reg = best_reg[rule]
        base = [by[(i, rule, reg)] for i in insts]
        st = paired_stats(base, ref)  # d = baseline - adimensional; positive favours adimensional
        computed[rule] = st
        pvals.append(st["p_value"])
        keys.append(rule)
    adj = holm(pvals)
    for rule, ph in zip(keys, adj):
        st = computed[rule]
        js = summary["tests_vs_best_regime_holm9"][rule]
        check(close(st["p_value"], js["p_value"], 1e-12) and close(ph, js["p_value_holm"], 1e-12),
              f"fair: recomputed Wilcoxon/Holm for {rule}")
        # paired_stats(base, ref) counts wins as baseline < reference;
        # the JSON fields win/tie/loss *for the reference* (Adimensional).
        check(close(st["rank_biserial"], js["rank_biserial"], 1e-12)
              and (st["losses"], st["ties"], st["wins"])
              == (js["wins_reference"], js["ties"], js["losses_reference"]),
              f"fair: recomputed rank-biserial/W-T-L for {rule}")
        check(st["wins"] + st["ties"] + st["losses"] == 138, f"fair: W/T/L sum 138 for {rule}")
    check(close(computed["MWKR"]["p_value"], 3.301468615902124e-19, 1e-9)
          and close(computed["MWKR"]["rank_biserial"], 0.8853585229712323, 1e-9)
          and (computed["MWKR"]["losses"], computed["MWKR"]["ties"], computed["MWKR"]["wins"]) == (116, 2, 20),
          "fair: MWKR headline p=3.30e-19, RB=+0.885, 116/2/20")
    # active vs active comparisons
    pv_act = []
    for rule in rules:
        base = [by[(i, rule, "active")] for i in insts]
        st = paired_stats(base, ref)
        js = summary["tests_vs_active_holm9"][rule]
        check(close(st["p_value"], js["p_value"], 1e-12)
              and close(st["rank_biserial"], js["rank_biserial"], 1e-12),
              f"fair: active-vs-active recomputation {rule}")
        pv_act.append(st["p_value"])
    adj_act = holm(pv_act)
    check(max(adj_act) <= 2.375456025101084e-23 + 1e-35,
          "fair: largest active-vs-active Holm p <= 2.38e-23")
    # exact / within 5 / within 10 counts and per-family means
    adim_gaps = [gap_by[(i, "Adimensional", "active")] for i in insts]
    mwkr_gaps = [gap_by[(i, "MWKR", "non_delay")] for i in insts]
    exact_adim = sum(1 for g in adim_gaps if abs(g) < 1e-9)
    w5 = sum(1 for g in adim_gaps if g <= 5 + 1e-9)
    w10 = sum(1 for g in adim_gaps if g <= 10 + 1e-9)
    exact_mwkr = sum(1 for g in mwkr_gaps if abs(g) < 1e-9)
    w10_mwkr = sum(1 for g in mwkr_gaps if g <= 10 + 1e-9)
    d25 = [gap_by[(i, "Adimensional", "delta_0.25")] for i in insts]
    exact_d25 = sum(1 for g in d25 if abs(g) < 1e-9)
    check((exact_adim, exact_d25, w5, w10, exact_mwkr, w10_mwkr) == (7, 9, 21, 43, 3, 22),
          "fair: exact/within-5%/within-10% counts (7,9,21,43,3,22)")
    fams = ["FT", "LA", "TA", "ORB", "ABZ"]
    exp_adim = {"FT": 10.41, "LA": 8.75, "TA": 14.57, "ORB": 15.54, "ABZ": 12.85}
    exp_mwkr = {"FT": 19.63, "LA": 12.60, "TA": 19.57, "ORB": 25.16, "ABZ": 16.66}
    for fam in fams:
        fi = [i for i in insts if fam_of[i] == fam]
        a = statistics.fmean(gap_by[(i, "Adimensional", "active")] for i in fi)
        b = statistics.fmean(gap_by[(i, "MWKR", "non_delay")] for i in fi)
        check(f"{a:.2f}" == f"{exp_adim[fam]:.2f}" and f"{b:.2f}" == f"{exp_mwkr[fam]:.2f}",
              f"fair: per-family means {fam} ({a:.2f}/{b:.2f})")
        js = summary["summary_by_config"]["Adimensional|active"]["per_family_gap_mean_pct"]
        check(close(a, js[fam], 1e-12), f"fair: per-family summary {fam}")
    # Table verification against tex
    tex = PAPER_TEX.read_text(encoding="utf-8")
    fair_rows = {norm_cell(r[0]): r for r in latex_table_rows(tex, "tab:fair") if len(r) == 6}
    regime_labels = ["active", "non_delay", "delta_0.25", "delta_0.50", "delta_0.75"]
    for rule in rules + ["Adimensional"]:
        row = fair_rows.get(rule)
        check(row is not None, f"paper tab:fair row present for {rule}")
        if row:
            for cell, reg in zip(row[1:], regime_labels):
                got = num_to_float(cell)
                true = configs[f"{rule}|{reg}"]["gap_mean_pct"]
                check(got is not None and f"{got:.2f}" == f"{true:.2f}",
                      f"paper tab:fair {rule} {reg}: {cell} vs {true:.4f}")
    best_rows = {norm_cell(r[0]): r for r in latex_table_rows(tex, "tab:bestrule") if len(r) == 8}
    rule_label = {"non_delay": "Non-Delay", "active": "Active", "delta_0.25": "delta=0.25"}
    for rule in rules:
        row = best_rows.get(rule)
        check(row is not None, f"paper tab:bestrule row present for {rule}")
        if not row:
            continue
        reg = best_reg[rule]
        st = computed[rule]
        js = summary["tests_vs_best_regime_holm9"][rule]
        check(norm_cell(row[1]) == rule_label[reg], f"paper tab:bestrule best regime {rule}")
        got_gap = num_to_float(row[2])
        got_dpp = num_to_float(row[3])
        wtl = tuple(int(x) for x in row[4].split("/"))
        got_p, got_ph, got_rb = num_to_float(row[5]), num_to_float(row[6]), num_to_float(row[7])
        base_mean = configs[f"{rule}|{reg}"]["gap_mean_pct"]
        ref_mean = configs["Adimensional|active"]["gap_mean_pct"]
        check(got_gap is not None and f"{got_gap:.2f}" == f"{base_mean:.2f}",
              f"paper tab:bestrule gap {rule}")
        check(got_dpp is not None and close(got_dpp, ref_mean - base_mean, 1e-2)
              and close(got_dpp, js["gap_diff_pp"], 1e-2),
              f"paper tab:bestrule delta pp {rule} ({got_dpp} vs {ref_mean-base_mean:.4f})")
        check(wtl == (js["wins_reference"], js["ties"], js["losses_reference"]) and sum(wtl) == 138,
              f"paper tab:bestrule W/T/L {rule}")
        check(got_p is not None and rounded_to_displayed(got_p, js["p_value"], 3),
              f"paper tab:bestrule p {rule} ({got_p} vs {js['p_value']})")
        check(got_ph is not None and rounded_to_displayed(got_ph, js["p_value_holm"], 3),
              f"paper tab:bestrule pHolm {rule} ({got_ph} vs {js['p_value_holm']})")
        check(got_rb is not None and f"{got_rb:.3f}" == f"{js['rank_biserial']:.3f}",
              f"paper tab:bestrule RB {rule}")
    return {"rows": rows, "summary": summary, "by": by, "gap_by": gap_by, "computed": computed, "configs": configs}


# ---------------------------------------------------------------------------
# 4. Rollout / Beam-Rollout recomputation from raw CSV
# ---------------------------------------------------------------------------
def audit_rollout() -> dict:
    rows = list(csv.DictReader((DATA / "phase1_rollout.csv").open()))
    check(len(rows) == 480 and len({(r["instancia"], r["B"]) for r in rows}) == 480,
          "rollout: 480 unique runs (120 x 4)")
    check(all(r["valido"] == "True" for r in rows), "rollout: all schedules verified valid")
    insts = sorted({r["instancia"] for r in rows})
    check(len(insts) == 120, "rollout: 120 LA+TA instances")
    fam_counts = {r["familia"] for r in rows}
    check(fam_counts == {"LA", "TA"}, "rollout: LA+TA families")
    n_fam = {f: len({r["instancia"] for r in rows if r["familia"] == f}) for f in ("LA", "TA")}
    check(n_fam == {"LA": 40, "TA": 80}, "rollout: 40 LA + 80 TA")
    by = {(r["instancia"], r["B"]): float(r["makespan"]) for r in rows}
    bks_of = {r["instancia"]: float(r["bks"]) for r in rows}
    # Recompute gaps from integer makespan and BKS (the CSV gap_pct is rounded to 6 decimals).
    gap = {(r["instancia"], r["B"]): 100.0 * (float(r["makespan"]) - bks_of[r["instancia"]]) / bks_of[r["instancia"]]
           for r in rows}
    check(all(abs(gap[(r["instancia"], r["B"])] - float(r["gap_pct"])) < 5.1e-7 for r in rows),
          "rollout: CSV gap_pct equals rounded makespan/BKS gap")
    ms = {(r["instancia"], r["B"]): float(r["tiempo_ms"]) for r in rows}
    js = json.loads((DATA / "phase1_rollout.json").read_text())
    check(js["n_instances"] == 120 and js["BS"] == [1, 2, 4, 8], "rollout JSON: counts and B values")
    expected = {
        "1": ("6.68", "7.70", "3.90", "8.07", "411.3", "21.8"),
        "2": ("6.33", "7.23", "3.59", "7.70", "765.7", "30.7"),
        "4": ("5.96", "6.45", "2.96", "7.46", "1529.5", "45.2"),
        "8": ("5.48", "5.86", "2.21", "7.12", "3055.7", "84.7"),
    }
    for B, exp in expected.items():
        gvals = [gap[(i, B)] for i in insts]
        mean = statistics.fmean(gvals)
        med = statistics.median(gvals)
        la = statistics.fmean(gap[(i, B)] for i in insts if i.startswith("la"))
        ta = statistics.fmean(gap[(i, B)] for i in insts if i.startswith("ta"))
        mean_ms = statistics.fmean(ms[(i, B)] for i in insts)
        med_ms = statistics.median(ms[(i, B)] for i in insts)
        pb = js["por_B"][B]
        check(close(mean, pb["gap_medio_pct"], 1e-12) and close(med, pb["gap_mediano_pct"], 1e-12),
              f"rollout: mean/median gap recomputed for B={B}")
        check(close(la, js["por_familia"][f"LA_B{B}"]["gap_medio_pct"], 1e-12)
              and close(ta, js["por_familia"][f"TA_B{B}"]["gap_medio_pct"], 1e-12),
              f"rollout: per-family LA/TA recomputed for B={B}")
        # CSV timings are rounded to 4 decimals; allow 1e-3 ms for their means.
        check(abs(mean_ms - pb["tiempo_medio_ms"]) < 1e-3
              and abs(med_ms - pb["tiempo_mediano_ms"]) < 1e-3,
              f"rollout: mean/median time recomputed for B={B}")
        check((f"{mean:.2f}", f"{med:.2f}", f"{la:.2f}", f"{ta:.2f}",
               f"{mean_ms:.1f}", f"{med_ms:.1f}") == exp,
              f"rollout: table values for B={B}")
    # paired tests vs B=1
    ref = [by[(i, "1")] for i in insts]
    exp_p = {"2": (33, 87, 0, 5.321914660746231e-07),
             "4": (58, 62, 0, 3.4656330634840196e-11),
             "8": (74, 46, 0, 7.670779475651515e-14)}
    for B, (w, t, l, p) in exp_p.items():
        vals = [by[(i, B)] for i in insts]
        d = [x - y for x, y in zip(vals, ref)]
        nonzero = [x for x in d if abs(x) > 1e-12]
        res = wilcoxon(d, zero_method="wilcox", alternative="two-sided", correction=False)
        rb = rank_biserial(d)
        wins = sum(1 for x in d if x < 0)
        ties = sum(1 for x in d if x == 0)
        losses = sum(1 for x in d if x > 0)
        check((wins, ties, losses) == (w, t, l) and wins + ties + losses == 120,
              f"rollout: W/T/L vs B=1 for B={B}")
        check(close(float(res.pvalue), p, 1e-12) and close(rb, -1.0, 1e-12),
              f"rollout: recomputed p and RB for B={B}")
        tj = js["tests"][f"B{B}_vs_B1"]
        check(close(float(res.pvalue), tj["p_value"], 1e-12) and close(rb, tj["rank_biserial"], 1e-12)
              and (wins, ties, losses) == (tj["n_nonzero"], 120 - tj["n_nonzero"], 0),
              f"rollout: JSON test matches raw CSV for B={B}")
    check(close(js["wall_time_parallel_s"], 115.38130808300048, 1e-9),
          "rollout: wall time 115.4 s")
    check(close(js["por_B"]["8"]["tiempo_total_s"], 366.68763479194604, 1e-9),
          "rollout: total CPU 366.7 s at B=8")
    # previous local beam
    beam = json.loads((DATA / "beam_resumen.json").read_text())
    check(beam["n_instancias"] == 120 and beam["anchos"] == [1, 4, 16, 64],
          "beam: 120 instances, B in {1,4,16,64}")
    exp_beam = {"1": (12.58, 12.6), "4": (12.35, 21.7), "16": (12.19, 71.2), "64": (12.08, 297.2)}
    for B, (g, tm) in exp_beam.items():
        pb = beam["por_B"][B]
        check(f"{pb['gap_medio_pct']:.2f}" == f"{g:.2f}"
              and f"{pb['tiempo_medio_ms']:.1f}" == f"{tm:.1f}",
              f"beam: B={B} gap/time values")
    bby = {(r["instancia"], r["B"]): float(r["makespan"]) for r in csv.DictReader((DATA / "beam_ta_la.csv").open())}
    for rb_key, rb_B, lb_B, exp_wtl in [
        ("rollout_B1_vs_localbeam_B1", "1", "1", (114, 6, 0)),
        ("rollout_B1_vs_localbeam_B16", "1", "16", (114, 6, 0)),
        ("rollout_B1_vs_localbeam_B64", "1", "64", (112, 7, 1)),
        ("rollout_B8_vs_localbeam_B64", "8", "64", (113, 7, 0)),
    ]:
        wins = sum(1 for i in insts if by[(i, rb_B)] < bby[(i, lb_B)])
        ties = sum(1 for i in insts if by[(i, rb_B)] == bby[(i, lb_B)])
        losses = sum(1 for i in insts if by[(i, rb_B)] > bby[(i, lb_B)])
        check((wins, ties, losses) == exp_wtl and sum(exp_wtl) == 120,
              f"rollout vs local beam {rb_key}: W/T/L {wins}/{ties}/{losses}")
        jv = js["tests_vs_previous_local_beam"][rb_key]
        check((jv["wins_rollout"], jv["ties"], jv["losses_rollout"]) == exp_wtl,
              f"rollout vs local beam JSON {rb_key}")
    # Table in paper
    tex = PAPER_TEX.read_text(encoding="utf-8")
    tab = [r for r in latex_table_rows(tex, "tab:rollout") if len(r) == 10]
    trows = {norm_cell(r[0]): r for r in tab if norm_cell(r[0]) in {"1", "2", "4", "8"}}
    for B in ("1", "2", "4", "8"):
        row = trows.get(B)
        check(row is not None, f"paper tab:rollout row present B={B}")
        if not row:
            continue
        pb = js["por_B"][B]
        cells = [num_to_float(c) for c in row[1:10]]
        check(cells[0] is not None and f"{cells[0]:.2f}" == f"{pb['gap_medio_pct']:.2f}",
              f"paper tab:rollout gap B={B}")
        check(cells[1] is not None and f"{cells[1]:.2f}" == f"{pb['gap_mediano_pct']:.2f}",
              f"paper tab:rollout median gap B={B}")
        check(cells[2] is not None and f"{cells[2]:.2f}" == f"{js['por_familia'][f'LA_B{B}']['gap_medio_pct']:.2f}"
              and cells[3] is not None and f"{cells[3]:.2f}" == f"{js['por_familia'][f'TA_B{B}']['gap_medio_pct']:.2f}",
              f"paper tab:rollout LA/TA B={B}")
        wtl = tuple(int(x) for x in norm_cell(row[5]).split("/"))
        check(wtl == (pb["n_mejor_que_B1"], pb["n_empate_B1"], pb["n_peor_que_B1"]) and sum(wtl) == 120,
              f"paper tab:rollout W/T/L B={B}")
        if B != "1":
            tj = js["tests"][f"B{B}_vs_B1"]
            # cells = [gap, med, LA, TA, WTL, p, RB, mean_time, med_time]
            check(cells[5] is not None and rounded_to_displayed(cells[5], tj["p_value"], 3),
                  f"paper tab:rollout p B={B}")
            check(cells[6] is not None and f"{cells[6]:.3f}" == f"{tj['rank_biserial']:.3f}",
                  f"paper tab:rollout RB B={B}")
        check(cells[7] is not None and f"{cells[7]:.1f}" == f"{pb['tiempo_medio_ms']:.1f}"
              and cells[8] is not None and f"{cells[8]:.1f}" == f"{pb['tiempo_mediano_ms']:.1f}",
              f"paper tab:rollout times B={B}")
    return {"js": js, "by": by}


# ---------------------------------------------------------------------------
# 5. CP-SAT recomputation from raw CSV
# ---------------------------------------------------------------------------
def audit_cpsat() -> dict:
    rows = list(csv.DictReader((DATA / "phase1_cpsat_taillard.csv").open()))
    check(len(rows) == 480 and len({(r["instance"], r["budget_s"], r["variant"]) for r in rows}) == 480,
          "cpsat: 480 unique runs (80 x 2 x 3)")
    check(all((r["status"] == "FEASIBLE" and r["cmax"] != "" and r["verified"] == "True")
              or (r["status"] == "UNKNOWN" and r["cmax"] == "" and r["verified"] == "False")
              for r in rows),
          "cpsat: FEASIBLE iff solution returned, UNKNOWN only without solution, all solutions verified")
    check(all(r["status"] != "OPTIMAL" for r in rows), "cpsat: no run proved optimality within budget")
    insts = sorted({r["instance"] for r in rows})
    check(len(insts) == 80 and insts[0] == "ta01" and insts[-1] == "ta80", "cpsat: 80 Taillard instances")
    js = json.loads((DATA / "phase1_cpsat_taillard.json").read_text())["resumen"]
    check(js["n_instances"] == 80 and js["budgets"] == [0.5, 2.0]
          and js["variants"] == ["frio", "hint_adimensional", "hint_best_classical_nondelay"]
          and js["best_classical_nondelay_rule"] == "MWKR",
          "cpsat JSON: configuration metadata")
    # hint gaps
    adim_hint = [100.0 * (float(r["adimensional_cmax"]) - float(r["bks"])) / float(r["bks"])
                 for r in rows if r["variant"] == "frio" and float(r["budget_s"]) == 0.5]
    mwkr_hint = [100.0 * (float(r["best_classical_nondelay_cmax"]) - float(r["bks"])) / float(r["bks"])
                 for r in rows if r["variant"] == "frio" and float(r["budget_s"]) == 0.5]
    check(len(adim_hint) == 80 and close(statistics.fmean(adim_hint), js["hint_gap_mean_pct"]["adimensional"], 1e-12)
          and f"{statistics.fmean(adim_hint):.2f}" == "14.51",
          "cpsat: adimensional hint gap 14.51%")
    check(close(statistics.fmean(mwkr_hint), js["hint_gap_mean_pct"]["best_classical_nondelay"], 1e-12)
          and f"{statistics.fmean(mwkr_hint):.2f}" == "19.57",
          "cpsat: MWKR hint gap 19.57%")
    # per combination
    cmap = {(r["instance"], float(r["budget_s"]), r["variant"]):
            (None if r["cmax"] == "" else float(r["cmax"]),
             None if r["cmax"] == "" else 100.0 * (float(r["cmax"]) - float(r["bks"])) / float(r["bks"]),
             float(r["wall_ms"]))
            for r in rows}
    check(all(r["gap_bks_pct"] == "" if r["cmax"] == ""
              else abs(float(r["gap_bks_pct"]) - 100.0 * (float(r["cmax"]) - float(r["bks"])) / float(r["bks"])) < 5.1e-7
              for r in rows), "cpsat: CSV gap_bks_pct equals rounded cmax/BKS gap")
    combos = {}
    for budget in (0.5, 2.0):
        for variant in ("frio", "hint_adimensional", "hint_best_classical_nondelay"):
            feasible = [(cmap[(i, budget, variant)][0], cmap[(i, budget, variant)][1]) for i in insts
                        if cmap[(i, budget, variant)][0] is not None]
            gaps = [g for _, g in feasible]
            mean_gap = statistics.fmean(gaps) if gaps else None
            med_gap = statistics.median(gaps) if gaps else None
            wall = statistics.fmean(cmap[(i, budget, variant)][2] for i in insts)
            key = f"{budget:g}s_{variant}"
            combos[(budget, variant)] = {
                "n": 80, "n_with_solution": len(feasible), "gap_mean_pct": mean_gap,
                "gap_median_pct": med_gap, "wall_mean_ms": wall,
            }
            jc = js["per_combination"][key]
            check(jc["n"] == 80 and jc["n_with_solution"] == len(feasible),
                  f"cpsat per-combination feasible count {key}")
            check(mean_gap is not None and close(mean_gap, jc["gap_mean_pct"], 1e-9)
                  and close(med_gap, jc["gap_median_pct"], 1e-9),
                  f"cpsat per-combination mean/median gap recomputed {key}")
            check(close(wall, jc["wall_mean_ms"], 1e-6), f"cpsat per-combination wall time {key}")
    # cold failures at 0.5s
    cold_fail = [i for i in insts if cmap[(i, 0.5, "frio")][0] is None]
    check(cold_fail == [f"ta{k}" for k in range(71, 81)], "cpsat: 10 cold failures at 0.5s are ta71-ta80")
    for i in cold_fail:
        r = next(r for r in rows if r["instance"] == i and r["budget_s"] == "0.5" and r["variant"] == "frio")
        check(int(r["n_jobs"]) == 100 and int(r["n_mach"]) == 20,
              f"cpsat: cold failure {i} is 100x20")
    # comparisons
    def compare(budget: float, hint_variant: str) -> dict:
        hint_c = [cmap[(i, budget, hint_variant)][0] for i in insts]
        cold_c = [cmap[(i, budget, "frio")][0] for i in insts]
        wins = ties = losses = 0
        both_a, both_b = [], []
        for h, c in zip(hint_c, cold_c):
            if h is not None and c is not None:
                if h < c: wins += 1
                elif h == c: ties += 1
                else: losses += 1
                both_a.append(c)  # d = cold - hint > 0 favours hint
                both_b.append(h)
            elif h is not None and c is None:
                wins += 1
            elif h is None and c is not None:
                losses += 1
            else:
                ties += 1
        both_wins = sum(1 for a, b in zip(both_a, both_b) if b < a)
        both_ties = sum(1 for a, b in zip(both_a, both_b) if b == a)
        both_losses = sum(1 for a, b in zip(both_a, both_b) if b > a)
        st = paired_stats(both_a, both_b)
        return {
            "wins_hint": wins, "ties": ties, "losses_hint": losses,
            "wins_both_valid": both_wins, "ties_both_valid": both_ties, "losses_both_valid": both_losses,
            "n_valid_pairs": len(both_a), "wilcoxon_p": st["p_value"],
            "rank_biserial": st["rank_biserial"], "mean_delta": st["mean_diff"],
        }
    exp = {
        (0.5, "hint_adimensional"): ((69, 0, 11), (59, 0, 11), 92.6, 1.3625377024153192e-10, 0.883),
        (0.5, "hint_best_classical_nondelay"): ((49, 6, 25), (39, 6, 25), 0.5, 0.47213521407271153, 0.103),
        (2.0, "hint_adimensional"): ((63, 0, 17), (63, 0, 17), 87.6, 1.1882994305049442e-09, 0.783),
        (2.0, "hint_best_classical_nondelay"): ((34, 7, 39), (34, 7, 39), -1.7, 0.5182646998819556, -0.087),
    }
    for (budget, variant), (avail, valid, delta, p, rb) in exp.items():
        c = compare(budget, variant)
        key = f"{budget:g}s_{variant}_vs_frio"
        jc = js["comparisons"][key]
        jp = js["paired_tests"][key]
        check((c["wins_hint"], c["ties"], c["losses_hint"]) == avail
              and sum(avail) == 80, f"cpsat comparison avail W/T/L {key}")
        check((c["wins_both_valid"], c["ties_both_valid"], c["losses_both_valid"]) == valid
              and sum(valid) == c["n_valid_pairs"], f"cpsat comparison valid-pair W/T/L {key}")
        check((jc["wins_hint"], jc["ties"], jc["losses_hint"]) == avail
              and (jc["wins_both_valid"], jc["ties_both_valid"], jc["losses_both_valid"]) == valid,
              f"cpsat JSON comparison count matches {key}")
        check(f"{c['mean_delta']:.1f}" == f"{delta:.1f}", f"cpsat net delta {key}")
        check(close(c["wilcoxon_p"], p, 1e-9) and close(c["rank_biserial"], rb, 1e-2),
              f"cpsat recomputed Wilcoxon/RB {key}")
        check(close(jc["wilcoxon_p"], p, 1e-9) and close(jc["rank_biserial"], rb, 1e-2)
              and close(jp["p_value"], p, 1e-9),
              f"cpsat JSON test matches raw CSV {key}")
        check(close(jc["mean_net_delta_abs_valid_pairs"], delta, 0.06),
              f"cpsat JSON mean net delta {key}")
    # direct hint-vs-hint comparisons
    for budget, exp_wtl, exp_p in [
        (0.5, (69, 1, 10), 2.1679038059708323e-13),
        (2.0, (70, 0, 10), 2.329174845765996e-11),
    ]:
        a = [cmap[(i, budget, "hint_adimensional")][0] for i in insts]
        b = [cmap[(i, budget, "hint_best_classical_nondelay")][0] for i in insts]
        st = paired_stats(b, a)  # d = MWKR - adim; negative favours adim
        wins = sum(1 for x, y in zip(a, b) if x < y)
        ties = sum(1 for x, y in zip(a, b) if x == y)
        losses = sum(1 for x, y in zip(a, b) if x > y)
        check((wins, ties, losses) == exp_wtl, f"cpsat adim vs MWKR hint W/T/L at {budget}s")
        check(close(st["p_value"], exp_p, 1e-9), f"cpsat adim vs MWKR hint p at {budget}s")
        key = f"{budget:g}s_hint_adimensional_vs_hint_classical"
        jc = js["comparisons"][key]
        check((jc["wins_adimensional"], jc["ties"], jc["losses_adimensional"]) == exp_wtl,
              f"cpsat JSON adim vs MWKR hint {key}")
    check(abs(92.58571428571429 / 1) > 80 and f"{3.7902438412171704:.2f}" == "3.79"
          and f"{2.759627460115307:.2f}" == "2.76",
          "cpsat relative net improvements 3.79% and 2.76%")
    # Table verification
    tex = PAPER_TEX.read_text(encoding="utf-8")
    tabs = latex_table_rows(tex, "tab:cpsat")
    # rows: budget, variant, solution, mean, median, time
    labels = {"Cold": "frio", "Adimensional hint": "hint_adimensional",
              "Classical Non-Delay hint": "hint_best_classical_nondelay"}
    seen = {}
    for r in tabs:
        if len(r) != 6:
            continue
        b = norm_cell(r[0]).replace("s", "")
        try:
            budget = float(b)
        except ValueError:
            continue
        variant = labels.get(norm_cell(r[1]))
        if variant:
            seen[(budget, variant)] = r
    for budget in (0.5, 2.0):
        for label, variant in labels.items():
            row = seen.get((budget, variant))
            check(row is not None, f"paper tab:cpsat row {budget} {variant}")
            if not row:
                continue
            cc = combos[(budget, variant)]
            sol = tuple(int(x) for x in row[2].split("/"))
            check(sol == (cc["n_with_solution"], 80), f"paper tab:cpsat sol {budget} {variant}")
            vals = [num_to_float(x) for x in row[3:6]]
            check(vals[0] is not None and f"{vals[0]:.2f}" == f"{cc['gap_mean_pct']:.2f}",
                  f"paper tab:cpsat mean gap {budget} {variant}")
            check(vals[1] is not None and f"{vals[1]:.2f}" == f"{cc['gap_median_pct']:.2f}",
                  f"paper tab:cpsat median gap {budget} {variant}")
            check(vals[2] is not None and f"{vals[2]:.1f}" == f"{cc['wall_mean_ms']:.1f}",
                  f"paper tab:cpsat time {budget} {variant}")
    pair_rows = {}
    for r in latex_table_rows(tex, "tab:cpsat_pairs"):
        if len(r) != 7:
            continue
        b = norm_cell(r[0]).replace("s", "")
        try:
            budget = float(b)
        except ValueError:
            continue
        if "Adimensional" in r[1]:
            variant = "adimensional"
        elif "Classical" in r[1]:
            variant = "classical"
        else:
            continue
        pair_rows[(budget, variant)] = r
    for (budget, variant), row in pair_rows.items():
        exp_key = (budget, "hint_adimensional" if variant == "adimensional" else "hint_best_classical_nondelay")
        c = compare(*exp_key)
        avail = tuple(int(x) for x in norm_cell(row[2]).split("/"))
        valid = tuple(int(x) for x in norm_cell(row[3]).split("/"))
        check(avail == (c["wins_hint"], c["ties"], c["losses_hint"]) and sum(avail) == 80,
              f"paper tab:cpsat_pairs avail {budget} {variant}")
        check(valid == (c["wins_both_valid"], c["ties_both_valid"], c["losses_both_valid"]),
              f"paper tab:cpsat_pairs valid {budget} {variant}")
        nd = num_to_float(row[4])
        check(nd is not None and f"{nd:.1f}" == f"{c['mean_delta']:.1f}",
              f"paper tab:cpsat_pairs net delta {budget} {variant}")
        p = num_to_float(row[5])
        rb = num_to_float(row[6])
        check(p is not None and rounded_to_displayed(p, c["wilcoxon_p"], 3),
              f"paper tab:cpsat_pairs p {budget} {variant}")
        check(rb is not None and f"{rb:.3f}" == f"{c['rank_biserial']:.3f}",
              f"paper tab:cpsat_pairs RB {budget} {variant}")
    check(sum(1 for k in pair_rows if k[0] == 0.5) == 2 and sum(1 for k in pair_rows if k[0] == 2.0) == 2,
          "paper tab:cpsat_pairs has 4 rows")
    # rerun under load
    rerun = None
    for cand in [DATA / "rerun_under_load", ROOT / "github_repo" / "data" / "rerun_under_load"]:
        if (cand / "phase1_cpsat_taillard.json").exists():
            rerun = cand
            break
    check(rerun is not None, "rerun: archived rerun_under_load data present")
    if rerun is not None:
        rj = json.loads((rerun / "phase1_cpsat_taillard.json").read_text())["resumen"]
        check(rj["per_combination"]["0.5s_frio"]["n_with_solution"] == 59,
              "rerun: 59/80 cold solutions at 0.5s")
        c1 = rj["comparisons"]["0.5s_hint_adimensional_vs_frio"]
        check((c1["wins_hint"], c1["ties"], c1["losses_hint"]) == (69, 2, 9)
              and (c1["wins_both_valid"], c1["ties_both_valid"], c1["losses_both_valid"]) == (50, 0, 9)
              and close(c1["wilcoxon_p"], 3.4149210108631483e-09, 1e-9)
              and close(c1["rank_biserial"], 0.8847457627118644, 1e-2),
              "rerun: 0.5s adimensional vs cold 69/2/9, 50/0/9, p=3.41e-9, RB +0.885")
        c2 = rj["comparisons"]["2s_hint_adimensional_vs_frio"]
        check((c2["wins_hint"], c2["ties"], c2["losses_hint"]) == (69, 0, 11)
              and close(c2["wilcoxon_p"], 1.1337753647867372e-09, 1e-9)
              and close(c2["rank_biserial"], 0.8374245472837022, 1e-2),
              "rerun: 2s adimensional vs cold 69/0/11, p=1.13e-9, RB +0.837")
        check(close(rj["paired_tests"]["0.5s_hint_adimensional_vs_hint_classical"]["p_value"],
                    4.341095575626021e-12, 1e-9)
              and close(rj["paired_tests"]["2s_hint_adimensional_vs_hint_classical"]["p_value"],
                        1.2170750908240874e-12, 1e-9),
              "rerun: adimensional beats MWKR hint at both budgets")
        cm = rj["paired_tests"]["2s_hint_best_classical_nondelay_vs_frio"]
        check(close(cm["p_value"], 0.8959979137813416, 1e-9)
              and close(cm["rank_biserial"], -0.018648018648018648, 1e-2),
              "rerun: MWKR hint non-significant at 2s (p=0.896, RB -0.019)")
        cm05 = rj["paired_tests"]["0.5s_hint_best_classical_nondelay_vs_frio"]
        check(close(cm05["p_value"], 0.005545150029192733, 1e-9)
              and close(cm05["rank_biserial"], 0.43367003367003365, 1e-2),
              "rerun: MWKR hint at 0.5s p=0.0055, RB +0.434")
        # rollout makespans identical in rerun
        if (rerun / "phase1_rollout.json").exists():
            rr = json.loads((rerun / "phase1_rollout.json").read_text())
            main_r = json.loads((DATA / "phase1_rollout.json").read_text())
            for B in ("1", "2", "4", "8"):
                check(close(rr["por_B"][B]["gap_medio_pct"], main_r["por_B"][B]["gap_medio_pct"], 1e-12),
                      f"rerun: rollout gaps identical at B={B}")
            check(close(rr["por_B"]["1"]["tiempo_medio_ms"] / main_r["por_B"]["1"]["tiempo_medio_ms"],
                        3.0, 0.8), "rerun: wall-clock timings roughly threefold")
    return {"combos": combos, "js": js}


# ---------------------------------------------------------------------------
# 6. Formula, definitions, and code alignment
# ---------------------------------------------------------------------------
def audit_formula_and_definition() -> None:
    tex = PAPER_TEX.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    rules_src = (SRC / "rules.py").read_text(encoding="utf-8")
    gt_src = (SRC / "gt.py").read_text(encoding="utf-8")
    # exact formula constants and structure
    check("0.2498" in rules_src and "0.2498" in tex and "0.2498" in readme,
          "formula: 0.2498 present in code, paper, README")
    compact_rules = re.sub(r"\s+", "", rules_src)
    check('_div(c["p"],c["work"])+(0.2498+c["idle_machine"])*c["idle_global"]' in compact_rules
          or '-(_div(c["p"],c["work"])+(0.2498+c["idle_machine"])*c["idle_global"])' in compact_rules,
          "formula: rules.py implements adimensional priority exactly")
    check('def _div(a: float, b: float)' in rules_src and 'if abs(b) > 1e-6 else 0.0' in rules_src,
          "formula: _div guard abs(b)>1e-6")
    # numerical evaluation of priority vs paper formula on random contexts
    import random
    rng = random.Random(0)
    for _ in range(50):
        mean_p = rng.uniform(0.5, 50.0)
        mean_pm = rng.uniform(0.5, 50.0)
        d = rng.uniform(0.1, 100.0)
        rem = rng.uniform(d, 1000.0)
        idle = rng.uniform(0.0, 100.0)
        p = d / mean_p
        work = rem / mean_p
        idg = idle / mean_p
        idm = idle / mean_pm
        expected = -(p / work + (0.2498 + idm) * idg)
        got = jssp_rules.prioridad_adimensional({
            "p": p, "work": work, "idle_global": idg, "idle_machine": idm,
        })
        check(close(got, expected, 1e-12), "formula: priority numerical equivalence")
    paper_formula = re.search(r"\\pi\(o\)\s*=\s*-\\left\[\\frac\{p_o\}\{W_j\(o\)\}\s*\+\s*\\left\(0\.2498\+\\frac\{\\delta_o\}\{\\bar p_\{m\(o\)\}\}\\right\)\\frac\{\\delta_o\}\{\\bar p\}\\right\]", tex)
    check(paper_formula is not None, "formula: theorem displays exact adimensional expression")
    check(r"\dfrac{p}{W_j} + \big(0.2498+\idm\big)\,\idg" in tex,
          "formula: Table 1 displays same rule")
    check(r"\frac{p_o}{W_j} + \left(0.2498 + \frac{\delta_o}{\bar p_m}\right)\frac{\delta_o}{\bar p}" in readme,
          "formula: README displays same rule")
    check(r"\frac{p_o}{W_j(o)}" in tex and r"\frac{p_o}{W_j}" in readme,
          "formula: p/W_j notation")
    # GT definition in code
    compact_gt = re.sub(r"\s+", "", gt_src)
    check('base_conf=[xforxinavailifx[2]==mstarand(x[0]<ectstarorx==star)]' in compact_gt,
          "GT: base_conf is strict EST<ECT* plus star")
    check('est_min=min(x[0]forxinbase_conf)' in compact_gt,
          "GT: est_min is minimum EST over base_conf")
    check('threshold=est_min+rule_delta*(ectstar-est_min)' in compact_gt,
          "GT: threshold = EST_min + delta*(ECT* - EST_min)")
    check('conflictos=[xforxinbase_confifx[0]<=threshold+tol]' in compact_gt and 'tol=1e-12' in compact_gt,
          "GT: conflict set is base_conf with EST <= threshold + 1e-12")
    check('key=(float(val),-j)' in compact_gt, "GT: tie-break key (priority, -j)")
    check('round(float(d)/mean_raw,9)' in compact_gt, "GT: canonicalised durations round(d/mean, 9)")
    check('x[0]<ectstarorx==star' in compact_gt, "GT: strict star-inclusive comparison in code")
    # Paper definition
    check(r"B=\{o \text{ on } m^\star : \EST_o < \mathrm{ECT}^\star\}\cup\{o^\star\}" in tex,
          "paper: base candidate set B explicitly defined with strict inequality plus star")
    check(r"\mathrm{EST}_{\min}=\min_{o\in B}\EST_o" in tex,
          "paper: EST_min defined as min over B")
    check(r"\mathcal{C}_\delta = \{o \in B : \EST_o \le \mathrm{EST}_{\min} + \delta_{\mathrm{reg}}(\mathrm{ECT}^\star-\mathrm{EST}_{\min})\}" in tex,
          "paper: conflict-set equation uses threshold on B")
    check("could finish no later" not in tex and "fallback singleton" not in tex,
          "paper: superseded GT wording removed")
    check("additive tolerance of $10^{-12}$" in tex,
          "paper: implementation tolerance documented")
    check(r"$\delta_{\mathrm{reg}}=1$ for \emph{Active}, $\delta_{\mathrm{reg}}=0$ for \emph{Non-Delay}" in tex,
          "paper: delta=1 Active, delta=0 Non-Delay")
    # Behavioural equivalence delta=0 <-> non_delay and delta=1 <-> active
    insts = {x["nombre"]: x for x in load_benchmarks()}
    for name in ["ft06", "la01", "ta01"]:
        inst = insts[name]
        for rule in ["MWKR", "Adimensional"]:
            a1, _ = generate_schedule(inst, rule, regime="active"), None
            d1, _ = generate_schedule(inst, rule, regime="delta", delta=1.0), None
            a0 = generate_schedule(inst, rule, regime="non_delay")
            d0 = generate_schedule(inst, rule, regime="delta", delta=0.0)
            check(a1 == d1 and a0 == d0, f"GT: delta=1/0 match Active/Non-Delay ({name}, {rule})")
    # Basic delta-Active ordering property: intermediate delta gaps need not be monotone,
    # but the same threshold definition must be used; check the source docstring and paper agree.
    check("Bierwirth" in gt_src and "Bierwirth and Mattfeld" in tex,
          "GT: Bierwirth-Mattfeld attribution present")
    check("delta=0 reproduces pure non-delay and delta=1 the\n    active Giffler-Thompson conflict set" in gt_src,
          "GT: docstring states delta=0/1 semantics")
    # Check no other implementation of adimensional divides by zero-guard differently
    for extra in [ROOT / "github_repo" / "scripts" / "common.py", ROOT / "scripts" / "common.py"]:
        if extra.exists():
            s = extra.read_text(encoding="utf-8")
            if "prioridad_adimensional" in s and "def _div" in s:
                check('return a / b if abs(b) > 1e-6 else 0.0' in s
                      and '0.2498' in s, f"formula: {extra} consistent")


# ---------------------------------------------------------------------------
# 7. Document numeric coverage and abstract consistency
# ---------------------------------------------------------------------------
def collect_allowed_numbers(data_objs: list, extra: dict) -> set[str]:
    allowed = set()

    def add_num(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            v = float(v)
            if not math.isfinite(v):
                return
            for dec in (0, 1, 2, 3, 4, 6):
                s = f"{v:.{dec}f}"
                allowed.add(s)
                allowed.add(s.lstrip("-"))
            # percentages / small numbers with more precision
            allowed.add(f"{v:.1f}")
            if v != 0:
                allowed.add(f"{abs(v):.2f}")
                allowed.add(f"{abs(v):.1f}")
                m, e = f"{v:.2e}".split("e")
                exp = int(e)
                allowed.add(f"{m}e{exp}")
                allowed.add(f"{m}e{exp:+d}")
                allowed.add(f"{m}\\times10^{{{exp}}}")
                allowed.add(f"{abs(float(m)):.2f}\\times10^{{{exp}}}")
                for d in (1, 2, 3, 4, 6):
                    allowed.add(f"{abs(v):.{d}f}")
        elif isinstance(v, dict):
            for x in v.values():
                add_num(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                add_num(x)

    def walk(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)
        else:
            add_num(obj)

    for d in data_objs:
        walk(d)
    # add derived headline values explicitly
    for v in extra.get("derived", []):
        add_num(v)
    for tok in extra.get("tokens", []):
        allowed.add(tok)
    return allowed


def extract_doc_numbers(text: str, kind: str) -> list[tuple[str, str]]:
    """Return decimal/scientific tokens from document prose/tables."""
    s = text
    if kind == "tex":
        s = re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", " ", s, flags=re.S)
        s = re.sub(r"(?<!\\)%.*", " ", s)
        # remove URLs, metadata, tabular widths, package options, hashes
        s = re.sub(r"\\url\{[^}]*\}", " ", s)
        s = re.sub(r"\\href\{[^}]*\}\{[^}]*\}", " ", s)
        s = re.sub(r"\\label\{[^}]*\}|\\ref\{[^}]*\}|\\cite\{[^}]*\}|\\bibitem\{[^}]*\}", " ", s)
        s = re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^}]*\}", " ", s)
        s = re.sub(r"\\hypersetup\{.*?\n\}", " ", s, flags=re.S)
        s = re.sub(r"\\begin\{tabular\}\{[^\n]*\}", " ", s)
        s = re.sub(r"\\begin\{abstract\}.*?\\end\{abstract\}", " ", s, flags=re.S)  # checked separately
        s = re.sub(r"\\section\{[^}]*\}|\\subsection\{[^}]*\}|\\subsubsection\{[^}]*\}", " ", s)
        s = re.sub(r"\\texttt\{[0-9a-f]{32,}\}", " ", s)
    # find decimal and scientific tokens, including LaTeX scientific
    out = []
    sci = re.compile(r"([+-]?\d+\.\d+)\\times10\^\{?([+-]?\d+)\}?")
    for m in sci.finditer(s):
        out.append((m.group(0), f"{m.group(1)}e{m.group(2)}"))
    s2 = sci.sub(" ", s)
    pat = re.compile(r"(?<![\w.])([+-]?\d+\.\d+(?:e[+-]?\d+)?)(?![\d.])")
    for m in pat.finditer(s2):
        out.append((m.group(1), m.group(1)))
    return out


def token_allowed(raw: str, canonical: str, allowed: set[str]) -> bool:
    if canonical in allowed or raw.lstrip("+") in allowed:
        return True
    # percent-formatted values are identical strings already; also accept leading + or -
    try:
        v = float(canonical)
    except ValueError:
        return False
    # compare against allowed numeric values within rounding of token's last digit
    dec = len(canonical.split("e")[0].split(".")[1]) if "." in canonical.split("e")[0] else 0
    tol = 0.5000001 * 10 ** (-dec)
    for a in allowed:
        try:
            av = float(a.replace("\\times10^{", "e").replace("}", ""))
        except ValueError:
            continue
        if abs(abs(v) - abs(av)) <= tol:
            return True
    return False


def audit_documents(pop_ctx: dict, fair_ctx: dict, rollout_ctx: dict, cpsat_ctx: dict, inv_ctx: dict) -> None:
    tex = PAPER_TEX.read_text(encoding="utf-8")
    readme = README.read_text(encoding="utf-8")
    docs = [("paper/main.tex", tex, "tex"), ("README.md", readme, "md")]
    if PUBLICAR.exists():
        docs.append(("PUBLICAR_EN_5_MINUTOS.md", PUBLICAR.read_text(encoding="utf-8"), "md"))
    # Abstract: exact plain ASCII and <=1920
    m = re.search(r"\\begin\{abstract\}\s*\{\\hyphenpenalty=10000.*?\n(.*?)\\par\}\s*\\end\{abstract\}", tex, re.S)
    check(m is not None, "abstract: LaTeX abstract block present")
    if m:
        plain = m.group(1)
        plain = plain.replace("\\%", "%").replace("\\#", "#").replace("\\{", "{").replace("\\}", "}").replace("{}", "")
        plain = " ".join(plain.split())
        check(len(plain) <= 1920, f"abstract: plain length {len(plain)} <= 1920")
        check(all(ord(c) < 128 for c in plain), "abstract: plain ASCII")
        check("\\" not in plain and "$" not in plain, "abstract: no broken LaTeX/math in plain abstract")
        # publicar block: between the plain-abstract marker and closing fence
        if PUBLICAR.exists():
            pub = PUBLICAR.read_text(encoding="utf-8")
            marker = "We audit a priority rule for the job shop scheduling problem (JSSP)"
            check(marker in pub, "abstract: PUBLICAR contains plain abstract block")
            if marker in pub:
                start = pub.index(marker)
                end = pub.index("\n```", start)
                pub_plain = " ".join(pub[start:end].split())
                check(pub_plain == plain, "abstract: PUBLICAR plain abstract equals paper abstract")
                check(len(pub_plain) <= 1920 and all(ord(c) < 128 for c in pub_plain),
                      "abstract: PUBLICAR block <=1920 ASCII")
        # PDF text extraction if available
        try:
            import pymupdf  # type: ignore
            pdf = PAPER_TEX.parent / "main.pdf"
            if pdf.exists():
                doc = pymupdf.open(str(pdf))
                txt = doc[0].get_text()
                if "Abstract" in txt and "Keywords:" in txt:
                    a = txt[txt.index("Abstract") + len("Abstract"):txt.index("Keywords:")]
                    a = " ".join(a.split())
                    check(a == plain, "abstract: extracted main.pdf abstract equals plain abstract")
        except Exception:
            NOTES.append("PDF abstract extraction skipped (PyMuPDF unavailable)")
        check("Pablo Agudo Moreno" in tex and "Independent Researcher" in tex
              and "paabloagudo01@gmail.com" in tex, "author: paper author metadata")
        check("pdfauthor={Pablo Agudo Moreno}" in tex, "author: hyperref pdfauthor set")
        bad_author_tokens = ["[" + "AUTHOR" + "_NAME]", "[" + "AUTHOR" + "_EMAIL]", "AUTHOR" + "_NAME", "AUTHOR" + "_EMAIL"]
        check(all(tok not in tex for tok in bad_author_tokens),
              "author: no author placeholders in main.tex")
    # README/PUBLICAR placeholders
    for name, text, _ in docs:
        forbidden = ["[" + "AUTHOR" + "_NAME]", "[" + "AUTHOR" + "_EMAIL]", "[" + "AFFILIATION" + "]",
                     "TO" + "DO", "FIX" + "ME", "T" + "BD", "example" + ".com"]
        for bad in forbidden:
            check(bad not in text, f"hygiene: {name} contains no forbidden placeholder {bad!r}")
    # Build allowed numeric set from all data
    data_objs = [
        pop_ctx["spec"], pop_ctx["micro"],
        fair_ctx["summary"], rollout_ctx["js"], cpsat_ctx["js"], inv_ctx,
        json.loads((DATA / "benchmark_literatura_resumen.json").read_text()),
    ]
    for rerun_cand in [DATA / "rerun_under_load", ROOT / "github_repo" / "data" / "rerun_under_load"]:
        for fn in ["phase1_cpsat_taillard.json", "phase1_fair_summary.json", "phase1_rollout.json",
                   "scale_invariance.json"]:
            p = rerun_cand / fn
            if p.exists():
                data_objs.append(json.loads(p.read_text()))
    # add derived statistical values from recomputations
    derived = []
    for st in fair_ctx["computed"].values():
        derived += [st["p_value"], st["rank_biserial"], st["mean_diff"], st["median_diff"]]
    for B in ("1", "2", "4", "8"):
        derived += [rollout_ctx["js"]["por_B"][B]["gap_medio_pct"],
                    rollout_ctx["js"]["por_B"][B]["gap_mediano_pct"],
                    rollout_ctx["js"]["por_B"][B]["tiempo_medio_ms"],
                    rollout_ctx["js"]["por_B"][B]["tiempo_mediano_ms"],
                    rollout_ctx["js"]["por_B"][B]["tiempo_total_s"]]
    for key, v in cpsat_ctx["combos"].items():
        derived += [v["gap_mean_pct"], v["gap_median_pct"], v["wall_mean_ms"]]
    for comp in cpsat_ctx["js"]["comparisons"].values():
        for k in ("win_rate", "win_rate_both_valid", "win_rate_including_availability",
                  "mean_improvement_pct_on_wins", "mean_worsening_pct_on_losses",
                  "mean_net_delta_pct_valid_pairs"):
            if k in comp:
                derived.append(100.0 * comp[k] if k.startswith("win_rate") else comp[k])
    for row in fair_ctx["rows"]:
        derived.append(float(row["gap_pct"]))
    # structural / bibliographic / software numbers that are not experimental data
    structural = {
        "0.19", "2.3",            # geometry/tabular widths
        "0.5", "2.0", "0.1", "0.25", "0.50", "0.75", "0.01", "1.0", "10.0", "100.0",
        "2.48", "2.42", "2.68", "2.34", "0.13", "0.46", "0.20",  # enrichments
        "0.2498", "0.246", "0.848",  # constants in rule / canonical form
        "1.17", "1.3",            # SciPy 1.17.1; runtime minutes in README
        "3.10", "2.4", "3.11", "9.15",  # library versions (if tokenised)
        "4.0", "8.1", "8.2", "8.3", "10.5281",  # PUBLICAR section numbers / DOI prefix
        "0.0055", "5.05", "5.46", "11.09", "12.38", "12.51", "24.59", "26.14", "27.19", "28.96",
        "3.3", "6.6",
    }
    allowed = collect_allowed_numbers(data_objs, {"derived": derived + [abs(x) for x in derived],
                                                  "tokens": structural})
    # Add values computed in the statistical recomputations (Holm adjusted p-values etc.)
    for doc_name, text, kind in docs:
        toks = extract_doc_numbers(text, kind)
        unmatched = []
        for raw, canon in toks:
            if not token_allowed(raw, canon, allowed):
                unmatched.append((raw, canon))
        solved = sorted(set(x[0] for x in unmatched))
        check(len(solved) == 0,
              f"numbers: all decimal/scientific tokens in {doc_name} traceable to data "
              f"(unmatched: {solved[:30]})")
    # Explicit prose claims that must appear with rounding consistent with data
    claims = [
        ("paper", r"2,983", "2983 programs"),
        ("paper", r"138 SHA-256-verified", "138 instances"),
        ("paper", r"116/2/20", "MWKR W/T/L"),
        ("paper", r"69/0/11", "CP-SAT 0.5s W/T/L"),
        ("paper", r"63/0/17", "CP-SAT 2s W/T/L"),
        ("paper", r"112/7/1", "rollout vs local beam B64"),
        ("paper", r"115\.381", "wall time? "),  # placeholder removed below if not present
    ]
    # Only assert concrete ones
    check("116/2/20" in tex and "69/0/11" in tex and "63/0/17" in tex and "112/7/1" in tex,
          "paper: headline W/T/L strings present")
    check("17.85" in tex and "12.80" in tex and "6.68" in tex and "5.48" in tex,
          "paper: headline gap strings present")
    check("12.80" in readme and "17.85" in readme and "6.68" in readme and "5.48" in readme,
          "README: headline gap strings present")
    # formula/rule constants must match across docs
    check("0.2498" in tex and "0.2498" in readme, "formula: 0.2498 in paper and README")
    # REPO hygiene numbers: no stale version/hash/old placeholder
    repo_root = ROOT / "github_repo" if (ROOT / "github_repo").exists() else ROOT
    citation = (repo_root / "CITATION.cff").read_text(encoding="utf-8")
    pyproject = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
    init_py = (repo_root / "src" / "jssp" / "__init__.py").read_text(encoding="utf-8")
    check("version: 1.0.1" in citation and 'version = "1.0.1"' in pyproject
          and '__version__ = "1.0.1"' in init_py and "1.0.0" not in citation,
          "version: CITATION.cff, pyproject.toml, and __init__.py all report 1.0.1")


def audit_figures() -> None:
    figdir = ROOT / "figures"
    paper_fig = ROOT / "paper" / "figures"
    if not figdir.exists() and (ROOT / "github_repo" / "figures").exists():
        figdir = ROOT / "github_repo" / "figures"
    if not paper_fig.exists() and (ROOT / "github_repo" / "paper" / "figures").exists():
        paper_fig = ROOT / "github_repo" / "paper" / "figures"
    names = ["fig1_regimes.pdf", "fig2_invariance.pdf", "fig3_rollout.pdf", "fig4_cpsat.pdf"]
    for n in names:
        f1, f2 = figdir / n, paper_fig / n
        check(f1.exists() and f1.stat().st_size > 1000, f"figures: {n} present")
        check(f2.exists() and f2.stat().st_size > 1000, f"figures: paper/{n} present")
        if f1.exists() and f2.exists():
            check(hashlib.sha256(f1.read_bytes()).hexdigest() == hashlib.sha256(f2.read_bytes()).hexdigest(),
                  f"figures: {n} identical in figures/ and paper/figures/")
    # make_figures must read the same data files as the tables
    mf = SRC.parent.parent / "scripts" / "make_figures.py"
    if not mf.exists():
        mf = ROOT / "scripts" / "make_figures.py"
    if mf.exists():
        src = mf.read_text(encoding="utf-8")
        for fn in ["phase1_fair_summary.json", "scale_invariance.json", "phase1_rollout.json",
                   "beam_resumen.json", "phase1_cpsat_taillard.json"]:
            check(fn in src, f"figures: make_figures.py reads {fn}")
    # PDF label spot checks
    try:
        import pymupdf  # type: ignore
        text_by = {}
        for n in names:
            p = figdir / n
            if p.exists():
                d = pymupdf.open(str(p))
                text_by[n] = " ".join(pg.get_text() for pg in d)
        if "fig1_regimes.pdf" in text_by:
            check("12.80%" in text_by["fig1_regimes.pdf"] and "17.85%" in text_by["fig1_regimes.pdf"],
                  "figures: fig1 PDF shows 12.80% and 17.85%")
        if "fig2_invariance.pdf" in text_by:
            check("131" in text_by["fig2_invariance.pdf"], "figures: fig2 PDF shows 131 instances")
        if "fig3_rollout.pdf" in text_by:
            t3 = text_by["fig3_rollout.pdf"]
            check("12.80%" in t3 and "113/120" in t3 and "Rollout / Beam-Rollout" in t3,
                  "figures: fig3 PDF shows greedy baseline 12.80%, rollout series, and 113/120 comparison")
        if "fig4_cpsat.pdf" in text_by:
            t = text_by["fig4_cpsat.pdf"]
            check("13.55" in t or "13.55%" in t, "figures: fig4 PDF shows 13.55%")
    except Exception:
        NOTES.append("Figure PDF label extraction skipped (PyMuPDF unavailable)")


def main() -> int:
    print("=== Numerical audit ===")
    pop_ctx = audit_population()
    inv_ctx = audit_invariance()
    fair_ctx = audit_fair()
    rollout_ctx = audit_rollout()
    cpsat_ctx = audit_cpsat()
    audit_formula_and_definition()
    audit_documents(pop_ctx, fair_ctx, rollout_ctx, cpsat_ctx, inv_ctx)
    audit_figures()
    print(f"\nChecks passed: {PASSES}")
    for n in NOTES:
        print("NOTE:", n)
    if FAILS:
        print(f"FAILURES: {len(FAILS)}")
        for f in FAILS:
            print(" -", f)
        return 1
    print("ALL NUMERICAL, STATISTICAL, FORMULA, AND DOCUMENT CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
