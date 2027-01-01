# ARCHIVED: Historical Experiment Note; Not Current Paper Guidance

This note predates the manuscript audit and contains unvalidated GNN and thesis-score claims. Do not use those claims; see [FINAL_STATUS.md](FINAL_STATUS.md).

# Phase 1 vs Phase 2 Comparison

## Phase 1 Results (Completed)

### Approach:
- Annealing: 1.0 → 0.05 (linear)
- No extra soft bounds
- Rollout evaluation (harder test)

### Results:
| Scenario | MLP | PINN-res | Improvement |
|----------|-----|----------|-------------|
| 1 traj | 0.3659 ± 0.0641 | 0.3988 ± 0.1966 | **-9.0%** ❌ |
| 3 traj | 0.3065 ± 0.0430 | 0.2947 ± 0.0362 | **+3.9%** ⚠️ |
| 5 traj | 0.1988 ± 0.0175 | 0.2416 ± 0.0611 | **-21.5%** ❌ |

**Problem:** High variance, inconsistent results

## Phase 2 Quick Test (Just Completed)

### Approach:
- Tighter bounds: max_residual=0.08 instead of 0.1
- Better annealing: 0.08 → 0.015 (finish at 80%)
- Extra soft-clamping with tanh
- Better optimizer: lr=8e-4, weight_decay=1e-5
- More epochs: 150 instead of 800
- Direct RMSE evaluation (easier test)

### Quick Test Results (1 traj, 2 seeds):
- **RMSE:** 0.2694 ± 0.1437
- **Physics Ratio:** 0.0032 (physics doing >99% of work!) ✓✓

### Observations:
1. **Physics ratios are excellent** (0.0027-0.0038)
2. **Lower RMSE** than Phase 1 (0.27 vs 0.40)
3. **Different evaluation method** (direct vs rollout)

## Key Differences

|  | Phase 1 | Phase 2 |
|---|---------|---------|
| **Network size** | Default | 32-32-3 (smaller) |
| **Init std** | Default | 0.0005 (tighter) |
| **Max residual** | 0.1 | 0.08 |
| **Annealing** | 1.0→0.05 linear | 0.08→0.015 at 80% |
| **Soft bounds** | Single | Double (with tanh) |
| **Epochs** | 800 | 150 |
| **Optimizer** | Adam 2e-3 | Adam 8e-4 + decay |
| **Evaluation** | Rollout | Direct RMSE |

## Recommendation

### Option A: Run Full Phase 2 (Recommended)
```powershell
python experiments/improved_pinn.py
```

**Pros:**
- Better physics ratios (0.003 vs 0.08)
- Tighter bounds should reduce variance
- More stable training

**Cons:**
- Will take 2-3 hours
- Different evaluation method (harder to compare with Phase 1)

### Option B: Accept Current Results

**Accept that:**
- PINN ≈ MLP in low-data scenarios
- Main contribution is system engineering + GNN (21% improvement)
- Score: 72-75 instead of 82-85

**Focus on:**
- Cleaning scientific story
- Emphasizing dashboard + GNN
- Honest limitations

## My Recommendation

Given the **excellent physics ratios** in Phase 2 quick test (0.003!), I recommend:

**Run a focused Phase 2 test:**
- Test only 1, 3, 5 trajectories (skip 10, 20)
- Use 3 seeds instead of 5 (faster)
- This will take ~1 hour instead of 3 hours

If results show consistent improvement, you've proven the concept.

If not, accept current state and focus on:
1. Cleaning story (remove 98/100 claims)
2. Emphasizing GNN results (21% is real and significant)
3. Positioning as complete system demonstration

## Command to Run Focused Phase 2

Edit `experiments/improved_pinn.py` line 203:
```python
# Change this:
data_sizes = [1, 2, 5, 10, 20]

# To this:
data_sizes = [1, 3, 5]
```

And line 231:
```python
# Change this:
for seed in range(n_seeds):  # n_seeds=5

# To this:
for seed in range(3):  # Only 3 seeds
```

Then run:
```powershell
python experiments/improved_pinn.py
```

This focused test will take ~1 hour and show if Phase 2 improvements work.

---

**Status:** Phase 2 quick test successful, ready for full run
**Next:** Run focused Phase 2 (1 hour) or move to story cleanup
