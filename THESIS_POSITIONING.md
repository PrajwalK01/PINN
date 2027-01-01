# FlightLab: Evidence-Based Positioning

## Defensible summary

FlightLab is a research prototype for quadrotor dynamics and wind-estimation experiments. It contains synthetic and real-flight data tools, several neural model implementations, a dashboard/replay application, and an exploratory multi-vehicle graph model.

The best-supported quantitative result currently available is the archived five-seed synthetic comparison: the saved run-vector means ± population standard deviation are 0.924 ± 0.458 m/s² for TCN, 1.275 ± 0.554 for LSTM, 1.290 ± 0.593 for PINN, and 1.296 ± 0.605 for MLP. The archive has no run IDs, so pairing is unverified; unpaired Welch sensitivity tests give p=0.359 for TCN vs PINN and p=0.990 for PINN vs MLP. The original metric reduction and exact model configuration are not recoverable. A new runner exists but has passed only a one-seed, one-epoch smoke test, so the archived findings remain exploratory and unreproduced.

## Claims to avoid

- Do not claim that the GNN improves RMSE by 21%; the historical archive is mixed across configurations, and the repaired trajectory-split pipeline has not completed a full evaluation.
- Do not report either real-flight RMSE pair as the definitive comparison. The archives use different evaluation protocols; the corrected LOO runner has only passed a smoke test.
- Do not claim hardware-closed-loop validation, deployment readiness, or a certified inference-latency result based only on log processing or dashboard prototypes.
- Do not claim that the paper is accepted, venue-compliant, plagiarism-checked, or approved by all authors.
- Do not use prior numerical project-score estimates as assessed academic grades.

## Remaining work

Run the new synthetic comparison at full settings and complete multi-seed real-flight and GNN evaluations. Keep the historical rollout archive excluded unless its horizon and generating evaluation are reproduced. Verify citations and author metadata, obtain each co-author's approval, run the institution-approved similarity check, and format against the exact selected venue CFP. The current manuscript PDF is only a generic IEEE-style draft.

See [FINAL_STATUS.md](FINAL_STATUS.md) and [paper/SUBMISSION_CHECKLIST.md](paper/SUBMISSION_CHECKLIST.md) for the audit details and submission blockers.
