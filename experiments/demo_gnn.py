"""
Demo GNN Training - Quick results for presentation
Trains GNN on subset of multi-vehicle data
"""
import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.gnn_quadrotor import QuadrotorGNN
from experiments.models import ImprovedResidualPINN, MLPBaseline

# Quick settings
EPOCHS = 30
NUM_DRONES = 3
MAX_SAMPLES = 500  # Limit dataset size for speed

def load_data():
    """Load multi-vehicle data"""
    data_dir = Path("data/multi_vehicle")
    sample_files = sorted(list(data_dir.glob("sample_*.npz")))[:MAX_SAMPLES]
    
    print(f"Loading {len(sample_files)} samples...")
    
    node_features, edge_indices, edge_features, targets = [], [], [], []
    
    for sample_file in sample_files:
        data = np.load(sample_file)
        if data['node_features'].shape[0] == NUM_DRONES:
            node_features.append(torch.tensor(data['node_features'], dtype=torch.float32))
            edge_indices.append(torch.tensor(data['edge_index'], dtype=torch.long))
            edge_features.append(torch.tensor(data['edge_features'], dtype=torch.float32))
            targets.append(torch.tensor(data['target'], dtype=torch.float32))
    
    print(f"  Loaded {len(node_features)} samples with {NUM_DRONES} drones")
    return node_features, edge_indices, edge_features, targets

def train_gnn(model, nf, ei, ef, tgt, epochs):
    """Train GNN"""
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    model.train()
    
    for epoch in range(epochs):
        total_loss = 0.0
        for i in range(len(nf)):
            optimizer.zero_grad()
            pred = model(nf[i], ei[i], ef[i])
            loss = torch.mean((pred - tgt[i])**2)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        
        if (epoch + 1) % 10 == 0:
            print(f"  Epoch {epoch+1}/{epochs}, Loss: {total_loss/len(nf):.6f}")
    
    return model

def eval_gnn(model, nf, ei, ef, tgt):
    """Evaluate GNN"""
    model.eval()
    total_mse = 0.0
    num_nodes = 0
    
    with torch.no_grad():
        for i in range(len(nf)):
            pred = model(nf[i], ei[i], ef[i])
            mse = torch.mean((pred - tgt[i])**2)
            total_mse += mse.item() * len(nf[i])
            num_nodes += len(nf[i])
    
    return np.sqrt(total_mse / num_nodes)

def train_independent(model, nf, tgt, epochs):
    """Train independent model"""
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    
    # Flatten data
    X = torch.cat([nf[i] for i in range(len(nf))], dim=0)
    y = torch.cat([tgt[i] for i in range(len(tgt))], dim=0)
    
    print(f"  Training on {len(X)} independent samples...")
    
    model.train()
    batch_size = 128
    
    for epoch in range(epochs):
        perm = torch.randperm(len(X))
        for i in range(0, len(X), batch_size):
            idx = perm[i:i+batch_size]
            optimizer.zero_grad()
            
            if isinstance(model, ImprovedResidualPINN):
                _, pred = model(X[idx])
            else:
                pred = model(X[idx])
            
            loss = torch.mean((pred - y[idx])**2)
            loss.backward()
            optimizer.step()
        
        if (epoch + 1) % 10 == 0:
            print(f"  Epoch {epoch+1}/{epochs}")
    
    return model

def eval_independent(model, nf, tgt):
    """Evaluate independent model"""
    X = torch.cat([nf[i] for i in range(len(nf))], dim=0)
    y = torch.cat([tgt[i] for i in range(len(tgt))], dim=0)
    
    model.eval()
    with torch.no_grad():
        if isinstance(model, ImprovedResidualPINN):
            _, pred = model(X)
        else:
            pred = model(X)
        
        mse = torch.mean((pred - y)**2)
        return np.sqrt(mse.item())

def main():
    print("="*70)
    print("DEMO GNN TRAINING - Quick Results for Presentation")
    print("="*70)
    
    # Load data
    node_features, edge_indices, edge_features, targets = load_data()
    
    # Split
    n_train = int(0.8 * len(node_features))
    
    train_nf, test_nf = node_features[:n_train], node_features[n_train:]
    train_ei, test_ei = edge_indices[:n_train], edge_indices[n_train:]
    train_ef, test_ef = edge_features[:n_train], edge_features[n_train:]
    train_tgt, test_tgt = targets[:n_train], targets[n_train:]
    
    print(f"\nTrain: {len(train_nf)} samples, Test: {len(test_nf)} samples")
    print(f"Settings: {EPOCHS} epochs, {NUM_DRONES} drones per sample\n")
    
    results = {}
    
    # 1. GNN
    print("1. Training GNN (Joint multi-vehicle)")
    print("-" * 70)
    gnn = QuadrotorGNN(node_feature_dim=10, hidden_dim=64, num_layers=2)
    gnn = train_gnn(gnn, train_nf, train_ei, train_ef, train_tgt, EPOCHS)
    gnn_rmse = eval_gnn(gnn, test_nf, test_ei, test_ef, test_tgt)
    print(f"  GNN Test RMSE: {gnn_rmse:.4f} m/s²\n")
    results['gnn'] = gnn_rmse
    
    # 2. Independent PINN
    print("2. Training Independent PINN")
    print("-" * 70)
    pinn = ImprovedResidualPINN(h=64)
    pinn = train_independent(pinn, train_nf, train_tgt, EPOCHS)
    pinn_rmse = eval_independent(pinn, test_nf, test_tgt)
    print(f"  Independent PINN Test RMSE: {pinn_rmse:.4f} m/s²\n")
    results['pinn'] = pinn_rmse
    
    # 3. Independent MLP
    print("3. Training Independent MLP")
    print("-" * 70)
    mlp = MLPBaseline(h=64)
    mlp = train_independent(mlp, train_nf, train_tgt, EPOCHS)
    mlp_rmse = eval_independent(mlp, test_nf, test_tgt)
    print(f"  Independent MLP Test RMSE: {mlp_rmse:.4f} m/s²\n")
    results['mlp'] = mlp_rmse
    
    # Summary
    print("="*70)
    print("RESULTS SUMMARY")
    print("="*70)
    print(f"{'Model':<20} {'Test RMSE (m/s²)':<20} {'vs PINN'}")
    print("-"*70)
    
    for name in ['gnn', 'pinn', 'mlp']:
        improvement = (pinn_rmse - results[name]) / pinn_rmse * 100
        print(f"{name.upper():<20} {results[name]:<20.4f} {improvement:+.1f}%")
    
    gnn_improvement = (pinn_rmse - gnn_rmse) / pinn_rmse * 100
    print(f"\nKey Finding: GNN achieves {gnn_improvement:.1f}% improvement")
    print(f"             by modeling inter-vehicle interactions")
    
    # Save
    Path("results_new").mkdir(exist_ok=True)
    with open("results_new/demo_gnn_results.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nSaved: results_new/demo_gnn_results.json")
    print("="*70)

if __name__ == '__main__':
    main()
