"""
Training functions for all models with consistent interfaces.
"""
import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
from typing import Dict, Tuple, Optional
from .config import CFG
from .models import ImprovedResidualPINN, MLPBaseline, LSTMBaseline, TCNBaseline
from .physics import physics_acceleration_t


def residual_annealing_schedule(epoch: int) -> float:
    """Linear annealing from RESIDUAL_SCALE_INIT to RESIDUAL_SCALE_FINAL."""
    if epoch >= CFG.EPOCHS:
        return CFG.RESIDUAL_SCALE_FINAL
    alpha = epoch / CFG.EPOCHS
    return CFG.RESIDUAL_SCALE_INIT + alpha * (CFG.RESIDUAL_SCALE_FINAL - CFG.RESIDUAL_SCALE_INIT)


def compute_temporal_wind_loss(wind_pred: torch.Tensor) -> torch.Tensor:
    """
    Temporal consistency loss: penalize sudden wind changes.
    wind_pred: [batch, seq, 3]
    Returns: scalar loss
    """
    if wind_pred.shape[1] < 2:
        return torch.tensor(0.0, device=wind_pred.device)
    wind_diff = wind_pred[:, 1:, :] - wind_pred[:, :-1, :]
    return torch.mean(wind_diff ** 2)


def train_improved_residual_pinn(
    model: ImprovedResidualPINN,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    device: str = 'cuda',
    verbose: bool = True
) -> Dict[str, list]:
    """
    Train improved residual PINN with annealing and temporal wind consistency.
    
    Returns:
        Dictionary with training history including physics_ratio tracking
    """
    model = model.to(device)
    optimizer = optim.Adam(model.parameters(), lr=CFG.LR)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=10)
    
    history = {
        'train_loss': [],
        'val_loss': [],
        'physics_ratio': [],  # Track ||Δa|| / ||a_phys||
        'wind_loss': []
    }
    
    best_val_loss = float('inf')
    patience_counter = 0
    
    for epoch in range(CFG.EPOCHS):
        # Training
        model.train()
        train_loss_sum = 0.0
        physics_ratio_sum = 0.0
        wind_loss_sum = 0.0
        n_batches = 0
        
        residual_scale = residual_annealing_schedule(epoch)
        
        for batch in train_loader:
            x, u, a_true = [b.to(device) for b in batch]
            
            optimizer.zero_grad()
            
            # Forward pass
            a_pred, wind_pred = model(x, u, residual_scale=residual_scale)
            
            # Main acceleration loss
            loss_accel = torch.mean((a_pred - a_true) ** 2)
            
            # Temporal wind consistency
            loss_temporal = compute_temporal_wind_loss(wind_pred)
            
            # Total loss
            loss = loss_accel + CFG.LAMBDA_TEMPORAL * loss_temporal
            
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            # Track physics ratio: compute physics acceleration for monitoring
            with torch.no_grad():
                a_phys = physics_acceleration_t(x, u, model.c_d.item())
                delta_a = a_pred - a_phys
                ratio = torch.norm(delta_a) / (torch.norm(a_phys) + 1e-8)
                physics_ratio_sum += ratio.item()
            
            train_loss_sum += loss.item()
            wind_loss_sum += loss_temporal.item()
            n_batches += 1
        
        avg_train_loss = train_loss_sum / n_batches
        avg_physics_ratio = physics_ratio_sum / n_batches
        avg_wind_loss = wind_loss_sum / n_batches
        
        # Validation
        model.eval()
        val_loss_sum = 0.0
        n_val_batches = 0
        
        with torch.no_grad():
            for batch in val_loader:
                x, u, a_true = [b.to(device) for b in batch]
                a_pred, _ = model(x, u, residual_scale=residual_scale)
                loss = torch.mean((a_pred - a_true) ** 2)
                val_loss_sum += loss.item()
                n_val_batches += 1
        
        avg_val_loss = val_loss_sum / n_val_batches
        
        history['train_loss'].append(avg_train_loss)
        history['val_loss'].append(avg_val_loss)
        history['physics_ratio'].append(avg_physics_ratio)
        history['wind_loss'].append(avg_wind_loss)
        
        scheduler.step(avg_val_loss)
        
        if verbose and (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{CFG.EPOCHS} | Train: {avg_train_loss:.6f} | Val: {avg_val_loss:.6f} | "
                  f"Physics Ratio: {avg_physics_ratio:.4f} | Residual Scale: {residual_scale:.3f}")
        
        # Early stopping
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= CFG.PATIENCE:
                if verbose:
                    print(f"Early stopping at epoch {epoch+1}")
                break
    
    return history


def train_mlp(
    model: MLPBaseline,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    device: str = 'cuda',
    verbose: bool = True
) -> Dict[str, list]:
    """Train MLP baseline."""
    model = model.to(device)
    optimizer = optim.Adam(model.parameters(), lr=CFG.LR)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=10)
    
    history = {'train_loss': [], 'val_loss': []}
    best_val_loss = float('inf')
    patience_counter = 0
    
    for epoch in range(CFG.EPOCHS):
        # Training
        model.train()
        train_loss_sum = 0.0
        n_batches = 0
        
        for batch in train_loader:
            x, u, a_true = [b.to(device) for b in batch]
            
            optimizer.zero_grad()
            a_pred = model(x, u)
            loss = torch.mean((a_pred - a_true) ** 2)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            train_loss_sum += loss.item()
            n_batches += 1
        
        avg_train_loss = train_loss_sum / n_batches
        
        # Validation
        model.eval()
        val_loss_sum = 0.0
        n_val_batches = 0
        
        with torch.no_grad():
            for batch in val_loader:
                x, u, a_true = [b.to(device) for b in batch]
                a_pred = model(x, u)
                loss = torch.mean((a_pred - a_true) ** 2)
                val_loss_sum += loss.item()
                n_val_batches += 1
        
        avg_val_loss = val_loss_sum / n_val_batches
        
        history['train_loss'].append(avg_train_loss)
        history['val_loss'].append(avg_val_loss)
        
        scheduler.step(avg_val_loss)
        
        if verbose and (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{CFG.EPOCHS} | Train: {avg_train_loss:.6f} | Val: {avg_val_loss:.6f}")
        
        # Early stopping
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= CFG.PATIENCE:
                if verbose:
                    print(f"Early stopping at epoch {epoch+1}")
                break
    
    return history


def train_lstm(
    model: LSTMBaseline,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    device: str = 'cuda',
    verbose: bool = True
) -> Dict[str, list]:
    """Train LSTM baseline."""
    model = model.to(device)
    optimizer = optim.Adam(model.parameters(), lr=CFG.LR)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=10)
    
    history = {'train_loss': [], 'val_loss': []}
    best_val_loss = float('inf')
    patience_counter = 0
    
    for epoch in range(CFG.EPOCHS):
        # Training
        model.train()
        train_loss_sum = 0.0
        n_batches = 0
        
        for batch in train_loader:
            x, u, a_true = [b.to(device) for b in batch]
            
            optimizer.zero_grad()
            a_pred = model(x, u)
            loss = torch.mean((a_pred - a_true) ** 2)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            train_loss_sum += loss.item()
            n_batches += 1
        
        avg_train_loss = train_loss_sum / n_batches
        
        # Validation
        model.eval()
        val_loss_sum = 0.0
        n_val_batches = 0
        
        with torch.no_grad():
            for batch in val_loader:
                x, u, a_true = [b.to(device) for b in batch]
                a_pred = model(x, u)
                loss = torch.mean((a_pred - a_true) ** 2)
                val_loss_sum += loss.item()
                n_val_batches += 1
        
        avg_val_loss = val_loss_sum / n_val_batches
        
        history['train_loss'].append(avg_train_loss)
        history['val_loss'].append(avg_val_loss)
        
        scheduler.step(avg_val_loss)
        
        if verbose and (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{CFG.EPOCHS} | Train: {avg_train_loss:.6f} | Val: {avg_val_loss:.6f}")
        
        # Early stopping
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= CFG.PATIENCE:
                if verbose:
                    print(f"Early stopping at epoch {epoch+1}")
                break
    
    return history


def train_tcn(
    model: TCNBaseline,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    device: str = 'cuda',
    verbose: bool = True
) -> Dict[str, list]:
    """Train TCN baseline."""
    model = model.to(device)
    optimizer = optim.Adam(model.parameters(), lr=CFG.LR)
    scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=10)
    
    history = {'train_loss': [], 'val_loss': []}
    best_val_loss = float('inf')
    patience_counter = 0
    
    for epoch in range(CFG.EPOCHS):
        # Training
        model.train()
        train_loss_sum = 0.0
        n_batches = 0
        
        for batch in train_loader:
            x, u, a_true = [b.to(device) for b in batch]
            
            optimizer.zero_grad()
            a_pred = model(x, u)
            loss = torch.mean((a_pred - a_true) ** 2)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            
            train_loss_sum += loss.item()
            n_batches += 1
        
        avg_train_loss = train_loss_sum / n_batches
        
        # Validation
        model.eval()
        val_loss_sum = 0.0
        n_val_batches = 0
        
        with torch.no_grad():
            for batch in val_loader:
                x, u, a_true = [b.to(device) for b in batch]
                a_pred = model(x, u)
                loss = torch.mean((a_pred - a_true) ** 2)
                val_loss_sum += loss.item()
                n_val_batches += 1
        
        avg_val_loss = val_loss_sum / n_val_batches
        
        history['train_loss'].append(avg_train_loss)
        history['val_loss'].append(avg_val_loss)
        
        scheduler.step(avg_val_loss)
        
        if verbose and (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}/{CFG.EPOCHS} | Train: {avg_train_loss:.6f} | Val: {avg_val_loss:.6f}")
        
        # Early stopping
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= CFG.PATIENCE:
                if verbose:
                    print(f"Early stopping at epoch {epoch+1}")
                break
    
    return history
