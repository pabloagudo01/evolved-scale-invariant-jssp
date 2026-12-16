#!/usr/bin/env python3
"""Generate publication-quality vector (PDF) and high-resolution PNG figures."""
from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
FIG = os.path.join(ROOT, "figures")
os.makedirs(FIG, exist_ok=True)

plt.rcParams.update({
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "legend.fontsize": 8.5,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.bbox": "tight",
})

RULES = ["SPT", "LPT", "MWKR", "LWKR", "MOR", "LOR", "WINQ", "FIFO", "ATC"]


def save(fig, name):
    fig.savefig(os.path.join(FIG, name + ".pdf"))
    fig.savefig(os.path.join(FIG, name + ".png"), dpi=300)
    plt.close(fig)


def fig1_regimes():
    s = json.load(open(os.path.join(DATA, "phase1_fair_summary.json")))
    cfg = s["summary_by_config"]
    regs = ["active", "delta_0.75", "delta_0.50", "delta_0.25", "non_delay"]
    labels = ["Active\n(δ=1)", "δ=0.75", "δ=0.50", "δ=0.25", "Non-Delay\n(δ=0)"]
    xs = [1.0, 0.75, 0.50, 0.25, 0.0]
    adim = [cfg[f"Adimensional|{r}"]["gap_mean_pct"] for r in regs]
    best_cl = []
    best_name = []
    for r in regs:
        cands = [(cfg[f"{rule}|{r}"]["gap_mean_pct"], rule) for rule in RULES]
        val, rule = min(cands)
        best_cl.append(val)
        best_name.append(rule)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4),
                                   gridspec_kw={"width_ratios": [1.15, 1.0]})
    ax1.plot(xs, adim, "-o", color="#2c7fb8", lw=2.2, ms=7, label="Adimensional rule")
    ax1.plot(xs, best_cl, "--s", color="#d95f0e", lw=1.8, ms=6,
             label="Best classical rule at each regime")
    for x, y, r in zip(xs, best_cl, best_name):
        ax1.annotate(f"{r}\n{y:.2f}%", (x, y), textcoords="offset points",
                     xytext=(0, -23), ha="center", fontsize=7.5, color="#a63603")
    for x, y in zip(xs, adim):
        ax1.annotate(f"{y:.2f}%", (x, y), textcoords="offset points",
                     xytext=(0, 9), ha="center", fontsize=8, color="#08519c")
    ax1.set_xticks(xs)
    ax1.set_xticklabels(labels)
    ax1.set_xlabel("Giffler–Thompson regime (Non-Delay at left, Active at right)")
    ax1.set_ylabel("Mean optimality gap vs BKS (%)")
    ax1.set_title("A. Adimensional rule vs best classical rule per regime")
    ax1.set_ylim(9.5, 26.5)
    ax1.grid(alpha=0.25)
    ax1.legend(loc="upper right")

    # Panel B: best regime per classical rule vs Adimensional
    best_per_rule = s["best_regime_per_classical_rule"]
    order = sorted(RULES, key=lambda r: best_per_rule[r]["gap_mean_pct"])
    y = np.arange(len(order))
    vals = [best_per_rule[r]["gap_mean_pct"] for r in order]
    active_vals = [cfg[f"{r}|active"]["gap_mean_pct"] for r in order]
    reg_lab = [best_per_rule[r]["regime"].replace("delta_", "δ=").replace("non_delay", "Non-Delay") for r in order]
    ax2.barh(y, vals, color="#9ecae1", edgecolor="#3182bd", height=0.62)
    ax2.scatter(active_vals, y, marker="D", s=28, color="#525252", zorder=3,
                label="Same rule in Active regime")
    for yi, v, rl, av in zip(y, vals, reg_lab, active_vals):
        ax2.text(max(v, av) + 1.0, yi, f"{v:.2f}% ({rl})", va="center", fontsize=7.5)
    ax2.axvline(cfg["Adimensional|active"]["gap_mean_pct"], color="#2c7fb8", ls="--", lw=1.2,
                label=f"Adimensional Active ({cfg['Adimensional|active']['gap_mean_pct']:.2f}%)")
    ax2.axvline(cfg["Adimensional|delta_0.25"]["gap_mean_pct"], color="#31a354", ls=":", lw=1.4,
                label=f"Adimensional δ=0.25 ({cfg['Adimensional|delta_0.25']['gap_mean_pct']:.2f}%)")
    ax2.set_yticks(y)
    ax2.set_yticklabels(order)
    ax2.set_xlabel("Mean optimality gap in each rule's best regime (%)")
    ax2.set_title("B. Fair comparison: best regime per classical rule")
    ax2.set_xlim(0, max(active_vals) * 1.42)
    ax2.grid(axis="x", alpha=0.25)
    ax2.legend(loc="lower right", fontsize=7.5)
    fig.tight_layout()
    save(fig, "fig1_regimes")


def fig2_invariance():
    r = json.load(open(os.path.join(DATA, "scale_invariance.json")))
    lambdas = r["lambdas"]
    n = r["n_instancias"]
    labs = [f"{x:g}" for x in lambdas]
    x = np.arange(len(lambdas))
    width = 0.26
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.2))
    series = [
        ("Adimensional (float-safe)", "#Adimensional", "#31a354"),
        ("#21 float-safe", "#Evolucionado_21_float", "#3182bd"),
        ("#21 original (int trunc.)", "#original_int", "#de2d26"),
    ]
    for k, (label, key, color) in enumerate(series):
        if key == "#Adimensional":
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["Adimensional"]["structural_valid"] / n for l in lambdas]
        elif key == "#Evolucionado_21_float":
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["Evolucionado_21_float"]["structural_valid"] / n for l in lambdas]
        else:
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["original_int"]["structural_valid_true_scaled"] / n for l in lambdas]
        bars = ax1.bar(x + (k - 1) * width, vals, width, color=color, label=label, edgecolor="white")
        for b, v, l in zip(bars, vals, lambdas):
            ax1.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.0f}%", ha="center", va="bottom", fontsize=6.8)
    for i, l in enumerate(lambdas):
        o = r["resumen"][f"lambda_{l:g}"]["original_int"]
        if o["crashed"] > 0:
            ax1.text(x[i] + width, 38, f"0 valid*\n{o['crashed']} crashes\n{100*o['generated']/n:.0f}% produced",
                     ha="center", va="center", fontsize=6.6, color="#a50f15")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labs)
    ax1.set_xlabel("Scale factor λ")
    ax1.set_ylabel("Instances with structurally valid schedule (%)")
    ax1.set_title("A. Structural validity for the true scaled instance")
    ax1.set_ylim(0, 112)
    ax1.grid(axis="y", alpha=0.25)
    for k, (label, key, color) in enumerate(series):
        if key == "#Adimensional":
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["Adimensional"]["decision_invariant"] / n for l in lambdas]
        elif key == "#Evolucionado_21_float":
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["Evolucionado_21_float"]["decision_invariant"] / n for l in lambdas]
        else:
            vals = [100.0 * r["resumen"][f"lambda_{l:g}"]["original_int"]["exact_invariant_vs_own_base"] / n for l in lambdas]
        bars = ax2.bar(x + (k - 1) * width, vals, width, color=color, label=label, edgecolor="white")
        for b, v in zip(bars, vals):
            if v < 99.5 or k == 2:
                ax2.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%" if v % 1 else f"{v:.0f}%",
                         ha="center", va="bottom", fontsize=6.8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labs)
    ax2.set_xlabel("Scale factor λ")
    ax2.set_ylabel("Instances with identical normalised decisions (%)")
    ax2.set_title("B. Scale invariance relative to λ = 1")
    ax2.set_ylim(0, 112)
    ax2.grid(axis="y", alpha=0.25)
    fig.legend(*ax1.get_legend_handles_labels(), loc="lower center", ncol=3,
               bbox_to_anchor=(0.5, -0.06), fontsize=8.5, frameon=False)
    fig.text(0.01, -0.11,
             "*Original int-truncated implementation at λ<1 produced schedules only for 18/131 (λ=0.01) and 48/131 (λ=0.1) "
             "instances; none satisfies the true fractional durations.",
             fontsize=7.5, color="#333333")
    fig.tight_layout()
    save(fig, "fig2_invariance")


def fig3_rollout():
    s = json.load(open(os.path.join(DATA, "phase1_rollout.json")))
    prev = json.load(open(os.path.join(DATA, "beam_resumen.json")))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))
    # Local beam line
    lb_B = prev["anchos"]
    lb_t = [prev["por_B"][str(B)]["tiempo_medio_ms"] for B in lb_B]
    lb_g = [prev["por_B"][str(B)]["gap_medio_pct"] for B in lb_B]
    ax1.plot(lb_t, lb_g, "--s", color="#7b3294", lw=1.7, ms=6, label="Local priority Beam")
    for B, x, y in zip(lb_B, lb_t, lb_g):
        ax1.annotate(f"B={B}", (x, y), textcoords="offset points", xytext=(6, 6),
                     fontsize=8, color="#54278f")
    ro_B = s["BS"]
    ro_t = [s["por_B"][str(B)]["tiempo_medio_ms"] for B in ro_B]
    ro_g = [s["por_B"][str(B)]["gap_medio_pct"] for B in ro_B]
    ax1.plot(ro_t, ro_g, "-o", color="#2c7fb8", lw=2.2, ms=7, label="Rollout / Beam-Rollout")
    for B, x, y in zip(ro_B, ro_t, ro_g):
        ax1.annotate(f"B={B}", (x, y), textcoords="offset points", xytext=(6, -12),
                     fontsize=8, color="#08519c", fontweight="bold")
    base_gap = json.load(open(os.path.join(DATA, "phase1_fair_summary.json")))["summary_by_config"]["Adimensional|active"]["gap_mean_pct"]
    ax1.axhline(base_gap, color="#31a354", ls=":", lw=1.3, label=f"Adimensional greedy ({base_gap:.2f}%)")
    ax1.set_xscale("log")
    ax1.set_xlabel("Mean wall-clock time per instance (ms, log scale)")
    ax1.set_ylabel("Mean optimality gap vs BKS (%)")
    ax1.set_title("A. Time–quality frontier on 120 LA+TA instances")
    ax1.grid(True, which="both", alpha=0.22)
    ax1.legend(loc="upper right", fontsize=7.8)
    # Panel B per-instance B=8 vs local beam B=64
    det_ro = s["detalle"]
    det_lb = prev["detalle"]
    names = sorted(det_ro.keys())
    gaps_ro = [det_ro[n]["8"]["gap_pct"] if isinstance(det_ro[n], dict) and "8" in det_ro[n] else det_ro[n][8]["gap_pct"] for n in names]
    gaps_lb = []
    for n in names:
        ent = det_lb[n]
        c = ent["64"]["makespan"] if isinstance(ent, dict) and "64" in ent else ent[64]["makespan"]
        bks = next(row["bks"] for row in prev["detalle"].values() if False) if False else None
        gaps_lb.append(float(c))
    # use CSV for BKS and local beam makespans
    csv_lb = pd.read_csv(os.path.join(DATA, "beam_ta_la.csv"))
    piv = csv_lb.pivot_table(index="instancia", columns="B", values="gap_pct")
    gaps_lb = [piv.loc[n, 64] for n in names]
    ax2.scatter(gaps_lb, gaps_ro, s=22, alpha=0.75, color="#2c7fb8", edgecolor="white", linewidth=0.3)
    lo = min(min(gaps_lb), min(gaps_ro)) - 1
    hi = max(max(gaps_lb), max(gaps_ro)) + 1
    ax2.plot([lo, hi], [lo, hi], "--", color="#444444", lw=0.9, label="Equal gap")
    wins = sum(1 for a, b in zip(gaps_lb, gaps_ro) if b < a - 1e-9)
    ties = sum(1 for a, b in zip(gaps_lb, gaps_ro) if abs(b - a) <= 1e-9)
    ax2.set_xlabel("Gap of local priority Beam B=64 (%)")
    ax2.set_ylabel("Gap of Beam-Rollout B=8 (%)")
    ax2.set_title(f"B. Per-instance comparison (Rollout B=8 wins {wins}/120, ties {ties})")
    ax2.grid(alpha=0.22)
    ax2.legend(loc="upper left")
    fig.tight_layout()
    save(fig, "fig3_rollout")


def fig4_cpsat():
    d = json.load(open(os.path.join(DATA, "phase1_cpsat_taillard.json")))
    res = d["resumen"]
    rows = d["filas"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.3),
                                   gridspec_kw={"width_ratios": [1.0, 1.05]})
    budgets = res["budgets"]
    variants = ["frio", "hint_adimensional", "hint_best_classical_nondelay"]
    labels = ["Cold", "Adimensional hint", "Best classical\nNon-Delay hint (MWKR)"]
    colors = ["#737373", "#2c7fb8", "#d95f0e"]
    x = np.arange(len(budgets))
    w = 0.25
    for i, (v, lab, col) in enumerate(zip(variants, labels, colors)):
        vals = [res["per_combination"][f"{budget:g}s_{v}"]["gap_mean_pct"] for budget in budgets]
        bars = ax1.bar(x + (i - 1) * w, vals, w, color=col, label=lab, edgecolor="white")
        for b, val, budget in zip(bars, vals, budgets):
            m = res["per_combination"][f"{budget:g}s_{v}"]
            extra = f"\n{m['n_with_solution']}/80 sol." if m["n_with_solution"] < 80 else ""
            ax1.text(b.get_x() + b.get_width() / 2, val + 0.35, f"{val:.2f}%{extra}", ha="center",
                     va="bottom", fontsize=7)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{b:g} s budget" for b in budgets])
    ax1.set_ylabel("Mean optimality gap vs BKS over 80 Taillard instances (%)")
    ax1.set_title("A. CP-SAT mean gap on all 80 Taillard instances")
    ax1.set_ylim(0, max(res["per_combination"][f"{b:g}s_frio"]["gap_mean_pct"] for b in budgets) * 1.22)
    ax1.grid(axis="y", alpha=0.25)
    ax1.legend(loc="upper right", fontsize=7.5)

    # Boxplot of paired improvements (cold - hint) on valid pairs
    data = []
    positions = []
    box_colors = []
    tick_labels = []
    by = {(r["instance"], r["budget_s"], r["variant"]): r for r in rows}
    names = sorted({r["instance"] for r in rows})
    pos = 1.0
    for budget in budgets:
        for v, lab, col in [("hint_adimensional", "Adim.", "#2c7fb8"),
                            ("hint_best_classical_nondelay", "Classical", "#d95f0e")]:
            vals = []
            for n in names:
                cf = by[(n, budget, "frio")]["cmax"]
                ch = by[(n, budget, v)]["cmax"]
                if cf is not None and ch is not None:
                    vals.append(cf - ch)
            data.append(vals)
            positions.append(pos)
            box_colors.append(col)
            tick_labels.append(f"{budget:g}s\n{lab}")
            pos += 1.0
        pos += 0.5
    bp = ax2.boxplot(data, positions=positions, widths=0.62, patch_artist=True,
                     showfliers=True, medianprops={"color": "black", "linewidth": 1.2},
                     flierprops={"markersize": 3, "alpha": 0.5})
    for patch, col in zip(bp["boxes"], box_colors):
        patch.set_facecolor(col)
        patch.set_alpha(0.65)
    ax2.axhline(0, color="#444444", ls="--", lw=0.9)
    ax2.set_xticks(positions)
    ax2.set_xticklabels(tick_labels, fontsize=8)
    ax2.set_ylabel("Paired makespan improvement: Cmax(cold) − Cmax(hint)")
    ax2.set_title("B. Paired per-instance effect of warm-start (positive = better)")
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    save(fig, "fig4_cpsat")


if __name__ == "__main__":
    fig1_regimes()
    fig2_invariance()
    fig3_rollout()
    fig4_cpsat()
    print("Figures written to", FIG)
