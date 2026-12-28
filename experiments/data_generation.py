"""Data generation for quadrotor flight simulations"""
import numpy as np
import torch
from typing import Dict
from experiments.config import CFG
from experiments.physics import GV_NP, thrust_np


def make_wind(n: int, rng: np.random.Generator, std: float, 
             gusts: bool = False) -> np.ndarray:
    """
    Generate realistic wind time-series using Ornstein-Uhlenbeck process.
    
    Args:
        n: Number of timesteps
        rng: Random number generator
        std: Base wind standard deviation (m/s)
        gusts: Whether to add discrete gusts
    
    Returns:
        w: Wind time-series [n, 3] in NED frame
    """
    tau = 5.0  # OU time constant (seconds)
    w = np.zeros((n, 3))
    w[0] = rng.normal(0, std, 3)
    
    # OU process noise
    sigma = std * np.sqrt(2 / tau)
    
    for t in range(1, n):
        dw = -w[t-1]/tau * CFG.DT + sigma * np.sqrt(CFG.DT) * rng.normal(size=3)
        w[t] = w[t-1] + dw
    
    if gusts:
        # Add 3 random discrete gusts with 1-cosine shape
        for _ in range(3):
            t0 = rng.integers(0, n - 40)
            gust_shape = 0.5 * (1 - np.cos(2*np.pi*np.arange(40)/40))
            w[t0:t0+40] += gust_shape[:, None] * rng.normal(0, 1.5*std, 3)
    
    return w


def make_controls(n: int, rng: np.random.Generator) -> np.ndarray:
    """
    Generate smooth random control inputs for realistic flight.
    
    Args:
        n: Number of timesteps
        rng: Random number generator
    
    Returns:
        u: Control inputs [n, 3] = [thrust, roll, pitch]
    """
    t = np.arange(n) * CFG.DT
    
    def multi_sine(amplitude: float) -> np.ndarray:
        """Sum of 3 random sinusoids"""
        signal = np.zeros(n)
        for _ in range(3):
            freq = rng.uniform(0.05, 0.4)  # 0.05-0.4 Hz
            phase = rng.uniform(0, 2*np.pi)
            gain = rng.uniform(0.3, 1.0)
            signal += gain * np.sin(2*np.pi*freq*t + phase)
        return amplitude * signal / 2
    
    # Thrust around hover, roll/pitch variations
    return np.stack([
        CFG.G * (1 + multi_sine(0.15)),  # Thrust ±15% around hover
        multi_sine(0.15),                 # Roll ±0.15 rad (±8.6°)
        multi_sine(0.15)                  # Pitch ±0.15 rad
    ], axis=-1)


def simulate_trajectory(n: int, rng: np.random.Generator, wind_std: float,
                       gusts: bool = False) -> Dict[str, np.ndarray]:
    """
    Simulate one quadrotor trajectory with true physics.
    
    Physics:
        v[t+1] = v[t] + a[t] * dt
        a[t] = g + F_thrust - kd*(v-w) - kq*|v-w|*(v-w)
    
    Args:
        n: Number of timesteps
        rng: Random number generator
        wind_std: Wind intensity (m/s)
        gusts: Whether to include gusts
    
    Returns:
        traj: Dictionary with keys:
            - v: True velocity [n, 3]
            - vm: Noisy velocity measurements [n, 3]
            - u: Control inputs [n, 3]
            - a: True acceleration [n, 3]
            - am: Noisy acceleration measurements [n, 3]
            - w: True wind [n, 3]
    """
    u = make_controls(n, rng)
    w = make_wind(n, rng, wind_std, gusts) if wind_std > 0 else np.zeros((n, 3))
    
    v = np.zeros((n, 3))
    a = np.zeros((n, 3))
    
    # Initial condition
    v[0] = rng.normal(0, 0.3, 3)
    
    # Forward simulation with true physics
    for t in range(n):
        va = v[t] - w[t]  # Apparent velocity
        speed = np.linalg.norm(va)
        
        # Full aerodynamic model
        a[t] = (GV_NP + thrust_np(u[t]) - 
                CFG.KD_TRUE * va - 
                CFG.KQ_TRUE * speed * va)
        
        if t < n - 1:
            v[t+1] = v[t] + a[t] * CFG.DT
    
    # Add measurement noise
    return {
        'v': v,
        'vm': v + rng.normal(0, CFG.SIG_V, v.shape),
        'u': u,
        'a': a,
        'am': a + rng.normal(0, CFG.SIG_A, a.shape),
        'w': w
    }


def make_dataset(n_traj: int, n_steps: int, seed: int, wind_std: float,
                gusts: bool = False) -> Dict[str, torch.Tensor]:
    """
    Generate dataset of multiple trajectories.
    
    Args:
        n_traj: Number of trajectories
        n_steps: Steps per trajectory
        seed: Random seed
        wind_std: Wind intensity
        gusts: Include gusts
    
    Returns:
        dataset: Dict of torch tensors on CFG.DEVICE
    """
    rng = np.random.default_rng(seed)
    trajs = [simulate_trajectory(n_steps, rng, wind_std, gusts) 
             for _ in range(n_traj)]
    
    # Stack and convert to torch
    dataset = {}
    for key in trajs[0]:
        stacked = np.stack([traj[key] for traj in trajs])
        dataset[key] = torch.tensor(stacked, dtype=torch.float32, device=CFG.DEVICE)
    
    return dataset


def build_features(v: torch.Tensor, u: torch.Tensor) -> torch.Tensor:
    """
    Build normalized feature vector [v_norm(3), u_norm(3)].
    
    Args:
        v: Velocity [B, T, 3]
        u: Controls [B, T, 3]
    
    Returns:
        features: [B, T, 6]
    """
    u_norm = torch.stack([
        (u[..., 0] - CFG.G) / CFG.G * 5,  # Thrust deviation
        u[..., 1] * 5,                     # Roll
        u[..., 2] * 5                      # Pitch
    ], dim=-1)
    
    return torch.cat([v / CFG.VS, u_norm], dim=-1)


def build_windowed_dataset(D: Dict[str, torch.Tensor]) -> Dict[str, torch.Tensor]:
    """
    Pre-compute windowed features for efficient training.
    
    Creates sliding windows of K timesteps for input features.
    
    Args:
        D: Raw dataset dict
    
    Returns:
        D_out: Dataset with windowed features added
    """
    # Build 6D features
    FE = build_features(D["vm"], D["u"])  # [n_traj, n_steps, 6]
    
    # Create sliding windows: [n_traj, n_steps-K+1, K*6]
    WIN = FE.unfold(1, CFG.K, 1).permute(0, 1, 3, 2).reshape(
        FE.shape[0], -1, CFG.K * 6
    )
    
    # Trim other arrays to match windowed length
    D_out = dict(D)
    D_out.update({
        'FE': FE,
        'WIN': WIN,
        'Vm': D["vm"][:, CFG.K-1:],
        'U': D["u"][:, CFG.K-1:],
        'Am': D["am"][:, CFG.K-1:],
        'W': D["w"][:, CFG.K-1:]
    })
    
    return D_out


def subset_dataset(D: Dict[str, torch.Tensor], n_traj: int) -> Dict[str, torch.Tensor]:
    """Take first n_traj trajectories from dataset"""
    return {k: v[:n_traj] for k, v in D.items()}



def make_dataset_split(n_train: int, n_val: int, n_test: int, seed: int,
                       wind_range: tuple = (0, 5)) -> tuple:
    """
    Generate train/val/test split with configurable wind range.
    
    Args:
        n_train: Number of training trajectories
        n_val: Number of validation trajectories
        n_test: Number of test trajectories
        seed: Random seed
        wind_range: (min, max) wind speed in m/s
    
    Returns:
        Tuple of (X_train, U_train, A_train, X_val, U_val, A_val, 
                 X_test, U_test, A_test, wind_train, wind_test)
        where X/U/A are numpy arrays [n_traj, n_steps, dim]
    """
    # Sample wind std from range
    rng = np.random.default_rng(seed)
    wind_std_train = rng.uniform(wind_range[0], wind_range[1])
    wind_std_val = rng.uniform(wind_range[0], wind_range[1])
    wind_std_test = rng.uniform(wind_range[0], wind_range[1])
    
    # Generate datasets
    if n_train > 0:
        D_train = make_dataset(n_train, CFG.N_STEPS, seed, wind_std_train, gusts=True)
        X_train = D_train['vm'].cpu().numpy()
        U_train = D_train['u'].cpu().numpy()
        A_train = D_train['am'].cpu().numpy()
        wind_train = D_train['w'].cpu().numpy()
    else:
        X_train = np.zeros((0, CFG.N_STEPS, 3))
        U_train = np.zeros((0, CFG.N_STEPS, 3))
        A_train = np.zeros((0, CFG.N_STEPS, 3))
        wind_train = np.zeros((0, CFG.N_STEPS, 3))
    
    if n_val > 0:
        D_val = make_dataset(n_val, CFG.N_STEPS, seed+10000, wind_std_val, gusts=True)
        X_val = D_val['vm'].cpu().numpy()
        U_val = D_val['u'].cpu().numpy()
        A_val = D_val['am'].cpu().numpy()
    else:
        X_val = np.zeros((0, CFG.N_STEPS, 3))
        U_val = np.zeros((0, CFG.N_STEPS, 3))
        A_val = np.zeros((0, CFG.N_STEPS, 3))
    
    if n_test > 0:
        D_test = make_dataset(n_test, CFG.N_STEPS, seed+20000, wind_std_test, gusts=True)
        X_test = D_test['vm'].cpu().numpy()
        U_test = D_test['u'].cpu().numpy()
        A_test = D_test['am'].cpu().numpy()
        wind_test = D_test['w'].cpu().numpy()
    else:
        X_test = np.zeros((0, CFG.N_STEPS, 3))
        U_test = np.zeros((0, CFG.N_STEPS, 3))
        A_test = np.zeros((0, CFG.N_STEPS, 3))
        wind_test = np.zeros((0, CFG.N_STEPS, 3))
    
    return (X_train, U_train, A_train, X_val, U_val, A_val, 
            X_test, U_test, A_test, wind_train, wind_test)



def create_data_loaders(X_train, U_train, A_train, X_val, U_val, A_val, X_test, U_test, A_test):
    """
    Create PyTorch DataLoaders from numpy arrays.
    
    Returns:
        train_loader, val_loader, test_loader
    """
    # Convert to torch tensors
    X_train_t = torch.FloatTensor(X_train)
    U_train_t = torch.FloatTensor(U_train)
    A_train_t = torch.FloatTensor(A_train)
    
    X_val_t = torch.FloatTensor(X_val)
    U_val_t = torch.FloatTensor(U_val)
    A_val_t = torch.FloatTensor(A_val)
    
    X_test_t = torch.FloatTensor(X_test)
    U_test_t = torch.FloatTensor(U_test)
    A_test_t = torch.FloatTensor(A_test)
    
    # Create datasets
    train_dataset = torch.utils.data.TensorDataset(X_train_t, U_train_t, A_train_t)
    val_dataset = torch.utils.data.TensorDataset(X_val_t, U_val_t, A_val_t)
    test_dataset = torch.utils.data.TensorDataset(X_test_t, U_test_t, A_test_t)
    
    # Create loaders
    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=CFG.BATCH_SIZE, shuffle=True
    )
    val_loader = torch.utils.data.DataLoader(
        val_dataset, batch_size=CFG.BATCH_SIZE, shuffle=False
    )
    test_loader = torch.utils.data.DataLoader(
        test_dataset, batch_size=CFG.BATCH_SIZE, shuffle=False
    )
    
    return train_loader, val_loader, test_loader
