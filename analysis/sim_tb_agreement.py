#!/usr/bin/env python3
"""
sim_tb_agreement.py -- how well the simulator and the Kubernetes testbed
agree on the ablation (report/generated/*_table_ablation.tex).

For every metric column and every arm other than FP, compare the sign of
(arm - FP) in the simulator and on the testbed. Also report the rank
correlation of the four arms per column. Pure Python.
"""
import os
import re
import sys

GEN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "report", "generated")
COLS = ["O succ", "O restarts", "P post", "H detect", "D restarts", "D succ"]


def table(name):
    out = {}
    for line in open(os.path.join(GEN, name)):
        cells = [c.strip() for c in line.strip().rstrip("\\").split("&")]
        if len(cells) < 9:
            continue
        out[cells[0]] = [float(x) for x in cells[3:9]]
    return out


def ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0] * len(v)
    for k, i in enumerate(order):
        r[i] = k
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    return 1 - 6 * sum((x - y) ** 2 for x, y in zip(ra, rb)) / (n * (n * n - 1))


sim, tb = table("sim_table_ablation.tex"), table("tb_table_ablation.tex")
arms = ["FP", "FP+A", "FP+B", "FP+A+B"]
agree = total = 0
rhos = []
for j, col in enumerate(COLS):
    for a in arms[1:]:
        ds, dt = sim[a][j] - sim["FP"][j], tb[a][j] - tb["FP"][j]
        if abs(ds) < 0.5 and abs(dt) < 0.5:
            same = True
        else:
            same = (ds > 0) == (dt > 0)
        agree += same
        total += 1
    rhos.append(spearman([sim[a][j] for a in arms], [tb[a][j] for a in arms]))
print(f"direction agreement {agree}/{total}; mean Spearman {sum(rhos)/len(rhos):.2f}",
      [round(r, 2) for r in rhos])
with open(os.path.join(GEN, "r1_agree.tex"), "w") as fh:
    fh.write(f"\\newcommand{{\\agreeK}}{{{agree}}}\n\\newcommand{{\\agreeN}}{{{total}}}\n")
    fh.write(f"\\newcommand{{\\agreeRho}}{{{sum(rhos)/len(rhos):.2f}}}\n")
