"""
Evaluation functions for rollout predictions and wind estimation.
"""
import torch
import numpy as np
from typing import Dict, Tuple, Optional
from .config import CFG
from .models import ImprovedResidualPINN, MLPBaseline, LSTMBaseline, TCNBaseline
from .physics import physics_acceleration_t


def rollout_residual_pinn(
    model: ImprovedResidualPINN,
    x0: np.ndarray,
    u_seq: np.ndarray,
    device: str = 'cuda'
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Closed-loop rollout with residual PINN.
    
    Args:
        model: Trained residual PINN
        x0: Initial state [13] (pos, vel, quat, omega)
        u_seq: Control sequence [T, 4] (thrust commands)
    
    Returns:
        x_pred: Predicted states [T+1, 13]
        wind_pred: Predicted wind [T, 3]
    """
    model.eval()
    T = len(u_seq)
    x_pred = np.zeros((T + 1, 13))
    wind_pred = np.zeros((T, 3))
    
    x_pred[0] = x0
    
    with torch.no_grad():
        for t in range(T):
            # Current state and control
            x_t = torch.FloatTensor(x_pred[t]).unsqueeze(0).unsqueeze(0).to(device)  # [1, 1, 13]
            u_t = torch.FloatTensor(u_seq[t]).unsqueeze(0).unsqueeze(0).to(device)  # [1, 1, 4]
            
            # Predict acceleration and wind
            a_pred, w_pred = model(x_t, u_t, residual_scale=CFG.RESIDUAL_SCALE_FINAL)
            a_pred = a_pred[0, 0].cpu().numpy()  # [3]
            w_pred = w_pred[0, 0].cpu().numpy()  # [3]
            
            wind_pred[t] = w_pred
            
            # Euler integration: v_{t+1} = v_t + a * dt
            x_pred[t + 1] = x_pred[t].copy()
            x_pred[t + 1, 3:6] += a_pred * CFG.DT  # Update velocity
            x_pred[t + 1, 0:3] += x_pred[t + 1, 3:6] * CFG.DT  # Update position
    
    return x_pred, wind_pred


def rollout_mlp(
    model: MLPBaseline,
    x0: np.ndarray,
    u_seq: np.ndarray,
    device: str = 'cuda'
) -> np.ndarray:
    """
    Closed-loop rollout with MLP baseline.
    
    Args:
        model: Trained MLP
        x0: Initial state [13]
        u_seq: Control sequence [T, 4]
    
    Returns:
        x_pred: Predicted states [T+1, 13]
    """
    model.eval()
    T = len(u_seq)
    x_pred = np.zeros((T + 1, 13))
    x_pred[0] = x0
    
    with torch.no_grad():
        for t in range(T):
            x_t = torch.FloatTensor(x_pred[t]).unsqueeze(0).unsqueeze(0).to(device)
            u_t = torch.FloatTensor(u_seq[t]).unsqueeze(0).unsqueeze(0).to(device)
            
            a_pred = model(x_t, u_t)
            a_pred = a_pred[0, 0].cpu().numpy()
            
            x_pred[t + 1] = x_pred[t].copy()
            x_pred[t + 1, 3:6] += a_pred * CFG.DT
            x_pred[t + 1, 0:3] += x_pred[t + 1, 3:6] * CFG.DT
    
    return x_pred


def rollout_lstm(
    model: LSTMBaseline,
    x0: np.ndarray,
    u_seq: np.ndarray,
    device: str = 'cuda'
) -> np.ndarray:
    """
    Closed-loop rollout with LSTM baseline.
    
    Args:
        model: Trained LSTM
        x0: Initial state [13]
        u_seq: Control sequence [T, 4]
    
    Returns:
        x_pred: Predicted states [T+1, 13]
    """
    model.eval()
    T = len(u_seq)
    x_pred = np.zeros((T + 1, 13))
    x_pred[0] = x0
    
    with torch.no_grad():
        for t in range(T):
            x_t = torch.FloatTensor(x_pred[t]).unsqueeze(0).unsqueeze(0).to(device)
            u_t = torch.FloatTensor(u_seq[t]).unsqueeze(0).unsqueeze(0).to(device)
            
            a_pred = model(x_t, u_t)
            a_pred = a_pred[0, 0].cpu().numpy()
            
            x_pred[t + 1] = x_pred[t].copy()
            x_pred[t + 1, 3:6] += a_pred * CFG.DT
            x_pred[t + 1, 0:3] += x_pred[t + 1, 3:6] * CFG.DT
    
    return x_pred


def rollout_tcn(
    model: TCNBaseline,
    x0: np.ndarray,
    u_seq: np.ndarray,
    device: str = 'cuda'
) -> np.ndarray:
    """
    Closed-loop rollout with TCN baseline.
    
    Args:
        model: Trained TCN
        x0: Initial state [13]
        u_seq: Control sequence [T, 4]
    
    Returns:
        x_pred: Predicted states [T+1, 13]
    """
    model.eval()
    T = len(u_seq)
    x_pred = np.zeros((T + 1, 13))
    x_pred[0] = x0
    
    with torch.no_grad():
        for t in range(T):
            x_t = torch.FloatTensor(x_pred[t]).unsqueeze(0).unsqueeze(0).to(device)
            u_t = torch.FloatTensor(u_seq[t]).unsqueeze(0).unsqueeze(0).to(device)
            
            a_pred = model(x_t, u_t)
            a_pred = a_pred[0, 0].cpu().numpy()
            
            x_pred[t + 1] = x_pred[t].copy()
            x_pred[t + 1, 3:6] += a_pred * CFG.DT
            x_pred[t + 1, 0:3] += x_pred[t + 1, 3:6] * CFG.DT
    
    return x_pred


def evaluate_rollout_error(
    x_pred: np.ndarray,
    x_true: np.ndarray
) -> Dict[str, float]:
    """
    Compute rollout errors: position RMSE, velocity RMSE, final position error.
    
    Args:
        x_pred: Predicted states [T+1, 13]
        x_true: True states [T+1, 13]
    
    Returns:
        Dictionary with error metrics
    """
    pos_pred = x_pred[:, 0:3]
    pos_true = x_true[:, 0:3]
    vel_pred = x_pred[:, 3:6]
    vel_true = x_true[:, 3:6]
    
    pos_rmse = np.sqrt(np.mean((pos_pred - pos_true) ** 2))
    vel_rmse = np.sqrt(np.mean((vel_pred - vel_true) ** 2))
    final_pos_error = np.linalg.norm(pos_pred[-1] - pos_true[-1])
    
    return {
        'pos_rmse': pos_rmse,
        'vel_rmse': vel_rmse,
        'final_pos_error': final_pos_error
    }


def evaluate_wind_estimation(
    wind_pred: np.ndarray,
    wind_true: np.ndarray
) -> Dict[str, float]:
    """
    Compute wind estimation errors.
    
    Args:
        wind_pred: Predicted wind [T, 3]
        wind_true: True wind [T, 3]
    
    Returns:
        Dictionary with wind RMSE and component errors
    """
    wind_rmse = np.sqrt(np.mean((wind_pred - wind_true) ** 2))
    
    # Component-wise RMSE
    wind_x_rmse = np.sqrt(np.mean((wind_pred[:, 0] - wind_true[:, 0]) ** 2))
    wind_y_rmse = np.sqrt(np.mean((wind_pred[:, 1] - wind_true[:, 1]) ** 2))
    wind_z_rmse = np.sqrt(np.mean((wind_pred[:, 2] - wind_true[:, 2]) ** 2))
    
    return {
        'wind_rmse': wind_rmse,
        'wind_x_rmse': wind_x_rmse,
        'wind_y_rmse': wind_y_rmse,
        'wind_z_rmse': wind_z_rmse
    }


def classical_wind_observer(
    x_seq: np.ndarray,
    u_seq: np.ndarray,
    c_d: float
) -> np.ndarray:
    """
    Classical momentum-based wind observer for comparison.
    
    Estimates wind from residual: w ≈ (a_measured - a_physics) / k_drag
    
    Args:
        x_seq: State sequence [T, 13]
        u_seq: Control sequence [T, 4]
        c_d: Drag coefficient
    
    Returns:
        wind_est: Estimated wind [T, 3]
    """
    T = len(x_seq)
    wind_est = np.zeros((T, 3))
    
    for t in range(T):
        # Compute physics acceleration
        x_t = torch.FloatTensor(x_seq[t]).unsqueeze(0).unsqueeze(0)
        u_t = torch.FloatTensor(u_seq[t]).unsqueeze(0).unsqueeze(0)
        a_phys = physics_acceleration_t(x_t, u_t, c_d)
        a_phys = a_phys[0, 0].numpy()
        
        # Measured acceleration (from finite differences if available)
        # For simplicity, use next velocity difference
        if t < T - 1:
            v_t = x_seq[t, 3:6]
            v_next = x_seq[t + 1, 3:6]
            a_measured = (v_next - v_t) / CFG.DT
        else:
            a_measured = a_phys  # Last step, no measurement
        
        # Residual-based wind estimate
        residual = a_measured - a_phys
        
        # Assume linear drag relationship: F_drag = c_d * v_rel
        # Wind causes velocity residual, so w ≈ residual / (c_d / m)
        # Simplified: just use residual scaled
        wind_est[t] = residual * (CFG.MASS / c_d) if c_d > 0 else residual
    
    return wind_est


def compute_step_ahead_error(
    model,
    test_loader: torch.utils.data.DataLoader,
    model_type: str,
    device: str = 'cuda'
) -> float:
    """
    Compute one-step-ahead prediction RMSE.
    
    Args:
        model: Trained model
        test_loader: Test data loader
        model_type: 'pinn', 'mlp', 'lstm', or 'tcn'
        device: Device to run on
    
    Returns:
        RMSE over test set
    """
    model.eval()
    errors = []
    
    with torch.no_grad():
        for batch in test_loader:
            x, u, a_true = [b.to(device) for b in batch]
            
            if model_type == 'pinn':
                a_pred, _ = model(x, u, residual_scale=CFG.RESIDUAL_SCALE_FINAL)
            else:
                a_pred = model(x, u)
            
            error = torch.sqrt(torch.mean((a_pred - a_true) ** 2, dim=-1))
            errors.append(error.cpu().numpy())
    
    errors = np.concatenate(errors)
    return float(np.mean(errors))
