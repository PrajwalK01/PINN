"""Quick test to verify experimental setup"""
import torch
import numpy as np
from experiments.config import CFG
from experiments.models import ImprovedResidualPINN
from experiments.data_generation import make_dataset_split, create_data_loaders
from experiments.training import train_improved_residual_pinn

print("Testing experimental setup...")
print(f"Device: {CFG.DEVICE}")

# Generate small dataset
print("\n1. Generating data...")
X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test, wind_train, wind_test = \
    make_dataset_split(n_train=2, n_val=1, n_test=1, seed=0)

print(f"   Train: X={X_train.shape}, U={U_train.shape}, A={A_train.shape}")
print(f"   Val: X={X_val.shape}")
print(f"   Test: X={X_test.shape}")

# Create data loaders
print("\n2. Creating data loaders...")
train_loader, val_loader, test_loader = create_data_loaders(
    X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test
)

print(f"   Train batches: {len(train_loader)}")
print(f"   Val batches: {len(val_loader)}")
print(f"   Test batches: {len(test_loader)}")

# Create model
print("\n3. Creating model...")
model = ImprovedResidualPINN()
print(f"   Model created: {sum(p.numel() for p in model.parameters())} parameters")

# Quick training test (1 epoch)
print("\n4. Testing training (CFG.EPOCHS=5 for quick test)...")
CFG.EPOCHS = 5
CFG.PATIENCE = 100
history = train_improved_residual_pinn(model, train_loader, val_loader, device='cpu', verbose=True)

print(f"\n5. Training completed!")
print(f"   Final train loss: {history['train_loss'][-1]:.6f}")
print(f"   Final val loss: {history['val_loss'][-1]:.6f}")
print(f"   Physics ratio: {history['physics_ratio'][-1]:.4f}")

print("\n✓ Setup test completed successfully!")
