#!/usr/bin/env python3
"""
stats_r1.py -- extended analysis added in response to Reviewer 1.

It answers four review comments with data, without changing the simulator
(sim/probesim.py) or the original results:

  (1) Statistical reliability: 30 seeds per key cell, mean with a 95 %
      percentile-bootstrap CI, difference to the NONE control with a 95 %
      bootstrap CI, two-sided Mann-Whitney U test (Holm-corrected within each
      cell) and Cliff's delta.
  (2) Operational definitions: every run is classified with the cascade /
      restart-loop / "availability worse" rules stated in Sec. IV of the paper.
  (3) Causal attribution: the simulator is instrumented from the outside
      (monkey-patched hooks) to log every liveness-probe outcome with its
      latency, every restart, every Ready transition and per-replica arrivals
      per second. Testbed runs are reconstructed from the 1 Hz pod-state
      trace, kubelet events and the load generator's per-second log.
  (4) Probabilistic boundary: each cell of the Cutoff-1 probe sweep is
      classified as worse / equivalent / better / inconclusive.

Outputs
    results/r1/*.csv                     per-run and per-cell tables
    report/generated/r1_*.tex            LaTeX tables and macros
    report/figures/r1_causal_*.pdf       causal-chain figures

Usage:  python3 analysis/stats_r1.py          (about 2-4 min on a laptop)
"""
from __future__ import annotations

import glob
import json
import os
import sys
from collections import defaultdict
from multiprocessing import Pool

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
import probesim as ps  # noqa: E402

GEN = os.path.join(ROOT, "report", "generated")
FIG = os.path.join(ROOT, "report", "figures")
OUT = os.path.join(ROOT, "results", "r1")
TB = os.path.join(ROOT, "results", "testbed")

SEEDS = range(1, 31)          # 30 seeds per cell
BOOT = 10_000
DELTA_PP = 1.0                # practical threshold, percentage points
CASCADE_WINDOW = 60.0         # s: a later restart is "secondary" if an earlier
                              # restarted replica is still not Ready and the
                              # earlier restart is at most this long ago
LOOP_K = 3                    # restarts of one replica => restart loop
LOAD_WIN = 5.0                # s: window for per-replica load before a restart
AMP_MIN = 1.2                 # a restart is "propagated" only if the replica
                              # received >= 1.2x its fair share of load first
SLO_S = 0.5                   # latency objective for A_slo (seconds)

ARM_LABEL = {"NONE": "NONE", "DP": "DP", "FP": "FP", "ISO": "ISO",
             "A": "FP+A", "B": "FP+B", "AB": "FP+A+B"}


# ===========================================================================
# 1. instrumented simulator (hooks only; probesim.py is not modified)
# ===========================================================================

def traced_run(kw):
    cfg = ps.sut_cfg(**kw)
    sim = ps.Sim(cfg)
    secs = int(cfg.duration) + 2
    arrivals = np.zeros((cfg.n, secs))
    live_log = []        # (t_sent, latency, idx, ok)
    ready_log = []       # (t, idx, ready)
    queue_log = []       # (sec, idx, queue_len, busy)

    # per-replica arrivals: Replica.enqueue is called exactly once per routed
    # request, so wrapping it counts the load each replica actually receives
    for r in sim.reps:
        orig_enq = r.enqueue

        def enq(now, item, _r=r, _orig=orig_enq):
            if item.kind == "work" and now >= sim.t_load:
                s = int(now - sim.t_load)
                if 0 <= s < secs:
                    arrivals[_r.idx, s] += 1
            return _orig(now, item)
        r.enqueue = enq

        orig_set = r.set_ready

        def set_ready(now, val, _r=r, _orig=orig_set):
            if _r.ready != val:
                ready_log.append((now - sim.t_load, _r.idx, bool(val)))
            return _orig(now, val)
        r.set_ready = set_ready

    orig_probe = sim.probe

    def probe(now, r, spec, cb):
        if spec is sim.cfg.liveness:
            t0 = now

            def cb2(t, ok, _r=r):
                live_log.append((t0 - sim.t_load, t - t0, _r.idx, bool(ok)))
                return cb(t, ok)
            return orig_probe(now, r, spec, cb2)
        return orig_probe(now, r, spec, cb)
    sim.probe = probe

    orig_sample = sim.sample

    def sample(now):
        s = int(round(now - sim.t_load))
        for r in sim.reps:
            queue_log.append((s, r.idx, len(r.queue), r.busy))
        return orig_sample(now)
    sim.sample = sample

    sim.run()
    out = ps.summarize(sim)
    recs = sim.records
    out["slo_success"] = sum(1 for (_, lat, o) in recs if o == "o" and lat <= SLO_S) / max(1, len(recs))
    if cfg.scenario == "P" and cfg.burst:
        b_end = cfg.burst[0] + cfg.burst[1]
        post = [r for r in recs if r[0] >= b_end]
        out["post_slo"] = sum(1 for (_, lat, o) in post if o == "o" and lat <= SLO_S) / max(1, len(post))
    ratio = out.pop("ratio_series")
    ready = out.pop("ready_series")
    kills = sorted((t - sim.t_load, r.idx, why) for r in sim.reps
                   for (t, why) in r.kill_times if sim.t_load <= t <= sim.t_end)
    tr = dict(kills=kills, ready_log=ready_log, arrivals=arrivals, live_log=live_log,
              queue_log=queue_log, ratio=ratio, ready=ready, rate=cfg.rate, n=cfg.n,
              inject=(cfg.inject_at if cfg.scenario in ("H", "D") else None))
    out.update(classify(tr))
    out["_kw"] = json.dumps(kw)
    out["ready_frac"] = out["availability"]
    if kw.get("trace"):
        out["_trace"] = tr
    return out


def ready_intervals(ready_log, n, t_end):
    """per replica: list of (start, end) intervals during which it was NOT Ready."""
    down = defaultdict(list)
    state = {i: True for i in range(n)}
    since = {}
    for t, i, val in sorted(ready_log):
        if t < 0:
            state[i] = val
            continue
        if state[i] and not val:
            since[i] = t
        elif not state[i] and val:
            down[i].append((since.get(i, 0.0), t))
        state[i] = val
    for i in range(n):
        if not state[i]:
            down[i].append((since.get(i, 0.0), t_end))
    return down


def not_ready_at(down, i, t):
    return any(a <= t < b for a, b in down.get(i, []))


def classify(tr):
    """Apply the operational definitions of Sec. IV to one traced run."""
    kills, n = tr["kills"], tr["n"]
    t_end = len(tr["ratio"])
    down = ready_intervals(tr["ready_log"], n, t_end)
    secondary, common, amps, lags = 0, 0, [], []
    per_rep = defaultdict(int)
    base = tr["rate"] / n
    for k, (t, j, _) in enumerate(kills):
        per_rep[j] += 1
        earlier = [(ti, i) for (ti, i, _) in kills[:k]
                   if i != j and t - ti <= CASCADE_WINDOW and not_ready_at(down, i, t)]
        if earlier:
            a0, a1 = max(0, int(t - LOAD_WIN)), max(1, int(t))
            seen = tr["arrivals"][j, a0:a1].mean() if a1 > a0 else np.nan
            amp = seen / base if base > 0 and not np.isnan(seen) else np.nan
            if amp >= AMP_MIN:
                secondary += 1
                amps.append(amp)
                lags.append(t - max(ti for ti, _ in earlier))
            else:
                common += 1
    # peak number of replicas simultaneously not Ready
    peak = 0
    for s in range(t_end):
        c = sum(1 for i in range(n) if not_ready_at(down, i, s + 0.5))
        peak = max(peak, c)
    first = kills[0][0] if kills else np.nan
    pre_fault = tr["inject"] is None or (kills and first < tr["inject"])
    distinct = len(per_rep)
    cascade = bool(kills) and secondary >= 1 and distinct >= 2 and peak >= 2
    loop = any(v >= LOOP_K for v in per_rep.values())
    # liveness-probe latency of the restarted replicas just before their kill
    pre_lat = []
    for (t, j, _) in kills:
        lat = [lt for (t0, lt, i, ok) in tr["live_log"] if i == j and t - 10 <= t0 < t]
        if lat:
            pre_lat.append(float(np.median(lat)))
    return dict(n_kills=len(kills), distinct_restarted=distinct, secondary=secondary,
                common_cause=common,
                peak_not_ready=peak, cascade=int(cascade), restart_loop=int(loop),
                spontaneous=int(bool(kills) and bool(pre_fault)),
                first_kill_s=first,
                load_amp=float(np.median(amps)) if amps else np.nan,
                lag_s=float(np.median(lags)) if lags else np.nan,
                pre_kill_probe_lat=float(np.median(pre_lat)) if pre_lat else np.nan)


# ===========================================================================
# 2. statistics helpers
# ===========================================================================
rng = np.random.default_rng(20261129)


def boot_mean(x):
    x = np.asarray(x, float)
    m = x[rng.integers(0, len(x), size=(BOOT, len(x)))].mean(axis=1)
    return x.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)


def boot_diff(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = (x[rng.integers(0, len(x), size=(BOOT, len(x)))].mean(axis=1)
         - y[rng.integers(0, len(y), size=(BOOT, len(y)))].mean(axis=1))
    return x.mean() - y.mean(), np.percentile(d, 2.5), np.percentile(d, 97.5)


def cliffs_delta(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    return ((x[:, None] > y[None, :]).sum() - (x[:, None] < y[None, :]).sum()) / (len(x) * len(y))


def mwu(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if np.ptp(np.concatenate([x, y])) == 0:
        return 1.0
    return float(mannwhitneyu(x, y, alternative="two-sided").pvalue)


def holm(ps_):
    ps_ = np.asarray(ps_, float)
    adj, run, m = np.empty(len(ps_)), 0.0, len(ps_)
    for rank, i in enumerate(np.argsort(ps_)):
        run = max(run, (m - rank) * ps_[i])
        adj[i] = min(1.0, run)
    return adj


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0, c - h), min(1, c + h)


def verdict(dlo, dhi):
    """Sec. IV: 'availability worse' needs the whole CI below -DELTA."""
    if dhi < -DELTA_PP:
        return "worse"
    if dlo > DELTA_PP:
        return "better"
    if dlo >= -DELTA_PP and dhi <= DELTA_PP:
        return "equivalent"
    return "inconclusive"


def fmt_p(p):
    return "$<$0.001" if p < 0.001 else f"{p:.3f}"


# ===========================================================================
# 3. testbed causal reconstruction
# ===========================================================================

def tb_run(path, prefix="sut-"):
    meta = json.load(open(os.path.join(path, "meta.json")))
    ts = pd.read_csv(os.path.join(path, "timeseries.csv"))
    t0 = meta["t0_ms"] / 1000.0
    rate = float(meta["offered_rate"])
    cap = float(meta["capacity_per_replica"])
    pods, rows = {}, []
    prev = {}
    restarts = []                       # (t, pod)
    for _, row in ts.iterrows():
        t = row.t_unix - t0
        if t < -0.5 or t > meta["duration_s"] + 0.5:
            continue
        nready = 0
        for part in str(row.details).split("|"):
            f = part.split(":")
            if len(f) < 4:
                continue
            name, ready, rc = f[0], f[1] == "1", int(f[3] or 0)
            if not name.startswith(prefix):
                continue
            pods.setdefault(name, []).append((t, ready))
            if name in prev and rc > prev[name]:
                restarts.extend([(t, name)] * (rc - prev[name]))
            prev[name] = rc
            nready += ready
        rows.append((t, nready))
    # per-second success from the load generator
    succ = {}
    for line in open(os.path.join(path, "loadgen.log")):
        if line.startswith("SEC,"):
            f = line.strip().split(",")
            s, sent, ok = int(f[1]), int(f[2]), int(f[3])
            succ[s] = ok / sent if sent else np.nan
    ready_at = {name: dict((round(t), r) for t, r in v) for name, v in pods.items()}
    nr = dict((round(t), k) for t, k in rows)

    def is_down(name, t):
        return ready_at.get(name, {}).get(round(t), True) is False

    secondary, amps = 0, []
    per = defaultdict(int)
    for k, (t, j) in enumerate(restarts):
        per[j] += 1
        earlier = [(ti, i) for (ti, i) in restarts[:k]
                   if i != j and t - ti <= CASCADE_WINDOW and is_down(i, t)]
        if earlier:
            r_before = [nr.get(round(t) - d) for d in range(1, int(LOAD_WIN) + 1)]
            r_before = [x for x in r_before if x]
            # inferred: offered rate shared by the Ready endpoints, relative to
            # the replica's fair share at full strength (rate / N)
            amp = (len(pods) / np.mean(r_before)) if r_before else np.nan
            if amp >= AMP_MIN:
                secondary += 1
                amps.append(amp)
    peak = max((len(pods) - k for _, k in rows), default=0)
    # liveness events (kubelet)
    ev = json.load(open(os.path.join(path, "events.json")))["items"]
    live_ev = [e for e in ev if e["reason"] == "Unhealthy" and e["message"].startswith("Liveness")]
    first_live = min((pd.Timestamp(e["firstTimestamp"]).timestamp() - t0 for e in live_ev), default=np.nan)
    backoff = sum(e.get("count", 1) for e in ev if e["reason"] == "BackOff")
    cascade = len(restarts) > 0 and secondary >= 1 and len(per) >= 2 and peak >= 2
    return dict(scenario=meta["scenario"], arm=meta["arm"], repeat=meta["repeat"],
                load_pct=meta["load_pct"], restarts=len(restarts), distinct=len(per),
                secondary=secondary, peak_not_ready=peak, cascade=int(cascade),
                restart_loop=int(any(v >= LOOP_K for v in per.values())),
                backoff_events=backoff, first_liveness_fail_s=first_live,
                load_amp=float(np.median(amps)) if amps else np.nan,
                load_vs_cap=float(rate / len(pods) / cap),
                _rows=rows, _restarts=restarts, _succ=succ, _rate=rate, _cap=cap)


# ===========================================================================
# 4. main
# ===========================================================================

def run_cells():
    jobs = []
    for load in (90, 100):
        for arm in ("NONE", "DP", "FP", "B", "A", "AB"):
            jobs += [dict(scenario="O", arm=arm, load_pct=load, seed=s) for s in SEEDS]
    for arm in ("NONE", "DP", "FP", "B", "A", "AB"):
        jobs += [dict(scenario="P", arm=arm, load_pct=70, burst_pct=150, seed=s) for s in SEEDS]
    for sc in ("D", "H"):
        for arm in ("NONE", "FP", "B", "A", "AB"):
            jobs += [dict(scenario=sc, arm=arm, load_pct=70, seed=s) for s in SEEDS]
    for load in (50, 100, 150):
        jobs += [dict(scenario="O", arm="NONE", load_pct=load, seed=s, sweep=1) for s in SEEDS]
        for t in (1, 2, 5):
            for f in (1, 3, 10):
                jobs += [dict(scenario="O", arm=f"SWEEP:{t}:{f}:5", load_pct=load, seed=s, sweep=1)
                         for s in SEEDS]
    return jobs


def _job(kw):
    kw = dict(kw)
    kw.pop("sweep", None)
    return traced_run(kw)


def main():
    for d in (GEN, FIG, OUT):
        os.makedirs(d, exist_ok=True)
    jobs = run_cells()
    print(f"running {len(jobs)} traced simulator runs ...")
    with Pool() as p:
        res = p.map(_job, jobs, chunksize=4)
    df = pd.DataFrame(res)
    kw = df["_kw"].map(json.loads)
    df["load_pct_"] = kw.map(lambda x: x.get("load_pct"))
    df["burst_pct_"] = kw.map(lambda x: x.get("burst_pct"))
    df.to_csv(os.path.join(OUT, "sim_runs_30seeds.csv"), index=False)

    O = df[(df.scenario == "O") & ~df.arm.str.startswith("SWEEP")]
    # NONE for O appears twice (cells + sweep); keep one copy
    O = O.drop_duplicates(subset=["arm", "load_pct_", "seed"])
    P = df[df.scenario == "P"]
    D = df[df.scenario == "D"]
    H = df[df.scenario == "H"]
    S = df[(df.scenario == "O") & (df.arm.str.startswith("SWEEP") | (df.arm == "NONE"))]
    S = S.drop_duplicates(subset=["arm", "load_pct_", "seed"])

    # ---------------- table: availability with CIs and tests --------------
    cells = [
        ("O, 90\\,\\% load", O[O.load_pct_ == 90], "success_rate", ["DP", "FP", "B", "A", "AB"]),
        ("O, 100\\,\\% load", O[O.load_pct_ == 100], "success_rate", ["DP", "FP", "B", "A", "AB"]),
        ("P, after the 150\\,\\% spike", P, "post_success", ["DP", "FP", "B", "A", "AB"]),
        ("D, 20\\,s dependency stall", D, "success_rate", ["FP", "B", "A", "AB"]),
        ("H, one silent hang", H, "success_rate", ["FP", "B", "A", "AB"]),
    ]
    L, flat, M = [], [], []
    for title, sub, metric, arms in cells:
        ctrl = sub[sub.arm == "NONE"][metric].to_numpy() * 100
        cm, clo, chi = boot_mean(ctrl)
        rows = []
        for a in arms:
            x = sub[sub.arm == a][metric].to_numpy() * 100
            m, lo, hi = boot_mean(x)
            d, dlo, dhi = boot_diff(x, ctrl)
            rd = sub[sub.arm == a]["ready_frac"].to_numpy() * 100
            slo_key = "post_slo" if metric == "post_success" else "slo_success"
            sl = sub[sub.arm == a][slo_key].to_numpy() * 100
            rows.append(dict(arm=a, n=len(x), mean=m, lo=lo, hi=hi, d=d, dlo=dlo, dhi=dhi,
                             p=mwu(x, ctrl), cliff=cliffs_delta(x, ctrl), ready=rd.mean(), slo=sl.mean()))
        for r, pa in zip(rows, holm([r["p"] for r in rows])):
            r["p_holm"] = pa
        crd = sub[sub.arm == "NONE"]["ready_frac"].mean() * 100
        slo_key = "post_slo" if metric == "post_success" else "slo_success"
        csl = sub[sub.arm == "NONE"][slo_key].mean() * 100
        L.append(f"\\multicolumn{{9}}{{@{{}}l}}{{\\textit{{{title}}} -- control NONE: "
                 f"$A_{{\\mathrm{{req}}}}$ {cm:.1f} [{clo:.1f}, {chi:.1f}], "
                 f"$A_{{\\mathrm{{ready}}}}$ {crd:.1f}, $A_{{\\mathrm{{slo}}}}$ {csl:.1f}}}\\\\")
        for r in rows:
            L.append(f"{ARM_LABEL[r['arm']]} & {r['n']} & {r['mean']:.1f} [{r['lo']:.1f}, {r['hi']:.1f}] & "
                     f"{r['ready']:.1f} & {r['slo']:.1f} & {r['d']:+.1f} [{r['dlo']:+.1f}, {r['dhi']:+.1f}] & "
                     f"{fmt_p(r['p_holm'])} & {r['cliff']:+.2f} & {verdict(r['dlo'], r['dhi'])}\\\\")
            flat.append(dict(cell=title.replace("\\,", " ").replace("\\%", "%"), metric=metric, **r))
        L.append("\\addlinespace")
    open(os.path.join(GEN, "r1_stats_main.tex"), "w").write("\n".join(L[:-1]) + "\n")
    pd.DataFrame(flat).to_csv(os.path.join(OUT, "stats_main.csv"), index=False)

    # ---------------- table: cascade classification (sim) -----------------
    C = []
    ccsv = []
    for title, sub in (("O, 90\\,\\%", O[O.load_pct_ == 90]), ("O, 100\\,\\%", O[O.load_pct_ == 100]),
                       ("P, 150\\,\\% spike", P), ("D, stall", D)):
        for a in ["NONE", "DP", "FP", "B", "A", "AB"]:
            s = sub[sub.arm == a]
            if s.empty:
                continue
            k, n = int(s.cascade.sum()), len(s)
            lo, hi = wilson(k, n)
            kl = int(s.restart_loop.sum())
            amp = s.load_amp.median()
            lat = s.pre_kill_probe_lat.median()
            C.append(f"{title} & {ARM_LABEL[a]} & {k}/{n} [{lo:.2f}, {hi:.2f}] & {kl}/{n} & "
                     f"{s.n_kills.mean():.1f} & {s.secondary.mean():.1f} & {s.common_cause.mean():.1f} & "
                     f"{s.peak_not_ready.mean():.1f} & "
                     f"{'--' if np.isnan(amp) else f'{amp:.2f}'} & "
                     f"{'--' if np.isnan(lat) else f'{lat:.2f}'}\\\\")
            ccsv.append(dict(cell=title, arm=a, cascades=k, n=n, wlo=lo, whi=hi, loops=kl,
                             restarts=s.n_kills.mean(), secondary=s.secondary.mean(),
                             peak=s.peak_not_ready.mean(), load_amp=amp, pre_kill_lat=lat))
        C.append("\\addlinespace")
    open(os.path.join(GEN, "r1_cascade_sim.tex"), "w").write("\n".join(C[:-1]) + "\n")
    pd.DataFrame(ccsv).to_csv(os.path.join(OUT, "cascade_sim.csv"), index=False)

    # ---------------- sweep: probabilistic boundary ------------------------
    sw, counts = [], defaultdict(int)
    for load in (50, 100, 150):
        sub = S[S.load_pct_ == load]
        ctrl = sub[sub.arm == "NONE"].success_rate.to_numpy() * 100
        for t in (1, 2, 5):
            for f in (1, 3, 10):
                s = sub[sub.arm == f"SWEEP:{t}:{f}:5"]
                x = s.success_rate.to_numpy() * 100
                d, dlo, dhi = boot_diff(x, ctrl)
                v = verdict(dlo, dhi)
                counts[(load, v)] += 1
                k = int(s.cascade.sum())
                sw.append(dict(load=load, timeout=t, threshold=f, n=len(x), d=d, dlo=dlo, dhi=dhi,
                               p=mwu(x, ctrl), verdict=v, p_cascade=k / len(x),
                               p_worse_run=float(np.mean(x < ctrl.mean() - DELTA_PP))))
    for r, pa in zip(sw, holm([r["p"] for r in sw])):
        r["p_holm"] = pa
    pd.DataFrame(sw).to_csv(os.path.join(OUT, "stats_sweep.csv"), index=False)
    SL = []
    for load in (100, 150, 50):
        for r in [r for r in sw if r["load"] == load]:
            SL.append(f"{r['load']} & {r['timeout']} & {r['threshold']} & "
                      f"{r['d']:+.1f} [{r['dlo']:+.1f}, {r['dhi']:+.1f}] & {fmt_p(r['p_holm'])} & "
                      f"{r['p_cascade']:.2f} & {r['verdict']}\\\\")
        SL.append("\\addlinespace")
    open(os.path.join(GEN, "r1_stats_sweep.tex"), "w").write("\n".join(SL[:-1]) + "\n")

    # ---------------- macros -----------------------------------------------
    def mac(name, val):
        M.append(f"\\newcommand{{\\{name}}}{{{val}}}")
    mac("rSeeds", len(SEEDS))
    for load, w in ((50, "Fifty"), (100, "Hundred"), (150, "OneFifty")):
        for v, vw in (("worse", "Worse"), ("equivalent", "Equiv"), ("better", "Better"),
                      ("inconclusive", "Incon")):
            mac(f"rS{w}{vw}", counts[(load, v)])
    for a in ("FP", "B", "A", "AB"):
        x = H[(H.arm == a)]
        det = x[x.detected == 1].t_queue.to_numpy()
        m, lo, hi = boot_mean(det)
        mac(f"rHdet{a}", f"{m:.1f}\\,s [{lo:.1f}, {hi:.1f}]")
        mac(f"rHk{a}", f"{int((x.detected == 1).sum())}/{len(x)}")
    for title, sub, tag in (("O90", O[O.load_pct_ == 90], "Onine"), ("O100", O[O.load_pct_ == 100], "Ohundred"),
                            ("P", P, "P"), ("D", D, "D")):
        for a in ("NONE", "DP", "FP", "B", "A", "AB"):
            s = sub[sub.arm == a]
            if s.empty:
                continue
            mac(f"r{tag}{a}casc", f"{int(s.cascade.sum())}/{len(s)}")
            if a != "NONE":
                mac(f"r{tag}{a}amp", "--" if np.isnan(s.load_amp.median()) else f"{s.load_amp.median():.2f}")
                mac(f"r{tag}{a}lag", "--" if np.isnan(s.lag_s.median()) else f"{s.lag_s.median():.1f}")
    # all secondary restarts across FP/DP O cells: share preceded by >=1.2x load
    sec_amp = O[(O.arm.isin(["FP", "DP"])) & (O.secondary > 0)].load_amp
    mac("rAmpShare", f"{100 * float(np.mean(sec_amp >= 1.2)):.0f}")
    mac("rAmpMed", f"{sec_amp.median():.2f}")

    # ---------------- testbed causal reconstruction ------------------------
    T, tb_rows, tb_raw = [], [], {}
    for path in sorted(glob.glob(os.path.join(TB, "[OPDH]", "*"))):
        r = tb_run(path)
        tb_raw[os.path.basename(path)] = r
        tb_rows.append({k: v for k, v in r.items() if not k.startswith("_")})
    tdf = pd.DataFrame(tb_rows)
    tdf.to_csv(os.path.join(OUT, "cascade_testbed.csv"), index=False)
    for sc in ("O", "P"):
        for a in ("NONE", "DP", "FP", "ISO", "B", "A", "AB"):
            s = tdf[(tdf.scenario == sc) & (tdf.arm == a)]
            if s.empty:
                continue
            amp = s.load_amp.median()
            T.append(f"{sc} & {ARM_LABEL[a]} & {len(s)} & {s.restarts.mean():.1f} & {s.distinct.mean():.1f} & "
                     f"{s.secondary.mean():.1f} & {s.peak_not_ready.mean():.1f} & "
                     f"{'--' if np.isnan(amp) else f'{amp:.2f}'} & "
                     f"{int(s.cascade.sum())}/{len(s)} & {int(s.restart_loop.sum())}/{len(s)}\\\\")
        T.append("\\addlinespace")
    open(os.path.join(GEN, "r1_cascade_tb.tex"), "w").write("\n".join(T[:-1]) + "\n")
    fp = tdf[(tdf.scenario == "O") & (tdf.arm == "FP")].iloc[0]
    mac("rTBfpFirstLive", f"{fp.first_liveness_fail_s:.0f}")
    mac("rTBfpAmp", f"{fp.load_amp:.2f}")
    open(os.path.join(GEN, "r1_numbers.tex"), "w").write("\n".join(M) + "\n")

    figures(tb_raw)
    print("\n".join(M))
    print(open(os.path.join(GEN, "r1_cascade_sim.tex")).read())
    print(open(os.path.join(GEN, "r1_cascade_tb.tex")).read())
    print(open(os.path.join(GEN, "r1_stats_main.tex")).read())
    print(open(os.path.join(GEN, "r1_stats_sweep.tex")).read())


# ===========================================================================
# 5. figures
# ===========================================================================

def figures(tb_raw):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                         "savefig.bbox": "tight", "lines.linewidth": 1.4})

    # --- simulator: one FP run at 90 % load, per-replica load and restarts ---
    r = traced_run(dict(scenario="O", arm="FP", load_pct=90, seed=1, trace=True))
    tr = r["_trace"]
    fig, ax = plt.subplots(3, 1, figsize=(3.5, 4.2), sharex=True,
                           gridspec_kw=dict(height_ratios=[1.2, 1, 0.8]))
    base = tr["rate"] / tr["n"]
    cols = plt.cm.tab10.colors
    for i in range(tr["n"]):
        a = tr["arrivals"][i]
        sm = np.convolve(a, np.ones(5) / 5, mode="same")
        ax[0].plot(sm / base, color=cols[i], lw=0.9)
    for (t, j, _) in tr["kills"]:
        ax[0].axvline(t, color=cols[j], lw=0.5, ls=":")
    ax[0].axhline(1, color="k", lw=0.6, ls="--")
    ax[0].set_ylabel("load / fair share")
    lt = [(t0, lat * 1000, i, ok) for (t0, lat, i, ok) in tr["live_log"]]
    for i in range(tr["n"]):
        xs = [t for t, l, k, ok in lt if k == i]
        ys = [min(l, 1000) for t, l, k, ok in lt if k == i]
        ax[1].plot(xs, ys, ".", ms=1.2, color=cols[i])
    ax[1].axhline(1000, color="k", lw=0.6, ls="--")
    ax[1].set_ylabel("probe latency (ms)")
    ax[2].step(range(len(tr["ready"])), tr["ready"], where="post", color="k")
    ax[2].set_ylabel("Ready replicas")
    ax[2].set_yticks([0, 2, 4, 6])
    ax[2].set_xlabel("time since load start (s)")
    ax[2].set_xlim(0, 120)
    fig.align_ylabels(ax)
    fig.savefig(os.path.join(FIG, "r1_causal_sim.pdf"))
    plt.close(fig)

    # --- testbed: FP at 90 % load -----------------------------------------
    t = tb_raw["O_FP_l90_r1"]
    fig, ax = plt.subplots(3, 1, figsize=(3.5, 4.0), sharex=True)
    xs = [a for a, _ in t["_rows"]]
    ys = [b for _, b in t["_rows"]]
    ax[0].step(xs, ys, where="post", color="k")
    for (tt, _) in t["_restarts"]:
        ax[0].axvline(tt, color="#d1495b", lw=0.4, alpha=0.6)
    ax[0].set_ylabel("Ready replicas")
    ax[0].set_yticks([0, 2, 4, 6])
    load = [t["_rate"] / max(y, 1) / t["_cap"] if y else np.nan for y in ys]
    ax[1].plot(xs, load, color="#00798c")
    ax[1].axhline(1, color="k", lw=0.6, ls="--")
    ax[1].set_ylabel("offered load per\nReady replica / cap.")
    ss = sorted(t["_succ"])
    ax[2].plot(ss, [100 * t["_succ"][s] for s in ss], color="#edae49")
    ax[2].set_ylabel("success (%)")
    ax[2].set_xlabel("time since load start (s)")
    ax[2].set_xlim(0, 240)
    fig.align_ylabels(ax)
    fig.savefig(os.path.join(FIG, "r1_causal_tb.pdf"))
    plt.close(fig)


if __name__ == "__main__":
    main()
