"""
Graph Neural Network for Multi-Quadrotor Dynamics

Implements GNN for learning inter-vehicle dynamics in multi-agent systems.
Addresses Phase 3 requirement for scalable multi-drone modeling.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Tuple, List
import numpy as np


class GraphConvLayer(nn.Module):
  """
  Graph Convolutional Layer for message passing between quadrotors
  
  Aggregates information from neighboring drones to predict dynamics
  """
  
  def __init__(self, in_channels: int, out_channels: int):
    super().__init__()
    
    # Node feature transformation
    self.node_linear = nn.Linear(in_channels, out_channels)
    
    # Edge feature transformation
    self.edge_linear = nn.Linear(6, out_channels)  # [rel_pos(3), rel_vel(3)]
    
    # Message aggregation
    self.message_linear = nn.Linear(out_channels * 2, out_channels)
    
  def forward(self, node_features: torch.Tensor, 
              edge_index: torch.Tensor,
              edge_features: torch.Tensor) -> torch.Tensor:
    """
    Args:
      node_features: [num_nodes, in_channels]
      edge_index: [2, num_edges] - connectivity
      edge_features: [num_edges, 6] - relative pos/vel
    
    Returns:
      updated_features: [num_nodes, out_channels]
    """
    # Transform node features
    node_out = self.node_linear(node_features)  # [num_nodes, out_channels]
    
    # Transform edge features
    edge_out = self.edge_linear(edge_features)  # [num_edges, out_channels]
    
    # Message passing
    source_nodes = edge_index[0]  # Source node indices
    target_nodes = edge_index[1]  # Target node indices
    
    # Get features of source nodes
    source_features = node_out[source_nodes]  # [num_edges, out_channels]
    
    # Combine source features with edge features
    messages = torch.cat([source_features, edge_out], dim=-1)  # [num_edges, 2*out_channels]
    messages = F.relu(self.message_linear(messages))  # [num_edges, out_channels]
    
    # Aggregate messages at target nodes
    aggregated = torch.zeros_like(node_out)
    for i in range(len(target_nodes)):
      aggregated[target_nodes[i]] += messages[i]
    
    # Combine with original node features
    output = F.relu(node_out + aggregated)
    
    return output


class QuadrotorGNN(nn.Module):
  """
  Graph Neural Network for Multi-Quadrotor Dynamics
  
  Architecture:
    - Node embedding: [pos(3), vel(3), u(4)] -> h(64)
    - 3 GCN layers with message passing
    - Per-node acceleration prediction
  
  Key Features:
    - Captures inter-vehicle aerodynamic effects
    - Scales to variable number of drones (2-10+)
    - Learns formation flight dynamics
    - Predicts wake turbulence interactions
  """
  
  def __init__(self, 
               node_feature_dim: int = 10,  # pos(3) + vel(3) + u(4)
               hidden_dim: int = 64,
               num_layers: int = 3):
    super().__init__()
    
    self.node_feature_dim = node_feature_dim
    self.hidden_dim = hidden_dim
    self.num_layers = num_layers
    
    # Node encoder
    self.node_encoder = nn.Sequential(
      nn.Linear(node_feature_dim, hidden_dim),
      nn.ReLU(),
      nn.Linear(hidden_dim, hidden_dim)
    )
    
    # Graph convolutional layers
    self.gcn_layers = nn.ModuleList([
      GraphConvLayer(hidden_dim, hidden_dim)
      for _ in range(num_layers)
    ])
    
    # Acceleration decoder (per node)
    self.decoder = nn.Sequential(
      nn.Linear(hidden_dim, hidden_dim // 2),
      nn.ReLU(),
      nn.Linear(hidden_dim // 2, 3)  # [ax, ay, az]
    )
    
  def forward(self, 
              node_features: torch.Tensor,
              edge_index: torch.Tensor,
              edge_features: torch.Tensor) -> torch.Tensor:
    """
    Forward pass for multi-drone dynamics prediction
    
    Args:
      node_features: [num_nodes, 10] - [pos, vel, control] per drone
      edge_index: [2, num_edges] - connectivity graph
      edge_features: [num_edges, 6] - [rel_pos, rel_vel] between drones
    
    Returns:
      accelerations: [num_nodes, 3] - predicted acceleration per drone
    """
    # Encode node features
    h = self.node_encoder(node_features)  # [num_nodes, hidden_dim]
    
    # Apply GCN layers
    for gcn_layer in self.gcn_layers:
      h = gcn_layer(h, edge_index, edge_features)
    
    # Decode to accelerations
    accelerations = self.decoder(h)  # [num_nodes, 3]
    
    return accelerations
  
  def count_parameters(self) -> int:
    """Count trainable parameters"""
    return sum(p.numel() for p in self.parameters() if p.requires_grad)


def build_graph(positions: np.ndarray, 
                velocities: np.ndarray,
                radius: float = 10.0) -> Tuple[torch.Tensor, torch.Tensor]:
  """
  Build graph connectivity based on spatial proximity
  
  Args:
    positions: [num_drones, 3]
    velocities: [num_drones, 3]
    radius: Maximum distance for edge creation (meters)
  
  Returns:
    edge_index: [2, num_edges]
    edge_features: [num_edges, 6] - [rel_pos, rel_vel]
  """
  num_drones = len(positions)
  
  edges = []
  edge_feats = []
  
  for i in range(num_drones):
    for j in range(num_drones):
      if i != j:
        # Compute relative position
        rel_pos = positions[j] - positions[i]
        distance = np.linalg.norm(rel_pos)
        
        # Only connect if within radius
        if distance < radius:
          # Add edge i -> j
          edges.append([i, j])
          
          # Compute edge features
          rel_vel = velocities[j] - velocities[i]
          edge_feat = np.concatenate([rel_pos, rel_vel])
          edge_feats.append(edge_feat)
  
  if len(edges) == 0:
    # No connections - return empty
    edge_index = torch.zeros((2, 0), dtype=torch.long)
    edge_features = torch.zeros((0, 6), dtype=torch.float32)
  else:
    edge_index = torch.tensor(edges, dtype=torch.long).T
    edge_features = torch.tensor(edge_feats, dtype=torch.float32)
  
  return edge_index, edge_features


def test_gnn():
  """Test GNN model creation and forward pass"""
  print("Testing QuadrotorGNN...")
  
  # Create model
  model = QuadrotorGNN(node_feature_dim=10, hidden_dim=64, num_layers=3)
  print(f"  Parameters: {model.count_parameters():,}")
  
  # Create sample data (3 drones)
  num_drones = 3
  
  # Node features: [pos(3), vel(3), u(4)]
  node_features = torch.randn(num_drones, 10)
  
  # Build graph (fully connected for test)
  edge_index = torch.tensor([
    [0, 0, 1, 1, 2, 2],  # source nodes
    [1, 2, 0, 2, 0, 1]   # target nodes
  ], dtype=torch.long)
  
  # Edge features: [rel_pos(3), rel_vel(3)]
  edge_features = torch.randn(6, 6)
  
  # Forward pass
  accelerations = model(node_features, edge_index, edge_features)
  print(f"  Input: {num_drones} drones")
  print(f"  Output shape: {accelerations.shape}")
  print(f"  Output range: [{accelerations.min():.3f}, {accelerations.max():.3f}]")
  
  print("  Test PASSED ✓")
  
  return model


if __name__ == '__main__':
  test_gnn()
