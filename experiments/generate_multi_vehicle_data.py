"""
Multi-Vehicle Data Generation

Generates synthetic data for multiple quadrotors flying in formation
to train and evaluate the GNN model.
"""

import argparse
from pathlib import Path

import numpy as np


def simulate_formation_flight(num_drones: int = 3,
                               duration: float = 10.0,
                               dt: float = 0.01,
                               formation_type: str = 'line',
                               seed: int = 0) -> dict:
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
  if num_drones < 1:
    raise ValueError("num_drones must be positive")
  if duration <= 0 or dt <= 0:
    raise ValueError("duration and dt must be positive")
  if formation_type not in {'line', 'triangle', 'square'}:
    raise ValueError(f"unknown formation_type: {formation_type}")
  rng = np.random.default_rng(seed)
  num_steps = int(duration / dt)
  if num_steps <= 10:
    raise ValueError("duration must produce more than 10 timesteps")
  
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
  
  # Desired formation trajectory (sinusoidal leader plus smooth follower motion).
  t = np.arange(num_steps) * dt
  phase = rng.uniform(-np.pi, np.pi)
  speed_scale = rng.uniform(0.9, 1.1)
  leader_pos_x = 5.0 * np.sin(0.5 * speed_scale * t + phase)
  leader_pos_y = 2.0 * speed_scale * t
  leader_pos_z = 1.0 * np.cos(0.5 * speed_scale * t + phase)

  leader_vel_x = 2.5 * speed_scale * np.cos(0.5 * speed_scale * t + phase)
  leader_vel_y = 2.0 * speed_scale * np.ones_like(t)
  leader_vel_z = -0.5 * speed_scale * np.sin(0.5 * speed_scale * t + phase)
  leader_acc_x = -1.25 * speed_scale**2 * np.sin(0.5 * speed_scale * t + phase)
  leader_acc_y = np.zeros_like(t)
  leader_acc_z = -0.25 * speed_scale**2 * np.cos(0.5 * speed_scale * t + phase)
  desired_positions = np.zeros_like(positions)
  desired_velocities = np.zeros_like(velocities)
  desired_accelerations = np.zeros_like(accelerations)

  # Set desired states and feed them through tracking and wake dynamics.
  for i in range(num_drones):
    desired_positions[:, i, 0] = leader_pos_x + offsets[i, 0]
    desired_positions[:, i, 1] = leader_pos_y + offsets[i, 1]
    desired_positions[:, i, 2] = leader_pos_z + offsets[i, 2]
    
    desired_velocities[:, i, 0] = leader_vel_x
    desired_velocities[:, i, 1] = leader_vel_y
    desired_velocities[:, i, 2] = leader_vel_z
    desired_accelerations[:, i, 0] = leader_acc_x
    desired_accelerations[:, i, 1] = leader_acc_y
    desired_accelerations[:, i, 2] = leader_acc_z
    
    if i > 0:
      follower_phase = rng.uniform(-np.pi, np.pi)
      offset = 0.05 * np.sin(0.7 * t + follower_phase)
      offset_velocity = 0.035 * np.cos(0.7 * t + follower_phase)
      offset_acceleration = -0.0245 * np.sin(0.7 * t + follower_phase)
      desired_positions[:, i, 0] += offset
      desired_velocities[:, i, 0] += offset_velocity
      desired_accelerations[:, i, 0] += offset_acceleration

  positions[0] = desired_positions[0]
  velocities[0] = desired_velocities[0]
  gravity = 9.81
  kp = 1.5
  kd = 2.0
  for step in range(num_steps):
    tracking_acceleration = (
      desired_accelerations[step]
      + kp * (desired_positions[step] - positions[step])
      + kd * (desired_velocities[step] - velocities[step])
    )
    wake_acceleration = np.zeros((num_drones, 3))
    for i in range(num_drones):
      for j in range(num_drones):
        if i != j:
          rel_pos = positions[step, j] - positions[step, i]
          distance = np.linalg.norm(rel_pos)
          if rel_pos[1] > 0 and distance < 3.0:
            wake_acceleration[i, 2] -= 0.5 * np.exp(-distance)

    accelerations[step] = tracking_acceleration + wake_acceleration
    thrust_vector = tracking_acceleration.copy()
    thrust_vector[:, 2] += gravity
    thrust_magnitude = np.linalg.norm(thrust_vector, axis=1)
    if np.any(thrust_magnitude <= 1e-8):
      raise FloatingPointError("generated thrust magnitude is too small")
    controls[step, :, 0] = thrust_magnitude
    controls[step, :, 1] = -np.arcsin(
      np.clip(thrust_vector[:, 1] / thrust_magnitude, -1.0, 1.0)
    )
    controls[step, :, 2] = np.arctan2(
      thrust_vector[:, 0], thrust_vector[:, 2]
    )

    if step + 1 < num_steps:
      velocities[step + 1] = velocities[step] + accelerations[step] * dt
      positions[step + 1] = (
        positions[step]
        + velocities[step] * dt
        + 0.5 * accelerations[step] * dt**2
      )
  
  return {
    'positions': positions,
    'velocities': velocities,
    'controls': controls,
    'accelerations': accelerations,
    'dt': dt,
    'num_drones': num_drones,
    'formation_type': formation_type
  }


def prepare_gnn_dataset(trajectories: list[dict],
                        window_size: int = 10) -> tuple:
  """
  Build per-timestep graph samples and retain each sample's trajectory ID.
  
  Args:
    trajectories: List of trajectory dicts from simulate_formation_flight
    window_size: Number of initial timesteps to skip as warm-up
  
  Returns:
    node_features_list: List of [num_samples, num_drones, feature_dim]
    edge_indices_list: List of edge connectivity
    edge_features_list: List of edge features
    targets_list: List of target accelerations [num_samples, num_drones, 3]
    trajectory_ids: Trajectory index for every graph sample
  """
  if window_size < 0:
    raise ValueError("window_size must be non-negative")
  node_features_list = []
  edge_indices_list = []
  edge_features_list = []
  targets_list = []
  trajectory_ids = []

  for trajectory_id, traj in enumerate(trajectories):
    positions = traj['positions']
    velocities = traj['velocities']
    controls = traj['controls']
    accelerations = traj['accelerations']
    num_drones = traj['num_drones']
    num_steps = len(positions)
    if window_size >= num_steps:
      raise ValueError("warm-up window must be shorter than each trajectory")

    for t in range(window_size, num_steps):
      node_feats = np.concatenate(
        [positions[t], velocities[t], controls[t]],
        axis=1,
      )
      edge_index = []
      edge_feats = []
      radius = 10.0
      for i in range(num_drones):
        for j in range(num_drones):
          if i != j:
            rel_pos = positions[t, j] - positions[t, i]
            distance = np.linalg.norm(rel_pos)
            if distance < radius:
              edge_index.append([i, j])
              rel_vel = velocities[t, j] - velocities[t, i]
              edge_feats.append(np.concatenate([rel_pos, rel_vel]))

      if edge_index:
        edge_index = np.asarray(edge_index, dtype=np.int64).T
        edge_feats = np.asarray(edge_feats, dtype=np.float64)
      else:
        edge_index = np.zeros((2, 0), dtype=np.int64)
        edge_feats = np.zeros((0, 6), dtype=np.float64)

      node_features_list.append(node_feats)
      edge_indices_list.append(edge_index)
      edge_features_list.append(edge_feats)
      targets_list.append(accelerations[t])
      trajectory_ids.append(trajectory_id)

  if not node_features_list:
    raise ValueError("no graph samples were generated")
  return (
    node_features_list,
    edge_indices_list,
    edge_features_list,
    targets_list,
    trajectory_ids,
  )


def generate_dataset(num_trajectories: int = 20,
                     num_drones: int = 3,
                     duration: float = 10.0,
                     output_dir: str = "data/multi_vehicle",
                     seed: int = 0) -> dict:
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
  if num_trajectories < 2:
    raise ValueError("at least two trajectories are required")
  
  trajectories = []
  formation_types = ['line', 'triangle', 'square']
  
  for i in range(num_trajectories):
    formation = formation_types[i % len(formation_types)]
    traj = simulate_formation_flight(
      num_drones=num_drones,
      duration=duration,
      formation_type=formation,
      seed=seed + i,
    )
    trajectories.append(traj)
    
    if (i + 1) % 5 == 0:
      print(f"  Generated {i+1}/{num_trajectories} trajectories")
  
  # Prepare GNN dataset
  print("Preparing GNN dataset...")
  (
    node_features,
    edge_indices,
    edge_features,
    targets,
    trajectory_ids,
  ) = prepare_gnn_dataset(trajectories)
  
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
    'trajectory_ids': trajectory_ids,
    'num_drones': num_drones,
    'num_trajectories': num_trajectories
  }
  
  save_path = output_path / f"multi_vehicle_{num_drones}drones_{num_trajectories}traj.npz"
  if save_path.exists():
    raise FileExistsError(
      f"refusing to overwrite existing trajectory archive: {save_path}"
    )
  archive = {
    'num_drones': np.asarray(num_drones),
    'num_trajectories': np.asarray(num_trajectories),
    'seed': np.asarray(seed),
    'warmup_steps': np.asarray(10),
    'dt': np.asarray(trajectories[0]['dt']),
  }
  for i, trajectory in enumerate(trajectories):
    for key in ('positions', 'velocities', 'controls', 'accelerations'):
      archive[f'trajectory_{i:04d}_{key}'] = trajectory[key]
    archive[f'trajectory_{i:04d}_formation_type'] = np.asarray(
      trajectory['formation_type']
    )
  np.savez_compressed(save_path, **archive)
  
  print(f"\nDataset saved to: {output_path}")
  print(f"  Main file: {save_path}")
  print(f"  {num_trajectories} trajectory records")
  
  return dataset


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    '--output-dir',
    default='results_new/multi_vehicle_reproduced',
    help='directory for new trajectory archives (existing files are never overwritten)',
  )
  args = parser.parse_args()

  # Generate datasets for different configurations
  print("="*80)
  print("MULTI-VEHICLE DATA GENERATION")
  print("="*80)
  
  # 2 drones
  print("\n1. Generating 2-drone dataset...")
  generate_dataset(
    num_trajectories=10, num_drones=2, duration=5.0,
    output_dir=args.output_dir, seed=20
  )
  
  # 3 drones
  print("\n2. Generating 3-drone dataset...")
  generate_dataset(
    num_trajectories=15, num_drones=3, duration=5.0,
    output_dir=args.output_dir, seed=30
  )
  
  # 4 drones
  print("\n3. Generating 4-drone dataset...")
  generate_dataset(
    num_trajectories=10, num_drones=4, duration=5.0,
    output_dir=args.output_dir, seed=40
  )
  
  print("\n" + "="*80)
  print("DATA GENERATION COMPLETE")
  print("="*80)
