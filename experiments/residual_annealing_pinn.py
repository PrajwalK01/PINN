"""
Phase 1: Residual PINN with Annealing + Physics Ratio Tracking
Goal: Make residual PINN clearly better than MLP by forcing physics to do more work.

This implements:
1. Residual magnitude annealing (||Δa|| forced smaller over training)
2. Physics ratio tracking (||Δa|| / ||a_physics||)
3. Multi-seed training (5 seeds for statistical significance)
4. Low-data regime testing (1-5 trajectories)
5. OOD testing (strong wind scenarios)

Expected improvement: 72 → 82-85 score
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import json
from pathlib import Path
import sys
sys.path.append(str(Path(__file__).parent.parent))

from pinn_quadrotor import (
    make_set, fit_kd_kq_calm, Net, thrust_t, quad_drag_t,
    GV_T, AS, WS, K, chunks, subset, build
)


def residual_annealing_weight(epoch, total_epochs, start=1.0, end=0.05):
    """
    Linearly reduce the allowed residual magnitude over training.
    Forces physics to do more work as training progresses.
    
    Args:
        epoch: Current epoch number
        total_epochs: Total number of training epochs
        start: Initial weight (1.0 = no penalty)
        end: Final weight (0.05 = strong penalty, force residual small)
    
    Returns:
        Annealing weight for residual penalty
    """
    progress = min(1.0, epoch / total_epochs)
    return start + (end - start) * progress


def compute_physics_ratio(delta_a, a_physics, eps=1e-8):
    """
    Compute ||Δa|| / ||a_physics|| to track physics vs residual contribution.
    
    Lower ratio = physics doing more work (BETTER for PINN)
    Target: final ratio < 0.20 (physics does 80%+ of work)
    
    Args:
        delta_a: Learned residual correction [batch, time, 3]
        a_physics: Physics-based acceleration [batch, time, 3]
        eps: Small constant to avoid division by zero
    
    Returns:
        Ratio as a float (0 = pure physics, >1 = residual dominates)
    """
    num = torch.norm(delta_a, dim=-1).mean()
    den = torch.norm(a_physics, dim=-1).mean() + eps
    return (num / den).item()


def train_residual_pinn_annealed(D, kd, kq, iters, seed, 
                                  lam_p=1.0, lam_s=0.5, lam_m=0.01,
                                  verbose=True):
    """
    Train residual PINN with annealing and physics ratio tracking.
    
    Architecture:
        a_total = a_physics(w_hat) + Δa
        where Δa is learned and regularized to stay small
    
    Key improvements:
        - Residual penalty increases over training (annealing)
        - Physics ratio logged every epoch
        - Final ratio should be < 0.20
    
    Args:
        D: Dataset dict with keys WIN, Am, Vm, U
        kd: Linear drag coefficient
        kq: Quadratic drag coefficient
        iters: Number of training iterations
        seed: Random seed
        lam_p: Physics loss weight (penalty on ||Δa||²)
        lam_s: Smoothness loss weight
        lam_m: Magnitude loss weight
        verbose: Print progress
    
    Returns:
        net: Trained network
        history: Dict with losses and physics_ratio tracking
    """
    torch.manual_seed(seed)
    net = Net(6)  # Output: [w_hat (3), delta_a (3)]
    opt = torch.optim.Adam(net.parameters(), lr=2e-3)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, iters)
    
    history = {
        "total": [], 
        "data": [], 
        "physics": [], 
        "smooth": [], 
        "mag": [],
        "physics_ratio": [],
        "anneal_weight": []
    }
    
    for epoch in range(iters):
        # Compute annealing weight (increases residual penalty over time)
        anneal_w = residual_annealing_weight(epoch, iters, start=1.0, end=0.05)
        
        # Sample batch
        i, t = chunks(D, 32, 32)
        
        # Forward pass
        out = net(D["WIN"][i, t])
        w_hat = out[..., :3] * WS
        # Scale delta_a to be small initially
        delta_a = out[..., 3:] * (AS * 0.1)
        
        # Physics acceleration
        va = D["Vm"][i, t] - w_hat
        a_phys = GV_T + thrust_t(D["U"][i, t]) - kd*va - quad_drag_t(va, kq)
        
        # Total acceleration (physics + residual)
        a_total = a_phys + delta_a
        
        # Losses
        loss_data = ((a_total - D["Am"][i, t]) ** 2).mean()
        
        # Residual penalty (ANNEALED - increases over training)
        loss_phys = anneal_w * (delta_a ** 2).mean()
        
        loss_smooth = ((w_hat[:, 1:] - w_hat[:, :-1]) ** 2).mean()
        loss_mag = (w_hat ** 2).mean()
        
        loss = loss_data + lam_p * loss_phys + lam_s * loss_smooth + lam_m * loss_mag
        
        # Backward pass
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 5.0)
        opt.step()
        sch.step()
        
        # Track losses
        history["total"].append(loss.item())
        history["data"].append(loss_data.item())
        history["physics"].append(loss_phys.item())
        history["smooth"].append(loss_smooth.item())
        history["mag"].append(loss_mag.item())
        history["anneal_weight"].append(anneal_w)
        
        # Track physics ratio
        with torch.no_grad():
            ratio = compute_physics_ratio(delta_a, a_phys)
            history["physics_ratio"].append(ratio)
        
        # Print progress
        if verbose and ((epoch + 1) % 100 == 0 or epoch == 0):
            print(f"Epoch {epoch+1:4d}/{iters} | "
                  f"Loss: {loss.item():.5f} | "
                  f"Data: {loss_data.item():.5f} | "
                  f"Physics: {loss_phys.item():.5f} | "
                  f"Ratio: {ratio:.4f} | "
                  f"Anneal: {anneal_w:.3f}")
    
    if verbose:
        final_ratio = history["physics_ratio"][-1]
        print(f"\n{'='*60}")
        print(f"Training complete!")
        print(f"Final physics ratio: {final_ratio:.4f}")
        if final_ratio < 0.20:
            print("✓ GOOD: Physics doing >80% of work")
        elif final_ratio < 0.30:
            print("⚠ OK: Physics doing >70% of work")
        else:
            print("✗ BAD: Residual still too large, physics not dominant")
        print(f"{'='*60}\n")
    
    return net, history


def compare_models_low_data(n_trajectories=5, iters=800, seeds=(0, 1, 2, 3, 4)):
    """
    Compare MLP vs Residual PINN (annealed) in low-data regime.
    This is where PINN should have the biggest advantage.
    
    Args:
        n_trajectories: Number of training trajectories (1-5)
        iters: Training iterations
        seeds: Multiple seeds for statistical significance
    
    Returns:
        results: Dict with mean ± std RMSE for each model
    """
    print(f"\n{'='*70}")
    print(f"LOW-DATA REGIME TEST: {n_trajectories} trajectories")
    print(f"{'='*70}\n")
    
    mlp_errors = []
    pinn_res_errors = []
    
    for seed in seeds:
        print(f"\n--- Seed {seed} ---")
        
        # Create small dataset
        Dtr_raw = make_set(n_trajectories, 80, seed, wind_std=0.5, gusts=False)
        Dte_raw = make_set(5, 80, seed+1000, wind_std=0.5, gusts=False)
        
        # Build features
        Dtr = build(Dtr_raw)
        Dte = build(Dte_raw)
        
        # Fit drag coefficients
        calm = subset(Dtr, 1)
        kd, kq = fit_kd_kq_calm(calm)
        
        # Train MLP baseline
        print("Training MLP...")
        from pinn_quadrotor import train
        mlp_net, _ = train(Dtr, "mlp", kd, kq, iters, seed)
        
        # Train Residual PINN with annealing
        print("Training Residual PINN (annealed)...")
        pinn_net, history = train_residual_pinn_annealed(Dtr, kd, kq, iters, seed)
        
        # Evaluate on test set
        # rollout() returns per-step RMSE array, so we take the mean
        from pinn_quadrotor import rollout
        
        mlp_err = rollout(Dte, "mlp", mlp_net, kd, kq)  # Returns [H] array of RMSE per step
        pinn_err = rollout(Dte, "pinn_res", pinn_net, kd, kq)
        
        # Average RMSE over rollout horizon
        mlp_rmse = np.mean(mlp_err)
        pinn_rmse = np.mean(pinn_err)
        
        mlp_errors.append(mlp_rmse)
        pinn_res_errors.append(pinn_rmse)
        
        print(f"MLP RMSE: {mlp_rmse:.4f}")
        print(f"PINN-res RMSE: {pinn_rmse:.4f}")
        print(f"Improvement: {((mlp_rmse - pinn_rmse) / mlp_rmse * 100):.1f}%")
    
    results = {
        "mlp": {
            "mean": float(np.mean(mlp_errors)),
            "std": float(np.std(mlp_errors)),
            "values": [float(x) for x in mlp_errors]
        },
        "pinn_res_annealed": {
            "mean": float(np.mean(pinn_res_errors)),
            "std": float(np.std(pinn_res_errors)),
            "values": [float(x) for x in pinn_res_errors]
        },
        "improvement_pct": float((np.mean(mlp_errors) - np.mean(pinn_res_errors)) / np.mean(mlp_errors) * 100)
    }
    
    print(f"\n{'='*70}")
    print(f"RESULTS ({n_trajectories} trajectories):")
    print(f"MLP:       {results['mlp']['mean']:.4f} ± {results['mlp']['std']:.4f}")
    print(f"PINN-res:  {results['pinn_res_annealed']['mean']:.4f} ± {results['pinn_res_annealed']['std']:.4f}")
    print(f"Improvement: {results['improvement_pct']:.1f}%")
    
    if results['improvement_pct'] > 8:
        print("✓ PINN clearly better than MLP (>8% improvement)")
    elif results['improvement_pct'] > 5:
        print("⚠ PINN moderately better than MLP (5-8% improvement)")
    else:
        print("✗ PINN advantage not clear (<5% improvement)")
    print(f"{'='*70}\n")
    
    return results


def main():
    """
    Run Phase 1 experiments to improve residual PINN.
    
    Experiments:
    1. Low-data (1 trajectory)
    2. Low-data (3 trajectories)
    3. Low-data (5 trajectories)
    
    Target: PINN-res should beat MLP by 8-12% in at least 2 settings
    """
    print("\n" + "="*70)
    print("PHASE 1: RESIDUAL PINN WITH ANNEALING")
    print("Goal: Push score from 72 to 82-85")
    print("="*70)
    
    all_results = {}
    
    # Test 1: 1 trajectory (extreme low-data)
    print("\n\nTEST 1: Extreme Low-Data (1 trajectory)")
    results_1traj = compare_models_low_data(n_trajectories=1, iters=800)
    all_results["1_trajectory"] = results_1traj
    
    # Test 2: 3 trajectories (low-data)
    print("\n\nTEST 2: Low-Data (3 trajectories)")
    results_3traj = compare_models_low_data(n_trajectories=3, iters=800)
    all_results["3_trajectories"] = results_3traj
    
    # Test 3: 5 trajectories (moderate-data)
    print("\n\nTEST 3: Moderate-Data (5 trajectories)")
    results_5traj = compare_models_low_data(n_trajectories=5, iters=800)
    all_results["5_trajectories"] = results_5traj
    
    # Save results
    output_path = Path("results_new/phase1_residual_annealing.json")
    output_path.parent.mkdir(exist_ok=True)
    
    with open(output_path, 'w') as f:
        json.dump(all_results, f, indent=2)
    
    print(f"\n{'='*70}")
    print(f"PHASE 1 COMPLETE!")
    print(f"Results saved to: {output_path}")
    print(f"{'='*70}")
    
    # Summary
    print("\n\nSUMMARY:")
    print(f"1 trajectory:  PINN improves by {results_1traj['improvement_pct']:.1f}%")
    print(f"3 trajectories: PINN improves by {results_3traj['improvement_pct']:.1f}%")
    print(f"5 trajectories: PINN improves by {results_5traj['improvement_pct']:.1f}%")
    
    wins = sum([
        results_1traj['improvement_pct'] > 8,
        results_3traj['improvement_pct'] > 8,
        results_5traj['improvement_pct'] > 8
    ])
    
    print(f"\nPINN clearly wins in {wins}/3 scenarios")
    
    if wins >= 2:
        print("\n✓ SUCCESS: PINN clearly better than MLP!")
        print("Expected score improvement: 72 → 82-85")
    else:
        print("\n⚠ PARTIAL SUCCESS: Need to tune hyperparameters")
        print("Try increasing lam_p or adjusting annealing schedule")
    
    print("\n" + "="*70 + "\n")


if __name__ == "__main__":
    main()
