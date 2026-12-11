# One-Page Summary for Co-Authors & Supervisors (Step 0.1)

**To:** Dr. Basharat Hussain, Dr. Muhammad Islam  
**From:** Aashir Sheraz, Muhammad Yasir Suhail  
**Date:** 2026-12-06  
**Subject:** Journal Revision Plan — *When Self-Healing Hurts: Liveness-Probe Restart Cascades in Kubernetes and a Cluster-Aware Restart Guard*

## 1. Target Journal
- **Primary targets:** *Journal of Systems and Software (JSS)* or *Future Generation Computer Systems (FGCS)* (Elsevier; both have no APC for subscription/green-OA).
- **Backup targets:** *Journal of Cloud Computing* (Springer Nature, OA with fee — check university agreement) or *Software: Practice and Experience (SPE)* if Framing B is triggered.

## 2. Scope of New Experiments
We keep all valid existing results (simulator, Roberts et al. reproduction, EKS P/H/D for NONE/FP/FP+A/FP+B/FP+A+B, SockShop catalogue, throttling data) and add only the experiments reviewers will ask for (~340 EKS runs ≈ 38 hours unattended; ~50 laptop `kind` runs ≈ 8 hours):
1. **Realistic probe baselines:** `KDEF` (Kubernetes defaults: period 10s, timeout 1s, threshold 3), `PROD` (10s/3s/3 + startupProbe), and `TUNED` (5s/5s/3) across O (90%, 100%), P (spike), H (hang), and D (stall) on Amazon EKS.
2. **Partial-slowdown scenario (X):** 4 fast replicas (200m CPU) + 2 slow replicas (100m CPU) at 80% load to isolate when Component A (progress-based liveness) is required beyond Component B (restart governor).
3. **Fixed TeaStore (`kind`):** Uniform startupProbe (period 5s, threshold 36) + `KDEF` arm.
4. **Optional scale check:** 12 replicas across 4 EKS nodes (subject to 16-vCPU quota approval).

## 3. Expected AWS Cost & Budget Controls
- **Estimated cost:** USD 15–40 (EKS control plane + two `m7i-flex.large` nodes for ~40 hours + storage).
- **Safeguards:** Monthly AWS Billing budget alerts at **USD 30** and **USD 50**; cluster deleted immediately after every session (`eksctl delete cluster`).
- **Action needed:** Confirm who covers the AWS billing (~USD 15–40).

## 4. Authorship & Corresponding Author Agreement
Please confirm and approve before Phase 2 runs begin:
- **Author order:** [Confirm order: Aashir Sheraz, Muhammad Yasir Suhail, Dr. Basharat Hussain, Dr. Muhammad Islam]
- **Corresponding author:** [Confirm corresponding author]
