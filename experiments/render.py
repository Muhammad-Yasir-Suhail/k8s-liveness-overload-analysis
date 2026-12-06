#!/usr/bin/env python3
"""render.py TEMPLATE  -> prints TEMPLATE with ${VARS} replaced from the environment.
Fails loudly if a variable is missing, so a typo never produces a broken run.

Two optional switches, used only on the multi-node EKS cluster (revision R3);
when they are unset the output is the plain substitution:
  TOOLS_IMAGE_OVERRIDE  replaces image g18/tools:latest (e.g. an ECR URI)
  NODE_SPLIT=1          pods of the service under test (app in SUT_APPS,
                        default "sut") get nodeSelector role=sut, every
                        other pod gets role=aux, so the load generator,
                        dependency and governor never share a node with it."""
import os, sys, string
tpl = string.Template(open(sys.argv[1]).read())
try:
    text = tpl.substitute(os.environ)
except KeyError as e:
    sys.exit(f"render.py: variable {e} is not set (template {sys.argv[1]})")

img = os.environ.get("TOOLS_IMAGE_OVERRIDE", "")
split = os.environ.get("NODE_SPLIT", "") == "1"
if not img and not split:
    sys.stdout.write(text)
    sys.exit(0)

import yaml  # noqa: E402
sut_apps = set(os.environ.get("SUT_APPS", "sut").split())
docs = [d for d in yaml.safe_load_all(text) if d]
for d in docs:
    kind = d.get("kind")
    if kind == "Pod":
        podspec, labels = d["spec"], d.get("metadata", {}).get("labels", {})
    elif kind in ("Deployment", "DaemonSet", "StatefulSet"):
        podspec = d["spec"]["template"]["spec"]
        labels = d["spec"]["template"].get("metadata", {}).get("labels", {})
    else:
        continue
    if img:
        for c in podspec.get("containers", []) + podspec.get("initContainers", []):
            if c.get("image") == "g18/tools:latest":
                c["image"] = img
                c["imagePullPolicy"] = "IfNotPresent"
    if split and kind != "DaemonSet":
        podspec["nodeSelector"] = {"role": "sut" if labels.get("app") in sut_apps else "aux"}
sys.stdout.write(yaml.safe_dump_all(docs, sort_keys=False))
