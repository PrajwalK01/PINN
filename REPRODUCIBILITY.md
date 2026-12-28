# Reproducibility Guide

This document provides complete instructions for reproducing all results from the paper:

**"Physics-Informed vs Temporal Convolutional Networks for Quadrotor Wind Estimation: A Comparative Study"**

---

## **System Requirements**

### **Hardware**:
- CPU: Any modern multi-core processor (Intel i5/AMD Ryzen 5 or better)
- RAM: 8GB minimum, 16GB recommended
- GPU: Optional (CUDA-capable for faster training)
- Storage: 2GB free space

### **Software**:
- Python: 3.8, 3.9, 3.10, or 3.11
- Operating System: Windows 10/11, Linux (Ubuntu 20.04+), or macOS 10.15+

---

## **Quick Start (5 minutes)**

### **1. Clone Repository**
```bash
git clone https://github.com/PrajwalK01/PINN.git
cd PINN
```

### **2. Install Dependencies**
```bash
pip install -r requirements.txt
```

### **3. Run All Experiments**
```bash
python -m experiments.run_all
```

**Expected Output**: All results regenerated in `results_new/` folder (~30-45 minutes)

---

## **Detailed Reproduction**

### **Installation**

#### **Option 1: pip (Recommended)**
```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

#### **Option 2: conda**
```bash
conda create -n pinn python=3.10
conda activate pinn
pip install -r requirements.txt
```

---

### **Verify Installation**

```bash
python -c "import torch; import numpy; print('✓ Dependencies OK')"
```

Expected output: `✓ Dependencies OK`

---

## **Reproducing Specific Results**

### **Table 1: Main Results (One-Step Prediction)**

```bash
python -m experiments.final_phases
```

**Output**: `results_new/all_phases_complete.json`

**Expected Results**:
| Model | RMSE (m/s²) |
|-------|-------------|
| TCN   | 0.924 ± 0.458 |
| LSTM  | 1.275 ± 0.554 |
| PINN  | 1.290 ± 0.593 |
| MLP   | 1.296 ± 0.605 |

---

### **Table 2: Data Efficiency**

```bash
python -m experiments.final_phases
```

**Output**: Same file, check `phase4` section

**Expected**: PINN ≈ MLP across all data sizes (1-20 trajectories)

---

### **Table 3: OOD Generalization**

```bash
python -m experiments.critical_experiments
```

**Output**: `results_new/critical_experiments.json`

**Expected**: Both degrade 200-400% on 2-3× training wind

---

### **Table 4: Closed-Loop Rollout**

```bash
python -m experiments.improved_rollout
```

**Output**: `results_new/improved_rollout_results.json`

**Expected Results** (RK2 integration):
| Model | Position RMSE (m) |
|-------|-------------------|
| LSTM  | 37.77 ± 24.11 |
| MLP   | 47.32 ± 20.91 |
| PINN  | 48.45 ± 24.07 |
| TCN   | 52.88 ± 19.15 |

---

### **Real Data Validation (LOO)**

```bash
python -m experiments.real_data_loo
```

**Output**: `results_new/real_data_loo_results.json`

**What it does**:
- Loads 11 real PX4 flight trajectories
- Trains on 10, tests on 1 (repeated 11 times)
- 5 seeds per fold = 55 experiments per model
- Reports mean ± std over all folds

**Time**: ~2-3 hours (220 total model trainings)

---

## **Figure Regeneration**

All figures are generated automatically during experiments.

**Location**: `figures/` and `results_new/figures/`

**Manual regeneration** (if needed):
```python
# Individual figure scripts
python -m experiments.quick_run  # Generates basic comparison
python -m experiments.critical_experiments  # OOD, rollout figures
python -m experiments.final_phases  # Data efficiency, final comparison
```

---

## **Expected Runtimes**

| Experiment | CPU Time | GPU Time | Output Size |
|------------|----------|----------|-------------|
| Phase 1-2 (Basic) | 10 min | 3 min | 500 KB |
| Phase 3-5 (Critical) | 15 min | 5 min | 1 MB |
| Phase 6-9 (Final) | 20 min | 7 min | 2 MB |
| Improved PINN | 10 min | 3 min | 500 KB |
| Improved Rollout | 15 min | 5 min | 1 MB |
| Real Data LOO | 180 min | 60 min | 5 MB |
| **Total** | **~250 min** | **~83 min** | **~10 MB** |

**Note**: LOO is longest due to 220 model trainings (11 folds × 4 models × 5 seeds)

---

## **Verification Checklist**

After running `python -m experiments.run_all`, verify:

- [ ] `results_new/quick_results.json` exists
- [ ] `results_new/critical_experiments.json` exists  
- [ ] `results_new/all_phases_complete.json` exists
- [ ] `results_new/improved_rollout_results.json` exists
- [ ] `results_new/strong_residual_results.json` exists
- [ ] `figures/` contains 7 PNG files
- [ ] All JSON files have non-empty `mean` and `std` fields
- [ ] TCN RMSE ≈ 0.92 ± 0.46 m/s²
- [ ] PINN RMSE ≈ 1.29 ± 0.59 m/s²

---

## **Troubleshooting**

### **Issue: ImportError**
```
Solution: pip install -r requirements.txt --upgrade
```

### **Issue: CUDA out of memory**
```python
# Edit experiments/config.py
BATCH_SIZE = 16  # Reduce from 32
```

### **Issue: Slow CPU training**
```bash
# Use quick mode (1 seed only)
python -m experiments.run_all --quick
```

### **Issue: Real data not found**
```
Error: data/real/combined.npz not found

Solution: Real data is included in repo. If missing, regenerate from:
  data/real/*.npz (11 individual flight files)
```

---

## **Customization**

### **Change Random Seeds**
```bash
python -m experiments.run_all --seed 123
```

### **Run Specific Phase**
```bash
python -m experiments.run_all --phase 3  # Only phase 3
```

### **Skip Figure Generation**
```bash
python -m experiments.run_all --skip-figures
```

---

## **Dataset Generation**

Synthetic training data is generated on-the-fly during experiments.

**Manual generation** (if needed):
```python
from experiments.data_generation import generate_dataset

data = generate_dataset(
    n_trajectories=20,
    n_steps=600,
    wind_range=[0, 5],
    seed=42
)
```

**Real data** is in `data/real/` (pre-collected from PX4 SITL flights).

---

## **Differences from Paper**

### **Minor variations expected**:
1. **Random seed differences**: Results may vary by ±0.05 m/s² due to stochastic training
2. **Hardware differences**: CPU vs GPU may cause small numerical differences
3. **Library versions**: Minor version differences in PyTorch/NumPy acceptable

### **Statistical significance**:
All main claims (TCN > PINN, physics ≈1% gain) hold across any reasonable seed/hardware variation.

---

## **Contact**

For reproducibility issues:
- **GitHub Issues**: https://github.com/PrajwalK01/PINN/issues
- **Email**: [your-email]@[domain]

---

## **Citation**

If you use this code, please cite:

```bibtex
@article{flightlab2024pinn,
  title={Physics-Informed vs Temporal Convolutional Networks for Quadrotor Wind Estimation},
  author={[Your Name]},
  journal={[Venue]},
  year={2024}
}
```

---

## **License**

This project is licensed under the MIT License - see LICENSE file for details.

---

**Last Updated**: December 28, 2024  
**Repository**: https://github.com/PrajwalK01/PINN  
**Paper**: [ArXiv/Conference Link]

---

## **Acknowledgments**

- External review and improvement suggestions
- PX4 SITL for realistic flight simulation
- PyTorch and Scientific Python ecosystem
