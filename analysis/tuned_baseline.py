#!/usr/bin/env python3
"""
tuned_baseline.py -- the strongest plain-probe baseline: a liveness probe on
the queued /healthz with conservative settings (timeoutSeconds=5,
failureThreshold=3, periodSeconds=5), i.e. a timeout above the 2 s client
deadline, which boundary_model.py predicts can never time out from queueing
below saturation. Runs it, and the FP and FP+A+B arms for reference, through
the same simulator and scenarios as the ablation (20 seeds each).

Pure Python (uses only sim/probesim.py). Writes results/r1/tuned_baseline.csv
and report/generated/r1_tuned.tex (one ablation-table row + macros).
"""
import csv
import os
import sys
from multiprocessing import Pool
from statistics import mean

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import probesim as ps  # noqa: E402

SEEDS = range(1, 21)
ARMS = {"TUNED": "SWEEP:5:3:5", "FP": "FP", "AB": "AB"}


def job(args):
    name, arm, sc, seed = args
    kw = dict(scenario=sc, arm=arm, seed=seed)
    if sc == "O":
        kw["load_pct"] = 90
    elif sc == "P":
        kw.update(load_pct=70, burst_pct=150)
    else:
        kw["load_pct"] = 70
    r = ps.simulate(ps.sut_cfg(**kw))
    r.pop("ratio_series"); r.pop("ready_series")
    r["name"] = name
    return r


def main():
    jobs = [(n, a, sc, s) for n, a in ARMS.items() for sc in "OPHD" for s in SEEDS]
    with Pool() as p:
        res = p.map(job, jobs, chunksize=4)
    os.makedirs(os.path.join(ROOT, "results", "r1"), exist_ok=True)
    keys = sorted({k for r in res for k in r})
    with open(os.path.join(ROOT, "results", "r1", "tuned_baseline.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(res)

    def m(name, sc, key, scale=1.0):
        v = [float(r[key]) * scale for r in res if r["name"] == name and r["scenario"] == sc
             and r.get(key) not in (None, "") and r[key] == r[key]]
        return mean(v) if v else float("nan")

    out = {}
    for n in ARMS:
        out[n] = dict(o_succ=m(n, "O", "success_rate", 100), o_rst=m(n, "O", "restarts"),
                      p_post=m(n, "P", "post_success", 100), h_det=m(n, "H", "t_queue"),
                      h_succ=m(n, "H", "success_rate", 100),
                      d_rst=m(n, "D", "restarts_after_inject"), d_succ=m(n, "D", "success_rate", 100))
        print(n, {k: round(v, 1) for k, v in out[n].items()})
    t = out["TUNED"]
    with open(os.path.join(ROOT, "report", "generated", "r1_tuned.tex"), "w") as fh:
        fh.write("Tuned probe$^\\ast$ & & & %.1f & %.1f & %.1f & %.1f & %.1f & %.1f \\\\\n"
                 % (t["o_succ"], t["o_rst"], t["p_post"], t["h_det"], t["d_rst"], t["d_succ"]))
    with open(os.path.join(ROOT, "report", "generated", "r1_tuned_numbers.tex"), "w") as fh:
        for k, v in t.items():
            fh.write("\\newcommand{\\tuned%s}{%.1f}\n" % (k.replace("_", "").capitalize(), v))


if __name__ == "__main__":
    main()
