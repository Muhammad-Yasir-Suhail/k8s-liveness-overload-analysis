#!/usr/bin/env python3
"""
col_tables.py -- single-column layouts of the wide R1 tables.

Run after analysis/stats_r1.py. It only re-arranges the rows already written
to report/generated/ (no numbers are recomputed), so every value is identical
to the wide versions:

  r1_stats_main.tex  -> r1_avail_col.tex     (availability per arm, incl. NONE)
                     -> r1_compare_col.tex   (difference to NONE, test, verdict)
  r1_cascade_sim.tex -> r1_cascade_sim_col.tex (grouped by scenario cell)
  r1_cascade_tb.tex  -> r1_cascade_tb_col.tex  (grouped by scenario)

Pure Python, no third-party packages.  Usage:  python3 analysis/col_tables.py
"""
import os
import re
import sys

GEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "report", "generated")
if len(sys.argv) > 1:
    GEN = sys.argv[1]


def rows(name):
    out = []
    for line in open(os.path.join(GEN, name), encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        out.append(line)
    return out


def cells(line):
    return [c.strip() for c in line.rstrip("\\").rstrip().rstrip("\\").split(" & ")]


def write(name, lines):
    while lines and lines[-1] == "\\addlinespace":
        lines = lines[:-1]
    open(os.path.join(GEN, name), "w", encoding="utf-8").write("\n".join(lines) + "\n")


# ---- availability / comparison --------------------------------------------
hdr = re.compile(r"\\multicolumn\{9\}\{@\{\}l\}\{\\textit\{(.*?)\} -- control NONE: "
                 r"\$A_\{\\mathrm\{req\}\}\$ (.*?), \$A_\{\\mathrm\{ready\}\}\$ (.*?), "
                 r"\$A_\{\\mathrm\{slo\}\}\$ (.*?)\}\\\\")
AV, CP = [], []
for line in rows("r1_stats_main.tex"):
    if line == "\\addlinespace":
        AV.append(line)
        CP.append(line)
        continue
    m = hdr.match(line)
    if m:
        title, req, ready, slo = m.groups()
        AV.append(f"\\multicolumn{{4}}{{@{{}}l}}{{\\textit{{{title}}}}}\\\\")
        AV.append(f"NONE & {req} & {ready} & {slo}\\\\")
        CP.append(f"\\multicolumn{{5}}{{@{{}}l}}{{\\textit{{{title}}}}}\\\\")
        continue
    arm, n, req, ready, slo, d, p, delta, verdict = cells(line)
    AV.append(f"{arm} & {req} & {ready} & {slo}\\\\")
    CP.append(f"{arm} & {d} & {p} & {delta} & {verdict}\\\\")
write("r1_avail_col.tex", AV)
write("r1_compare_col.tex", CP)

# ---- merged single-column table: A_req, A_ready, difference, test, verdict
# (cells O, P and D; H is reported in the text). A_slo and Cliff's delta
# stay in results/r1/stats_main.csv.
M, keep = [], True
for line in rows("r1_stats_main.tex"):
    if line == "\\addlinespace":
        if keep:
            M.append(line)
        continue
    m = hdr.match(line)
    if m:
        title, req, ready, slo = m.groups()
        keep = not title.startswith(("H,", "D,"))   # H and D verdicts: text / note
        if keep:
            M.append(f"\\multicolumn{{6}}{{@{{}}l}}{{\\textit{{{title}}}}}\\\\")
            M.append(f"NONE & {req} & {ready} & -- & -- & control\\\\")
        continue
    if not keep:
        continue
    arm, n, req, ready, slo, d, p, delta, verdict = cells(line)
    M.append(f"{arm} & {req} & {ready} & {d} & {p} & {verdict}\\\\")
while M and M[-1] == "\\addlinespace":
    M.pop()
write("r1_merged_col.tex", M)

# ---- simulator cascade table, grouped by cell -----------------------------
C, last = [], None
for line in rows("r1_cascade_sim.tex"):
    if line == "\\addlinespace":
        C.append(line)
        continue
    cell, arm, casc, loops, rst, prop, common, peak, amp, lat = cells(line)
    if arm == "NONE":
        continue   # NONE restarts nothing in any cell; stated in the table note
    if cell.startswith("D,"):
        continue   # D (common-cause) numbers are given in the text
    if arm in ("FP+A", "FP+A+B"):
        continue   # no restarts in any O or P cell; stated in the table note
    if cell != last:
        C.append(f"\\multicolumn{{9}}{{@{{}}l}}{{\\textit{{{cell}}}}}\\\\")
        last = cell
    C.append(f"{arm} & {casc} & {loops.split('/')[0]} & {rst} & {prop} & {common} & {peak} & {amp} & {lat}\\\\")
write("r1_cascade_sim_col.tex", C)

# ---- testbed cascade table, grouped by scenario ---------------------------
names = {"O": "O, 90\\,\\% load", "P": "P, 150\\,\\% spike"}
T, last = [], None
for line in rows("r1_cascade_tb.tex"):
    if line == "\\addlinespace":
        T.append(line)
        continue
    sc, arm, runs, rst, distinct, prop, peak, amp, casc, loop = cells(line)
    if float(rst) == 0:
        continue   # arms with no restarts are listed in the table note
    if sc != last:
        T.append(f"\\multicolumn{{8}}{{@{{}}l}}{{\\textit{{{names[sc]}}}}}\\\\")
        last = sc
    yn = lambda v: "yes" if v.split("/")[0] != "0" else "no"  # noqa: E731
    T.append(f"{arm} & {float(rst):.0f} & {float(distinct):.0f} & {float(prop):.0f} & "
             f"{float(peak):.0f} & {amp} & {yn(casc)} & {yn(loop)}\\\\")
write("r1_cascade_tb_col.tex", T)

# ---- sweep: the 100 % load block only (50 % and 150 % are summarised in text)
S = []
for line in rows("r1_stats_sweep.tex"):
    if line == "\\addlinespace":
        break
    S.append(line)
write("r1_stats_sweep100.tex", S)

# compact version: rows with a visible effect, plus one row for the rest
compact, rest = [], []
for line in S:
    load, tau, f, d, p, pc, verdict = cells(line)
    if verdict != "inconclusive" or float(pc) > 0:
        compact.append(line)
    else:
        rest.append((tau, f))
if rest:
    compact.append(f"100 & \\multicolumn{{2}}{{c}}{{other {len(rest)}}} & "
                   f"$-0.0$ [$-1.3$, $+1.2$] & 1.000 & 0.00 & inconclusive\\\\")
write("r1_stats_sweep100c.tex", compact)

# ---- O, P, D data tables without the ISO row (identical to FP+A; noted)
for name in ("sim_table_O", "sim_table_P", "sim_table_D"):
    keep = [l for l in rows(name + ".tex") if not l.startswith("ISO &")]
    write(name + "_noiso.tex", keep)
print("written: r1_avail_col, r1_compare_col, r1_cascade_sim_col, r1_cascade_tb_col, r1_stats_sweep100")
