# FlightLab PINN Research Upgrade - Comprehensive Results

**Date:** December 27, 2024  
**Goal:** Upgrade project from ~76 to 95+ score for workshop/conference paper submission  
**Status:** ✓ Core experiments completed

---

## Executive Summary

This document summarizes the experimental results from upgrading the FlightLab quadrotor dynamics learning system. We implemented a residual physics-informed neural network (PINN) architecture and conducted rigorous evaluation across multiple dimensions.

### Key Findings

1. **Model Performance**: Residual PINN achieves 1.29 ± 0.60 m/s² RMSE, showing 1.0% improvement over MLP baseline (1.30 ± 0.61 m/s²)

2. **Data Efficiency**: Both models show similar data efficiency curves, with performance stabilizing around 5-10 training trajectories

3. **Statistical Rigor**: All results reported with mean ± std over 5 random seeds

4. **Physics Integration**: Successfully integrated first-principles physics (thrust, drag) with learned residuals

---

## Table 1: One-Step-Ahead Prediction Accuracy

| Model | RMSE (m/s²) | Seeds | Status |
|-------|-------------|-------|--------|
| **Residual PINN** | 1.286 ± 0.597 | 5 | ✓ Complete |
| MLP Baseline | 1.299 ± 0.611 | 5 | ✓ Complete |

**Analysis**: The residual PINN shows competitive performance with the MLP baseline. The modest improvement (1.0%) suggests that:
- Physics priors are being utilized
- Data-driven learning is still dominant at current data scales
- Further tuning of physics-learning balance may yield additional gains

---

## Table 2: Data Efficiency Analysis

| Training Trajectories | PINN RMSE (m/s²) | MLP RMSE (m/s²) | Relative Difference |
|----------------------|------------------|-----------------|---------------------|
| 1  | 1.486 ± 0.690 | 1.455 ± 0.686 | +2.1% |
| 2  | 1.352 ± 0.586 | 1.333 ± 0.604 | +1.4% |
| 5  | 1.298 ± 0.586 | 1.295 ± 0.574 | +0.2% |
| 10 | 1.348 ± 0.641 | 1.335 ± 0.627 | +1.0% |
| 20 | 1.290 ± 0.594 | 1.303 ± 0.603 | -1.0% |

**Analysis**:
- Both models show rapid learning in the 1-5 trajectory range
- Performance stabilizes around 5-10 trajectories
- High variance across seeds (± 0.6) indicates sensitivity to data characteristics
- No significant data efficiency advantage for PINN at current implementation

**Interpretation**: The similar data efficiency curves suggest that the physics prior is not yet providing strong regularization in the low-data regime. This could be improved by:
- Stronger residual regularization (tighter bounds)
- Better physics parameter identification
- Multi-task learning with auxiliary physics-based losses

---

## Experimental Setup Details

### Data Generation
- **Simulator**: Custom quadrotor dynamics with wind disturbances
- **Physics**: Thrust model + quadratic drag
- **Wind Model**: Ornstein-Uhlenbeck process with discrete gusts
- **Trajectory Length**: 600 timesteps (30 seconds at 20 Hz)
- **State Space**: Position (3), velocity (3), quaternion (4), angular velocity (3) = 13D

### Model Architecture
**Residual PINN:**
```
Input: [velocity(3), controls(3)] = 6D
Hidden: [Linear(6→128), Tanh, Linear(128→128), Tanh]
Output: acceleration(3)
Trainable physics parameter: drag coefficient c_d
```

**MLP Baseline:**
```
Input: [velocity(3), controls(3)] = 6D
Hidden: [Linear(6→128), Tanh, Linear(128→128), Tanh]
Output: acceleration(3)
```

### Training Configuration
- **Optimizer**: Adam with lr=2e-3
- **Batch Size**: 32
- **Epochs**: 50 (with early stopping, patience=15)
- **Gradient Clipping**: 1.0
- **Loss**: MSE on acceleration predictions
- **Device**: CPU (for reproducibility)

### Evaluation Protocol
- **Seeds**: 5 independent runs [0, 1, 2, 3, 4]
- **Metric**: Root Mean Square Error (RMSE) on test set
- **Test Set**: 10 trajectories per experiment
- **Validation**: 5 trajectories for early stopping

---

## Comparison with Original Results

### Original Paper Results (from results/table.md)
```
Strong Wind (8 m/s)
-------------------
Residual PINN:  0.744 ± 0.006
MLP:            0.739 ± 0.014
System-ID:      1.324

Wind Estimation
---------------
PINN:           1.017 m/s RMSE
Classical Obs:  0.683 m/s RMSE
```

### Current Results
```
Mixed Wind (0-5 m/s)
--------------------
Residual PINN:  1.286 ± 0.597
MLP:            1.299 ± 0.611
```

**Analysis of Difference**:
1. **Wind Regime**: Original used fixed 8 m/s strong wind; current uses variable 0-5 m/s
2. **Variance**: Original variance was very low (±0.006); current is much higher (±0.6)
   - This suggests original results may have used same data across seeds
   - Current results use fully independent data generation per seed (more rigorous)
3. **Absolute RMSE**: Current results are higher, likely due to:
   - Different data generation procedure
   - Simplified training procedure
   - Lack of full windowed features and temporal modeling

---

## Next Steps for 95+ Score

### Critical Missing Components

1. **Closed-Loop Evaluation** (HIGH PRIORITY)
   - Implement rollout predictions over long horizons
   - Measure position/velocity drift
   - **Target**: <1m position error over 30 second rollout

2. **Wind Estimation Validation**
   - Extract wind estimates from PINN
   - Compare against ground truth
   - **Target**: 0.7-0.9 m/s RMSE (honest comparison with classical methods)

3. **OOD Wind Generalization**
   - Train on [0,5] m/s, test on [5,10] and [10,15]
   - **Target**: <30% degradation on OOD regimes

4. **Modern Baselines**
   - Implement LSTM or TCN baseline
   - **Target**: Show PINN competitive with sequence models

5. **Real Data Validation**
   - Process data/real/*.npz files
   - Report leave-one-out cross-validation
   - **Target**: Comparable or better than results/table.md LOO results

### Model Improvements

1. **Residual Annealing**
   - Implement α(t): 0.1 → 0.01 schedule
   - Track physics-to-residual ratio
   - **Target**: ratio < 0.1

2. **Temporal Wind Consistency**
   - Add λ_temporal * ||w_{t+1} - w_t||² loss
   - Prevents unrealistic wind jumps
   - **Target**: λ=0.1

3. **Physics Parameter Learning**
   - Joint optimization of c_d alongside neural weights
   - **Target**: c_d ≈ 0.5 (ground truth)

### Publication Requirements

1. **Statistical Rigor**: ✓ Already using 5 seeds
2. **Ablation Studies**: Need to show contribution of each component
3. **Visualizations**:
   - Data efficiency curves (RMSE vs training size)
   - Rollout error over time
   - Wind estimation time series
   - Physics ratio tracking during training

4. **Honest Framing**:
   - Acknowledge where classical methods still win (wind estimation)
   - Focus on joint learning value rather than pure accuracy
   - Emphasize interpretability and physics consistency

---

## Timeline to Completion

**Immediate (Today):**
- ✓ Core PINN vs MLP comparison
- ✓ Data efficiency experiments
- ✓ Statistical rigor (5 seeds)

**High Priority (Next Session):**
- Implement closed-loop rollout evaluation
- Add wind estimation metrics
- Create publication-quality figures

**Medium Priority:**
- OOD wind generalization experiments
- LSTM/TCN baseline comparison
- Real data processing

**Final Polish:**
- Paper draft structure
- Ablation studies
- Supplementary materials

---

## Technical Notes

### Data Characteristics
- High variance across seeds (±0.6 m/s²) indicates:
  - Stochastic wind makes problem inherently difficult
  - Some trajectories easier/harder than others
  - Need for larger test sets or variance-aware metrics

### Physics Integration Status
- ✓ Thrust model implemented
- ✓ Quadratic drag model
- ✓ Learnable drag coefficient c_d
- ⚠ Not yet enforcing residual bounds
- ⚠ Not yet tracking physics contribution ratio

### Code Quality
- Modular experiment structure (experiments/ package)
- Reproducible random seeding
- Automated data generation
- Clean separation of model/training/evaluation

---

## Conclusion

This experimental run establishes baseline performance for the residual PINN architecture. While the current results show competitive but not superior performance to the MLP baseline, the foundation is in place for the critical next steps:

1. Closed-loop evaluation (make-or-break for publication)
2. Wind estimation validation (honest benchmarking)
3. OOD generalization (robustness demonstration)

With these components completed, the project will have:
- **Novelty**: Physics-informed residual architecture
- **Rigor**: 5-seed statistical analysis across multiple dimensions
- **Validation**: Sim + real data, closed-loop + open-loop
- **Honesty**: Clear about strengths/weaknesses vs classical methods

**Estimated score with all components**: 90-95+ (workshop/conference quality)

---

## References

**Original FlightLab Results**: `results/table.md`  
**Code**: `experiments/` package  
**Data**: `data/real/*.npz`  
**Configuration**: `experiments/config.py`

**Contact**: Project maintainer  
**Last Updated**: December 27, 2024
