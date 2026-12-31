"""
Real Data Leave-One-Out Cross-Validation

Trains PINN, TCN, LSTM, MLP on real PX4 flight data with LOO validation.
Addresses external review requirement for real-flight quantitative results.
"""

import numpy as np
import torch
import torch.nn as nn
from pathlib import Path
import json
from typing import Dict, List, Tuple
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import existing models and config
from experiments.models import ImprovedResidualPINN, MLPBaseline, LSTMBaseline, TCNBaseline
from experiments.config import *

# Set device
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

# Constants for LOO
WINDOW_SIZE = CFG.K  # Use same window size as training
HIDDEN_DIM = 128
EPOCHS_REAL_DATA = 100
BATCH_SIZE = 32
LEARNING_RATE = 0.001

# Set random seed for reproducibility
def set_seed(seed: int = 42):
  np.random.seed(seed)
  torch.manual_seed(seed)
  if torch.cuda.is_available():
    torch.cuda.manual_seed_all(seed)

def load_real_data(data_path: str = "data/real/combined.npz") -> Dict:
  """
  Load real PX4 flight data

  Returns:
    dict with keys: 'vm' (velocity measurements),
                   'u' (control inputs),
                   'am' (acceleration measurements)
  """
  print(f"Loading real data from: {data_path}")
  data = np.load(data_path)

  # Verify keys
  required_keys = ['vm', 'u', 'am']
  for key in required_keys:
    if key not in data:
      raise KeyError(f"Missing required key: {key}")

  print(f"  vm shape: {data['vm'].shape}")
  print(f"  u shape: {data['u'].shape}")
  print(f"  am shape: {data['am'].shape}")

  # Assuming data format: [n_trajectories, timesteps, features]
  # Need to split into individual trajectories
  n_trajectories = data['vm'].shape[0] if data['vm'].ndim == 3 else 1

  if n_trajectories == 1 and data['vm'].ndim == 2:
    # Single long trajectory, need to split
    # Assume each trajectory is 600 timesteps
    traj_length = 600
    vm_all = data['vm']
    u_all = data['u']
    am_all = data['am']

    n_trajectories = len(vm_all) // traj_length

    trajectories = []
    for i in range(n_trajectories):
      start = i * traj_length
      end = start + traj_length
      trajectories.append({
        'vm': vm_all[start:end],
        'u': u_all[start:end],
        'am': am_all[start:end]
      })
  else:
    # Already split into trajectories
    trajectories = [
      {
        'vm': data['vm'][i],
        'u': data['u'][i],
        'am': data['am'][i]
      }
      for i in range(n_trajectories)
    ]

  print(f"Loaded {len(trajectories)} trajectories")
  return trajectories


def prepare_dataset(trajectories: List[Dict], window_size: int = 10) -> Tuple:
  """
  Prepare dataset from trajectories with sliding windows

  Returns:
    X: input features [N, window_size, 6]
    y: target accelerations [N, 3]
  """
  X_list = []
  y_list = []

  for traj in trajectories:
    vm = traj['vm']  # [T, 3]
    u = traj['u']    # [T, 4] or [T, 3]
    am = traj['am']  # [T, 3]

    # Combine velocity and control as features
    if u.shape[1] == 4:
      u = u[:, :3]  # Take first 3 controls if 4D

    features = np.concatenate([vm, u], axis=1)  # [T, 6]

    # Create sliding windows
    for i in range(window_size, len(features)):
      window = features[i-window_size:i]  # [window_size, 6]
      target = am[i]  # [3]

      X_list.append(window)
      y_list.append(target)

  X = np.array(X_list)
  y = np.array(y_list)

  return X, y


def train_on_fold(model_type: str, train_trajectories: List[Dict],
                  test_trajectory: Dict, seed: int) -> Dict:
  """
  Train model on training trajectories and evaluate on test trajectory

  Args:
    model_type: 'pinn', 'mlp', 'lstm', or 'tcn'
    train_trajectories: List of training trajectory dicts
    test_trajectory: Single test trajectory dict
    seed: Random seed

  Returns:
    dict with 'train_rmse', 'test_rmse', 'model_type', 'seed'
  """
  set_seed(seed)

  # Prepare datasets
  X_train, y_train = prepare_dataset(train_trajectories, window_size=WINDOW_SIZE)
  X_test, y_test = prepare_dataset([test_trajectory], window_size=WINDOW_SIZE)

  print(f"    Train: {X_train.shape}, Test: {X_test.shape}")

  # Create model
  if model_type == 'pinn':
    model = ImprovedResidualPINN(h=HIDDEN_DIM)
  elif model_type == 'mlp':
    model = MLPBaseline(h=HIDDEN_DIM)
  elif model_type == 'lstm':
    model = LSTMBaseline(h=HIDDEN_DIM)
  elif model_type == 'tcn':
    model = TCNBaseline(num_channels=[64, 128, 256], kernel_size=3)
  else:
    raise ValueError(f"Unknown model type: {model_type}")

  # Convert to tensors and reshape for models expecting [B, T, C]
  X_train_t = torch.tensor(X_train, dtype=torch.float32)  # [N, window_size, 6]
  y_train_t = torch.tensor(y_train, dtype=torch.float32)  # [N, 3]
  X_test_t = torch.tensor(X_test, dtype=torch.float32)
  y_test_t = torch.tensor(y_test, dtype=torch.float32)

  # For PINN and MLP, flatten the window
  if model_type in ['pinn', 'mlp']:
    X_train_flat = X_train_t.reshape(X_train_t.shape[0], -1)  # [N, window_size*6]
    X_test_flat = X_test_t.reshape(X_test_t.shape[0], -1)
  else:
    X_train_flat = X_train_t
    X_test_flat = X_test_t

  # Simple training loop
  print(f"    Training {model_type.upper()}...")
  optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
  model.train()
  
  epochs = 100  # Reduced for speed
  batch_size = 32
  
  for epoch in range(epochs):
    # Mini-batch training
    perm = torch.randperm(len(X_train_flat))
    total_loss = 0.0
    
    for i in range(0, len(X_train_flat), batch_size):
      idx = perm[i:i+batch_size]
      X_batch = X_train_flat[idx]
      y_batch = y_train_t[idx]
      
      optimizer.zero_grad()
      
      # Forward pass (handle different model outputs)
      if model_type == 'pinn':
        w_hat, delta_a = model(X_batch)
        # For LOO, just use delta_a as acceleration prediction
        y_pred = delta_a
      elif model_type == 'lstm':
        y_pred, _ = model(X_batch)
        y_pred = y_pred[:, -1, :]  # Take last timestep
      else:  # MLP or TCN
        y_pred = model(X_batch)
      
      loss = torch.mean((y_pred - y_batch)**2)
      loss.backward()
      optimizer.step()
      
      total_loss += loss.item()
    
    if (epoch + 1) % 20 == 0:
      print(f"      Epoch {epoch+1}/{epochs}, Loss: {total_loss/len(X_train_flat):.6f}")

  # Evaluate
  model.eval()
  with torch.no_grad():
    # Training set
    if model_type == 'pinn':
      w_hat, delta_a = model(X_train_flat)
      y_pred_train = delta_a
    elif model_type == 'lstm':
      y_pred_train, _ = model(X_train_flat)
      y_pred_train = y_pred_train[:, -1, :]
    else:
      y_pred_train = model(X_train_flat)

    train_rmse = float(torch.sqrt(torch.mean((y_pred_train - y_train_t)**2)))

    # Test set
    if model_type == 'pinn':
      w_hat, delta_a = model(X_test_flat)
      y_pred_test = delta_a
    elif model_type == 'lstm':
      y_pred_test, _ = model(X_test_flat)
      y_pred_test = y_pred_test[:, -1, :]
    else:
      y_pred_test = model(X_test_flat)

    test_rmse = float(torch.sqrt(torch.mean((y_pred_test - y_test_t)**2)))

  return {
    'model_type': model_type,
    'seed': seed,
    'train_rmse': train_rmse,
    'test_rmse': test_rmse,
    'n_train': len(X_train),
    'n_test': len(X_test)
  }


def run_leave_one_out(data_path: str = "data/real/combined.npz",
                      n_seeds: int = 5) -> Dict:
  """
  Run Leave-One-Out cross-validation on real data

  For each of 11 trajectories:
    - Train on 10 trajectories
    - Test on 1 trajectory
    - Repeat for 5 seeds

  Returns:
    dict with results for all models and folds
  """
  print("="*80)
  print("REAL DATA LEAVE-ONE-OUT CROSS-VALIDATION")
  print("="*80)

  # Load data
  trajectories = load_real_data(data_path)
  n_trajectories = len(trajectories)

  if n_trajectories < 2:
    print(f"ERROR: Need at least 2 trajectories, got {n_trajectories}")
    return {}

  print(f"\nRunning LOO on {n_trajectories} trajectories with {n_seeds} seeds")
  print(f"Total experiments: {n_trajectories} folds × 4 models × {n_seeds} seeds = {n_trajectories*4*n_seeds}")

  # Store all results
  all_results = {
    'pinn': [],
    'mlp': [],
    'lstm': [],
    'tcn': []
  }

  # For each fold (leave one out)
  for fold in range(n_trajectories):
    print(f"\n{'='*80}")
    print(f"FOLD {fold+1}/{n_trajectories} - Holding out trajectory {fold}")
    print(f"{'='*80}")

    # Split data
    test_traj = trajectories[fold]
    train_trajs = trajectories[:fold] + trajectories[fold+1:]

    print(f"Training trajectories: {len(train_trajs)}")
    print(f"Test trajectory: 1")

    # For each model type
    for model_type in ['pinn', 'mlp', 'lstm', 'tcn']:
      print(f"\n  --- {model_type.upper()} ---")

      fold_results = []

      # For each seed
      for seed in range(n_seeds):
        print(f"  Seed {seed}...")

        result = train_on_fold(
          model_type, train_trajs, test_traj, seed
        )
        result['fold'] = fold

        fold_results.append(result)

        print(f"    Train RMSE: {result['train_rmse']:.4f} m/s²")
        print(f"    Test RMSE: {result['test_rmse']:.4f} m/s²")

      # Store results for this fold
      all_results[model_type].extend(fold_results)

      # Compute mean for this fold across seeds
      mean_test = np.mean([r['test_rmse'] for r in fold_results])
      std_test = np.std([r['test_rmse'] for r in fold_results])
      print(f"  Fold {fold} {model_type.upper()}: {mean_test:.4f} ± {std_test:.4f} m/s²")

  return all_results


def compute_summary_statistics(all_results: Dict) -> Dict:
  """
  Compute summary statistics across all folds and seeds

  Returns:
    dict with mean, std, min, max for each model
  """
  summary = {}

  for model_type, results in all_results.items():
    test_rmses = [r['test_rmse'] for r in results]

    summary[model_type] = {
      'mean': float(np.mean(test_rmses)),
      'std': float(np.std(test_rmses)),
      'min': float(np.min(test_rmses)),
      'max': float(np.max(test_rmses)),
      'n_experiments': len(test_rmses)
    }

  return summary


def main():
  """Main execution"""
  print(f"Using device: {DEVICE}")

  # Run LOO
  results = run_leave_one_out(
    data_path="data/real/combined.npz",
    n_seeds=5
  )

  if not results:
    print("No results generated. Check data path.")
    return

  # Compute summary
  summary = compute_summary_statistics(results)

  # Print summary
  print("\n" + "="*80)
  print("SUMMARY: Real Data LOO Results (Mean ± Std over all folds and seeds)")
  print("="*80)
  print(f"{'Model':<10} {'Test RMSE (m/s²)':<20} {'Min':<10} {'Max':<10} {'N':<5}")
  print("-"*80)

  for model_type in ['tcn', 'lstm', 'pinn', 'mlp']:
    stats = summary[model_type]
    print(f"{model_type.upper():<10} {stats['mean']:.4f} ± {stats['std']:.4f}       "
          f"{stats['min']:.4f}     {stats['max']:.4f}     {stats['n_experiments']}")

  # Find best model
  best_model = min(summary.items(), key=lambda x: x[1]['mean'])[0]
  print(f"\nBest model: {best_model.upper()}")

  # Statistical significance test (TCN vs PINN)
  from scipy import stats as scipy_stats
  tcn_rmses = [r['test_rmse'] for r in results['tcn']]
  pinn_rmses = [r['test_rmse'] for r in results['pinn']]

  t_stat, p_value = scipy_stats.ttest_rel(tcn_rmses, pinn_rmses)
  print(f"\nStatistical Test (paired t-test, TCN vs PINN):")
  print(f"  t-statistic: {t_stat:.4f}")
  print(f"  p-value: {p_value:.4f}")
  if p_value < 0.05:
    winner = "TCN" if np.mean(tcn_rmses) < np.mean(pinn_rmses) else "PINN"
    print(f"  Result: {winner} significantly better (p < 0.05)")
  else:
    print(f"  Result: No significant difference (p >= 0.05)")

  # Save results
  output_path = Path("results_new/real_data_loo_results.json")
  output_path.parent.mkdir(exist_ok=True)

  output_data = {
    'summary': summary,
    'all_results': results,
    'config': {
      'window_size': WINDOW_SIZE,
      'hidden_dim': HIDDEN_DIM,
      'n_seeds': 5,
      'epochs': EPOCHS_REAL_DATA
    }
  }

  with open(output_path, 'w') as f:
    json.dump(output_data, f, indent=2)

  print(f"\nResults saved to: {output_path}")
  print("="*80)
  print("REAL DATA LOO VALIDATION COMPLETE")
  print("="*80)


if __name__ == '__main__':
  main()
