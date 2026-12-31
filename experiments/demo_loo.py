"""
Demo LOO - Just 3 folds for quick presentation results
"""
import numpy as np
import torch
import torch.nn as nn
from pathlib import Path
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.models import ImprovedResidualPINN, MLPBaseline, LSTMBaseline, TCNBaseline

# Ultra-fast settings
WINDOW_SIZE = 10
HIDDEN_DIM = 64  # Smaller
EPOCHS = 30  # Faster
N_SEEDS = 2  # Just 2
BATCH_SIZE = 128  # Bigger batches
N_FOLDS = 3  # Only 3 folds

def set_seed(seed):
    np.random.seed(seed)
    torch.manual_seed(seed)

def prepare_dataset(trajectories):
    X_list, y_list = [], []
    for traj in trajectories:
        vm, u, am = traj['vm'], traj['u'], traj['am']
        features = np.concatenate([vm, u[:, :3]], axis=1)
        for i in range(WINDOW_SIZE, len(features)):
            X_list.append(features[i-WINDOW_SIZE:i])
            y_list.append(am[i])
    return np.array(X_list), np.array(y_list)

def train_eval(model_type, X_train, y_train, X_test, y_test):
    models = {
        'pinn': ImprovedResidualPINN(h=HIDDEN_DIM),
        'mlp': MLPBaseline(h=HIDDEN_DIM),
        'lstm': LSTMBaseline(h=HIDDEN_DIM),
        'tcn': TCNBaseline(num_channels=[32, 64], kernel_size=3)
    }
    model = models[model_type]
    
    X_tr = torch.tensor(X_train, dtype=torch.float32)
    y_tr = torch.tensor(y_train, dtype=torch.float32)
    X_te = torch.tensor(X_test, dtype=torch.float32)
    y_te = torch.tensor(y_test, dtype=torch.float32)
    
    if model_type in ['pinn', 'mlp']:
        X_tr = X_tr.reshape(X_tr.shape[0], -1)
        X_te = X_te.reshape(X_te.shape[0], -1)
    
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    model.train()
    
    for epoch in range(EPOCHS):
        perm = torch.randperm(len(X_tr))
        for i in range(0, len(X_tr), BATCH_SIZE):
            idx = perm[i:i+BATCH_SIZE]
            optimizer.zero_grad()
            
            if model_type == 'pinn':
                _, y_pred = model(X_tr[idx])
            elif model_type == 'lstm':
                y_pred, _ = model(X_tr[idx])
                y_pred = y_pred[:, -1, :]
            else:
                y_pred = model(X_tr[idx])
            
            loss = torch.mean((y_pred - y_tr[idx])**2)
            loss.backward()
            optimizer.step()
    
    model.eval()
    with torch.no_grad():
        if model_type == 'pinn':
            _, y_pred = model(X_te)
        elif model_type == 'lstm':
            y_pred, _ = model(X_te)
            y_pred = y_pred[:, -1, :]
        else:
            y_pred = model(X_te)
        
        return float(torch.sqrt(torch.mean((y_pred - y_te)**2)))

def main():
    print("="*70)
    print("DEMO LOO VALIDATION - Quick Results for Presentation")
    print("="*70)
    
    data = np.load("data/real/combined.npz")
    trajectories = [{'vm': data['vm'][i], 'u': data['u'][i], 'am': data['am'][i]} 
                    for i in range(data['vm'].shape[0])]
    
    print(f"\nRunning {N_FOLDS} folds × 4 models × {N_SEEDS} seeds = {N_FOLDS*4*N_SEEDS} experiments")
    print(f"Settings: {EPOCHS} epochs, batch={BATCH_SIZE}, hidden={HIDDEN_DIM}\n")
    
    results = {m: [] for m in ['pinn', 'mlp', 'lstm', 'tcn']}
    
    for fold in range(N_FOLDS):
        print(f"Fold {fold+1}/{N_FOLDS}")
        
        test_traj = [trajectories[fold]]
        train_trajs = trajectories[:fold] + trajectories[fold+1:]
        
        X_train, y_train = prepare_dataset(train_trajs)
        X_test, y_test = prepare_dataset(test_traj)
        
        for model in ['pinn', 'mlp', 'lstm', 'tcn']:
            rmses = []
            for seed in range(N_SEEDS):
                set_seed(seed)
                rmse = train_eval(model, X_train, y_train, X_test, y_test)
                rmses.append(rmse)
                results[model].append(rmse)
            print(f"  {model.upper()}: {np.mean(rmses):.4f} m/s²")
    
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    
    summary = {}
    for model in ['tcn', 'lstm', 'pinn', 'mlp']:
        rmses = results[model]
        summary[model] = {
            'mean': float(np.mean(rmses)),
            'std': float(np.std(rmses))
        }
        print(f"{model.upper():<10} {summary[model]['mean']:.4f} ± {summary[model]['std']:.4f} m/s²")
    
    Path("results_new").mkdir(exist_ok=True)
    with open("results_new/demo_loo_results.json", 'w') as f:
        json.dump(summary, f, indent=2)
    
    print("\nSaved: results_new/demo_loo_results.json")
    print("="*70)

if __name__ == '__main__':
    main()
