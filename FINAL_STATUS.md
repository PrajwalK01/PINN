# FlightLab Research and Manuscript Status

**Status:** The manuscript remains an anonymous, generic IEEE-style draft and is not ready for submission.

ICUAS 2027 was considered because its official [CFP](https://uasconferences.com/2027_icuas/call-for-papers/) matches the UAV topic and sets a February 5, 2027 deadline, but it requires in-person presentation. The user reports that no author can attend, so ICUAS is not a viable target. A future target must permit remote presentation.

## Evidence currently reported

- The archived five-seed synthetic vectors report TCN 0.924 ± 0.458, LSTM 1.275 ± 0.554, PINN 1.290 ± 0.593, and MLP 1.296 ± 0.605 m/s²; their original reduction and exact configuration are not recoverable. The new five-seed current-code run is a separate protocol and reports PINN 0.523857 ± 0.327848, MLP 0.431992 ± 0.259198, LSTM 1.539116 ± 1.349758, and TCN 1.206103 ± 0.728811 m/s². Its output records the environment, configuration, per-run epochs, and split seeds; it does not reproduce the archived vectors.
- The archived JSON has no run IDs, so paired inference cannot be verified. Unpaired, two-sided Welch sensitivity tests give p=0.359 for TCN vs PINN and p=0.990 for PINN vs MLP; these are exploratory tests with five values per model and no multiple-comparison correction.
- The separate high-data archive covers 10, 20, and 50 trajectories over three runs. Its metric is an unweighted mean of batch RMSE values, not global RMSE; it shows no consistent PINN advantage and substantial variance.
- Real-flight archives reporting 0.321/0.373 and 0.5472/0.5538 m/s² come from different protocols. The current LOO runner includes the physical acceleration term. The attempted three-seed, 30-epoch-per-fold evaluation did not finish or write an output file; neither archived pair is a verified head-to-head result.
- The corrected GNN pipeline has completed five seeded trajectory-level holdout runs on a fresh synthetic archive. GNN mean RMSE is 0.1161 ± 0.0158 m/s² versus 0.0341 ± 0.0133 for the independent MLP; GNN RMSE was worse in all five runs. This is exploratory synthetic evidence, not flight validation. The mixed historical archive remains unsuitable for comparison.
- The archived rollout metrics have no documented horizon or matching evaluation entry point, so they are excluded from manuscript quantitative claims and figures.

## Required before submission

1. Rebuild and verify the anonymous PDF against the completed synthetic outputs, tables, captions, and figures; the archived vectors remain a separate protocol.
2. Rerun and validate the corrected three-seed real-archive LOO evaluation, retaining fold-level outputs and a manifest. The prior attempt did not finish or produce evidence. This uses converted data, not raw-log validation.
3. Validate raw PX4 log conversion only if `.ulg` files become available; the user reports none are currently available.
4. Have all four authors review the exact final PDF and, after selecting a venue, confirm its author and corresponding-author rules. The user supplied the updated author order and emails, requested no institutional affiliation, and reports approval in principle.
5. Run an institution-approved similarity check and retain its report; the user has not submitted the work to an institution and no report is available.
6. Select a venue compatible with remote presentation and apply its exact official template and current CFP requirements; no venue is selected and no paper has been submitted.

See [paper/SUBMISSION_CHECKLIST.md](paper/SUBMISSION_CHECKLIST.md) and [paper/Anonymous_IEEE_Draft.tex](paper/Anonymous_IEEE_Draft.tex).

The archived status and positioning documents contain unsupported claims and are retained only for history; do not use them as current project guidance.
