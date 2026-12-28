"""Improved model architectures with Phase 1 enhancements"""
import torch
import torch.nn as nn
from typing import Tuple
from experiments.config import CFG

class ImprovedResidualPINN(nn.Module):
    """
    Improved Residual PINN with key enhancements:
    
    1. Annealed residual scaling: Forces physics to do heavy lifting
    2. Physics ratio tracking: Monitor ||Δa|| / ||a_physics||
    3. Temporal wind consistency: Prevents unrealistic wind jumps
    4. Tight residual bounds: Δa ∈ [0.01, 0.1] × AS (not 1.0 × AS)
    
    Architecture:
        Input: windowed features [B, K*6=60]
        Hidden: 2×128 Tanh layers
        Output: [wind_estimate(3), residual_correction(3)]
    
    Key equation:
        a_total = a_physics(w_hat, kd, kq) + Δa
        where Δa is kept small via annealing and penalty
    """
    
    def __init__(self, h: int = 128):
        super().__init__()
        
        self.encoder = nn.Sequential(
            nn.Linear(CFG.K * 6, h),
            nn.Tanh(),
            nn.Linear(h, h),
            nn.Tanh(),
            nn.Linear(h, 6)  # [wind(3), delta_a(3)]
        )
        
        # Residual scale (annealed during training)
        self.residual_scale = CFG.RESIDUAL_SCALE_INIT
        
        # Statistics tracking
        self.physics_ratios = []
    
    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            x: Windowed features [B, T, K*6] or [B, K*6]
        
        Returns:
            w_hat: Wind estimate [B, T, 3] or [B, 3]
            delta_a: Residual correction [B, T, 3] or [B, 3]
        """
        out = self.encoder(x)
        
        # Wind estimate (always full scale)
        w_hat = out[..., :3] * CFG.WS
        
        # Residual correction (annealed to stay small)
        delta_a = out[..., 3:] * (CFG.AS * self.residual_scale)
        
        return w_hat, delta_a
    
    def set_residual_scale(self, scale: float):
        """Update annealing schedule"""
        self.residual_scale = scale
    
    def compute_physics_ratio(self, delta_a: torch.Tensor, a_phys: torch.Tensor) -> float:
        """
        Compute ||Δa|| / ||a_phys|| to verify physics is doing the work.
        Target: ratio < 0.1 means physics explains 90%+ of dynamics
        """
        with torch.no_grad():
            norm_delta = torch.norm(delta_a).item()
            norm_phys = torch.norm(a_phys).item()
            ratio = norm_delta / (norm_phys + 1e-8)
        return ratio


class MLPBaseline(nn.Module):
    """MLP baseline for direct acceleration prediction (no physics)"""
    
    def __init__(self, h: int = 128):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(CFG.K * 6, h),
            nn.Tanh(),
            nn.Linear(h, h),
            nn.Tanh(),
            nn.Linear(h, 3)
        )
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Direct acceleration prediction"""
        return self.net(x) * CFG.AS


class LSTMBaseline(nn.Module):
    """LSTM baseline for sequence modeling"""
    
    def __init__(self, h: int = 64):
        super().__init__()
        self.rnn = nn.LSTM(6, h, batch_first=True)
        self.head = nn.Linear(h, 3)
    
    def forward(self, x: torch.Tensor, state=None):
        """
        Args:
            x: Features [B, T, 6]
            state: Hidden state tuple
        
        Returns:
            a_pred: Predicted acceleration [B, T, 3]
            state: Updated hidden state
        """
        out, state = self.rnn(x, state)
        a_pred = self.head(out) * CFG.AS
        return a_pred, state


class TCNBaseline(nn.Module):
    """
    Temporal Convolutional Network (modern baseline)
    Uses dilated causal convolutions for temporal modeling
    """
    
    def __init__(self, num_channels=[64, 128, 128], kernel_size=3):
        super().__init__()
        
        layers = []
        num_levels = len(num_channels)
        
        for i in range(num_levels):
            dilation = 2 ** i
            in_channels = 6 if i == 0 else num_channels[i-1]
            out_channels = num_channels[i]
            
            layers.append(
                nn.Conv1d(in_channels, out_channels, kernel_size,
                         padding=(kernel_size-1)*dilation, dilation=dilation)
            )
            layers.append(nn.Tanh())
        
        self.network = nn.Sequential(*layers)
        self.head = nn.Linear(num_channels[-1], 3)
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Args:
            x: Windowed features [B, T, 6]
        
        Returns:
            a_pred: Predicted acceleration [B, 3]
        """
        # TCN expects [B, C, T]
        x_t = x.transpose(1, 2)
        
        # Pass through conv layers
        out = self.network(x_t)
        
        # Take last timestep
        out_last = out[:, :, -1]
        
        # Predict acceleration
        return self.head(out_last) * CFG.AS


def count_parameters(model: nn.Module) -> int:
    """Count trainable parameters"""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def get_model_info(model: nn.Module) -> dict:
    """Get model statistics"""
    return {
        'name': model.__class__.__name__,
        'parameters': count_parameters(model),
        'device': next(model.parameters()).device
    }
