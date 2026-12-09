#!/usr/bin/env python3
"""
plot_onecol.py -- single-column versions of the three wide simulator figures.

Reads the saved simulator results (no new simulation) and redraws
  sim_O_load.pdf      -> sim_O_load_col.pdf      (two stacked panels)
  sim_P_timeline.pdf  -> sim_P_timeline_col.pdf
  sim_D_timeline.pdf  -> sim_D_timeline_col.pdf
with the same data, arms, colours and line styles as sim/run_all.py, at a
width that fits one column of an IEEE two-column page (3.45 in).

Usage:  python3 analysis/plot_onecol.py
"""
import csv
import json
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results", "sim")
FIG = os.path.join(ROOT, "report", "figures")

SHORT = {"NONE": "NONE", "DP": "DP", "KDEF": "KDEF", "TUNED": "TUNED", "FP": "FP", "ISO": "ISO", "A": "FP+A", "B": "FP+B", "AB": "FP+A+B"}
COLOR = {"FP": "#eb6834", "A": "#2a78d6", "B": "#eda100", "AB": "#1baf7a",
         "DP": "#e87ba4", "KDEF": "#8c564b", "TUNED": "#9467bd",
         "ISO": "#4a3aa7", "NONE": "#52514e"}
MARK = {"NONE": "o", "DP": "v", "KDEF": "<", "TUNED": "*", "FP": "s", "ISO": "x", "A": "^", "B": "D", "AB": "P"}
W = 3.45

plt.rcParams.update({
    "font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6,
    "axes.edgecolor": "#8a8984", "axes.labelcolor": "#0b0b0b",
    "xtick.color": "#52514e", "ytick.color": "#52514e", "legend.frameon": False,
    "lines.linewidth": 1.6, "lines.markersize": 4, "savefig.bbox": "tight",
})


def o_figure():
    rows = list(csv.DictReader(open(os.path.join(RES, "O.csv"))))
    loads = [50, 60, 70, 80, 90, 100, 110, 120, 150]
    fig, axs = plt.subplots(2, 1, figsize=(W, 3.9), sharex=True)
    for arm in ["NONE", "KDEF", "TUNED", "DP", "FP", "B", "A", "AB"]:
        ys, ys2 = [], []
        for ld in loads:
            rr = [r for r in rows if r["arm"] == arm and json.loads(r["_kw"])["load_pct"] == ld]
            ys.append(st.mean(float(r["success_rate"]) * 100 for r in rr))
            ys2.append(st.mean(float(r["restarts"]) for r in rr))
        ls = "--" if arm == "AB" else (":" if arm == "TUNED" else "-")
        axs[0].plot(loads, ys, color=COLOR[arm], marker=MARK[arm], ls=ls, label=SHORT[arm])
        axs[1].plot(loads, ys2, color=COLOR[arm], marker=MARK[arm], ls=ls, label=SHORT[arm])
    axs[0].set_ylabel("successful requests (%)")
    axs[1].set_ylabel("restarts per run")
    axs[1].set_xlabel("offered load (% of cluster capacity)")
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.55, 1.01))
    fig.align_ylabels(axs)
    fig.savefig(os.path.join(FIG, "sim_O_load_col.pdf"))
    plt.close(fig)


def timeline(series_file, arms, span, label, label_xy, out):
    data = json.load(open(os.path.join(RES, series_file)))
    fig, ax = plt.subplots(figsize=(W, 2.2))
    ax.axvspan(*span, color="#eb6834", alpha=0.08, lw=0)
    ax.text(*label_xy, label, ha="center", fontsize=6.5, color="#52514e")
    for arm in arms:
        rr = [d for d in data if d["arm"] == arm]
        n = min(len(d["ratio"]) for d in rr) - 1      # last second is partial
        m = [100 * st.mean(d["ratio"][i] for d in rr) for i in range(n)]
        ax.plot(range(n), m, color=COLOR[arm], ls="--" if arm == "AB" else "-", label=SHORT[arm])
    ax.set_xlabel("time since load start (s)")
    ax.set_ylabel("successful requests (%)")
    ax.set_ylim(-3, 110)
    ax.legend(fontsize=7, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.2))
    fig.savefig(os.path.join(FIG, out))
    plt.close(fig)


if __name__ == "__main__":
    o_figure()
    timeline("P_timeline_series.json", ["NONE", "B", "FP", "AB"], (60, 120),
             "load spike\n150 %", (90, 70), "sim_P_timeline_col.pdf")
    timeline("D_series.json", ["NONE", "FP", "A", "AB"], (60, 80),
             "dependency\nstalled", (70, 30), "sim_D_timeline_col.pdf")
    print("written: sim_O_load_col.pdf, sim_P_timeline_col.pdf, sim_D_timeline_col.pdf")
