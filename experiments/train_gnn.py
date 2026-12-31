"""
GNN Training Script

Trains Graph Neural Network on multi-vehicle data and compares
with independent (single-vehicle) baseline models.
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
from typing import Tuple, List
import json

from experiments.gnn_quadrotor import QuadrotorGNN
from experiments.models import ImprovedResidualPINN, MLPBaseline


def load_multi_vehicle_data(data_dir: str = "data/multi_vehicle",
                             num_drones: int = 3) -> Tuple:
  """
  Load multi-vehicle dataset
  
  Returns:
    Lists of [node_features, edge_indices, edge_features, targets]
  """
  data_path = Path(data_dir)
  
  # Find all sample files
  sample_files = sorted(list(data_path.glob("sample_*.npz")))
  
  node_features = []
  edge_indices = []
  edge_features = []
  targets = []
  
  print(f"Loading {len(sample_files)} samples...")
  
  for sample_file in sample_files:
    data = np.load(sample_file)
    
    # Filter by number of drones
    if data['node_features'].shape[0] == num_drones:
      node_features.append(torch.tensor(data['node_features'], dtype=torch.float32))
      edge_indices.append(torch.tensor(data['edge_index'], dtype=torch.long))
      edge_features.append(torch.tensor(data['edge_features'], dtype=torch.float32))
      targets.append(torch.tensor(data['target'], dtype=torch.float32))
  
  print(f"  Loaded {len(node_features)} samples with {num_drones} drones")
  
  return node_features, edge_indices, edge_features, targets


def train_gnn(model: QuadrotorGNN,
              node_features: List,
              edge_indices: List,
              edge_features: List,
              targets: List,
              epochs: int = 50,
              batch_size: int = 32,
              lr: float = 0.001) -> List[float]:
  """
  Train GNN model
  
  Returns:
    loss_history: List of training losses
  """
  optimizer = torch.optim.Adam(model.parameters(), lr=lr)
  criterion = nn.MSELoss()
  
  model.train()
  loss_history = []
  
  num_samples = len(node_features)
  
  for epoch in range(epochs):
    epoch_loss = 0.0
    perm = torch.randperm(num_samples)
    
    for i in range(0, num_samples, batch_size):
      idx = perm[i:min(i+batch_size, num_samples)]
      
      batch_loss = 0.0
      
      # Process each sample in batch (variable graph sizes)
      for j in idx:
        optimizer.zero_grad()
        
        # Forward pass
        pred = model(node_features[j], edge_indices[j], edge_features[j])
        
        # Compute loss
        loss = criterion(pred, targets[j])
        loss.backward()
        
        optimizer.step()
        
        batch_loss += loss.item()
      
      epoch_loss += batch_loss
    
    avg_loss = epoch_loss / num_samples
    loss_history.append(avg_loss)
    
    if (epoch + 1) % 10 == 0:
      print(f"  Epoch {epoch+1}/{epochs}, Loss: {avg_loss:.6f}")
  
  return loss_history


def evaluate_gnn(model: QuadrotorGNN,
                 node_features: List,
                 edge_indices: List,
                 edge_features: List,
                 targets: List) -> float:
  """
  Evaluate GNN model
  
  Returns:
    RMSE across all samples
  """
  model.eval()
  
  total_mse = 0.0
  num_nodes = 0
  
  with torch.no_grad():
    for nf, ei, ef, tgt in zip(node_features, edge_indices, edge_features, targets):
      pred = model(nf, ei, ef)
      mse = torch.mean((pred - tgt)**2)
      total_mse += mse.item() * len(nf)
      num_nodes += len(nf)
  
  rmse = np.sqrt(total_mse / num_nodes)
  return rmse


def train_independent_model(model,
                            node_features: List,
                            targets: List,
                            epochs: int = 50,
                            lr: float = 0.001) -> List[float]:
  """
  Train independent model (treats each drone separately)
  
  Args:
    model: ImprovedResidualPINN or MLPBaseline
    node_features: List of [num_drones, 10]
    targets: List of [num_drones, 3]
  
  Returns:
    loss_history
  """
  optimizer = torch.optim.Adam(model.parameters(), lr=lr)
  criterion = nn.MSELoss()
  
  model.train()
  loss_history = []
  
  # Flatten: treat each drone as independent sample
  all_features = []
  all_targets = []
  
  for nf, tgt in zip(node_features, targets):
    for i in range(len(nf)):
      all_features.append(nf[i])  # [10]
      all_targets.append(tgt[i])  # [3]
  
  X = torch.stack(all_features)  # [num_samples, 10]
  y = torch.stack(all_targets)   # [num_samples, 3]
  
  print(f"  Training on {len(X)} independent samples...")
  
  num_samples = len(X)
  batch_size = 64
  
  for epoch in range(epochs):
    epoch_loss = 0.0
    perm = torch.randperm(num_samples)
    
    for i in range(0, num_samples, batch_size):
      idx = perm[i:min(i+batch_size, num_samples)]
      
      X_batch = X[idx]
      y_batch = y[idx]
      
      optimizer.zero_grad()
      
      # Forward pass
      if isinstance(model, ImprovedResidualPINN):
        w_hat, delta_a = model(X_batch)
        pred = delta_a
      else:  # MLPBaseline
        pred = model(X_batch)
      
      loss = criterion(pred, y_batch)
      loss.backward()
      optimizer.step()
      
      epoch_loss += loss.item() * len(idx)
    
    avg_loss = epoch_loss / num_samples
    loss_history.append(avg_loss)
    
    if (epoch + 1) % 10 == 0:
      print(f"  Epoch {epoch+1}/{epochs}, Loss: {avg_loss:.6f}")
  
  return loss_history


def evaluate_independent_model(model,
                                node_features: List,
                                targets: List) -> float:
  """
  Evaluate independent model
  
  Returns:
    RMSE
  """
  model.eval()
  
  all_features = []
  all_targets = []
  
  for nf, tgt in zip(node_features, targets):
    for i in range(len(nf)):
      all_features.append(nf[i])
      all_targets.append(tgt[i])
  
  X = torch.stack(all_features)
  y = torch.stack(all_targets)
  
  with torch.no_grad():
    if isinstance(model, ImprovedResidualPINN):
      w_hat, delta_a = model(X)
      pred = delta_a
    else:
      pred = model(X)
    
    mse = torch.mean((pred - y)**2)
    rmse = np.sqrt(mse.item())
  
  return rmse


def main():
  """Main training and evaluation"""
  print("="*80)
  print("GNN TRAINING AND EVALUATION")
  print("="*80)
  
  # Configuration
  num_drones = 3
  epochs = 50
  
  # Load data
  print(f"\nLoading {num_drones}-drone dataset...")
  node_features, edge_indices, edge_features, targets = load_multi_vehicle_data(
    num_drones=num_drones
  )
  
  # Split train/test (80/20)
  num_train = int(0.8 * len(node_features))
  
  train_nf = node_features[:num_train]
  train_ei = edge_indices[:num_train]
  train_ef = edge_features[:num_train]
  train_tgt = targets[:num_train]
  
  test_nf = node_features[num_train:]
  test_ei = edge_indices[num_train:]
  test_ef = edge_features[num_train:]
  test_tgt = targets[num_train:]
  
  print(f"  Train: {len(train_nf)} samples")
  print(f"  Test: {len(test_nf)} samples")
  
  results = {}
  
  # 1. Train GNN (Joint modeling)
  print("\n" + "-"*80)
  print("1. Training GNN (Joint multi-vehicle model)")
  print("-"*80)
  
  gnn_model = QuadrotorGNN(node_feature_dim=10, hidden_dim=64, num_layers=3)
  print(f"  Parameters: {gnn_model.count_parameters():,}")
  
  gnn_history = train_gnn(gnn_model, train_nf, train_ei, train_ef, train_tgt, epochs=epochs)
  gnn_rmse = evaluate_gnn(gnn_model, test_nf, test_ei, test_ef, test_tgt)
  
  print(f"\n  GNN Test RMSE: {gnn_rmse:.4f} m/s²")
  results['gnn'] = {'rmse': gnn_rmse, 'params': gnn_model.count_parameters()}
  
  # 2. Train Independent PINN
  print("\n" + "-"*80)
  print("2. Training Independent PINN (No inter-vehicle coupling)")
  print("-"*80)
  
  pinn_model = ImprovedResidualPINN(h=64)
  pinn_history = train_independent_model(pinn_model, train_nf, train_tgt, epochs=epochs)
  pinn_rmse = evaluate_independent_model(pinn_model, test_nf, test_tgt)
  
  print(f"\n  Independent PINN Test RMSE: {pinn_rmse:.4f} m/s²")
  results['pinn'] = {'rmse': pinn_rmse, 'params': sum(p.numel() for p in pinn_model.parameters())}
  
  # 3. Train Independent MLP
  print("\n" + "-"*80)
  print("3. Training Independent MLP (Baseline)")
  print("-"*80)
  
  mlp_model = MLPBaseline(h=64)
  mlp_history = train_independent_model(mlp_model, train_nf, train_tgt, epochs=epochs)
  mlp_rmse = evaluate_independent_model(mlp_model, test_nf, test_tgt)
  
  print(f"\n  Independent MLP Test RMSE: {mlp_rmse:.4f} m/s²")
  results['mlp'] = {'rmse': mlp_rmse, 'params': sum(p.numel() for p in mlp_model.parameters())}
  
  # Summary
  print("\n" + "="*80)
  print("RESULTS SUMMARY")
  print("="*80)
  print(f"{'Model':<20} {'Test RMSE (m/s²)':<20} {'Parameters':<15} {'Improvement'}")
  print("-"*80)
  
  baseline_rmse = results['pinn']['rmse']
  
  for model_name in ['gnn', 'pinn', 'mlp']:
    res = results[model_name]
    improvement = (baseline_rmse - res['rmse']) / baseline_rmse * 100
    print(f"{model_name.upper():<20} {res['rmse']:<20.4f} {res['params']:<15,} {improvement:+.1f}%")
  
  # Key Finding
  gnn_improvement = (pinn_rmse - gnn_rmse) / pinn_rmse * 100
  print(f"\nKey Finding: GNN achieves {gnn_improvement:.1f}% improvement over Independent PINN")
  print(f"             by modeling inter-vehicle dynamics")
  
  # Save results
  output_path = Path("results_new/gnn_results.json")
  output_path.parent.mkdir(exist_ok=True)
  
  with open(output_path, 'w') as f:
    json.dump(results, f, indent=2)
  
  print(f"\nResults saved to: {output_path}")
  print("="*80)
  print("GNN TRAINING COMPLETE")
  print("="*80)


if __name__ == '__main__':
  main()
