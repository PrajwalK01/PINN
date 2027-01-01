"""
REAL Improved Residual PINN - Forces physics to do actual work
This is what we should have done from the start.
"""
import torch
import torch.nn as nn
import numpy as np
from pathlib import Path
import json
import sys

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from experiments.config import CFG
from experiments.data_generation import make_dataset_split, create_data_loaders
from experiments.physics import physics_acceleration_t

RESULTS_DIR = Path("results_new")
RESULTS_DIR.mkdir(exist_ok=True)
DEVICE = 'cpu'


class StrongResidualPINN(nn.Module):
    """
    Improved Residual PINN - more stable version
    Forces physics to do the heavy lifting with better control
    """
    def __init__(self, max_residual_ratio=0.08):
        super().__init__()

        # Smaller and more constrained residual network
        self.residual_net = nn.Sequential(
            nn.Linear(6, 32),
            nn.Tanh(),
            nn.Linear(32, 32),
            nn.Tanh(),
            nn.Linear(32, 3)
        )

        # Very small initialization
        for layer in self.residual_net:
            if isinstance(layer, nn.Linear):
                nn.init.normal_(layer.weight, std=0.0005)
                nn.init.zeros_(layer.bias)

        # Learnable drag coefficient (bounded)
        self.c_d = nn.Parameter(torch.tensor(0.45))

        self.max_residual_ratio = max_residual_ratio
        self.current_residual_scale = 0.08

    def forward(self, x, u):
        B, T = x.shape[:2]

        # Physics acceleration (forced)
        w_zero = torch.zeros_like(x)
        a_physics = physics_acceleration_t(u, x, w_zero, self.c_d, 0.02)

        # Residual
        x_flat = x.reshape(-1, 3)
        u_flat = u.reshape(-1, 3)
        features = torch.cat([x_flat, u_flat], dim=-1)
        delta_a = self.residual_net(features).reshape(B, T, 3)

        # Soft clamp residual relative to physics
        a_physics_norm = torch.norm(a_physics, dim=-1, keepdim=True) + 1e-8
        delta_a_scaled = delta_a * (self.current_residual_scale * a_physics_norm)

        # Extra soft bound
        delta_a_scaled = torch.tanh(delta_a_scaled / 0.5) * 0.5 * a_physics_norm * self.current_residual_scale

        a_total = a_physics + delta_a_scaled
        return a_total, a_physics, delta_a_scaled

    def set_residual_scale(self, scale):
        self.current_residual_scale = scale


def residual_annealing_schedule(epoch, total_epochs):
    """Slower and smoother annealing - finish at 80% of training"""
    alpha = min(1.0, epoch / (total_epochs * 0.8))  # finish annealing at 80% of training
    return 0.08 * (1 - alpha) + 0.015 * alpha


def train_strong_residual_pinn(model, train_loader, val_loader, epochs=150, verbose=True):
    """Train with improved stability and better annealing"""
    optimizer = torch.optim.Adam(model.parameters(), lr=8e-4, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    history = {
        'train_loss': [],
        'val_loss': [],
        'physics_ratio': [],
        'c_d': []
    }

    best_val_loss = float('inf')
    best_state = None
    patience = 25
    patience_counter = 0

    for epoch in range(epochs):
        scale = residual_annealing_schedule(epoch, epochs)
        model.set_residual_scale(scale)

        # ---- Train ----
        model.train()
        train_loss = 0.0
        physics_ratio_sum = 0.0
        n_batches = 0

        for x, u, a_true in train_loader:
            x, u, a_true = x.to(DEVICE), u.to(DEVICE), a_true.to(DEVICE)

            optimizer.zero_grad()
            a_pred, a_physics, delta_a = model(x, u)

            loss_data = torch.mean((a_pred - a_true) ** 2)
            loss_res = torch.mean(delta_a ** 2) * 0.5   # extra residual penalty

            loss = loss_data + loss_res
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.5)
            optimizer.step()

            with torch.no_grad():
                ratio = torch.norm(delta_a) / (torch.norm(a_physics) + 1e-8)
                physics_ratio_sum += ratio.item()

            train_loss += loss.item()
            n_batches += 1

        avg_train_loss = train_loss / n_batches
        avg_physics_ratio = physics_ratio_sum / n_batches

        # ---- Validation ----
        model.eval()
        val_loss = 0.0
        n_val = 0
        with torch.no_grad():
            for x, u, a_true in val_loader:
                x, u, a_true = x.to(DEVICE), u.to(DEVICE), a_true.to(DEVICE)
                a_pred, _, _ = model(x, u)
                val_loss += torch.mean((a_pred - a_true)**2).item()
                n_val += 1
        avg_val_loss = val_loss / n_val

        history['train_loss'].append(avg_train_loss)
        history['val_loss'].append(avg_val_loss)
        history['physics_ratio'].append(avg_physics_ratio)
        history['c_d'].append(model.c_d.item())

        scheduler.step()

        # Save best
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1

        if verbose and (epoch + 1) % 20 == 0:
            print(f"Epoch {epoch+1:3d} | Train: {avg_train_loss:.5f} | Val: {avg_val_loss:.5f} | "
                  f"Ratio: {avg_physics_ratio:.4f} | Scale: {scale:.3f}")

        if patience_counter >= patience:
            if verbose:
                print(f"Early stopping at epoch {epoch+1}")
            break

    # Load best model
    if best_state is not None:
        model.load_state_dict(best_state)

    return history


def evaluate_model_rmse(model, test_loader):
    """Evaluate RMSE"""
    model.eval()
    rmse = 0.0
    n = 0

    with torch.no_grad():
        for x, u, a_true in test_loader:
            x, u, a_true = x.to(DEVICE), u.to(DEVICE), a_true.to(DEVICE)
            a_pred, _, _ = model(x, u)
            rmse += torch.sqrt(torch.mean((a_pred - a_true) ** 2)).item()
            n += 1

    return rmse / n


def run_strong_residual_experiments(n_seeds=5):
    """
    Run experiments with STRONG residual PINN that forces physics.
    Target: Beat MLP by 15-20% at low data (1-5 trajectories)
    """
    print("\n" + "="*80)
    print("STRONG RESIDUAL PINN EXPERIMENTS")
    print("Goal: Show clear physics advantage through forced residual bounds")
    print("="*80 + "\n")

    # Test at different data sizes (focused on low-data scenarios)
    data_sizes = [1, 3, 5]
    n_test_seeds = 3  # Use 3 seeds for faster results

    strong_pinn_results = {size: [] for size in data_sizes}

    for size in data_sizes:
        print(f"\n{'='*80}")
        print(f"Training with {size} trajectories")
        print(f"{'='*80}")

        for seed in range(n_test_seeds):
            print(f"\nSeed {seed}:")
            torch.manual_seed(seed)
            np.random.seed(seed)

            # Generate data
            X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, _, _ = \
                make_dataset_split(n_train=size, n_val=5, n_test=10, seed=seed)

            train_loader, val_loader, test_loader = create_data_loaders(
                X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
            )

            # Train STRONG residual PINN
            strong_model = StrongResidualPINN(max_residual_ratio=0.08).to(DEVICE)
            history = train_strong_residual_pinn(strong_model, train_loader, val_loader,
                                                epochs=150, verbose=False)
            strong_rmse = evaluate_model_rmse(strong_model, test_loader)
            strong_pinn_results[size].append(strong_rmse)

            final_ratio = history['physics_ratio'][-1]
            final_cd = history['c_d'][-1]

            print(f"  Strong PINN: {strong_rmse:.4f} | Ratio: {final_ratio:.4f} | c_d: {final_cd:.4f}")

    # Aggregate and report
    print(f"\n{'='*80}")
    print("STRONG RESIDUAL PINN RESULTS")
    print(f"{'='*80}")
    print(f"\n{'Data Size':<12} {'RMSE (mean±std)':<25} {'Improvement'}")
    print("-"*80)

    for size in data_sizes:
        strong_mean = np.mean(strong_pinn_results[size])
        strong_std = np.std(strong_pinn_results[size])
        
        # Just show results for now (comparison with MLP requires that data)
        print(f"{size:<12} {strong_mean:.4f} ± {strong_std:.4f}")

    # Save results
    results = {
        'strong_pinn': {str(k): [float(v) for v in vals] for k, vals in strong_pinn_results.items()},
        'data_sizes': data_sizes
    }

    with open(RESULTS_DIR / "strong_residual_results.json", 'w') as f:
        json.dump(results, f, indent=2)

    print(f"\nResults saved to: results_new/strong_residual_results.json")
    print("="*80 + "\n")

    return results


if __name__ == "__main__":
    print("="*80)
    print("PHASE 2: IMPROVED RESIDUAL PINN")
    print("="*80)

    results = run_strong_residual_experiments(n_seeds=5)

    print("\n" + "="*80)
    print("Phase 2 Complete!")
    print("="*80)
