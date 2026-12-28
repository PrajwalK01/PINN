"""Central configuration for reproducible experiments"""
import torch
from pathlib import Path

class Config:
    """Centralized configuration - ensures consistency across all experiments"""
    
    # === Physics Constants ===
    G = 9.81           # Gravity (m/s²)
    DT = 0.05          # Timestep (s) - 20 Hz
    K = 10             # History window size (steps)
    
    # === Normalization Scales ===
    VS = 3.0           # Velocity scale (m/s)
    AS = 5.0           # Acceleration scale (m/s²)
    WS = 3.0           # Wind scale (m/s)
    
    # === True Physical Parameters ===
    KD_TRUE = 0.5      # Linear drag coefficient
    KQ_TRUE = 0.02     # Quadratic drag coefficient
    
    # === Sensor Noise ===
    SIG_V = 0.005      # Velocity measurement noise std (m/s)
    SIG_A = 0.05       # Acceleration measurement noise std (m/s²)
    
    # === Model Architecture ===
    HIDDEN_SIZE = 128
    
    # === Training Hyperparameters ===
    BATCH_SIZE = 32
    SEQ_LENGTH = 32
    LEARNING_RATE = 2e-3
    LR = 2e-3                # Alias for consistency
    WEIGHT_DECAY = 1e-4
    GRAD_CLIP = 5.0
    EPOCHS = 100             # Training epochs
    EPOCHS_REAL_DATA = 30    # Fewer epochs for real data (smaller dataset)
    PATIENCE = 20            # Early stopping patience
    
    # === Quadrotor Parameters ===
    MASS = 1.0               # Quadrotor mass (kg)
    
    # === Loss Weights (Phase 1 Improvements) ===
    LAMBDA_DATA = 1.0
    LAMBDA_PHYSICS = 1.0      # Residual magnitude penalty
    LAMBDA_SMOOTH = 0.5       # Wind smoothness (tuned from 5.0)
    LAMBDA_TEMPORAL = 0.1     # NEW: Wind temporal consistency
    LAMBDA_MAG = 0.01         # Wind magnitude regularization
    
    # === Residual Annealing (KEY PHASE 1 IMPROVEMENT) ===
    RESIDUAL_SCALE_INIT = 0.1    # Start: Δa = 0.1 × AS
    RESIDUAL_SCALE_FINAL = 0.01  # End: Δa = 0.01 × AS (force physics!)
    ANNEAL_ITERS = 500           # Anneal over first 500 iterations
    
    # === Experiment Settings (5 seeds for statistical rigor) ===
    SEEDS = [0, 1, 2, 3, 4]
    TRAIN_SIZES = [1, 2, 5, 10, 20]  # Data efficiency sweep
    
    # === Evaluation Settings ===
    ROLLOUT_HORIZON = 40     # 2 seconds
    ROLLOUT_STRIDE = 60      # Sample every 3 seconds
    
    # === Dataset Sizes ===
    N_STEPS = 600            # 30 seconds per trajectory
    N_TEST = 8               # Test set size
    N_TRAIN_TRAJ = 20        # Training trajectories
    N_VAL_TRAJ = 5           # Validation trajectories
    N_TEST_TRAJ = 10         # Test trajectories
    
    # === Paths ===
    ROOT = Path(__file__).parent.parent
    RESULTS_DIR = ROOT / "results" / "experiments"
    FIGURES_DIR = ROOT / "figures" / "experiments"
    DATA_DIR = ROOT / "data"
    
    # === Device ===
    DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    
    @classmethod
    def get_device_info(cls):
        if cls.DEVICE.type == "cuda":
            return f"CUDA ({torch.cuda.get_device_name(0)})"
        return "CPU"

CFG = Config()
