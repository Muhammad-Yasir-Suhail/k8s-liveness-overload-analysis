# Related Work & Table I Update (Step 4.2)

## Verified Prior Work & One-Sentence Differentiations

1. **Envoy Panic Threshold** (Envoy Proxy Documentation — Load Balancing, `healthy_panic_threshold`, default 50%):
   - *What it does:* When fewer than 50% (configurable) of upstream hosts in a cluster are healthy, Envoy enters panic mode and ignores health-check status, routing traffic to all hosts regardless of health.
   - *Difference:* Envoy's panic threshold guards **traffic routing** and never restarts containers, whereas our cluster-aware restart governor guards **kubelet container restarts**.

2. **AWS Builders' Library — "Implementing health checks"** (David Yanacek, Amazon Web Services):
   - *What it does:* Provides practitioner guidance on fail-open health checks (resuming traffic when all targets fail) and warns that deep/dependency checks cause cascading failures.
   - *Difference:* It offers qualitative practitioner guidance without controlled measurement, whereas we measure restart cascades quantitatively against a no-probe (`NONE`) control on EKS and in simulation.

3. **Kubernetes Node Lifecycle Controller — Unhealthy-Zone Eviction Rate Limiting** (`kube-controller-manager`: `--unhealthy-zone-threshold` = 0.55, `--node-eviction-rate` = 0.1/s, `--secondary-node-eviction-rate` = 0.01/s, `--large-cluster-size-threshold` = 50):
   - *What it does:* Slows or halts pod eviction (to 0.01 nodes/s in large clusters, or 0 in small clusters or when all zones are unhealthy) when >55% of nodes in a zone become unhealthy.
   - *Difference:* It applies the same correlated-failure principle at the **node/zone eviction** level, whereas nothing comparable exists in Kubernetes for **container liveness restarts**.

4. **Kubernetes CrashLoopBackOff Tuning KEPs** (KEP-4603 *Tune CrashLoopBackOff* and KEP-5593 *Configure max CrashLoopBackOff delay*, `maxContainerRestartPeriod` in `KubeletConfiguration`):
   - *What it does:* Proposes tuning or capping the kubelet's exponential `CrashLoopBackOff` restart delay (historically 10s–300s).
   - *Difference:* These KEPs show that restart back-off timing is an active, open design question; our spike (`P`) results demonstrate why back-off timing directly governs recovery vs. lasting outage.

5. **Practitioner Incident Collections** (Kubernetes Failure Stories `k8s.af`, public postmortems, `kubernetes/kubernetes` issues #66230, #16607, #57187):
   - *What it does:* Documents production postmortems and operator bug reports where liveness probes caused cascading restarts under overload or dependency stalls.
   - *Difference:* These are qualitative anecdotes and issue reports; we provide controlled, reproducible measurements and a systematic incident coding (Step 4.3).

6. **Overload Control — Breakwater** (Cho et al., *Overload Control for μs-scale RPCs with Breakwater*, OSDI 2020):
   - *What it does:* Uses server-driven credit-based admission control and active queue management to keep tail latency bounded under overload.
   - *Difference:* Admission control removes the overload trigger upstream and is complementary to restart guarding when overload or partial slowdowns still occur.

## Updated Table I Specification
Add rows for **Envoy panic threshold**, **AWS Builders' Library (fail-open)**, and **K8s node lifecycle controller**, and add column **"Acts on container restarts"** where **only our work (CRG / FP+A+B)** is **"Yes"** (all others **"No"**).

## Padding Citations to Remove in Phase 5
Remove generic cloud/microservices survey citations that do not support a specific claim: Armbrust, Buyya, Zhang, Xavier, Balalaie, Taibi, Jamshidi, Aderaldo, and similar filler references. Target **35–45 references**, all directly cited for specific claims.
