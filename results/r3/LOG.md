# Phase 2 Session Log (`results/r3/LOG.md`)

| Date | Session | Platform | K8s Version | 6-Replica Capacity (req/s) | Drift vs 137.4 req/s | Runs Done | Invalid Runs & Reason |
|---|---|---|---|---|---|---|---|
| | | | | | | | |
2026-12-09T16:58:22+05:00 batch6 capacity=21.4 earlier=21.5 drift=0.5%
2026-12-09 batch6 smoke run (O4 KDEF) failed: webui never became ready within 600 s.
  Diagnosis: with the startup probe of guide Step 1.4 (period 5 s, threshold 36 = 180 s) even the
  NONE arm had replicas killed during start-up (cold JVM at 250m CPU answers its first request after
  more than 180 s). Fix before any measured run: startup threshold 72 (360 s) for every arm.
  Smoke runs are not reported.
2026-12-09T17:33:45+05:00 batch6 capacity=21.4 earlier=21.5 drift=0.5%
  Deviation (rule 3): the warm-up window is the last 90 s warm-up step at 75 % load (logged success rate), not 60 s; set before any measured run.
2026-12-09T18:39:58+05:00 eks session: k8s v1.37.1-eks-91f89a9, capacity/replica=22.5 earlier=22.9 drift=1.7%
2026-12-09T18:56:26+05:00 smoke_eks (O:100; KDEF PROD TUNED): 3 runs, 0 invalid
2026-12-09T19:07:42+05:00 smoke_eks (X:80; NONE AB): 5 runs, 0 invalid
2026-12-09T19:18:59+05:00 batch6: repetition 1 ran while a game (VALORANT) loaded the host (CPU 65 %); NONE warm-up 11 % -> invalid under rule 3. Game closed ~19:35; power mode on AC already Best performance. run_b6_rerun.sh adds repetitions after run_b6 until 5 are valid (max 10).
2026-12-10T00:21:32+05:00 batch1 (O:100; NONE FP KDEF PROD TUNED AB): 60 runs, 0 invalid
2026-12-10T00:25 batch1 (EKS O 100 %, 10 reps/arm) analysed with analysis/analyze_journal.py:
  NONE 98.2 [96.6,99.4]; KDEF 98.9 (diff +0.7 [-1.1,+2.6], 2.0 restarts/run, loop 2/10) -> H1 NOT supported (inconclusive, not worse);
  PROD +0.3, TUNED -0.3, AB +0.3 (all inconclusive, 0 restarts); FP 68.0 (diff -30.2 [-46.0,-14.7], p_holm 0.018, 22.8 restarts, loop 9/10) -> worse.
  Guide step 5.1: KDEF equivalent-or-better than NONE -> framing B. Simulator KDEF prediction (-10.0) not reproduced on EKS.
2026-12-10T03:53:02+05:00 batch6 done: 50 runs
2026-12-10T03:53:56+05:00 batch6: adding repetition 6 (valid so far 4)
2026-12-10T04:37:13+05:00 batch2 (P:70; NONE FP KDEF PROD TUNED): 50 runs, 0 invalid
2026-12-10T04:37:59+05:00 batch2 (EKS P 70 %) analysed: NONE 99.6; FP 8.5 (diff -91.1, 30.4 rst, loop 10/10); KDEF 99.0 (equivalent, -0.6 [-0.9,-0.4], 11.3 rst/run); PROD, TUNED equivalent, 0 rst.
2026-12-10T05:57:44+05:00 batch6 reruns done: 6 repetitions made, 5 valid
2026-12-10T09:44:45+05:00 batch3 (O:90; NONE FP KDEF PROD TUNED AB): 60 runs, 0 invalid
2026-12-10T09:48:52+05:00 batch3 (EKS O 90 %): all arms equivalent to NONE (100.0 %), FP 0.2 rst/run. batch6 + rerun done: O4 reps 2-6 valid (rep 1 dropped, game), P4 uses first 5 valid reps (1-5); rep 6 P4 unused per prereg n=5.
2026-12-10T11:28:53+05:00 batch3b (O:100; A B): 20 runs, 0 invalid
2026-12-10T11:29:50+05:00 batch3b (EKS O 100 %, A and B only; control = batch1 NONE): A 99.8 (+1.6 [0.4,3.2], 0 rst); B 92.9 (-5.3 [-10.2,-1.0], worse, 6.8 rst, loop 5/10) -> above Prop 1 bound B alone restarts, A needed.
2026-12-10T18:05:26+05:00 EKS runner interrupted at ~17:45 by a laptop shutdown during batch4 H FP rep 8 (partial run deleted, never analysed); cluster kept running; resumed with run_eks_r3.sh (completed runs skipped, same order seed).
2026-12-10T18:06:08+05:00 eks session: k8s v1.37.1-eks-91f89a9, capacity/replica=22.5 earlier=22.9 drift=1.7%
2026-12-10T18:06:17+05:00 batch1 (O:100; NONE FP KDEF PROD TUNED AB): 60 runs, 0 invalid
2026-12-10T18:06:26+05:00 batch2 (P:70; NONE FP KDEF PROD TUNED): 50 runs, 0 invalid
2026-12-10T18:06:34+05:00 batch3 (O:90; NONE FP KDEF PROD TUNED AB): 60 runs, 0 invalid
2026-12-10T18:06:41+05:00 batch3b (O:100; A B): 20 runs, 0 invalid
2026-12-10T20:28:11+05:00 batch4 (H:70 D:70; NONE FP KDEF PROD TUNED): 100 runs, 0 invalid
2026-12-10T20:35:01+05:00 batch2 and batch4 had been launched without FP+A+B (setup error; H2/H4 need it). Parent runner killed during batch5 (batch5 continues unchanged); run_eks_r3b.sh adds batch2b (P:70) and batch4b (H:70 D:70) with NONE+AB, 10 reps, same cluster/calibration, then deletes the cluster. Decided after seeing batch4 results for the other arms, before any AB H/D/P data.
2026-12-11T01:48:51+05:00 batch5 (X:80; NONE FP KDEF A B AB): 60 runs, 0 invalid
2026-12-11T03:31:11+05:00 batch2b (P:70; NONE AB): 15 runs, 5 invalid
2026-12-11T03:45:39+05:00 batch2b/4b: an EKS API 'TLS handshake timeout' at 03:09 failed P NONE r8 before its cleanup; its namespace held the SUT node's CPU, so the next 6 runs could not schedule (INVALID, never measured). Leftover namespaces deleted, run_r3.sh now deletes leftover run namespaces after any failed run; runner resumed, invalid runs rerun (prereg rule 4).
2026-12-11T03:45:40+05:00 batch2b (P:70; NONE AB): 15 runs, 5 invalid
2026-12-11T03:45:40+05:00 batch4b (H:70 D:70; NONE AB): 0 runs, 2 invalid
2026-12-11T03:48:39+05:00 MISTAKE: editing run_r3.sh from Windows Python saved it with CRLF line endings; the resumed run_eks_r3b.sh then saw both batches 'finish' at once and started 'eksctl delete cluster'. Stopped after ~4 min: both node groups were deleted, control plane and ECR kept. No measured data lost (batch2b 15 runs, batches 1-5 intact). Recovery: run_eks_r3c.sh recreates node groups = new session with calibration + drift check; deletes the cluster only if all planned runs exist.
2026-12-11T04:18:39+05:00 batch6_more session: capacity/replica=26.7 batch6=21.4 drift=24.8%
2026-12-11T04:22:00+05:00 recovery: recreated node groups stayed NotReady because the partial delete had removed the vpc-cni add-on; re-added it (nodes Ready, kubelet v1.37.3 vs v1.37.1 in session 1).
2026-12-11T04:38:15+05:00 eks session 2 (new nodes): capacity/replica=21.4 session1=22.5 drift=4.9%
2026-12-11T04:39:41+05:00 batch6_more stopped at its drift check (TeaStore capacity 26.7 vs 21.4 req/s, +25 %; batch6 was calibrated while a game was possibly loading the host). Not pooled: run_b6b.sh runs an independent replication session at its own capacity, reported separately.
2026-12-11T04:39:41+05:00 batch6b (TeaStore replication session): capacity/replica=26.7, order seed 1796945981
2026-12-11T05:04:12+05:00 batch2b (P:70; NONE AB): 20 runs, 5 invalid (cumulative)
2026-12-11T11:18:06+05:00 runners stopped at ~07:04 (laptop sleep/shutdown); batch4b had 23/40. Partial D/NONE/6 removed, leftover namespace deleted, run_eks_r3c.sh relaunched (calibration kept).
2026-12-11T11:18:44+05:00 eks session 2 (new nodes): capacity/replica=21.4 session1=22.5 drift=4.9%
2026-12-11T11:18:54+05:00 runner stopped on user request (laptop battery); resume later with run_eks_r3c.sh after removing partial run dirs.
2026-12-11T11:28:55+05:00 paused for laptop battery: node groups sut+aux deleted on user request (0 EC2 instances running). Control plane, vpc-cni add-on, ECR repo and in-cluster objects kept. batch2b complete (20); batch4b 23/40 (H NONE 6, H AB 6, D NONE 5, D AB 6). Resume: recreate node groups, new calibration as session 3 with drift check against session 1, then run_eks_r3c.sh remainder.
2026-12-11T13:25:55+05:00 resume: run_eks_r3c.sh with CAL2=results/r3/eks_cal3 (session 3, new nodes)
2026-12-11T13:27:20+05:00 batch6b: repetition 2 interrupted by laptop shutdown (3 of 10 runs made) -> discarded whole; session resumed after repetition 1.
2026-12-11T13:27:37+05:00 batch6b (TeaStore replication session): capacity/replica=26.7, order seed 1796945981
2026-12-11T13:46:24+05:00 eks session eks_cal3 (new nodes): capacity/replica=23.7 session1=22.5 drift=5.3%
2026-12-11T13:46:31+05:00 batch2b (P:70; NONE AB): 20 runs, 5 invalid (cumulative)
2026-12-11T15:17:13+05:00 batch4b (H:70 D:70; NONE AB): 40 runs, 2 invalid (cumulative)
2026-12-11T15:30:22+05:00 all EKS runs complete; cluster and ECR repository deleted
2026-12-11T23:12:28+05:00 batch6b: 5 repetitions made, 1 valid in both
2026-12-12T01:49:32+05:00 batch6b (TeaStore replication session): capacity/replica=26.7, order seed 1796945981
2026-12-12T01:49:37+05:00 batch6b: repetitions 3-5 invalid (NONE warm-up < 0.90; host under heavy load from another application from about 16:45); repetition 6 run under the same load, stopped and set aside in results/r3/batch6b_discarded; cap raised from 8 to 11 repetitions; session resumed at repetition 6 with the host idle.
2026-12-12T03:53:45+05:00 batch6b: 6 repetitions made, 2 valid in both
2026-12-12T05:59:35+05:00 batch6b: 7 repetitions made, 3 valid in both
2026-12-12T08:05:41+05:00 batch6b: 8 repetitions made, 4 valid in both
2026-12-12T10:06:57+05:00 batch6b: 9 repetitions made, 5 valid in both
