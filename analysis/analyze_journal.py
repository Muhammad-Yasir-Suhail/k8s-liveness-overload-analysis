#!/usr/bin/env python3
"""analyze_journal.py -- journal revision (guide Phase 3): EKS Batches 1-5
(results/r3/batch*/<SC>/<ARM>/<REP>/) and TeaStore Batch 6
(results/r3/batch6/teastore/<SC>/<SC>_<ARM>_l<L>_r<R>/).

Per run: A_req (2xx within the 2 s deadline / offered; after the spike for P),
A_ready, restarts, cascade and restart loop (operational definitions of the
paper), hang-detection time (H), restarts after the fault (D), restarts of
the slow replicas (X). Per cell, every arm against NONE as pre-registered:
mean with 95 % bootstrap CI, difference with CI, two-sided Mann-Whitney U
with Holm correction within the cell, Cliff's delta, four-way verdict at
+-1 point, Wilson intervals for cascade and loop probabilities.

Pre-registered exclusions: EKS has no overload filter. TeaStore: a
repetition is valid only if its NONE run served >= 90 % in the last
warm-up step (deviation logged in results/r3/LOG.md: that step is 90 s).

Writes results/r3/journal_runs.csv, results/r3/journal_stats.csv and
report/generated/jr_numbers.tex (\\jr@<cell>@<arm>@<metric> macros).
Run from the repository root."""
import csv
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.argv = sys.argv[:1]
import analyze_testbed as at  # noqa: E402
import stats_r1 as sr  # noqa: E402

R3 = os.path.join(ROOT, "results", "r3")
GEN = os.path.join(ROOT, "report", "generated")
ORDER = ["NONE", "FP", "KDEF", "PROD", "TUNED", "A", "B", "AB"]
TS_MIN_WARM = 0.90

# cell name -> (session, scenario, load) for EKS; TeaStore handled apart
EKS_CELLS = {"O100": ("batch1", "O"), "P": ("batch2", "P"), "O90": ("batch3", "O"),
             "O100b": ("batch3b", "O"), "H": ("batch4", "H"), "D": ("batch4", "D"),
             "X": ("batch5", "X"),
             # FP+A+B with its own same-session NONE control (added after
             # batch2/batch4 were found to lack the method arm)
             "Pb": ("batch2b", "P"), "Hb": ("batch4b", "H"), "Db": ("batch4b", "D")}


def run_metrics(d, sc, prefix="sut-"):
    meta = at.load_json(os.path.join(d, "meta.json"))
    if not meta:
        return None
    _, secs, summ = at.read_loadgen(os.path.join(d, "loadgen.log"))
    ts = at.read_timeseries(os.path.join(d, "timeseries.csv"))
    evs = at.events(os.path.join(d, "events.json"))
    t0, dur, n = meta["t0_ms"] / 1000.0, float(meta["duration_s"]), int(meta["replicas"])
    r = dict(arm=meta["arm"], rep=int(meta["repeat"]), load=meta["load_pct"], dir=os.path.relpath(d, ROOT))
    r["a_req"] = 100.0 * summ.get("success_rate", np.nan)
    win = at.window_samples(ts, t0, dur)
    r["a_ready"] = 100.0 * np.mean([s["ready"] / n for s in win]) if win else np.nan
    r["restarts"] = (win[-1]["rs"] - win[0]["rs"]) if win else np.nan
    sc0 = sc.rstrip("4")
    tin = meta.get("t_inject_ms", 0) / 1000.0
    if sc0 == "P":
        b_end = int(meta["inject_at_s"] + meta.get("burst_len_s", 60))
        post = [s for s in secs[:-1] if s["s"] >= b_end]
        r["a_req_all"] = r["a_req"]
        r["a_req"] = 100.0 * sum(s["ok"] for s in post) / max(1, sum(s["sent"] for s in post))
    if sc0 == "H" and tin > 0:
        victim = meta.get("victim", "")
        if meta["arm"] in ("B", "AB"):
            tt = []
            gov = os.path.join(d, "governor.log")
            if os.path.exists(gov):
                for line in open(gov, errors="replace"):
                    m = re.search(r"GOV-RESTART pod=(\S+)", line)
                    if m and m.group(1) == victim:
                        t = at.ts_golog(line)
                        if t >= tin - 0.5:
                            tt.append(t)
        else:
            tt = at.liveness_kills(evs, pod=victim, after=tin)
        r["detect_s"] = (tt[0] - tin) if tt else np.nan
        r["detected"] = int(bool(tt))
    if sc0 == "D" and tin > 0:
        before = [s for s in ts if s["t"] <= tin]
        rc0 = before[-1]["rs"] if before else 0
        r["restarts_after"] = (ts[-1]["rs"] - rc0) if ts else np.nan
    try:
        c = sr.tb_run(d, prefix=prefix)
        r["cascade"], r["loop"], r["propagated"] = c["cascade"], c["restart_loop"], c["secondary"]
        if sc == "X":
            r["slow_restarts"] = sum(1 for _, p in c["_restarts"] if p.startswith("sut-slow-"))
            r["fast_restarts"] = r["restarts"] - r["slow_restarts"]
    except Exception as e:  # noqa: BLE001
        print(f"  cascade classification failed for {d}: {e}")
    return r


def eks_runs():
    rows = {}
    for cell, (sess, sc) in EKS_CELLS.items():
        base = os.path.join(R3, sess, sc)
        out = []
        for d in sorted(glob.glob(os.path.join(base, "*", "*"))):
            if os.path.isdir(d):
                m = run_metrics(d, sc)
                if m:
                    out.append(m)
        if out:
            rows[cell] = out
    # batch3b ran only A and B at 100 % load; its control is batch1's NONE
    # (same cluster, same load, same calibration, about 9 h earlier)
    if "O100b" in rows and "O100" in rows:
        rows["O100b"] += [m for m in rows["O100"] if m["arm"] == "NONE"]
    return rows


def warm_success(logf):
    """(scenario, arm, rep) -> success of the last warm-up step, from run_b6.log"""
    res, cur = {}, None
    lines = []
    extra = [logf.replace("run_b6b.log", "run_b6b_part1.log"), logf.replace("run_b6b.log", "run_b6b_part2.log")] if "run_b6b" in logf else [logf.replace("run_b6.log", "run_b6_rerun.log"),
                                            logf.replace("run_b6.log", "run_b6_more.log")]
    for lf in ([*extra, logf] if "run_b6b" in logf else [logf] + extra):
        if os.path.exists(lf):
            lines += open(lf, errors="replace").readlines()
    for line in lines:
        m = re.search(r"\]\s+(O4|P4|H4|D4)_(\w+?)_l\d+_r(\d+)\s+rate=", line)
        if m:
            cur = (m.group(1), m.group(2), int(m.group(3)))
        m = re.search(r'warm-up 75%: "success_rate":([0-9.eE-]+)', line)
        if m and cur:
            res[cur] = float(m.group(1))
    return res


def ts_runs():
    base = os.path.join(R3, "batch6", "teastore")
    warm = warm_success(os.path.join(ROOT, "logs", "run_b6.log"))
    rows, dropped = {}, {}
    for sc in ("O4", "P4"):
        out = []
        for d in sorted(glob.glob(os.path.join(base, sc, f"{sc}_*"))):
            m = run_metrics(d, sc, prefix="webui-")
            if m:
                m["warm"] = warm.get((sc, m["arm"], m["rep"]), np.nan)
                out.append(m)
        good = {m["rep"] for m in out if m["arm"] == "NONE" and m["warm"] >= TS_MIN_WARM}
        # pre-registration: 5 runs per cell -> the first 5 valid repetitions;
        # a top-up repetition made for the other scenario is not used here
        allgood = set(sorted(good)[:10])
        good = set(sorted(good)[:5])
        reps = {m["rep"] for m in out if m["rep"] < max(good, default=0)} | good
        dropped[sc] = sorted(reps - good)
        rows["TS" + sc[0]] = [m for m in out if m["rep"] in good]
        # review R1: all valid repetitions, up to 10 (beyond the pre-registration)
        rows["TS" + sc[0] + "10"] = [m for m in out if m["rep"] in allgood]
    # review R1: independent replication session (batch6b, own calibration)
    base = os.path.join(R3, "batch6b", "teastore")
    warm = warm_success(os.path.join(ROOT, "logs", "run_b6b.log"))
    for sc in ("O4", "P4"):
        out = []
        for d in sorted(glob.glob(os.path.join(base, sc, f"{sc}_*"))):
            m = run_metrics(d, sc, prefix="webui-")
            if m:
                m["warm"] = warm.get((sc, m["arm"], m["rep"]), np.nan)
                out.append(m)
        good = {m["rep"] for m in out if m["arm"] == "NONE" and m["warm"] >= TS_MIN_WARM}
        good = set(sorted(good)[:5])
        dropped[sc + "b"] = sorted({m["rep"] for m in out} - good)
        rows["TS" + sc[0] + "2"] = [m for m in out if m["rep"] in good]
    return rows, dropped


def cell_stats(runs):
    by = {}
    for r in runs:
        by.setdefault(r["arm"], []).append(r)
    stats = {}
    if "NONE" not in by:
        return stats
    base = [r["a_req"] for r in by["NONE"]]
    arms = [a for a in ORDER if a in by and a != "NONE"]
    ps = []
    for a in arms:
        ps.append(sr.mwu([r["a_req"] for r in by[a]], base))
    adj = sr.holm(ps) if ps else []
    for a in ORDER:
        if a not in by:
            continue
        x = [r["a_req"] for r in by[a]]
        m, lo, hi = sr.boot_mean(x)
        s = dict(n=len(x), a_req=m, a_lo=lo, a_hi=hi,
                 a_ready=float(np.nanmean([r["a_ready"] for r in by[a]])),
                 restarts=float(np.nanmean([r["restarts"] for r in by[a]])))
        for k in ("detect_s", "restarts_after", "slow_restarts", "fast_restarts", "a_req_all"):
            v = [r[k] for r in by[a] if k in r and not np.isnan(r[k])]
            if v:
                s[k] = float(np.mean(v))
                if k == "detect_s":
                    s["detect_lo"], s["detect_hi"] = sr.boot_mean(v)[1:]
        if "detected" in by[a][0]:
            s["detected"] = sum(r["detected"] for r in by[a])
        for k in ("cascade", "loop"):
            v = [r[k] for r in by[a] if k in r]
            if v:
                s[k] = sum(v)
                s[k + "_lo"], s[k + "_hi"] = sr.wilson(sum(v), len(v))
        if a != "NONE":
            dm, dlo, dhi = sr.boot_diff(x, base)
            s.update(diff=dm, d_lo=dlo, d_hi=dhi, p_holm=float(adj[arms.index(a)]),
                     cliff=float(sr.cliffs_delta(x, base)), verdict=sr.verdict(dlo, dhi))
        stats[a] = s
    return stats


def fmt(v, d=1):
    if isinstance(v, str):
        return v
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "--"
    return f"{v:.{d}f}"


VMARK = {"worse": "w", "equivalent": "e", "inconclusive": "i", "better": "b"}


def eks_table(st):
    """rows of the EKS results table (report/generated/jr_table_eks.tex)"""
    def get(cells, arm):
        for c in cells:
            if c in st and arm in st[c]:
                return st[c][arm]
        return None

    def areq(s, with_diff=True):
        if s is None:
            return "--"
        out = fmt(s["a_req"])
        if with_diff and "diff" in s:
            out += f" ({s['diff']:+.1f})$^{{\mathrm{{{VMARK[s['verdict']]}}}}}$"
        return out

    lines = []
    for arm, lab in (("NONE", "NONE"), ("FP", "FP"), ("KDEF", "KDEF"), ("PROD", "PROD"),
                     ("TUNED", "TUNED"), ("A", "FP+A"), ("B", "FP+B"), ("AB", "FP+A+B")):
        o1 = get(["O100", "O100b"], arm)
        o9 = get(["O90"], arm)
        pp = get(["P", "Pb"], arm)
        hh = get(["H", "Hb"], arm)
        dd = get(["D", "Db"], arm)
        xx = get(["X"], arm)
        c = [lab,
             areq(o1), fmt(o1["restarts"]) if o1 else "--",
             areq(o9, False), fmt(o9["restarts"]) if o9 else "--",
             areq(pp), fmt(pp["restarts"]) if pp else "--",
             fmt(hh.get("detect_s")) if hh and "detect_s" in hh else ("never" if hh else "--"),
             areq(dd), fmt(dd["restarts"]) if dd else "--",
             areq(xx), (f"{xx.get('slow_restarts', 0):.1f}/{xx.get('fast_restarts', 0):.1f}" if xx else "--")]
        lines.append(" & ".join(c) + " \\\\")
    return "\n".join(lines) + "\n"


def ts_table(st):
    """TeaStore rows for the 'other services' table (jr_table_ts.tex):
    pre-registered session (first 5 valid repetitions) and the replication
    session, Load 70 % and Spike; 8 columns to match the catalogue rows."""
    lines = []
    for o, pcell, title in (("TSO", "TSP", "TeaStore WebUI, session 1 (pre-registered, 5 valid repetitions)"),
                            ("TSO2", "TSP2", "TeaStore WebUI, session 2 (replication, own calibration)")):
        if o not in st and pcell not in st:
            continue
        lines.append(f"\\multicolumn{{8}}{{@{{}}l}}{{\\textit{{{title}}}}} \\\\")
        for arm, lab in (("NONE", "NONE"), ("FP", "FP"), ("KDEF", "KDEF"), ("A", "FP+A"), ("AB", "FP+A+B")):
            a, b = st.get(o, {}).get(arm), st.get(pcell, {}).get(arm)
            def ci(x):
                if x is None:
                    return "--"
                out = f"{x['a_req']:.1f} [{x['a_lo']:.0f}, {x['a_hi']:.0f}]"
                if "verdict" in x:
                    out += f"$^{{\\mathrm{{{VMARK[x['verdict']]}}}}}$"
                return out
            lines.append(" & ".join([lab, ci(a), fmt(a["restarts"]) if a else "--",
                                     ci(b), fmt(b["restarts"]) if b else "--", "--", "--", "--"]) + " \\\\")
    return "\n".join(lines) + "\n"


def main():
    cells = eks_runs()
    tsc, dropped = ts_runs()
    cells.update({k: v for k, v in tsc.items() if v})
    allrows, macros, statrows = [], [], []
    allst = {}
    for cell, runs in cells.items():
        for r in runs:
            allrows.append(dict(cell=cell, **r))
        st = cell_stats(runs)
        allst[cell] = st
        for a, s in st.items():
            statrows.append(dict(cell=cell, arm=a, **s))
            for k, v in s.items():
                d = 3 if k in ("p_holm", "cliff") else 1
                if k in ("n", "detected", "cascade", "loop"):
                    d = 0
                if k == "p_holm" and not isinstance(v, str) and v < 0.001:
                    v = "$<$0.001"
                macros.append(f"\\@namedef{{jr@{cell}@{a}@{k}}}{{{fmt(v, d)}}}")
        print(f"\n== {cell}")
        for a, s in st.items():
            print(f"  {a:5s} n={s['n']:2d} A_req={s['a_req']:5.1f} [{s['a_lo']:5.1f},{s['a_hi']:5.1f}]"
                  f" rst={s['restarts']:5.1f}"
                  + (f" diff={s['diff']:6.1f} [{s['d_lo']:6.1f},{s['d_hi']:6.1f}] p={s['p_holm']:.3g}"
                     f" d={s['cliff']:+.2f} {s['verdict']}" if "diff" in s else "")
                  + "".join(f" {k}={fmt(s[k])}" for k in ("detect_s", "detected", "restarts_after",
                                                          "slow_restarts", "fast_restarts", "cascade", "loop")
                            if k in s))
    for sc, reps in dropped.items():
        macros.append(f"\\@namedef{{jr@TS{sc[0]}{'2' if sc.endswith('b') else ''}@dropped}}{{{len(reps)}}}")
        print(f"TeaStore {sc}: dropped repetitions {reps}")
    os.makedirs(R3, exist_ok=True)
    for name, rows in (("journal_runs.csv", allrows), ("journal_stats.csv", statrows)):
        if rows:
            keys = sorted({k for r in rows for k in r})
            with open(os.path.join(R3, name), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=keys)
                w.writeheader()
                w.writerows(rows)
    os.makedirs(GEN, exist_ok=True)
    with open(os.path.join(GEN, "jr_numbers.tex"), "w") as f:
        f.write("% generated by analysis/analyze_journal.py -- do not edit\n\\makeatletter\n")
        f.write("\n".join(macros) + "\n\\makeatother\n")
    with open(os.path.join(GEN, "jr_table_eks.tex"), "w") as f:
        f.write(eks_table(allst))
    with open(os.path.join(GEN, "jr_table_ts.tex"), "w") as f:
        f.write(ts_table(allst))
    print(f"\nwritten: results/r3/journal_runs.csv, journal_stats.csv, report/generated/jr_numbers.tex")


if __name__ == "__main__":
    main()
