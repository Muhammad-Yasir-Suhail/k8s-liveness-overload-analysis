# Response to the reviewer (Round 1, Major Revision)

**Manuscript:** When Self-Healing Hurts: Liveness-Probe Restart Cascades in Kubernetes and a Cluster-Aware Restart Guard

We thank the reviewer for a careful and constructive report. Every comment is answered below in the reviewer's order. For each one we say what we changed and where it now appears in the revised manuscript. We also say plainly what we could not do.

Section, table and figure numbers refer to the revised PDF. Every number in the paper is generated from the raw run data by the analysis scripts in the artifact; none is typed by hand.

## Summary of the main changes

1. **New main evidence.** The main evidence now comes from a pre-registered study on a two-node Amazon EKS cluster, with ten runs per arm in every cell. The laptop testbed no longer carries it.
   - It covers six scenarios: sustained load at 100 % and 90 %, load spike, silent hang, dependency stall, and partial slowdown.
   - It covers eight arms: no probe, the fast probe, the Kubernetes defaults, a production-style probe, a tuned probe, and our A, B and A+B.
   - The pre-registration fixed the arms, scenarios, primary outcome, verdict rule, tests and run counts before the runs. Every verdict (worse / equivalent / inconclusive / better) comes from the 95 % bootstrap interval of the difference to no probe, with Holm-corrected Mann–Whitney tests and Cliff's δ.
   - All results are in Table III.
2. **Reframed paper.** The paper is now framed around what the data show:
   - fast probes cause restart cascades;
   - the Kubernetes defaults avoid them only because they detect hangs slowly;
   - the proposed guard gives both properties.
   One of our own pre-registered hypotheses was not supported: that the Kubernetes defaults are worse than no probe on EKS. We report this as such.
3. **New simulator experiments** on the governor:
   - scale, from 6 to 96 replicas;
   - parameter sensitivity, including several replicas really hanging at once.
   These are in Table V and Sec. VI-I.
4. **New measurements:**
   - a second, separately calibrated TeaStore replication session;
   - a sidecar overhead benchmark;
   - a test of the queueing model against EKS.
5. **New subsections on limitations:**
   - where progress tracking fits (Sec. VII-C);
   - deployment configurations not tested (Sec. VII-D);
   - deviations from the pre-registration (Sec. VIII).

---

## Major comments

### Major 1: Limited number of testbed repetitions; increase them or qualify the conclusions

**Response.** We did both.

**What we changed:**
- **More repetitions, on a better platform.** Every conclusion about a real cluster now rests on Amazon EKS with **ten runs per arm and cell**, analysed as pre-registered (Sec. V-B, V-E, Table III).
  - EKS has 11 cells across 8 arms: Load 100 %, Load 90 %, Spike, Hang, Stall and Slow, plus the follow-up batches.
  - EKS also removes the laptop's shared-host confound: client and server run on different machines.
- **Proper statistics.** Each EKS cell reports:
  - the difference to no probe, with its 95 % bootstrap CI;
  - a verdict from a rule fixed in advance, with ±1 point as the equivalence margin;
  - Holm-corrected Mann–Whitney p-values and Cliff's δ;
  - Wilson intervals for the probability of a cascade or a restart loop.
- **Qualified laptop results.** The laptop testbed is now described as the platform on which the method was developed, plus the SockShop-catalogue check. Its 3–10-run cells are reported only descriptively, with no tests (Sec. V-E, Sec. VIII "Host speed and few testbed repetitions").
- **Honest about interval width.** Even with ten runs, several cells are *inconclusive* rather than equivalent: KDEF, PROD and TUNED at 100 % load. We say so in the text (Sec. VI-B) and in Threats (Sec. VIII).

**Key numbers (EKS, Table III):**

| Cell | Result |
|---|---|
| Load 100 %, fast probe | 68.0 % against 98.2 % with no probe. Δ = −30.2 points, 95 % CI [−46.0, −14.7], p_Holm = 0.018. Restart loop in 9 of 10 runs. |
| Spike, fast probe | 8.5 % after the spike against 99.6 %. Loop in 10 of 10 runs. |
| Load 90 % | Every arm at 100.0 %. |

### Major 2: TeaStore: wide confidence intervals and few valid repetitions; more validation or more conservative conclusions

**Response.** We added validation, and we made the conclusions considerably more conservative.

**What we changed:**
- **Pre-registered validity rule** (Sec. VI-J):
  - Every TeaStore run first warms up the JVMs at 25, 50 and 75 % of capacity for 90 s each.
  - A repetition is valid only if the no-probe control served ≥ 90 % in the last warm-up step.
  - The first five valid repetitions per cell are analysed. One repetition was dropped, because a background program loaded the host; this is logged in the artifact.
- **Replication session.** We ran a second, independent TeaStore session with its own calibration, the same arms and the same rule (Table VI, lower block).
  - We tried to top up the first session, but its pre-planned drift check stopped the top-up: the host's TeaStore capacity had moved by 25 %.
  - So the new runs are reported as a replication beside the pre-registered session, not pooled with it.
  - The replication is complete: 5 valid repetitions per cell (repetitions 1, 3, 6, 7, 8 under load and 1, 6, 7, 8, 9 after the spike). Repetitions 2–5 failed the warm-up rule because the host was under heavy load from another application, and one more repetition run under that load was stopped and set aside. All of this is logged in `results/r3/LOG.md`, and the set-aside runs are kept in `results/r3/batch6b_discarded`.
  - Results (Table VI, lower block), as availability % with 95 % CIs, under load / after the spike:

    | Arm | Session 1 | Session 2 (replication) |
    |---|---|---|
    | NONE | 98.6 / 99.9 | 99.9 / 100.0 |
    | FP | 0.0 / 0.0 | 0.0 / 0.0 |
    | KDEF | 95.7 / 99.0 | 75.6 [38, 95] / 78.2 [38, 100] |
    | FP+A | 19.1 / 0.0 | 0.0 / 0.0 |
    | FP+A+B | 96.3 / 87.5 | 89.9 [87, 93] / 95.5 [90, 99] |

  - The replication confirms that FP and FP+A fail completely on a Java service with a slow start. FP+A+B never loops, but it is significantly worse than NONE by 4–10 points; the Kubernetes default (KDEF) entered restart loops in some runs. The paper states these limits in Sec. VI-J, the abstract and the conclusion: the guard was not shown to match running without a probe on TeaStore.
- **Conservative conclusions** (Sec. VI-J, abstract, conclusion, Sec. VIII). We now state only what TeaStore shows with confidence:
  - the fast probe and the progress check alone fail completely on a Java service with a slow start: 0.0 % and 19.1 % under steady load;
  - the governor breaks that restart loop.
  We state explicitly that TeaStore **does not** show our method to be equivalent to running without a probe:
  - steady load: A+B 96.3 % against 98.6 %, Δ CI [−4.3, −0.1];
  - after the spike: 87.5 % against 99.9 %, CI of A+B from 75 to 99 %.
  This limitation now appears in the abstract.
- **Older runs demoted.** The older TeaStore hang and stall runs, made before the warm-up rule with 2–3 valid repetitions, are no longer used for conclusions. They are mentioned as inconclusive and kept in the artifact.

### Major 3: Scalability of the governor beyond 6 replicas

**Response.** We added a scale experiment, and we state clearly that it was run in the simulator only.

**What we changed:**
- **New Sec. VI-I and Table V (top):** the governor at N = 6, 12, 24, 48 and 96 replicas, 30 seeds per cell.
  - The restart budget is b = ⌊βN⌋.
  - In the Hang scenario, one replica in six hangs at once, so larger deployments also have more hung replicas.

| N | Load 100 %: NONE / FP / FP+B / FP+A+B | Spike, after: FP / FP+A+B | Stall: FP+A+B | Hang detection: KDEF / FP+A+B |
|---|---|---|---|---|
| 6 | 90.4 / 14.4 / 69.1 / 90.4 | 4.9 / 99.4 | 92.1 | 25.9 s / 5.3 s |
| 24 | 90.8 / 12.9 / 61.4 / 90.8 | 3.9 / 99.5 | 92.1 | 28.4 s / 5.5 s |
| 96 | 91.1 / 12.7 / 64.1 / 91.1 | 3.7 / 99.5 | 92.2 | 30.4 s / 5.4 s |

- **Findings:**
  - FP+A+B matches no probe at every size and keeps its spike and stall results.
  - It restarts every hung replica after about 5.4 s at every size.
  - FP+B alone gets slightly worse beyond six replicas. The text explains why with the capacity bound of Proposition 1, which falls from 83 % to 75 % of capacity when β = 0.25 allows a quarter of the replicas out at once.
  - Cost per tick is linear in N: N checks per second, and a sort of at most N suspects.
- **What we could not do.** We could not test the governor on a large real cluster. The AWS account is limited to 5 vCPUs, which allows only the two-node EKS cluster used here. This is stated in Sec. V-B, Sec. VII-D and the conclusion.

### Major 4: Sensitivity and justification of θ, β and T_hold, especially under legitimate simultaneous failures

**Response.** We added a sensitivity study that varies one parameter at a time. It includes the case the reviewer raises: 1, 2, 3 or all 6 replicas *really* hanging at once (Table V, bottom; Sec. VI-I).

**Justification of the defaults** (Sec. IV, VI-I):
- θ = 0.5 means "a majority of replicas failing together is treated as a common cause".
- β = 0.25 keeps at least three quarters of the replicas serving. Proposition 1 turns this into a capacity bound.
- T_hold = 60 s covers dependency stalls of the length we inject (20 s), with margin.

**Results:**
- θ and β between 0.34 and 0.67 change no overload, spike or stall result.
- Turning the correlation rule off (θ > 1) costs 1.3 points in the stall and adds 7 restarts per run.

**Simultaneous real hangs.** The study exposes the real cost of the rule, and we now report it rather than hide it:

| Replicas hung at once | Time to restart the last hung replica |
|---|---|
| 1 | 5.3 s |
| 2 | 7.4 s (the rule does not apply, since 2/6 < θ) |
| 3 | 67.4 s (the governor holds for T_hold) |
| 6 | the default governor restarts only about two replicas within three minutes, because each recovered replica leaves a correlated group behind and starts a new hold |

- A shorter hold shortens the delay proportionally: 23.9 s for three replicas with T_hold = 15 s. The price is letting more restarts through during long stalls.
- **New extension (simulator only):** release the hold once a replica restarted in the same episode stays healthy for 10 s. With it, all six hung replicas are restarted after about 85 s, and no other result in Table V changes.
  - It is labelled as simulator-only everywhere, because it was not part of the EKS runs.
- The limitation appears in Sec. VII-C, Sec. VI-I and the conclusion.

### Major 5: Limits of progress tracking for asynchronous, background and other execution patterns

**Response.** We added a dedicated subsection, **Sec. VII-C, "Where progress tracking fits, and where it does not"**, covering each pattern:
- **Asynchronous consumers:** wrap one message in Begin/End and count acknowledgements.
- **Background tasks:** A does not see a hung background loop while requests still complete. Such loops need their own heartbeat or tracker.
- **Long requests and streams:** W must exceed the longest normal gap between completions. For streams, a forwarded message rather than a closed request should count as progress.
- **Idle replicas with stuck work:** detection needs one request to arrive, then takes W.

The subsection also covers:
- the runtime requirement of the in-process version (GOMAXPROCS above the pool size);
- the two failure modes of the sidecar version: far above capacity, and a cold JVM. In both, only B prevents a restart loop.
- the T_hold delay of B for simultaneous real hangs (see Major 4).

The partial-slowdown scenario (new, Sec. VI-G) shows one more boundary:
- A correctly does not call a slow-but-progressing replica dead.
- The remedy for a slow replica is to send it less traffic, through outlier ejection or a readiness signal. Neither the kubelet nor our method does that.
- On EKS, FP+B, which restarts the slow replicas, actually served more (80.8 % against 68.8 %), because restarting acts as a crude ejection. We report this honestly.

### Major 6: Justification and validation of the queueing model beyond the simulator

**Response.** We validated the model on EKS and replaced its approximate tail with the exact one as a check (Sec. VI-B, VI-N).

**What we changed:**
- **EKS validation.**
  - We set the model to the EKS capacity of 22.5 req/s per replica, without refitting.
  - It predicts whether each probe restarts healthy containers in **7 of 8 EKS cells**: four probes at two loads.
  - The one miss is FP at 90 % load. The model predicts a first false restart after about 16 s, and EKS shows 0.2 restarts per run.
  - We explain the miss: the model inherits the simulator's exponential service times and treats capacity as exact, so it is pessimistic near the knee.
- **Exact tail.** We replaced the single-server geometric tail with the exact multi-server Erlang-C tail. No prediction changes: 7 of 8 EKS cells, and 42 of 45 simulator cells, the same as before. The "left for future work" sentence has been removed.
- **Assumptions stated** (Sec. VI-N): Poisson arrivals, FIFO service shared with the probe, a fixed service rate, and no restarts before the first false one. The model locates the boundary; it does not model the cascade that follows.
- **Simulator versus cluster.** The simulator itself is now explicitly an upper bound on harm:
  - KDEF loses 10 points at 100 % load in the simulator and none on EKS (Sec. VI-B, Sec. VIII).
  - All conclusions about real clusters are drawn from EKS only.

### Major 7: Reconcile 58.9 % vs 68.0 % for 90 % sustained-load FP

**Response.** The two numbers come from two different versions of the simulator table, not from two different results.

**What happened:**
- **58.9 %** came from an obsolete generated table (`generated/sim_table_O_noiso.tex`). It was produced early in the project with 10 seeds per cell and is no longer included anywhere in the paper.
- **68.0 %** is the current 30-seed result. It is the value in the ablation table (Table IV) and in every other place in the paper.

**What we changed:**
- Every simulator number in the paper is now read from the current 30-seed output.
- The stale file is no longer included.
- The abstract no longer quotes simulator numbers at all; it uses EKS numbers.
- By coincidence, FP at 100 % load on EKS also serves 68.0 %. The text always names the platform and load next to each number, so the two cannot be confused.

---

## Minor comments

### Minor 1: Instrumentation and sidecar overhead

**Response.** We measured it (Sec. IV, "Overhead"). One replica of the main service, capped at 0.2 CPU, received the same Poisson load directly and through the sidecar: three runs of 120 s at each of two rates.

| Measure | Result |
|---|---|
| Sidecar CPU | 0.75 ms and 0.69 ms per request (the service itself used about 6.9 ms) |
| Median latency added | 0.11 ms and 0.13 ms |
| Failed requests | none on either path |

The 99th percentile was lower through the sidecar, which we attribute to tail noise.

The in-process version of A costs two atomic counters per request. The governor used the CPU and memory reported in Sec. IV per run.

### Minor 2: Trade-off between faster hang detection and false restarts

**Response.** This trade-off is now the central result of the paper.
- **New Fig. 6** plots it directly on EKS:
  - horizontal: time to restart a silently hung replica;
  - vertical: false restarts per run at 100 % load and in the spike.
- **New Sec. VI-E** discusses it with numbers:
  - FP detects in 3.5 s but restarts 22.8 and 30.4 containers per run;
  - TUNED detects in 19.7 s, KDEF in 27.2 s and PROD in 30.5 s;
  - FP+A+B detects in 8.7 s [8.1, 9.2], about W plus one governor tick and three times sooner than KDEF. It makes one restart per run (the hung replica) and serves 99.6 % against 97.8 % for its control (better).
  - In the dependency stall, FP+A+B makes no restarts and is equivalent to no probe (92.3 % vs 92.3 %, Δ 0.0 [−0.1, 0.2]).
  - So on EKS FP+A+B combines FP's fast detection with the safety of the slow defaults: no false restarts under load, after the spike or in the stall.
- **Discussion and Implications for operators** (Sec. VII, VII-A) explain that the probes that were safe under load are exactly the slow ones.
- **Advice for operators** who cannot deploy the guard: raise the timeout above the client deadline and accept slower detection.

### Minor 3: Limitations of deployment configurations

**Response.** We added **Sec. VII-D, "Deployment configurations we did not test"**:
- pods without CPU limits, where the cascade needs node-level overload;
- service meshes and outlier detection;
- autoscalers, with only one FP+HPA run;
- multi-node and multi-zone spread, with the two-node EKS cluster and governor scale in the simulator only.

Sec. VIII also covers:
- the two-node EKS limit;
- the single-host laptop testbed;
- the small number of services, three in all.

### Minor 4: Consistency between abstract, results and conclusion

**Response.** We rewrote the abstract, introduction, results, discussion and conclusion together. Every number in the abstract and conclusion is now drawn from the same generated macros as the results tables, so they cannot diverge.

**Specifically:**
- **The abstract uses EKS numbers only.** It now states the negative result: the defaults are not worse on average, only slow to detect hangs. It also states the TeaStore limitation.
- **The introduction's contributions** match the sections that deliver them.
- **The conclusion** states the same three findings and the same limitations as the results:
  - no routing around slow replicas;
  - the T_hold delay with simultaneous hangs;
  - TeaStore not shown equivalent.
- **Old claims removed.** The conclusion and discussion were reproduction-centred and claimed the method "removes every false restart". They have been rewritten. The reproduction of the base study has moved to an appendix.

---

## What remains open

**Completed during the revision:**
- The last EKS batch: FP+A+B with its own control in Hang and Stall, ten runs each (results under Minor 2). It ran on new nodes in two sittings, each re-calibrated before use (21.4 and 23.7 req/s per replica, against 22.5 in the first session; within 6 %). This is disclosed in Sec. V-B and Sec. VIII. All AWS resources were deleted afterwards.

- The TeaStore replication session: 5 valid repetitions per cell (results under Major 2).

**Not possible within this revision:**
- A large multi-node cluster, because of the 5-vCPU account limit. Governor scale is simulator-only and stated as such.
- EKS runs of the hold-release extension.
