"""
Quick Leave-One-Out Validation for Presentation
Runs faster with reduced epochs and seeds
"""

import numpy as np
import torch
import torch.nn as nn
from pathlib import Path
import json
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.models import ImprovedResidualPINN, MLPBaseline, LSTMBaseline, TCNBaseline
from experiments.config import CFG

# Quick settings for presentation
WINDOW_SIZE = 10
HIDDEN_DIM = 128
EPOCHS = 50  # Reduced from 100
N_SEEDS = 3  # Reduced from 5
BATCH_SIZE = 64  # Increased for speed

def set_seed(seed: int = 42):
    np.random.seed(seed)
    torch.manual_seed(seed)

def load_real_data():
    """Load real PX4 flight data"""
    data_path = "data/real/combined.npz"
    print(f"Loading: {data_path}")
    data = np.load(data_path)
    
    trajectories = [
        {
            'vm': data['vm'][i],
            'u': data['u'][i],
            'am': data['am'][i]
        }
        for i in range(data['vm'].shape[0])
    ]
    
    print(f"Loaded {len(trajectories)} trajectories")
    return trajectories

def prepare_dataset(trajectories, window_size=10):
    """Create sliding windows"""
    X_list, y_list = [], []
    
    for traj in trajectories:
        vm, u, am = traj['vm'], traj['u'], traj['am']
        features = np.concatenate([vm, u[:, :3]], axis=1)  # [T, 6]
        
        for i in range(window_size, len(features)):
            X_list.append(features[i-window_size:i])
            y_list.append(am[i])
    
    return np.array(X_list), np.array(y_list)

def train_model(model_type, X_train, y_train, X_test, y_test):
    """Train and evaluate model"""
    # Create model
    if model_type == 'pinn':
        model = ImprovedResidualPINN(h=HIDDEN_DIM)
    elif model_type == 'mlp':
        model = MLPBaseline(h=HIDDEN_DIM)
    elif model_type == 'lstm':
        model = LSTMBaseline(h=HIDDEN_DIM)
    else:  # tcn
        model = TCNBaseline(num_channels=[64, 128], kernel_size=3)
    
    # Convert to tensors
    X_train_t = torch.tensor(X_train, dtype=torch.float32)
    y_train_t = torch.tensor(y_train, dtype=torch.float32)
    X_test_t = torch.tensor(X_test, dtype=torch.float32)
    y_test_t = torch.tensor(y_test, dtype=torch.float32)
    
    # Flatten for PINN/MLP
    if model_type in ['pinn', 'mlp']:
        X_train_flat = X_train_t.reshape(X_train_t.shape[0], -1)
        X_test_flat = X_test_t.reshape(X_test_t.shape[0], -1)
    else:
        X_train_flat = X_train_t
        X_test_flat = X_test_t
    
    # Train
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    model.train()
    
    for epoch in range(EPOCHS):
        perm = torch.randperm(len(X_train_flat))
        total_loss = 0.0
        
        for i in range(0, len(X_train_flat), BATCH_SIZE):
            idx = perm[i:i+BATCH_SIZE]
            X_batch = X_train_flat[idx]
            y_batch = y_train_t[idx]
            
            optimizer.zero_grad()
            
            if model_type == 'pinn':
                w_hat, delta_a = model(X_batch)
                y_pred = delta_a
            elif model_type == 'lstm':
                y_pred, _ = model(X_batch)
                y_pred = y_pred[:, -1, :]
            else:
                y_pred = model(X_batch)
            
            loss = torch.mean((y_pred - y_batch)**2)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
    
    # Evaluate
    model.eval()
    with torch.no_grad():
        if model_type == 'pinn':
            _, y_pred_test = model(X_test_flat)
        elif model_type == 'lstm':
            y_pred_test, _ = model(X_test_flat)
            y_pred_test = y_pred_test[:, -1, :]
        else:
            y_pred_test = model(X_test_flat)
        
        test_rmse = float(torch.sqrt(torch.mean((y_pred_test - y_test_t)**2)))
    
    return test_rmse

def run_quick_loo():
    """Run fast LOO validation"""
    print("="*80)
    print("QUICK LOO VALIDATION (For Presentation)")
    print("="*80)
    
    trajectories = load_real_data()
    n_traj = len(trajectories)
    
    print(f"\nSettings: {N_SEEDS} seeds, {EPOCHS} epochs per model")
    print(f"Total: {n_traj} folds × 4 models × {N_SEEDS} seeds = {n_traj*4*N_SEEDS} experiments\n")
    
    results = {'pinn': [], 'mlp': [], 'lstm': [], 'tcn': []}
    
    for fold in range(n_traj):
        print(f"\nFold {fold+1}/{n_traj} - Test trajectory {fold}")
        
        test_traj = trajectories[fold]
        train_trajs = trajectories[:fold] + trajectories[fold+1:]
        
        X_train, y_train = prepare_dataset(train_trajs, WINDOW_SIZE)
        X_test, y_test = prepare_dataset([test_traj], WINDOW_SIZE)
        
        for model_type in ['pinn', 'mlp', 'lstm', 'tcn']:
            fold_rmses = []
            
            for seed in range(N_SEEDS):
                set_seed(seed)
                rmse = train_model(model_type, X_train, y_train, X_test, y_test)
                fold_rmses.append(rmse)
                results[model_type].append({'fold': fold, 'seed': seed, 'test_rmse': rmse})
            
            mean_rmse = np.mean(fold_rmses)
            print(f"  {model_type.upper()}: {mean_rmse:.4f} m/s²")
    
    # Summary
    print("\n" + "="*80)
    print("SUMMARY (Mean ± Std across all folds)")
    print("="*80)
    
    summary = {}
    for model_type in ['tcn', 'lstm', 'pinn', 'mlp']:
        rmses = [r['test_rmse'] for r in results[model_type]]
        summary[model_type] = {
            'mean': float(np.mean(rmses)),
            'std': float(np.std(rmses)),
            'min': float(np.min(rmses)),
            'max': float(np.max(rmses))
        }
        
        print(f"{model_type.upper():<10} {summary[model_type]['mean']:.4f} ± {summary[model_type]['std']:.4f} m/s²")
    
    # Save results
    output_path = Path("results_new/quick_loo_results.json")
    output_path.parent.mkdir(exist_ok=True)
    
    with open(output_path, 'w') as f:
        json.dump({'summary': summary, 'all_results': results}, f, indent=2)
    
    print(f"\nResults saved: {output_path}")
    print("="*80)
    
    return summary

if __name__ == '__main__':
    run_quick_loo()
