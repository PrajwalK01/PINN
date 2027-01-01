"""
Quick Phase 2 test - 1 trajectory only with 2 seeds
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import json

import numpy as np
import torch

from experiments.data_generation import create_data_loaders, make_dataset_split
from experiments.improved_pinn import (
    StrongResidualPINN,
    evaluate_model_rmse,
    train_strong_residual_pinn,
)

DEVICE = 'cpu'

print("\n" + "="*70)
print("PHASE 2 QUICK TEST: Improved Residual PINN (1 trajectory, 2 seeds)")
print("="*70 + "\n")

results = []

for seed in range(2):
    print(f"\n--- Seed {seed} ---")
    torch.manual_seed(seed)
    np.random.seed(seed)
    
    # Generate data (1 trajectory)
    X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, _, _ = \
        make_dataset_split(n_train=1, n_val=5, n_test=10, seed=seed)
    
    train_loader, val_loader, test_loader = create_data_loaders(
        X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
    )
    
    # Train Phase 2 improved PINN
    model = StrongResidualPINN(max_residual_ratio=0.08).to(DEVICE)
    history = train_strong_residual_pinn(model, train_loader, val_loader,
                                        epochs=150, verbose=True)
    
    # Evaluate
    rmse = evaluate_model_rmse(model, test_loader)
    final_ratio = history['physics_ratio'][-1]
    
    results.append({
        'rmse': rmse,
        'ratio': final_ratio
    })
    
    print(f"\nRMSE: {rmse:.4f}")
    print(f"Physics Ratio: {final_ratio:.4f}")

# Summary
rmses = [r['rmse'] for r in results]
ratios = [r['ratio'] for r in results]

print(f"\n{'='*70}")
print("PHASE 2 RESULTS (1 trajectory, 2 seeds):")
print(f"RMSE: {np.mean(rmses):.4f} ± {np.std(rmses):.4f}")
print(f"Physics Ratio: {np.mean(ratios):.4f}")
print(f"{'='*70}")

# Save
Path("results_new").mkdir(exist_ok=True)
output = {
    'rmse_mean': float(np.mean(rmses)),
    'rmse_std': float(np.std(rmses)),
    'ratio_mean': float(np.mean(ratios)),
    'all_rmse': [float(x) for x in rmses]
}

with open("results_new/quick_phase2_test.json", 'w') as f:
    json.dump(output, f, indent=2)

print("\nSaved to: results_new/quick_phase2_test.json")
print("\nIf this works without errors, run full Phase 2:")
print("python experiments/improved_pinn.py")
