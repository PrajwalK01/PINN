"""Physics functions for quadrotor dynamics"""
import numpy as np
import torch
from experiments.config import CFG

# Global tensors
GV_NP = np.array([0.0, 0.0, -CFG.G])
GV_T = torch.tensor(GV_NP, dtype=torch.float32, device=CFG.DEVICE)


def thrust_np(u: np.ndarray) -> np.ndarray:
    """
    Thrust vector in inertial frame (numpy).
    
    Args:
        u: Control [T, roll, pitch] where mass=1kg, yaw=0
    
    Returns:
        F_thrust: Thrust vector in NED frame [3]
    """
    T, phi, theta = u[..., 0], u[..., 1], u[..., 2]
    return np.stack([
        T * np.sin(theta) * np.cos(phi),   # North
        -T * np.sin(phi),                   # East  
        T * np.cos(theta) * np.cos(phi)    # Down
    ], axis=-1)


def thrust_t(u: torch.Tensor) -> torch.Tensor:
    """Thrust vector in inertial frame (torch)"""
    T, phi, theta = u[..., 0], u[..., 1], u[..., 2]
    return torch.stack([
        T * torch.sin(theta) * torch.cos(phi),
        -T * torch.sin(phi),
        T * torch.cos(theta) * torch.cos(phi)
    ], dim=-1)


def quadratic_drag_t(va: torch.Tensor, kq: float) -> torch.Tensor:
    """
    Quadratic drag force: -kq * |va| * va
    
    Args:
        va: Apparent velocity (v - w)
        kq: Quadratic drag coefficient
    
    Returns:
        F_drag_quad: Quadratic drag force
    """
    speed = torch.norm(va, dim=-1, keepdim=True)
    return kq * speed * va


def physics_acceleration_t(u: torch.Tensor, v: torch.Tensor, w_hat: torch.Tensor,
                          kd: float, kq: float) -> torch.Tensor:
    """
    Full nonlinear aerodynamic acceleration (torch).
    
    Equation:
        a = g + F_thrust/m - kd*(v-w) - kq*|v-w|*(v-w)
    
    Args:
        u: Control inputs [B, T, 3]
        v: Velocity [B, T, 3]
        w_hat: Wind estimate [B, T, 3]
        kd: Linear drag coefficient
        kq: Quadratic drag coefficient
    
    Returns:
        a: Acceleration [B, T, 3]
    """
    va = v - w_hat  # Apparent velocity
    return GV_T + thrust_t(u) - kd * va - quadratic_drag_t(va, kq)


def fit_drag_coefficients(calm_data: dict) -> tuple:
    """
    Fit linear and quadratic drag from calm-air flight data.
    
    Uses least-squares to solve:
        a_measured - g - thrust = -(kd*v + kq*|v|*v)
    
    Args:
        calm_data: Dict with keys 'vm', 'am', 'u' (wind=0 flight)
    
    Returns:
        kd: Linear drag coefficient
        kq: Quadratic drag coefficient (non-negative)
    """
    with torch.no_grad():
        # Residual acceleration
        r = calm_data["am"] - GV_T - thrust_t(calm_data["u"])
        v = calm_data["vm"]
        speed = torch.norm(v, dim=-1, keepdim=True)
        
        # Build regression matrices: [−v, −|v|*v] @ [kd, kq]ᵀ = r
        A1 = (-v).reshape(-1, 3)
        A2 = (-speed * v).reshape(-1, 3)
        b = r.reshape(-1, 3)
        
        # Solve per axis and average
        kd_vals, kq_vals = [], []
        for axis in range(3):
            A = torch.stack([A1[:, axis], A2[:, axis]], dim=1)
            b_ax = b[:, axis:axis+1]
            x, _, _, _ = torch.linalg.lstsq(A, b_ax, rcond=None)
            kd_vals.append(float(x[0]))
            kq_vals.append(float(x[1]))
        
        kd = float(np.mean(kd_vals))
        kq = max(0.0, float(np.mean(kq_vals)))  # Enforce non-negative
    
    return kd, kq
