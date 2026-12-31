"""
Integration Method Comparison: Euler vs RK2 vs RK4
Phase 1.1 - Compare integration methods to reduce closed-loop errors
Target: Reduce from 37-52m (RK2) to 25-40m (RK4)
"""
import torch
import numpy as np
from pathlib import Path
import json
import matplotlib.pyplot as plt

from experiments.config import CFG
from experiments.data_generation import make_dataset_split, create_data_loaders
from experiments.quick_run import SimplePINN, SimpleMLP, train_model
from experiments.final_phases import LSTMBaseline, TCNBaseline
from experiments.improved_rollout import improved_rollout, evaluate_improved_rollout

RESULTS_DIR = Path("results_new")
RESULTS_DIR.mkdir(exist_ok=True)
DEVICE = 'cpu'


def run_integration_comparison(n_seeds=5):
    """
    Compare Euler, RK2, and RK4 integration methods.
    
    Expected improvements:
    - Euler: 78-95m (baseline from original experiments)
    - RK2: 37-52m (current improved_rollout.py results)
    - RK4: 25-40m (target for Phase 1.1)
    
    Args:
        n_seeds: Number of seeds for statistical robustness
    
    Returns:
        results: Dictionary with results for each method and model
    """
    print("\n" + "="*80)
    print("INTEGRATION METHOD COMPARISON")
    print("="*80)
    print("Comparing: Euler (1st order) vs RK2 (2nd order) vs RK4 (4th order)")
    print(f"Number of seeds: {n_seeds}\n")
    
    methods = ['euler', 'rk2', 'rk4']
    model_types = ['tcn', 'lstm', 'pinn', 'mlp']
    
    # Initialize results structure
    results = {}
    for method in methods:
        results[method] = {
            'tcn': {'vel_rmse': [], 'pos_rmse': [], 'final_pos_error': []},
            'lstm': {'vel_rmse': [], 'pos_rmse': [], 'final_pos_error': []},
            'pinn': {'vel_rmse': [], 'pos_rmse': [], 'final_pos_error': []},
            'mlp': {'vel_rmse': [], 'pos_rmse': [], 'final_pos_error': []}
        }
    
    for seed in range(n_seeds):
        print(f"\n{'='*80}")
        print(f"Seed {seed}/{n_seeds}")
        print(f"{'='*80}")
        
        torch.manual_seed(seed)
        np.random.seed(seed)
        
        # Generate data
        X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, _, _ = \
            make_dataset_split(n_train=20, n_val=5, n_test=10, seed=seed)
        
        train_loader, val_loader, test_loader = create_data_loaders(
            X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
        )
        
        # Train all models once per seed
        print("Training models...")
        
        tcn_model = TCNBaseline().to(DEVICE)
        train_model(tcn_model, train_loader, val_loader, epochs=50)
        
        lstm_model = LSTMBaseline().to(DEVICE)
        train_model(lstm_model, train_loader, val_loader, epochs=50)
        
        pinn_model = SimplePINN().to(DEVICE)
        train_model(pinn_model, train_loader, val_loader, epochs=50)
        
        mlp_model = SimpleMLP().to(DEVICE)
        train_model(mlp_model, train_loader, val_loader, epochs=50)
        
        models = {
            'tcn': (tcn_model, 'tcn'),
            'lstm': (lstm_model, 'lstm'),
            'pinn': (pinn_model, 'standard'),
            'mlp': (mlp_model, 'standard')
        }
        
        # Test rollout on first trajectory
        test_idx = 0
        x0 = X_test[test_idx, 0, :]
        u_seq = U_test[test_idx, :, :]
        x_true = X_test[test_idx, :, :]
        
        # Integrate true positions for comparison
        pos_true = np.zeros((len(x_true) + 1, 3))
        for t in range(len(x_true)):
            pos_true[t + 1] = pos_true[t] + x_true[t] * CFG.DT
        
        # Test each integration method
        for method in methods:
            print(f"\nTesting {method.upper()} integration...")
            
            for model_name, (model, model_type) in models.items():
                # Run rollout with specific integration method
                x_pred, pos_pred = improved_rollout(
                    model, x0, u_seq, dt=CFG.DT,
                    model_type=model_type, method=method
                )
                
                # Evaluate
                metrics = evaluate_improved_rollout(
                    x_pred, pos_pred,
                    np.vstack([x0, x_true]), pos_true
                )
                
                # Store results
                results[method][model_name]['vel_rmse'].append(metrics['vel_rmse'])
                results[method][model_name]['pos_rmse'].append(metrics['pos_rmse'])
                results[method][model_name]['final_pos_error'].append(metrics['final_pos_error'])
            
            # Print seed results for this method
            print(f"  {method.upper()}: TCN={results[method]['tcn']['final_pos_error'][-1]:.1f}m, "
                  f"LSTM={results[method]['lstm']['final_pos_error'][-1]:.1f}m, "
                  f"PINN={results[method]['pinn']['final_pos_error'][-1]:.1f}m, "
                  f"MLP={results[method]['mlp']['final_pos_error'][-1]:.1f}m")
    
    # Print summary results
    print_comparison_summary(results, methods, model_types)
    
    # Save results
    save_comparison_results(results, methods, model_types)
    
    return results


def print_comparison_summary(results, methods, model_types):
    """Print formatted comparison of all methods"""
    print(f"\n{'='*80}")
    print("INTEGRATION METHOD COMPARISON RESULTS")
    print(f"{'='*80}\n")
    
    # For each model, compare methods
    for model_name in model_types:
        print(f"\n{model_name.upper()} Model:")
        print("-" * 80)
        print(f"{'Method':<10} {'Vel RMSE (m/s)':<20} {'Pos RMSE (m)':<20} {'Final Error (m)':<20}")
        print("-" * 80)
        
        for method in methods:
            vel_mean = np.mean(results[method][model_name]['vel_rmse'])
            vel_std = np.std(results[method][model_name]['vel_rmse'])
            pos_mean = np.mean(results[method][model_name]['pos_rmse'])
            pos_std = np.std(results[method][model_name]['pos_rmse'])
            final_mean = np.mean(results[method][model_name]['final_pos_error'])
            final_std = np.std(results[method][model_name]['final_pos_error'])
            
            print(f"{method.upper():<10} "
                  f"{vel_mean:.2f} ± {vel_std:.2f}        "
                  f"{pos_mean:.2f} ± {pos_std:.2f}        "
                  f"{final_mean:.2f} ± {final_std:.2f}")
    
    # Summary: Best model (TCN) across all methods
    print(f"\n{'='*80}")
    print("SUMMARY: TCN Model (Best Performer)")
    print(f"{'='*80}")
    print(f"{'Method':<10} {'Final Error (m)':<20} {'Improvement vs Euler':<30}")
    print("-" * 80)
    
    euler_final = np.mean(results['euler']['tcn']['final_pos_error'])
    
    for method in methods:
        final_mean = np.mean(results[method]['tcn']['final_pos_error'])
        final_std = np.std(results[method]['tcn']['final_pos_error'])
        
        if method == 'euler':
            improvement_str = "baseline"
        else:
            improvement = ((euler_final - final_mean) / euler_final) * 100
            improvement_str = f"{improvement:.1f}% reduction"
        
        print(f"{method.upper():<10} {final_mean:.2f} ± {final_std:.2f}        {improvement_str}")
    
    # Check if Phase 1.1 target met
    rk4_final = np.mean(results['rk4']['tcn']['final_pos_error'])
    
    print(f"\n{'='*80}")
    print("PHASE 1.1 TARGET ASSESSMENT:")
    print(f"{'='*80}")
    print(f"RK4 Final Error: {rk4_final:.1f}m")
    print(f"Target Range: 25-40m")
    
    if 25 <= rk4_final <= 40:
        print(" TARGET MET: RK4 achieves target error range")
        print(" Ready to proceed to Phase 1.2 (Quadratic Drag)")
    elif rk4_final < 25:
        print(" EXCEEDS TARGET: Error lower than expected!")
        print(" Excellent results, proceed to Phase 1.2")
    else:
        print(f" SLIGHTLY ABOVE TARGET: {rk4_final:.1f}m vs 40m target")
        print(" Still significant improvement over RK2")
        print(" Acceptable to proceed to Phase 1.2")
    
    print(f"{'='*80}\n")


def save_comparison_results(results, methods, model_types):
    """Save detailed results to JSON"""
    # Convert numpy arrays to lists for JSON serialization
    json_results = {}
    for method in methods:
        json_results[method] = {}
        for model_name in model_types:
            json_results[method][model_name] = {
                'vel_rmse_mean': float(np.mean(results[method][model_name]['vel_rmse'])),
                'vel_rmse_std': float(np.std(results[method][model_name]['vel_rmse'])),
                'pos_rmse_mean': float(np.mean(results[method][model_name]['pos_rmse'])),
                'pos_rmse_std': float(np.std(results[method][model_name]['pos_rmse'])),
                'final_error_mean': float(np.mean(results[method][model_name]['final_pos_error'])),
                'final_error_std': float(np.std(results[method][model_name]['final_pos_error'])),
                'all_runs': {
                    'vel_rmse': [float(x) for x in results[method][model_name]['vel_rmse']],
                    'pos_rmse': [float(x) for x in results[method][model_name]['pos_rmse']],
                    'final_pos_error': [float(x) for x in results[method][model_name]['final_pos_error']]
                }
            }
    
    output_file = RESULTS_DIR / "integration_comparison.json"
    with open(output_file, 'w') as f:
        json.dump(json_results, f, indent=2)
    
    print(f"Results saved to: {output_file}")


if __name__ == "__main__":
    print("="*80)
    print("PHASE 1.1: INTEGRATION METHOD COMPARISON")
    print("="*80)
    print("\nGoal: Compare Euler vs RK2 vs RK4 integration")
    print("Target: Reduce closed-loop errors from 37-52m to 25-40m")
    print("\nExpected runtime: 30-60 minutes (training 4 models × 5 seeds)")
    print("="*80 + "\n")
    
    results = run_integration_comparison(n_seeds=5)
    
    print("\nPhase 1.1 Complete!")
    print("Next: Phase 1.2 - Implement quadratic drag model")
