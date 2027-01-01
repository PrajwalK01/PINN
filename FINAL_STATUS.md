# FlightLab Research and Manuscript Status

**Status:** Manuscript is an exploratory generic IEEE-style draft, not ready for submission.

## Evidence currently reported

- The five-seed synthetic archive reports run-vector means ± population standard deviation: TCN 0.924 ± 0.458, LSTM 1.275 ± 0.554, PINN 1.290 ± 0.593, and MLP 1.296 ± 0.605 m/s². Its original metric reduction and exact model configuration are not recoverable; the new runner is a separate protocol and has only passed a one-seed, one-epoch smoke test.
- The archived JSON has no run IDs, so paired inference cannot be verified. Unpaired, two-sided Welch sensitivity tests give p=0.359 for TCN vs PINN and p=0.990 for PINN vs MLP; these are exploratory tests with five values per model and no multiple-comparison correction.
- The separate high-data archive covers 10, 20, and 50 trajectories over three runs. Its metric is an unweighted mean of batch RMSE values, not global RMSE; it shows no consistent PINN advantage and substantial variance.
- Real-flight archives reporting 0.321/0.373 and 0.5472/0.5538 m/s² come from different protocols. The current LOO runner includes the physical acceleration term, but only a one-seed, one-epoch-per-fold smoke test has run. Neither archived pair is a verified head-to-head result.
- The current GNN pipeline now uses compatible feature dimensions and trajectory-level splits. Its one-epoch smoke test is not a performance result; the old mixed sample archive remains unsuitable for comparison.
- The archived rollout metrics have no documented horizon or matching evaluation entry point, so they are excluded from manuscript quantitative claims and figures.

## Required before submission

1. Run the new synthetic comparison at full multi-seed settings and record environment, exact configs, seeds, and splits; either reproduce or replace the archived vectors.
2. Run the corrected real-flight evaluation with multiple seeds and retain fold-level outputs and a manifest.
3. Run the corrected GNN experiment across multiple seeds using fresh per-trajectory archives.
4. Verify the citations, author order, author approval, and final affiliation details.
5. Run an institution-approved similarity check and retain its report.
6. Select an open conference CFP and apply its exact current template and page rules.

See [paper/SUBMISSION_CHECKLIST.md](paper/SUBMISSION_CHECKLIST.md) and [paper/Prajwal_PINN_IEEE_ICRA.tex](paper/Prajwal_PINN_IEEE_ICRA.tex).

The archived status and positioning documents contain unsupported claims and are retained only for history; do not use them as current project guidance.
