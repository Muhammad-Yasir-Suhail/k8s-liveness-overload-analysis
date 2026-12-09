#!/usr/bin/env python3
"""
Step 4.1: Verify Proposition 1 against simulator data.
With N = 6, beta = 0.25 -> b = 1, threshold = (N - b) / N = 5/6 (~83.3% load).
Run FP+B (arm='B') at 70% and 80% load (below 83.3%) for 30 seeds and verify
that restarts = 0 (zero propagated restarts).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sim"))
from probesim import simulate, sut_cfg  # noqa: E402


def main():
    for load_pct in (70, 80, 90, 100):
        restarts = []
        avail = []
        for s in range(1, 31):
            r = simulate(sut_cfg("O", "B", load_pct=load_pct, seed=s))
            restarts.append(r["restarts"])
            avail.append(r["success_rate"] * 100.0)
        print(
            f"FP+B load={load_pct:3d}% (30 seeds): "
            f"mean_restarts={sum(restarts)/len(restarts):.2f}, "
            f"max_restarts={max(restarts)}, "
            f"mean_A_req={sum(avail)/len(avail):.1f}%"
        )


if __name__ == "__main__":
    main()
