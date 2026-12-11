#!/usr/bin/env python3
"""
plot_spike_journal.py -- the load spike over time in the pre-registered runs.

(a) main service on Amazon EKS: batch2 (NONE, FP, KDEF, PROD, TUNED) and
    batch2b (FP+A+B with its own NONE control), 10 runs per arm;
(b) TeaStore WebUI on kind, session 1: the valid repetitions only
    (pre-registration rule 3, as in analyze_journal.py).
Per-second success averaged over runs, 5 s bins.

Output: report/figures/spike_journal.pdf
"""
import glob
import os
import statistics as st
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_testbed as at  # noqa: E402
import analyze_journal as aj  # noqa: E402
from plot_onecol import COLOR, W  # noqa: E402

COLOR = dict(COLOR, PROD="#17becf")
SHORT = {"NONE": "NONE", "FP": "FP", "KDEF": "KDEF", "PROD": "PROD", "TUNED": "TUNED",
         "A": "FP+A", "AB": "FP+A+B"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R3 = os.path.join(ROOT, "results", "r3")
FIG = os.path.join(ROOT, "report", "figures")
BIN = 5


def series(d):
    _, secs, _ = at.read_loadgen(os.path.join(d, "loadgen.log"))
    out = {}
    for x in secs[:-1]:
        b = int(x["s"]) // BIN
        o, s = out.get(b, (0, 0))
        out[b] = (o + x["ok"], s + x["sent"])
    return {b * BIN: 100 * o / s for b, (o, s) in out.items() if s}


def draw(ax, runs_by_arm):
    meta = None
    for arm, runs in runs_by_arm.items():
        if not runs:
            continue
        meta = meta or at.load_json(os.path.join(runs[0], "meta.json"))
        ss = [series(d) for d in runs]
        ts = sorted(set.intersection(*[set(s) for s in ss]))
        ax.plot(ts, [st.mean(s[t] for s in ss) for t in ts], color=COLOR[arm],
                ls="--" if arm == "AB" else (":" if arm == "TUNED" else "-"), lw=1.3,
                label=SHORT[arm])
    a = int(meta["inject_at_s"])
    L = int(meta.get("burst_len_s", 60))
    ax.axvspan(a, a + L, color="#eb6834", alpha=0.08, lw=0)
    ax.set_ylim(-3, 108)
    ax.set_ylabel("successful (%)")


def main():
    eks = {}
    for arm in ("NONE", "FP", "KDEF", "PROD", "TUNED"):
        eks[arm] = sorted(d for d in glob.glob(os.path.join(R3, "batch2", "P", arm, "*"))
                          if os.path.exists(os.path.join(d, "meta.json")))
    eks["AB"] = sorted(d for d in glob.glob(os.path.join(R3, "batch2b", "P", "AB", "*"))
                       if os.path.exists(os.path.join(d, "meta.json")))
    rows, _ = aj.ts_runs()
    ts = {}
    for arm in ("NONE", "FP", "KDEF", "A", "AB"):
        ts[arm] = [m["dir"] for m in rows.get("TSP", []) if m["arm"] == arm]
    fig, axs = plt.subplots(2, 1, figsize=(W, 3.7), sharex=True)
    draw(axs[0], eks)
    axs[0].set_title(f"(a) main service, Amazon EKS ({len(eks['NONE'])} runs per arm)", fontsize=7, loc="left")
    draw(axs[1], ts)
    axs[1].set_title(f"(b) TeaStore WebUI, kind ({len(ts['NONE'])} valid repetitions)", fontsize=7, loc="left")
    axs[1].set_xlabel("time since load start (s)")
    hs, ls = [], []
    for ax in axs:
        for h, l in zip(*ax.get_legend_handles_labels()):
            if l not in ls:
                hs.append(h); ls.append(l)
    fig.legend(hs, ls, fontsize=6.5, ncol=4, loc="upper center", bbox_to_anchor=(0.55, 1.06),
               handlelength=1.6, columnspacing=0.8)
    out = os.path.join(FIG, "spike_journal.pdf")
    fig.savefig(out)
    print("written", out)


if __name__ == "__main__":
    main()
