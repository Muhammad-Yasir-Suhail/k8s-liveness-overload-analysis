#!/usr/bin/env python3
"""
boundary_model.py -- a closed-form estimate of when a liveness probe that
shares the worker queue starts to kill healthy replicas, checked against
every simulator cell. Pure Python (no third-party packages).

Model. One replica serves requests at rate mu = c_cpu / s (CPU limit over
CPU seconds per request) with c worker slots in front of a FIFO queue.
A probe sent at load rho = lambda/(N mu) waits behind the requests already
queued. It times out if more than k = c + mu*tau requests are ahead of it.

  * Requests that have waited longer than the client deadline D are
    skipped, so at most about K = c + max(1, rho)*mu*D live requests can be
    ahead. If c + mu*tau >= K the probe cannot time out from queueing.
  * For rho < 1 the number in system is roughly geometric, so
        P_fail(tau) ~= rho ** (c + mu*tau)
    and excursions are short, so f consecutive failures are independent:
        T_kill ~= p / P_fail ** f .
  * For rho >= 1 the queue stays long, roughly uniform up to K:
        P_fail(tau) ~= 1 - (c + mu*tau) / K
    and consecutive failures are correlated:
        T_kill ~= p * f / P_fail .
We predict "false restarts" when T_kill is shorter than the 240 s run.

Outputs: results/r1/boundary_model.csv and report/generated/r1_model.tex
(macros used in the text).
"""
import csv
import json
import os
from statistics import mean

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "results", "sim")
OUT = os.path.join(ROOT, "results", "r1")
GEN = os.path.join(ROOT, "report", "generated")

C_CPU, S_CPU, C, D, HORIZON = 0.2, 0.010, 4, 2.0, 240.0
MU = C_CPU / S_CPU                       # 20 req/s per replica in the simulator


def p_fail(rho, tau):
    """Probability that a probe waits longer than tau."""
    k = C + MU * tau                       # requests ahead that cause a timeout
    cap = C + max(1.0, rho) * MU * D       # live requests that can be queued
    if k >= cap:
        return 0.0
    if rho < 1:
        return rho ** k
    return 1 - k / cap


def t_kill(rho, tau, f, p):
    """Expected time to the first false restart."""
    pf = p_fail(rho, tau)
    if pf <= 0:
        return float("inf")
    if rho < 1:
        return p / pf ** f                 # short, independent excursions
    return p * f / pf                      # persistent queue: failures correlate


def load(name):
    rows = list(csv.DictReader(open(os.path.join(SIM, name + ".csv"))))
    for r in rows:
        r["kw"] = json.loads(r["_kw"])
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    cells = []
    O = load("O")
    for arm, (p, tau, f) in {"FP": (1, 1, 1), "DP": (3, 1, 3)}.items():
        for ld in sorted({r["kw"]["load_pct"] for r in O}):
            rr = [r for r in O if r["arm"] == arm and r["kw"]["load_pct"] == ld]
            cells.append((f"O {arm}", ld, p, tau, f, mean(float(r["restarts"]) for r in rr)))
    S = load("S")
    for r0 in {(r["arm"], r["kw"]["load_pct"]) for r in S if r["arm"].startswith("SWEEP")}:
        arm, ld = r0
        _, tau, f, p = arm.split(":")
        rr = [r for r in S if r["arm"] == arm and r["kw"]["load_pct"] == ld]
        cells.append((f"S t={tau} f={f}", ld, float(p), float(tau), int(f),
                      mean(float(r["restarts"]) for r in rr)))
    rows, agree = [], 0
    for name, ld, p, tau, f, obs in sorted(cells, key=lambda x: (x[0], x[1])):
        rho = ld / 100
        tk = t_kill(rho, tau, f, p)
        pred = tk < HORIZON
        seen = obs >= 1.0               # at least one restart per run on average
        agree += pred == seen
        rows.append(dict(cell=name, load=ld, p=p, tau=tau, f=f, T_kill=tk,
                         predicted=int(pred), observed_restarts=round(obs, 2),
                         observed=int(seen), agree=int(pred == seen)))
    with open(os.path.join(OUT, "boundary_model.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    n = len(rows)
    miss = [r for r in rows if not r["agree"]]
    print(f"{agree}/{n} cells agree")
    for r in miss:
        print("  disagree:", r)
    # values quoted in the text
    pf90 = p_fail(0.9, 1.0)
    os.makedirs(GEN, exist_ok=True)
    with open(os.path.join(GEN, "r1_model.tex"), "w") as fh:
        fh.write(f"\\newcommand{{\\mAgree}}{{{agree}}}\n\\newcommand{{\\mCells}}{{{n}}}\n")
        fh.write(f"\\newcommand{{\\mPfNinety}}{{{pf90:.2f}}}\n")
        fh.write(f"\\newcommand{{\\mTkFPNinety}}{{{t_kill(0.9,1,1,1):.0f}}}\n")
        fh.write(f"\\newcommand{{\\mTkDPNinety}}{{{t_kill(0.9,1,3,3):.0f}}}\n")
        fh.write(f"\\newcommand{{\\mTkFPEighty}}{{{t_kill(0.8,1,1,1):.0f}}}\n")
    for r in rows:
        print(f"{r['cell']:16s} load {r['load']:>3}  Tkill {r['T_kill']:>10.1f}  pred {r['predicted']}  obs {r['observed_restarts']}")


if __name__ == "__main__":
    main()
