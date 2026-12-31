"""
Multi-Vehicle Data Generation

Generates synthetic data for multiple quadrotors flying in formation
to train and evaluate the GNN model.
"""

import numpy as np
import torch
from pathlib import Path
from typing import Tuple, List, Dict


def simulate_formation_flight(num_drones: int = 3,
                               duration: float = 10.0,
                               dt: float = 0.01,
                               formation_type: str = 'line') -> Dict:
  """
  Simulate multiple drones flying in formation
  
  Args:
    num_drones: Number of drones in formation
    duration: Simulation time (seconds)
    dt: Timestep (seconds)
    formation_type: 'line', 'triangle', 'square'
  
  Returns:
    dict with 'positions', 'velocities', 'controls', 'accelerations'
  """
  num_steps = int(duration / dt)
  
  # Initialize arrays
  positions = np.zeros((num_steps, num_drones, 3))
  velocities = np.zeros((num_steps, num_drones, 3))
  controls = np.zeros((num_steps, num_drones, 4))
  accelerations = np.zeros((num_steps, num_drones, 3))
  
  # Formation offsets (relative to leader)
  if formation_type == 'line':
    offsets = np.array([[i * 2.0, 0, 0] for i in range(num_drones)])
  elif formation_type == 'triangle':
    # Extend for more drones
    base_offsets = [
      [0, 0, 0],
      [-1.5, 2.0, 0],
      [1.5, 2.0, 0],
      [0, 4.0, 0]
    ]
    offsets = np.array(base_offsets[:num_drones] + 
                      [[i*2.0, (i//3)*2.0, 0] for i in range(num_drones - len(base_offsets))])
  elif formation_type == 'square':
    # Grid formation
    offsets = []
    grid_size = int(np.ceil(np.sqrt(num_drones)))
    for i in range(num_drones):
      row = i // grid_size
      col = i % grid_size
      offsets.append([col * 2.0, row * 2.0, 0])
    offsets = np.array(offsets)
  else:
    offsets = np.zeros((num_drones, 3))
  
  # Leader trajectory (sinusoidal)
  t = np.linspace(0, duration, num_steps)
  leader_pos_x = 5.0 * np.sin(0.5 * t)
  leader_pos_y = 2.0 * t
  leader_pos_z = 1.0 * np.cos(0.5 * t)
  
  leader_vel_x = 2.5 * np.cos(0.5 * t)
  leader_vel_y = 2.0 * np.ones_like(t)
  leader_vel_z = -0.5 * np.sin(0.5 * t)
  
  # Set positions and velocities for all drones
  for i in range(num_drones):
    positions[:, i, 0] = leader_pos_x + offsets[i, 0]
    positions[:, i, 1] = leader_pos_y + offsets[i, 1]
    positions[:, i, 2] = leader_pos_z + offsets[i, 2]
    
    velocities[:, i, 0] = leader_vel_x
    velocities[:, i, 1] = leader_vel_y
    velocities[:, i, 2] = leader_vel_z
    
    # Add small perturbations for followers
    if i > 0:
      positions[:, i] += 0.2 * np.random.randn(num_steps, 3)
      velocities[:, i] += 0.1 * np.random.randn(num_steps, 3)
  
  # Compute accelerations (finite differences)
  for i in range(num_drones):
    accelerations[1:, i] = (velocities[1:, i] - velocities[:-1, i]) / dt
    accelerations[0, i] = accelerations[1, i]
  
  # Generate controls (simplified)
  g = 9.81
  mass = 1.0
  for i in range(num_drones):
    # Thrust to counteract gravity + acceleration
    thrust = mass * (g + accelerations[:, i, 2])
    controls[:, i, 0] = thrust
    controls[:, i, 1:] = 0.1 * np.random.randn(num_steps, 3)  # Small angular rates
  
  # Add aerodynamic interactions (simplified wake effect)
  for step in range(num_steps):
    for i in range(num_drones):
      # Check if any drone is ahead and close
      for j in range(num_drones):
        if i != j:
          rel_pos = positions[step, j] - positions[step, i]
          distance = np.linalg.norm(rel_pos)
          
          # If j is ahead of i and close, i experiences wake turbulence
          if rel_pos[1] > 0 and distance < 3.0:
            # Downwash effect
            wake_effect = -0.5 * np.exp(-distance) * np.array([0, 0, 1])
            accelerations[step, i] += wake_effect
  
  return {
    'positions': positions,
    'velocities': velocities,
    'controls': controls,
    'accelerations': accelerations,
    'dt': dt,
    'num_drones': num_drones,
    'formation_type': formation_type
  }


def prepare_gnn_dataset(trajectories: List[Dict],
                        window_size: int = 10) -> Tuple:
  """
  Prepare dataset for GNN training
  
  Args:
    trajectories: List of trajectory dicts from simulate_formation_flight
    window_size: Temporal window size
  
  Returns:
    node_features_list: List of [num_samples, num_drones, feature_dim]
    edge_indices_list: List of edge connectivity
    edge_features_list: List of edge features
    targets_list: List of target accelerations [num_samples, num_drones, 3]
  """
  node_features_list = []
  edge_indices_list = []
  edge_features_list = []
  targets_list = []
  
  for traj in trajectories:
    positions = traj['positions']
    velocities = traj['velocities']
    controls = traj['controls']
    accelerations = traj['accelerations']
    num_drones = traj['num_drones']
    
    num_steps = len(positions)
    
    # Create samples with sliding window
    for t in range(window_size, num_steps):
      # Node features: [pos(3), vel(3), u(4)]
      node_feats = np.concatenate([
        positions[t],      # [num_drones, 3]
        velocities[t],     # [num_drones, 3]
        controls[t]        # [num_drones, 4]
      ], axis=1)  # [num_drones, 10]
      
      # Build graph connectivity (fully connected within radius)
      edge_index = []
      edge_feats = []
      
      radius = 10.0  # meters
      for i in range(num_drones):
        for j in range(num_drones):
          if i != j:
            rel_pos = positions[t, j] - positions[t, i]
            distance = np.linalg.norm(rel_pos)
            
            if distance < radius:
              edge_index.append([i, j])
              rel_vel = velocities[t, j] - velocities[t, i]
              edge_feat = np.concatenate([rel_pos, rel_vel])
              edge_feats.append(edge_feat)
      
      if len(edge_index) > 0:
        edge_index = np.array(edge_index).T  # [2, num_edges]
        edge_feats = np.array(edge_feats)    # [num_edges, 6]
      else:
        edge_index = np.zeros((2, 0), dtype=np.int64)
        edge_feats = np.zeros((0, 6))
      
      # Target: acceleration at time t
      target = accelerations[t]  # [num_drones, 3]
      
      node_features_list.append(node_feats)
      edge_indices_list.append(edge_index)
      edge_features_list.append(edge_feats)
      targets_list.append(target)
  
  return node_features_list, edge_indices_list, edge_features_list, targets_list


def generate_dataset(num_trajectories: int = 20,
                     num_drones: int = 3,
                     duration: float = 10.0,
                     output_dir: str = "data/multi_vehicle") -> Dict:
  """
  Generate complete multi-vehicle dataset
  
  Args:
    num_trajectories: Number of flight trajectories to generate
    num_drones: Number of drones per trajectory
    duration: Duration of each trajectory (seconds)
    output_dir: Output directory
  
  Returns:
    Dataset dictionary
  """
  print(f"Generating {num_trajectories} trajectories with {num_drones} drones each...")
  
  trajectories = []
  formation_types = ['line', 'triangle', 'square']
  
  for i in range(num_trajectories):
    formation = formation_types[i % len(formation_types)]
    traj = simulate_formation_flight(
      num_drones=num_drones,
      duration=duration,
      formation_type=formation
    )
    trajectories.append(traj)
    
    if (i + 1) % 5 == 0:
      print(f"  Generated {i+1}/{num_trajectories} trajectories")
  
  # Prepare GNN dataset
  print("Preparing GNN dataset...")
  node_features, edge_indices, edge_features, targets = prepare_gnn_dataset(trajectories)
  
  print(f"  Total samples: {len(node_features)}")
  print(f"  Node features shape: {node_features[0].shape}")
  print(f"  Avg edges per sample: {np.mean([len(e[0]) for e in edge_indices]):.1f}")
  
  # Save dataset
  output_path = Path(output_dir)
  output_path.mkdir(parents=True, exist_ok=True)
  
  dataset = {
    'node_features': node_features,
    'edge_indices': edge_indices,
    'edge_features': edge_features,
    'targets': targets,
    'num_drones': num_drones,
    'num_trajectories': num_trajectories
  }
  
  save_path = output_path / f"multi_vehicle_{num_drones}drones_{num_trajectories}traj.npz"
  
  # Convert lists to arrays for saving (note: variable-size edges require special handling)
  np.savez(save_path,
           num_drones=num_drones,
           num_trajectories=num_trajectories,
           num_samples=len(node_features))
  
  # Save individual samples
  for i, (nf, ei, ef, tgt) in enumerate(zip(node_features, edge_indices, edge_features, targets)):
    sample_path = output_path / f"sample_{i:05d}.npz"
    np.savez(sample_path,
             node_features=nf,
             edge_index=ei,
             edge_features=ef,
             target=tgt)
  
  print(f"\nDataset saved to: {output_path}")
  print(f"  Main file: {save_path}")
  print(f"  {len(node_features)} sample files")
  
  return dataset


if __name__ == '__main__':
  # Generate datasets for different configurations
  print("="*80)
  print("MULTI-VEHICLE DATA GENERATION")
  print("="*80)
  
  # 2 drones
  print("\n1. Generating 2-drone dataset...")
  generate_dataset(num_trajectories=10, num_drones=2, duration=5.0)
  
  # 3 drones
  print("\n2. Generating 3-drone dataset...")
  generate_dataset(num_trajectories=15, num_drones=3, duration=5.0)
  
  # 4 drones
  print("\n3. Generating 4-drone dataset...")
  generate_dataset(num_trajectories=10, num_drones=4, duration=5.0)
  
  print("\n" + "="*80)
  print("DATA GENERATION COMPLETE")
  print("="*80)
