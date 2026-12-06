#!/usr/bin/env python3
"""cgsnap.py NS SELECTOR OUT.json LABEL
Appends one snapshot of the POD-level cgroup cpu.stat (and cpu.max) of every
pod behind SELECTOR to OUT.json (a JSON list). Needs the cgreader DaemonSet
(manifests/cgreader.yaml); without it the script does nothing and exits 0,
so it never breaks a run. Pure standard library + kubectl."""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ns, sel, out, label = sys.argv[1:5]


def kc(*a, timeout=15):
    r = subprocess.run(["kubectl", *a], capture_output=True, text=True, timeout=timeout)
    return r.stdout


try:
    readers = json.loads(kc("-n", "g18-sys", "get", "pod", "-l", "app=cgreader", "-o", "json"))["items"]
    pods = json.loads(kc("-n", ns, "get", "pod", "-l", sel, "-o", "json"))["items"]
except Exception:
    sys.exit(0)
by_node = {p["spec"].get("nodeName"): p["metadata"]["name"] for p in readers
           if p.get("status", {}).get("phase") == "Running"}
if not by_node:
    sys.exit(0)

SCRIPT = ('d=$(find /host-cg -maxdepth 6 -type d \\( -name "*pod{u}*" -o -name "*pod{uu}*" \\) '
          '2>/dev/null | head -1); [ -n "$d" ] && {{ echo "path $d"; cat "$d/cpu.stat"; '
          'echo "cpumax $(cat $d/cpu.max 2>/dev/null)"; }}')


def one(p):
    uid = p["metadata"]["uid"]
    rd = by_node.get(p["spec"].get("nodeName"))
    if not rd:
        return p["metadata"]["name"], None
    try:
        txt = kc("-n", "g18-sys", "exec", rd, "--", "sh", "-c",
                 SCRIPT.format(u=uid.replace("-", "_"), uu=uid))
    except Exception:
        return p["metadata"]["name"], None
    d = {}
    for line in txt.splitlines():
        k, _, v = line.partition(" ")
        if k == "path" or k == "cpumax":
            d[k] = v.strip()
        elif v.strip().isdigit():
            d[k] = int(v)
    return p["metadata"]["name"], (d or None)


t = time.time()
with ThreadPoolExecutor(8) as ex:
    res = dict(ex.map(one, pods))
snaps = []
if os.path.exists(out):
    try:
        snaps = json.load(open(out))
    except Exception:
        snaps = []
snaps.append({"label": label, "t_unix": t, "pods": res})
json.dump(snaps, open(out, "w"), indent=1)
