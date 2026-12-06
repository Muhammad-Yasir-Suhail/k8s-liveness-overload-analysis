# Pre-Registration: When Self-Healing Hurts (Journal Revision)

**Date:** 2026-12-06  
**Authors:** Aashir Sheraz, Muhammad Yasir Suhail, Dr. Basharat Hussain, Dr. Muhammad Islam  
**Status:** Locked prior to Phase 2 experimental runs (`prereg-2026-12`)

## 1. Hypotheses

- **H1:** With the Kubernetes-default liveness probe (`KDEF`: `periodSeconds=10`, `timeoutSeconds=1`, `failureThreshold=3`, `initialDelaySeconds=5`), request-level availability (`A_req`) at 100% offered load on Amazon EKS is worse than `NONE` (no liveness probe) by more than 1 percentage point.
- **H2:** `FP+A+B` (fast probe with progress-based liveness and cluster-aware restart governor) is equivalent to `NONE` (within ±1 percentage point) in scenarios **O** (overload), **P** (spike), and **D** (shared dependency stall).
- **H3:** In the partial-slowdown scenario (**X**, 2 of 6 replicas CPU-throttled to 100m vs. 200m CPU), `FP+B` restarts the slow replicas and `FP+A+B` does not.
- **H4:** The tuned probe (`TUNED`: `periodSeconds=5`, `timeoutSeconds=5`, `failureThreshold=3`, `initialDelaySeconds=5`) detects a hang (**H**) more slowly than `FP+A+B`.

## 2. Primary Outcome

- **`A_req`**: Request-level availability (fraction of requests succeeding within the 2 s client deadline), measured per run.
- Secondary outcomes: `A_ready` (readiness availability), `A_slo` (SLO compliance), hang detection time, false restarts per run, cascade/loop probabilities, and cgroup CPU throttling share.

## 3. Exclusion Rules (Fixed Before Data Collection)

1. A run is **invalid** only if:
   - the load generator crashed,
   - a pod failed to schedule, or
   - the run lasted less than 95% of its planned duration.
2. **EKS has no overload filter.** Every valid run counts.
3. **TeaStore:** A repetition is valid only if `NONE` served at least 90% of requests in the 60 s warm-up window before the measured phase.
4. Invalid runs are rerun at the end of the same session and reported in a dedicated table in the artifact.

## 4. Sample Sizes

- **EKS:** 10 runs per cell (Batch 7 scale check: 5 runs per cell).
- **TeaStore (`kind`):** 5 runs per cell.
- **Simulator:** 30 seeds per cell.

## 5. Statistical Analysis Plan

- Bootstrap 95% confidence intervals (CIs) for mean `A_req` and difference from `NONE`.
- Two-sided Mann–Whitney U test against `NONE` with Holm–Bonferroni correction per cell.
- Effect size via Cliff's $\delta$.
- Equivalence to `NONE` evaluated using the ±1 percentage point equivalence rule (two one-sided bounds within $[-1, +1]$ pp).
- Wilson score 95% intervals for cascade and restart-loop probabilities.
