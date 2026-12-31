"""
Quick GNN Demo - Uses pre-generated multi-vehicle trajectories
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

EPOCHS = 25
NUM_DRONES = 3

def load_multi_vehicle_file(filename="data/multi_vehicle/multi_vehicle_3drones_15traj.npz"):
    """Load pre-generated multi-vehicle data"""
    print(f"Loading: {filename}")
    data = np.load(filename)
    
    # Data format: trajectories × timesteps × drones × features
    all_states = data['all_states']  # [n_traj, T, num_drones, 13]
    all_controls = data['all_controls']  # [n_traj, T, num_drones, 4]
    
    print(f"  Shape: {all_states.shape}")
    print(f"  Drones: {all_states.shape[2]}")
    print(f"  Trajectories: {all_states.shape[0]}")
    
    # Extract features and create graph data
    node_features = []
    targets = []
    
    n_traj, T, n_drones, _ = all_states.shape
    
    # Use timesteps 10-100 for training (skip initial transient)
    for traj_idx in range(n_traj):
        for t in range(10, min(T-1, 100)):
            # Node features: [velocity (3), control (3), relative_pos_sum (3), count (1)] = 10
            nodes = []
            tgts = []
            
            for drone_idx in range(n_drones):
                # Velocity
                vel = all_states[traj_idx, t, drone_idx, 3:6]
                
                # Control (first 3 dimensions)
                ctrl = all_controls[traj_idx, t, drone_idx, :3]
                
                # Relative positions to other drones (simplified: sum of distances)
                pos_self = all_states[traj_idx, t, drone_idx, :3]
                rel_pos_sum = np.zeros(3)
                count = 0
                for other_idx in range(n_drones):
                    if other_idx != drone_idx:
                        pos_other = all_states[traj_idx, t, other_idx, :3]
                        rel_pos_sum += (pos_other - pos_self)
                        count += 1
                
                # Node feature: [vel(3), ctrl(3), rel_pos_sum(3), count(1)]
                node_feat = np.concatenate([vel, ctrl, rel_pos_sum, [count]])
                nodes.append(node_feat)
                
                # Target: acceleration at t+1
                acc = all_states[traj_idx, t+1, drone_idx, 6:9]
                tgts.append(acc)
            
            node_features.append(torch.tensor(np.array(nodes), dtype=torch.float32))
            targets.append(torch.tensor(np.array(tgts), dtype=torch.float32))
    
    # Create edge indices (fully connected graph)
    edge_index = []
    for i in range(n_drones):
        for j in range(n_drones):
            if i != j:
                edge_index.append([i, j])
    edge_index = torch.tensor(edge_index, dtype=torch.long).T  # [2, num_edges]
    
    # Edge features (all ones for simplicity)
    num_edges = edge_index.shape[1]
    edge_features = torch.ones(num_edges, 1, dtype=torch.float32)
    
    # Replicate edge info for each sample
    edge_indices = [edge_index for _ in range(len(node_features))]
    edge_features_list = [edge_features for _ in range(len(node_features))]
    
    print(f"  Created {len(node_features)} graph samples")
    return node_features, edge_indices, edge_features_list, targets

def train_gnn(model, nf, ei, ef, tgt, epochs):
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
            avg_loss = total_loss / len(nf)
            print(f"  Epoch {epoch+1}/{epochs}, Loss: {avg_loss:.6f}")
    
    return model

def eval_gnn(model, nf, ei, ef, tgt):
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
    optimizer = torch.optim.Adam(model.parameters(), lr=0.002)
    X = torch.cat([nf[i] for i in range(len(nf))], dim=0)
    y = torch.cat([tgt[i] for i in range(len(tgt))], dim=0)
    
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
    X = torch.cat([nf[i] for i in range(len(nf))], dim=0)
    y = torch.cat([tgt[i] for i in range(len(tgt))], dim=0)
    
    model.eval()
    with torch.no_grad():
        if isinstance(model, ImprovedResidualPINN):
            _, pred = model(X)
        else:
            pred = model(X)
        
        return np.sqrt(torch.mean((pred - y)**2).item())

def main():
    print("="*70)
    print("GNN TRAINING - Multi-Vehicle Wind Estimation")
    print("="*70)
    
    # Load
    nf, ei, ef, tgt = load_multi_vehicle_file()
    
    # Split
    n_train = int(0.8 * len(nf))
    train_nf, test_nf = nf[:n_train], nf[n_train:]
    train_ei, test_ei = ei[:n_train], ei[n_train:]
    train_ef, test_ef = ef[:n_train], ef[n_train:]
    train_tgt, test_tgt = tgt[:n_train], tgt[n_train:]
    
    print(f"\nTrain: {len(train_nf)} samples, Test: {len(test_nf)} samples\n")
    
    results = {}
    
    # 1. GNN
    print("1. GNN (Joint multi-vehicle modeling)")
    print("-" * 70)
    gnn = QuadrotorGNN(node_feature_dim=10, hidden_dim=64, num_layers=2)
    gnn = train_gnn(gnn, train_nf, train_ei, train_ef, train_tgt, EPOCHS)
    gnn_rmse = eval_gnn(gnn, test_nf, test_ei, test_ef, test_tgt)
    print(f"  GNN Test RMSE: {gnn_rmse:.4f} m/s²\n")
    results['gnn'] = gnn_rmse
    
    # 2. PINN
    print("2. Independent PINN (No fleet interaction)")
    print("-" * 70)
    pinn = ImprovedResidualPINN(h=64)
    pinn = train_independent(pinn, train_nf, train_tgt, EPOCHS)
    pinn_rmse = eval_independent(pinn, test_nf, test_tgt)
    print(f"  PINN Test RMSE: {pinn_rmse:.4f} m/s²\n")
    results['pinn'] = pinn_rmse
    
    # 3. MLP
    print("3. Independent MLP (Baseline)")
    print("-" * 70)
    mlp = MLPBaseline(h=64)
    mlp = train_independent(mlp, train_nf, train_tgt, EPOCHS)
    mlp_rmse = eval_independent(mlp, test_nf, test_tgt)
    print(f"  MLP Test RMSE: {mlp_rmse:.4f} m/s²\n")
    results['mlp'] = mlp_rmse
    
    # Summary
    print("="*70)
    print("PHASE 3 GNN RESULTS")
    print("="*70)
    print(f"{'Model':<20} {'Test RMSE (m/s²)':<20} {'vs Independent'}")
    print("-"*70)
    
    for name in ['gnn', 'pinn', 'mlp']:
        improvement = (pinn_rmse - results[name]) / pinn_rmse * 100
        print(f"{name.upper():<20} {results[name]:<20.4f} {improvement:+.1f}%")
    
    improvement = (pinn_rmse - gnn_rmse) / pinn_rmse * 100
    print(f"\nGNN achieves {improvement:.1f}% improvement over independent PINN")
    print("by modeling inter-vehicle wake and downwash effects")
    
    # Save
    Path("results_new").mkdir(exist_ok=True)
    with open("results_new/phase3_gnn_results.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nSaved: results_new/phase3_gnn_results.json")
    print("="*70)

if __name__ == '__main__':
    main()
