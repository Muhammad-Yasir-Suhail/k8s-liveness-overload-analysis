#!/usr/bin/env python3
"""
plot_tradeoff.py -- review R1, minor point 2: the trade-off between fast hang
detection and false restarts, on EKS (results/r3/journal_stats.csv).

x: time to restart a silently hung replica (Hang cell, 70 % load).
y: restarts per run when nothing is broken (Load at 100 % and Spike), i.e.
   false restarts; restarts are counted on a symlog axis.
Each arm is one point per no-fault scenario; NONE never detects the hang
and is drawn at the right edge.

Output: report/figures/eks_tradeoff.pdf
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R3 = os.path.join(ROOT, "results", "r3")
FIG = os.path.join(ROOT, "report", "figures")
SHORT = {"NONE": "NONE", "KDEF": "KDEF", "PROD": "PROD", "TUNED": "TUNED", "FP": "FP", "AB": "FP+A+B"}
COLOR = {"FP": "#eb6834", "AB": "#1baf7a", "KDEF": "#8c564b", "TUNED": "#9467bd",
         "PROD": "#17becf", "NONE": "#52514e"}
MARK = {"NONE": "o", "KDEF": "<", "TUNED": "*", "FP": "s", "AB": "P", "PROD": "D"}

plt.rcParams.update({
    "font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6,
    "axes.edgecolor": "#8a8984", "axes.labelcolor": "#0b0b0b",
    "xtick.color": "#52514e", "ytick.color": "#52514e", "legend.frameon": False,
    "lines.markersize": 6, "savefig.bbox": "tight",
})


def main():
    st = {}
    for r in csv.DictReader(open(os.path.join(R3, "journal_stats.csv"))):
        st[(r["cell"], r["arm"])] = r

    def val(cells, arm, key):
        for c in cells:
            r = st.get((c, arm))
            if r and r.get(key) not in (None, ""):
                return float(r[key])
        return None

    never = 45.0
    fig, ax = plt.subplots(figsize=(3.45, 2.5))
    for arm in ("FP", "TUNED", "KDEF", "PROD", "AB", "NONE"):
        det = val(["H", "Hb"], arm, "detect_s")
        x = never if (arm == "NONE" or det is None) else det
        y1 = val(["O100", "O100b"], arm, "restarts")
        y2 = val(["P", "Pb"], arm, "restarts")
        if y1 is None and y2 is None:
            continue
        if y1 is not None:
            ax.scatter([x], [y1], marker=MARK[arm], color=COLOR[arm], label=SHORT[arm], zorder=3)
        if y2 is not None:
            ax.scatter([x], [y2], marker=MARK[arm], facecolor="none", edgecolor=COLOR[arm], zorder=3)
        if y1 is not None and y2 is not None:
            ax.plot([x, x], [y1, y2], color=COLOR[arm], lw=0.8, zorder=2)
    ax.set_yscale("symlog", linthresh=1)
    ax.set_ylim(-0.2, 60)
    ax.set_xlim(0, never + 4)
    ax.set_xticks([0, 10, 20, 30, 40, never])
    ax.set_xticklabels(["0", "10", "20", "30", "40", "never"])
    ax.set_xlabel("time to restart a hung replica (s)")
    ax.set_ylabel("false restarts per run")
    ax.legend(fontsize=7, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=6,
              handletextpad=0.1, columnspacing=0.7)
    os.makedirs(FIG, exist_ok=True)
    out = os.path.join(FIG, "eks_tradeoff.pdf")
    fig.savefig(out)
    print("written", out)


if __name__ == "__main__":
    main()
