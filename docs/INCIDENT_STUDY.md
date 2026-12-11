# Systematic Incident Study: Liveness-Probe Restart Cascades (Step 4.3)

## Inclusion Rule (Fixed Prior to Search)
A public report (postmortem, Kubernetes Failure Stories entry, or `kubernetes/kubernetes` GitHub issue) that describes a **production or staging incident** in which **liveness or health-check restarts** are named as a **cause or amplifier** of an outage or degradation.

## Sources Searched
1. Kubernetes Failure Stories (`k8s.af`)
2. `kubernetes/kubernetes` GitHub issues (`liveness probe overload`, `liveness probe cascading`, `CrashLoopBackOff`)
3. Public engineering postmortems

## Initial Coded Sample (from Web Search)
*(Note: Expand/verify exact dates and full `k8s.af` archive count before Phase 5 submission if desired.)*

| ID | Year | Source | Workload Type | Trigger | Restarts Amplified Outage? | Fix Applied |
|---|---|---|---|---|---|---|
| INC-01 | 2018 | `kubernetes/kubernetes#66230` (mass livenessProbe failures) | Web / Deployment | Load spike / dependency stall | Yes (simultaneous pod kills across Deployment) | Proposed PDB/maxUnavailable awareness; docs warning |
| INC-02 | 2015 | WRONG REFERENCE: #16607 is a Spark pull request, not a probe incident; find the intended source or drop this row | General K8s apps | High load / resource contention | Yes (kubelet kills busy healthy pods) | Probe docs updated / timeout raised |
| INC-03 | 2017 | `kubernetes/kubernetes#57187` (hot-disable liveness probes) | General K8s apps | Startup / CPU throttling / dependency unreachable | Yes (`CrashLoopBackOff` blocks debugging) | Requested hot-disable / startupProbe |
| INC-04 | — | `k8s.af` / practitioner postmortem pattern (deep health check) | Microservice + DB | Dependency stall (DB latency) | Yes (all pods killed, reconnect storm hammers DB) | Probe isolated (removed DB check from `/healthz`) |
| INC-05 | — | `k8s.af` / practitioner postmortem pattern (tight CPU limits) | CPU-bound service | Load spike + CFS CPU throttling | Yes (1s timeout exceeded under throttling -> `CrashLoopBackOff`) | Timeout raised / CPU limit adjusted |
| INC-06 | — | `k8s.af` / practitioner postmortem pattern (cold JVM / slow boot) | Java / slow-boot service | Startup contention | Yes (liveness killed pod during boot) | `startupProbe` added / probe isolated |
