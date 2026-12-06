#!/usr/bin/env python3
"""combine_gen.py -- one table for the generalisation runs: the unmodified
SockShop catalogue (O, P, H, D on kind) and the main service on Amazon EKS
(P, H, D). Reads tb_table_app2.tex and tb_table_eks.tex from results/r3 and
writes results/r3/tb_table_gen.tex. EKS has no O run, so its O cells are '--'.
"""
import os

R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results", "r3")
EOL = r" \\"


def rows(name):
    with open(os.path.join(R, f"tb_table_{name}.tex")) as f:
        return [l.strip() for l in f if l.strip().endswith(r"\\")]


def group(title):
    return r"\multicolumn{8}{@{}l}{\textit{" + title + "}}" + EOL


out = [group("SockShop catalogue, testbed (3 runs per arm)")]
out += rows("app2")
out += [r"\midrule", group("Main service, Amazon EKS (10 runs per arm)")]
for r in rows("eks"):
    arm, rest = r.split("&", 1)
    out.append(f"{arm.strip()} & -- & --&{rest}")
with open(os.path.join(R, "tb_table_gen.tex"), "w") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
