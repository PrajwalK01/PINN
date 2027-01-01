"""
Quick Phase 1 Test - Fast version to verify implementation works
Runs with 2 seeds and fewer iterations for quick feedback
"""

import json
from pathlib import Path

from residual_annealing_pinn import compare_models_low_data

print("\nQUICK PHASE 1 TEST (2 seeds, 400 iterations)")
print("="*60)

# Test with 3 trajectories only
results = compare_models_low_data(
    n_trajectories=3,
    iters=400,  # Half the normal
    seeds=(0, 1)  # Only 2 seeds for speed
)

# Save
output_path = Path("results_new/quick_phase1_test.json")
output_path.parent.mkdir(exist_ok=True)

with open(output_path, 'w') as f:
    json.dump(results, f, indent=2)

print(f"\nResults saved to: {output_path}")
print("\nIf PINN improvement > 5%, Phase 1 is working correctly!")
print("Run full version with: python experiments/residual_annealing_pinn.py")
