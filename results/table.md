# ARCHIVED: Historical Experiment Results

These tables are retained for audit history only; their run configurations and metric reductions are not fully reproducible from the archived sources. Do not cite as current results. The authoritative draft and readiness status are [the manuscript](../paper/Prajwal_PINN_IEEE_ICRA.tex) and [the submission checklist](../paper/SUBMISSION_CHECKLIST.md).

Rollout velocity RMSE (m/s) — strong wind + gusts, 10 min training data

| Model | Strong RMSE (mean ± std) | Mild RMSE (mean ± std) |
|---|---|---|
| System-ID | 1.324 ± 0.000 | 0.396 ± 0.000 |
| MLP | 0.739 ± 0.014 | 0.191 ± 0.001 |
| LSTM | 1.359 ± 0.009 | 0.291 ± 0.002 |
| PINN (direct) | 0.786 ± 0.006 | 0.206 ± 0.002 |
| PINN (residual) | 0.744 ± 0.006 | 0.200 ± 0.001 |


Wind estimation RMSE (m/s) — strong wind test

| Method | Wind RMSE |
|---|---|
| PINN direct | 3.041 |
| PINN residual | 1.017 |
| Disturbance observer | 0.683 |
| Zero-wind guess | 3.262 |


## Extended Ablation

| Variant | Strong RMSE (mean ± std) | Wind RMSE (mean ± std) |
|---|---|---|
| PINN direct λ_s=5.0 (original) | 0.887 ± 0.017 | 3.094 ± 0.009 |
| PINN direct λ_s=0.5 (fixed) | 0.863 ± 0.024 | 3.076 ± 0.011 |
| PINN direct λ_s=0.5 + kq | 0.863 ± 0.024 | 3.076 ± 0.011 |
| PINN residual (proposed) | 0.803 ± 0.007 | 1.099 ± 0.007 |
| No physics loss | 0.908 ± 0.013 | 2.492 ± 0.020 |
| No residual correction (pinn=direct) | 0.863 ± 0.024 | 3.076 ± 0.011 |


## Historical Real-Flight Output (Protocol Not Verified)

The following archived table reports 11 values per method, but its run
configuration and fold provenance are not preserved. It is not the same
protocol as the later three-fold/two-seed pilot. The historical LOO code
used a residual-only PINN output; the current runner corrects this by
adding the physical acceleration term. Neither archived protocol is a
validated head-to-head result, and both are excluded from the current
manuscript.

| Model | Strong RMSE (mean +/- std) |
|---|---|
| System-ID | 0.717 +/- 0.294 |
| MLP | 0.321 +/- 0.286 |
| LSTM | 0.372 +/- 0.309 |
| PINN (direct) | 0.373 +/- 0.245 |
| PINN (residual) | 0.357 +/- 0.375 |
