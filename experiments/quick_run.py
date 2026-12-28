"""
Simplified experimental run - focus on core results
"""
import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
from pathlib import Path
import json

from experiments.config import CFG
from experiments.data_generation import make_dataset_split, create_data_loaders

# Results directory
RESULTS_DIR = Path("results_new")
RESULTS_DIR.mkdir(exist_ok=True)

DEVICE = 'cpu'  # Use CPU for compatibility
print(f"Using device: {DEVICE}")


# Simplified models
class SimplePINN(nn.Module):
    """Simplified PINN for quick experiments"""
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(6, 128),  # Input: [v(3), u(3)]
            nn.Tanh(),
            nn.Linear(128, 128),
            nn.Tanh(),
            nn.Linear(128, 3)   # Output: acceleration
        )
        self.c_d = nn.Parameter(torch.tensor(0.5))
    
    def forward(self, x, u):
        # x: [B, T, 3], u: [B, T, 3]
        # Flatten time dimension
        B, T = x.shape[:2]
        x_flat = x.reshape(-1, 3)
        u_flat = u.reshape(-1, 3)
        
        # Concatenate features
        features = torch.cat([x_flat, u_flat], dim=-1)
        
        # Predict acceleration
        a_pred = self.net(features)
        
        # Reshape back
        a_pred = a_pred.reshape(B, T, 3)
        
        return a_pred


class SimpleMLP(nn.Module):
    """Simplified MLP baseline"""
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(6, 128),
            nn.Tanh(),
            nn.Linear(128, 128),
            nn.Tanh(),
            nn.Linear(128, 3)
        )
    
    def forward(self, x, u):
        B, T = x.shape[:2]
        x_flat = x.reshape(-1, 3)
        u_flat = u.reshape(-1, 3)
        features = torch.cat([x_flat, u_flat], dim=-1)
        a_pred = self.net(features)
        return a_pred.reshape(B, T, 3)


def train_model(model, train_loader, val_loader, epochs=50, lr=2e-3):
    """Simple training loop"""
    optimizer = optim.Adam(model.parameters(), lr=lr)
    
    best_val_loss = float('inf')
    patience_counter = 0
    patience = 15
    
    for epoch in range(epochs):
        # Train
        model.train()
        train_loss = 0.0
        for x, u, a in train_loader:
            x, u, a = x.to(DEVICE), u.to(DEVICE), a.to(DEVICE)
            
            optimizer.zero_grad()
            a_pred = model(x, u)
            loss = torch.mean((a_pred - a) ** 2)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            train_loss += loss.item()
        
        train_loss /= len(train_loader)
        
        # Validate
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for x, u, a in val_loader:
                x, u, a = x.to(DEVICE), u.to(DEVICE), a.to(DEVICE)
                a_pred = model(x, u)
                loss = torch.mean((a_pred - a) ** 2)
                val_loss += loss.item()
        
        val_loss /= len(val_loader)
        
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= patience:
                break
    
    return best_val_loss


def evaluate_model(model, test_loader):
    """Evaluate on test set"""
    model.eval()
    rmse = 0.0
    n = 0
    
    with torch.no_grad():
        for x, u, a in test_loader:
            x, u, a = x.to(DEVICE), u.to(DEVICE), a.to(DEVICE)
            a_pred = model(x, u)
            rmse += torch.sqrt(torch.mean((a_pred - a) ** 2)).item()
            n += 1
    
    return rmse / n


def run_experiments():
    """Run simplified experiments"""
    
    print("\n" + "="*80)
    print("SIMPLIFIED EXPERIMENTAL RUN")
    print("="*80 + "\n")
    
    # Phase 1: Basic comparison (5 seeds)
    print("Phase 1: PINN vs MLP comparison (5 seeds)")
    print("-" * 80)
    
    pinn_results = []
    mlp_results = []
    
    for seed in [0, 1, 2, 3, 4]:
        print(f"\nSeed {seed}:")
        
        # Generate data
        X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, _, _ = \
            make_dataset_split(n_train=20, n_val=5, n_test=10, seed=seed)
        
        train_loader, val_loader, test_loader = create_data_loaders(
            X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
        )
        
        # Train PINN
        pinn = SimplePINN().to(DEVICE)
        train_model(pinn, train_loader, val_loader, epochs=50)
        pinn_rmse = evaluate_model(pinn, test_loader)
        pinn_results.append(pinn_rmse)
        
        # Train MLP
        mlp = SimpleMLP().to(DEVICE)
        train_model(mlp, train_loader, val_loader, epochs=50)
        mlp_rmse = evaluate_model(mlp, test_loader)
        mlp_results.append(mlp_rmse)
        
        print(f"  PINN RMSE: {pinn_rmse:.4f}")
        print(f"  MLP RMSE: {mlp_rmse:.4f}")
    
    pinn_mean = np.mean(pinn_results)
    pinn_std = np.std(pinn_results)
    mlp_mean = np.mean(mlp_results)
    mlp_std = np.std(mlp_results)
    
    print(f"\n" + "="*80)
    print("PHASE 1 RESULTS:")
    print(f"  PINN: {pinn_mean:.4f} ± {pinn_std:.4f} m/s²")
    print(f"  MLP:  {mlp_mean:.4f} ± {mlp_std:.4f} m/s²")
    print(f"  Improvement: {((mlp_mean - pinn_mean) / mlp_mean * 100):.1f}%")
    print("="*80 + "\n")
    
    # Phase 2: Data efficiency
    print("Phase 2: Data efficiency (5 seeds × 5 sizes)")
    print("-" * 80)
    
    data_sizes = [1, 2, 5, 10, 20]
    pinn_data_eff = {size: [] for size in data_sizes}
    mlp_data_eff = {size: [] for size in data_sizes}
    
    for size in data_sizes:
        print(f"\nData size: {size} trajectories")
        
        for seed in [0, 1, 2, 3, 4]:
            X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, _, _ = \
                make_dataset_split(n_train=size, n_val=5, n_test=10, seed=seed)
            
            train_loader, val_loader, test_loader = create_data_loaders(
                X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
            )
            
            # PINN
            pinn = SimplePINN().to(DEVICE)
            train_model(pinn, train_loader, val_loader, epochs=50)
            pinn_rmse = evaluate_model(pinn, test_loader)
            pinn_data_eff[size].append(pinn_rmse)
            
            # MLP
            mlp = SimpleMLP().to(DEVICE)
            train_model(mlp, train_loader, val_loader, epochs=50)
            mlp_rmse = evaluate_model(mlp, test_loader)
            mlp_data_eff[size].append(mlp_rmse)
        
        p_m = np.mean(pinn_data_eff[size])
        p_s = np.std(pinn_data_eff[size])
        m_m = np.mean(mlp_data_eff[size])
        m_s = np.std(mlp_data_eff[size])
        print(f"  PINN: {p_m:.4f} ± {p_s:.4f}")
        print(f"  MLP:  {m_m:.4f} ± {m_s:.4f}")
    
    print(f"\n" + "="*80)
    print("PHASE 2 RESULTS:")
    print(f"{'Size':<8} {'PINN RMSE':<20} {'MLP RMSE':<20}")
    print("-" * 80)
    for size in data_sizes:
        p_m = np.mean(pinn_data_eff[size])
        p_s = np.std(pinn_data_eff[size])
        m_m = np.mean(mlp_data_eff[size])
        m_s = np.std(mlp_data_eff[size])
        print(f"{size:<8} {p_m:.4f} ± {p_s:.4f}      {m_m:.4f} ± {m_s:.4f}")
    print("="*80 + "\n")
    
    # Save results
    results = {
        'phase1': {
            'pinn': {'mean': float(pinn_mean), 'std': float(pinn_std), 'values': [float(v) for v in pinn_results]},
            'mlp': {'mean': float(mlp_mean), 'std': float(mlp_std), 'values': [float(v) for v in mlp_results]}
        },
        'phase2': {
            'data_sizes': data_sizes,
            'pinn': {str(k): [float(v) for v in vals] for k, vals in pinn_data_eff.items()},
            'mlp': {str(k): [float(v) for v in vals] for k, vals in mlp_data_eff.items()}
        }
    }
    
    with open(RESULTS_DIR / "quick_results.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nResults saved to {RESULTS_DIR}/quick_results.json")
    print("\n" + "="*80)
    print("EXPERIMENTS COMPLETE!")
    print("="*80)


if __name__ == "__main__":
    run_experiments()
