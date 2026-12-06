#!/usr/bin/env python3
"""analyze_r3_testbed.py -- revision R3: everything of R2 plus
  EP, EH, ED  results/eks/{P,H,D}          two-node Amazon EKS cluster
  O4..D4      results/testbed2/teastore/   TeaStore WebUI (Java), six replicas
and the pod-level CPU-throttling counters (throttle.json) of every run that
has them. Writes results/r3/: tb_r2_numbers.tex (all \\tbr@ macros, R2 names
kept), tb_table_*.tex of R2, tb_table_eks.tex, tb_table_ts.tex,
tb_table_thr.tex, throttle.csv, runs.csv, cascade.csv
Run from the repository root."""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_r2_testbed as r2  # noqa: E402

at, mean, ci, f, mci, ok, NAN = r2.at, r2.mean, r2.ci, r2.f, r2.mci, r2.ok, r2.NAN
SHORT = r2.SHORT
OUT = "results/r3"
os.makedirs(OUT, exist_ok=True)
r2.OUT = OUT
r2.SRC.update({"EP": ("results/eks", "P"), "EH": ("results/eks", "H"), "ED": ("results/eks", "D"),
               "O4": ("results/testbed2/teastore", "O4"), "P4": ("results/testbed2/teastore", "P4"),
               "H4": ("results/testbed2/teastore", "H4"), "D4": ("results/testbed2/teastore", "D4"),
               # H4 runs whose freeze never happened (in-pod pgrep found no JVM):
               # steady 70 % load with no fault, kept as their own experiment
               "S4": ("results/testbed2/teastore_h4_noinject", "H4")})
r2.PREFIX.update({k: "webui-" for k in ("O4", "P4", "H4", "D4", "S4")})
SEL = {"O2": "cat-", "P2": "cat-", "H2": "cat-", "D2": "cat-",
       "O4": "webui-", "P4": "webui-", "H4": "webui-", "D4": "webui-"}


def throttle(d):
    """Pod-level throttling over the load window of one run, or None.
    frac = throttled periods / periods; thr_s = throttled seconds per pod;
    cpu_s = CPU seconds per pod. Pods replaced during the run (new UID) are
    counted only over the part of the run in which they appear in both
    snapshots, so the governor arms are compared on surviving pods."""
    p = os.path.join(d, "throttle.json")
    if not os.path.exists(p):
        return None
    try:
        snaps = json.load(open(p))
    except Exception:
        return None
    st = next((s for s in snaps if s["label"] == "start"), None)
    en = next((s for s in reversed(snaps) if s["label"] == "end"), None)
    if not st or not en:
        return None
    per, thr, us, use, n = 0, 0, 0, 0, 0
    for name, a in st["pods"].items():
        b = en["pods"].get(name)
        if not a or not b or a.get("path") != b.get("path"):
            continue
        try:
            per += b["nr_periods"] - a["nr_periods"]
            thr += b["nr_throttled"] - a["nr_throttled"]
            us += b["throttled_usec"] - a["throttled_usec"]
            use += b["usage_usec"] - a["usage_usec"]
            n += 1
        except KeyError:
            continue
    if n == 0 or per <= 0:
        return None
    dt = max(1.0, en["t_unix"] - st["t_unix"])
    return dict(frac=thr / per, thr_s=us / 1e6 / n, cpu_s=use / 1e6 / n,
                thr_per_s=us / 1e6 / n / dt, pods=n, dt=dt)


# ---- spike validity --------------------------------------------------------
# Capacity is calibrated once, but the laptop host's speed drifts by up to 3x
# over a day (median request latency 6.6 ms in some runs, 12-20 ms in others).
# A spike run only tests anything if the spike overloaded the service, i.e.
# some requests were lost during the spike window. Runs in which every request
# of the spike window succeeded are dropped, for every arm alike.
SPIKE_FILTER = ("P",)          # applied; other spike sets only reported
SPIKE_CHECK = ("P", "P2", "EP", "P4")
DROPPED = {}


def spike_window_success(d):
    meta = at.load_json(os.path.join(d, "meta.json"))
    _, secs, _ = at.read_loadgen(os.path.join(d, "loadgen.log"))
    a = int(meta["inject_at_s"]); b = a + int(meta.get("burst_len_s", 60))
    w = [x for x in secs[:-1] if a <= x["s"] < b]
    return sum(x["ok"] for x in w) / max(1, sum(x["sent"] for x in w))


_load = r2.load


def load_valid(e):
    rows = _load(e)
    if e not in SPIKE_CHECK:
        return rows
    keep, drop = [], []
    for r in rows:
        try:
            r["spike_success"] = spike_window_success(r["_dir"])
        except Exception:
            r["spike_success"] = NAN
        (drop if ok(r["spike_success"]) and r["spike_success"] >= 0.999 else keep).append(r)
    print(f"spike check {e}: {len(rows)} runs, {len(drop)} with no loss in the spike window: "
          + " ".join(f"{r['arm']}r{r['repeat']}" for r in drop))
    if e in SPIKE_FILTER:
        DROPPED[e] = drop
        return keep
    return rows


r2.load = load_valid


# TeaStore's Java front end needs a fast host to finish JIT warm-up; on the
# shared laptop host whole repetitions never warmed (even the no-probe run
# served nothing). A TeaStore repetition counts only if its NONE run served at
# least half of its requests before the fault; all arms of a failed
# repetition are dropped together.
TS_CHECK = ("P4", "H4", "D4", "S4")
TS_MIN_PRE = 0.5


def pre_fault_success(d):
    meta = at.load_json(os.path.join(d, "meta.json"))
    _, secs, _ = at.read_loadgen(os.path.join(d, "loadgen.log"))
    a = int(meta.get("inject_at_s", 60))
    w = [x for x in secs if x["s"] < a]
    return sum(x["ok"] for x in w) / max(1, sum(x["sent"] for x in w))


_load2 = load_valid


def load_ts(e):
    rows = _load2(e)
    if e not in TS_CHECK:
        return rows
    good = set()
    for r in rows:
        if r["arm"] == "NONE":
            try:
                v = pre_fault_success(r["_dir"])
            except Exception:
                v = 0.0
            r["pre_success"] = v
            if v >= TS_MIN_PRE:
                good.add(r["repeat"])
    keep = [r for r in rows if r["repeat"] in good]
    drop = [r for r in rows if r["repeat"] not in good]
    print(f"teastore check {e}: valid repeats {sorted(good)}, dropped {len(drop)} of {len(rows)}")
    DROPPED[e] = drop
    return keep


r2.load = load_ts


def main():
    r2.main()                                   # all R2 outputs, now in results/r3
    res = {e: r2.load(e) for e in r2.SRC}
    sel = lambda e, a: [r for r in res.get(e, []) if r["arm"] == a]

    N = open(os.path.join(OUT, "tb_r3_numbers.tex"), "w")
    N.write("% generated by analysis/analyze_r3_testbed.py -- do not edit\n\\makeatletter\n")
    num = lambda k, v: N.write(f"\\@namedef{{tbr@{k}}}{{{v}}}\n")

    # ---- throttling --------------------------------------------------------
    T = []
    for e, rr in res.items():
        for r in rr:
            t = throttle(r["_dir"])
            if t:
                t.update(exp=e, arm=r["arm"], repeat=r["repeat"])
                T.append(t)
    with open(os.path.join(OUT, "throttle.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["exp", "arm", "repeat", "frac", "thr_s", "cpu_s", "thr_per_s", "pods", "dt"])
        w.writeheader()
        for t in T:
            w.writerow(t)
    for e in r2.SRC:
        for a in sorted({t["arm"] for t in T if t["exp"] == e}):
            s = [t for t in T if t["exp"] == e and t["arm"] == a]
            num(f"{e}@{a}@thrn", len(s))
            num(f"{e}@{a}@thrfrac", f(100 * mean([t["frac"] for t in s])))
            num(f"{e}@{a}@thrs", f(mean([t["thr_s"] for t in s])))
            num(f"{e}@{a}@cpus", f(mean([t["cpu_s"] for t in s])))
    num("thrruns", len(T))

    # ---- cascade classification for the new spike sets --------------------
    import stats_r1 as sr
    for e in ("EP", "P4", "O4", "S4"):
        C = []
        for r in res.get(e, []):
            try:
                c = sr.tb_run(r["_dir"], prefix=r2.PREFIX.get(e, "sut-"))
            except Exception:
                continue
            c["arm"] = r["arm"]
            C.append(c)
        for a in sorted({c["arm"] for c in C}):
            s = [c for c in C if c["arm"] == a]
            num(f"{e}@{a}@ccasc", f"{sum(c['cascade'] for c in s)}/{len(s)}")
            num(f"{e}@{a}@cloop", f"{sum(c['restart_loop'] for c in s)}/{len(s)}")
            num(f"{e}@{a}@cpeak", f(mean([c["peak_not_ready"] for c in s])))
    for name, path in (("ekscap", "results/eks/calibration/CAPACITY"),
                       ("tscap", "results/testbed2/teastore/CAPACITY")):
        if os.path.exists(path):
            c = float(open(path).read().strip())
            num(name, f"{c:.1f}")
            num(name + "six", f"{6 * c:.1f}")
    for e, dr in DROPPED.items():
        num(f"{e}@dropped", len(dr))
        num(f"{e}@kept", len(res.get(e, [])))
        num(f"runs{e}", len(res.get(e, [])) + len(dr))
    num("runsall", sum(len(v) for v in res.values()))
    num("runseks", sum(len(res[e]) for e in ("EP", "EH", "ED")))
    num("runsts", sum(len(res[e]) for e in ("O4", "P4", "H4", "D4", "S4")))
    N.write("\\makeatother\n")
    N.close()

    # ---- tables ------------------------------------------------------------
    def row(a, o, p, h, d):
        return (f"{SHORT[a]} & "
                + (f"{mci([r['success_rate'] for r in o], 1, 100)} & {f(mean([r['restarts'] for r in o]))} & " if o is not None else "")
                + f"{mci([r.get('post_success', NAN) for r in p], 1, 100)} & {f(mean([r['restarts'] for r in p]))} & "
                f"{f(mean([r.get('t_queue', NAN) for r in h]))} & "
                f"{f(mean([r.get('restarts_after_inject', NAN) for r in d]))} & "
                f"{f(100*mean([r['success_rate'] for r in d]))} \\\\\n")
    with open(os.path.join(OUT, "tb_table_eks.tex"), "w") as T_:
        for a in ("NONE", "FP", "A", "B", "AB"):
            p, h, d = sel("EP", a), sel("EH", a), sel("ED", a)
            if p or h or d:
                T_.write(row(a, None, p, h, d))
    with open(os.path.join(OUT, "tb_table_ts.tex"), "w") as T_:
        for a in ("NONE", "FP", "A", "B", "AB"):
            s4, p, h, d = sel("S4", a), sel("P4", a), sel("H4", a), sel("D4", a)
            if s4 or p or h or d:
                sr_ = lambda rr: mci([r["success_rate"] for r in rr], 1, 100)
                rs_ = lambda rr: f(mean([r["restarts"] for r in rr]))
                T_.write(f"{SHORT[a]} & {sr_(s4)} & {rs_(s4)} & "
                         f"{mci([r.get('post_success', NAN) for r in p], 1, 100)} & {rs_(p)} & "
                         f"{sr_(h)} & {rs_(h)} & {sr_(d)} & {rs_(d)} \\\\\n")
    with open(os.path.join(OUT, "tb_table_thr.tex"), "w") as T_:
        for e, lab in (("H", "Main, H"), ("D", "Main, D"), ("EP", "EKS, P"), ("EH", "EKS, H"),
                       ("S4", "TeaStore, steady"), ("P4", "TeaStore, P")):
            cells = []
            for a in ("NONE", "FP", "A", "AB"):
                s = [t for t in T if t["exp"] == e and t["arm"] == a]
                cells.append(f"{f(100 * mean([t['frac'] for t in s]))}" if s else "--")
            T_.write(f"{lab} & " + " & ".join(cells) + " \\\\\n")

    # ---- spike with and without the overload filter -----------------------
    allp = _load("P")                       # unfiltered (before load_valid)
    keptp = res.get("P", [])
    BS = "\\"
    NN = open(os.path.join(OUT, "tb_r3_pall.tex"), "w")
    NN.write(BS + "makeatletter\n")
    deg = lambda rr: sum(1 for r in rr if ok(r.get("post_success", NAN)) and r["post_success"] < 0.9)
    with open(os.path.join(OUT, "tb_table_pall.tex"), "w") as T_:
        for a in ("NONE", "DP", "FP", "ISO", "A", "B", "AB"):
            ra = [r for r in allp if r["arm"] == a]
            rk = [r for r in keptp if r["arm"] == a]
            if not ra:
                continue
            T_.write(f"{SHORT[a]} & {len(ra)} & {mci([r.get('post_success', NAN) for r in ra], 1, 100)} & "
                     f"{deg(ra)} & {len(rk)} & {mci([r.get('post_success', NAN) for r in rk], 1, 100)} & "
                     f"{deg(rk)} " + BS + BS + "\n")
            NN.write(BS + f"@namedef{{tbr@Pall@{a}@post}}{{{f(100 * mean([r.get('post_success', NAN) for r in ra]))}}}\n")
            NN.write(BS + f"@namedef{{tbr@Pall@{a}@deg}}{{{deg(ra)}/{len(ra)}}}\n")
            NN.write(BS + f"@namedef{{tbr@Pkept@{a}@deg}}{{{deg(rk)}/{len(rk)}}}\n")
    NN.write(BS + "makeatother\n")
    NN.close()

    for e in ("EP", "EH", "ED", "S4", "P4", "H4", "D4"):
        print(e, len(res.get(e, [])), "runs")
        for a in ("NONE", "FP", "A", "B", "AB"):
            s = sel(e, a)
            if s:
                print(f"   {a:5s} n={len(s)} succ={mci([r['success_rate'] for r in s],1,100):>16s} "
                      f"rst={f(mean([r['restarts'] for r in s]))} post={f(100*mean([r.get('post_success', NAN) for r in s]))} "
                      f"tq={f(mean([r.get('t_queue', NAN) for r in s]))} rsi={f(mean([r.get('restarts_after_inject', NAN) for r in s]))}")
    print("throttle runs:", len(T))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
