#!/usr/bin/env python3
"""plot_r3.py -- single-column timelines for the R3 evidence (EKS spike, TeaStore spike/stall).

Per-second success ratio averaged over the runs of each arm, 5-s bins.
Usage: python3 analysis/plot_r3.py
"""
import glob, os, statistics as st, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_testbed as at
from plot_onecol import COLOR, SHORT, W  # same palette and rcParams

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "report", "figures")
BIN = 5


def series(d):
    _, secs, _ = at.read_loadgen(os.path.join(d, "loadgen.log"))
    secs = secs[:-1]
    out = {}
    for x in secs:
        b = int(x["s"]) // BIN
        o, s = out.get(b, (0, 0))
        out[b] = (o + x["ok"], s + x["sent"])
    return {b * BIN: 100 * o / s for b, (o, s) in out.items() if s}


def panel(ax, base, exp, arms, keep=lambda d: True):
    meta = None
    for arm in arms:
        runs = [d for d in sorted(glob.glob(os.path.join(base, exp, f"{exp}_{arm}_l70_r*")))
                if os.path.exists(os.path.join(d, "loadgen.log")) and keep(d)]
        if not runs:
            continue
        meta = meta or at.load_json(os.path.join(runs[0], "meta.json"))
        ss = [series(d) for d in runs]
        ts = sorted(set.intersection(*[set(s) for s in ss]))
        ax.plot(ts, [st.mean(s[t] for s in ss) for t in ts], color=COLOR[arm],
                ls="--" if arm == "AB" else "-", label=f"{SHORT[arm]} ({len(runs)})")
    a = int(meta["inject_at_s"]); L = int(meta["stall_s"] if meta.get("scenario") == "D" else meta.get("burst_len_s", 60))
    ax.axvspan(a, a + L, color="#eb6834", alpha=0.08, lw=0)
    ax.set_ylim(-3, 108)
    ax.set_ylabel("successful (%)")
    return a, L


def main():
    arms = ["NONE", "FP", "A", "AB"]
    # EKS spike
    fig, ax = plt.subplots(figsize=(W, 2.1))
    a, L = panel(ax, os.path.join(ROOT, "results", "eks"), "P", arms)
    ax.text(a + L / 2, 38, "load spike", ha="center", fontsize=6.5, color="#52514e")
    ax.set_xlabel("time since load start (s)")
    ax.legend(fontsize=6.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    fig.savefig(os.path.join(FIG, "eks_P_timeline.pdf")); plt.close(fig)
    # TeaStore spike: only repetitions whose NONE run warmed up (same rule as
    # analyze_r3_testbed.py: >= 50 % success before the fault)
    base = os.path.join(ROOT, "results", "testbed2", "teastore")
    good = set()
    for d in glob.glob(os.path.join(base, "P4", "P4_NONE_l70_r*")):
        s = series(d)
        pre = [v for t, v in s.items() if t < 60]
        if pre and st.mean(pre) >= 50:
            good.add(d.rsplit("_r", 1)[1])
    fig, ax = plt.subplots(figsize=(W, 2.1))
    a, L = panel(ax, base, "P4", arms, keep=lambda d: d.rsplit("_r", 1)[1] in good)
    ax.text(a + L / 2, 50, "load spike", ha="center", fontsize=6.5, color="#52514e")
    ax.set_xlabel("time since load start (s)")
    ax.legend(fontsize=6.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    fig.savefig(os.path.join(FIG, "ts_P4_timeline.pdf")); plt.close(fig)
    # local spike: only runs whose spike caused some loss (as in analyze_r3_testbed.py)
    def lossy(d):
        meta = at.load_json(os.path.join(d, "meta.json"))
        a0 = int(meta["inject_at_s"]); b0 = a0 + int(meta.get("burst_len_s", 60))
        _, secs, _ = at.read_loadgen(os.path.join(d, "loadgen.log"))
        w = [x for x in secs[:-1] if a0 <= x["s"] < b0]
        return sum(x["ok"] for x in w) / max(1, sum(x["sent"] for x in w)) < 0.999
    fig, ax = plt.subplots(figsize=(W, 2.1))
    a, L = panel(ax, os.path.join(ROOT, "results", "testbed2"), "P", arms, keep=lossy)
    ax.text(a + L / 2, 104, "load spike", ha="center", fontsize=6.5, color="#52514e")
    ax.set_xlabel("time since load start (s)")
    ax.legend(fontsize=6.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    fig.savefig(os.path.join(FIG, "tb_P_kept_timeline.pdf")); plt.close(fig)
    # dependency stall, testbed and EKS
    fig, axs = plt.subplots(2, 1, figsize=(W, 3.6), sharex=True)
    for ax, base, name in ((axs[0], os.path.join(ROOT, "results", "testbed2"), "testbed (kind)"),
                           (axs[1], os.path.join(ROOT, "results", "eks"), "Amazon EKS")):
        a, L = panel(ax, base, "D", arms)
        ax.set_title(name, fontsize=7, loc="left")
    axs[1].set_xlabel("time since load start (s)")
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, [x.split(" (")[0] for x in lab], fontsize=6.5, ncol=4, loc="upper center",
               bbox_to_anchor=(0.55, 1.03))
    fig.savefig(os.path.join(FIG, "d_timeline.pdf")); plt.close(fig)
    # load spike on three platforms in one figure (replaces the three single panels in the paper)
    fig, axs = plt.subplots(3, 1, figsize=(W, 4.9), sharex=True)
    for ax, base, exp, keep, name in (
            (axs[0], os.path.join(ROOT, "results", "testbed2"), "P", lossy, "(a) main service, testbed (kind)"),
            (axs[1], os.path.join(ROOT, "results", "eks"), "P", lambda d: True, "(b) main service, Amazon EKS"),
            (axs[2], os.path.join(ROOT, "results", "testbed2", "teastore"), "P4", lambda d: d.rsplit("_r", 1)[1] in good, "(c) TeaStore WebUI, testbed (kind)")):
        panel(ax, base, exp, arms, keep=keep)
        ax.set_title(name, fontsize=7, loc="left")
    axs[2].set_xlabel("time since load start (s)")
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, [x.split(" (")[0] for x in lab], fontsize=6.5, ncol=4, loc="upper center",
               bbox_to_anchor=(0.55, 1.02))
    fig.savefig(os.path.join(FIG, "spike_platforms.pdf")); plt.close(fig)
    print("written: eks_P_timeline.pdf, ts_P4_timeline.pdf, tb_P_kept_timeline.pdf, d_timeline.pdf")


if __name__ == "__main__":
    main()
