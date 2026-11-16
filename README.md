# When Self-Healing Hurts

**Reproducing signal-based health monitoring for Kubernetes and fixing probe-induced restart cascades**

Cloud Computing Research Project — Group G18, Section A, FAST-NUCES Islamabad.

## Authors

- M. Aashir Sheraz (23i-0025)
- M. Yasir Suhail (23i-0566)

## Overview

Kubernetes restarts containers when liveness probes fail. Under heavy load, a health request can wait behind normal work and time out even though the service is still making progress. Restarting that healthy replica moves its traffic to the survivors, which can trigger a restart cascade.

This project:

1. Reproduces the core results of *Signalling Health for Improved Kubernetes Microservice Availability* on stock Kubernetes.
2. Explains probe-induced restarts using a calibrated simulator and real Kubernetes testbed.
3. Implements progress-based liveness, which distinguishes slow replicas from replicas that have stopped making progress.
4. Implements a cluster-aware restart governor, which avoids restarting many replicas for a shared failure.
5. Evaluates the complete method using sustained overload, load spikes, silent hangs, and dependency stalls.

## Key results

The Kubernetes testbed reproduced the base paper's failure-detection ordering:

| Arm | Queue restart | Start restart |
|---|---:|---:|
| Default probes (DP) | 7.9 s | 38.9 s |
| Fast probes (FP) | 0.1 s | 2.5 s |
| Signal-based monitoring (SKI) | 0.1 s | 2.1 s |

The proposed FP+A+B method:

- avoided false restarts during overload;
- recovered after the load spike instead of remaining in a restart loop;
- prevented restarts during the shared dependency stall;
- retained bounded detection of a silently hung replica.

Raw runs are stored under `results/`. Generated paper tables and figures are stored under `report/generated/` and `report/figures/`.

## Reproduce the results

Run the deterministic simulator:

```bash
python3 sim/run_all.py
```

Run the local real-process check:

```bash
docker build -t g18/tools:latest src/
python3 experiments/local_check.py --docker
```

Run a Kubernetes smoke test before starting the full experiment:

```bash
PROFILE=smoke bash experiments/run_all.sh
```

Run the report testbed and regenerate its tables and figures:

```bash
PROFILE=quick bash experiments/run_all.sh
python3 analysis/analyze_testbed.py
```

Rebuild the paper:

```bash
cd report
latexmk -pdf main.tex
```

Detailed setup and execution instructions are available in [docs/GUIDE.md](docs/GUIDE.md).

## Research paper

The final article source is in [report/main.tex](report/main.tex), with bibliography data in [report/references.bib](report/references.bib).

The paper uses the IEEE two-column conference format, includes the completed simulator and Kubernetes testbed results, and cites 31 DOI-bearing references. The last sentence of the abstract links back to this repository so the experiments can be reproduced.

For Overleaf, upload the complete `report/` directory, select `main.tex` as the main document, use pdfLaTeX, and recompile from scratch.

## Repository layout

```text
src/          Go implementation: SUT, load generator, SKI emulation, governor
manifests/    Kubernetes workloads and experiment deployments
cluster/      Reproducible kind cluster configurations
experiments/  Setup, calibration, workload, fault, and sweep scripts
sim/          Seeded discrete-event simulator
analysis/     Testbed analysis and report generation
results/      Simulator, local-process, and Kubernetes testbed outputs
report/       Final LaTeX paper, generated tables, and figures
docs/         Setup guide, viva notes, and earlier project material
```

## Tests

```bash
cd src
go test ./...
```
