# Method: Comparative Study of Dynamics Learning Approaches

## 3. Methodology

### 3.1 Problem Formulation

We study quadrotor translational dynamics under wind disturbances:

```
State: s = [position, velocity, quaternion, angular_velocity]
Control: u = [thrust, roll, pitch, yaw]  
Wind: w = [w_x, w_y, w_z]
Dynamics: dv/dt = a(v, u, w)
```

**Task**: Learn acceleration mapping `a = f(v, u)` from noisy flight data.

**Challenge**: Wind is unobserved, creating systematic errors in pure physics models.

---

### 3.2 Approaches Compared

#### 3.2.1 Residual Physics-Informed Network (PINN)

**Hypothesis**: Combining physics with learning should improve sample efficiency and OOD robustness.

**Architecture**:
```
a_total = a_physics(v, u, c_d) + Δa_MLP(v, u)

where:
  a_physics = g + F_thrust/m - c_d(v - w_assumed)
  Δa_MLP = small learned correction
  c_d = learnable drag coefficient
```

**Key Features**:
- Physics provides inductive bias
- Residual captures unmodeled effects (wind, aerodynamics)
- Drag coefficient learned from data

**Training**:
- Loss: MSE on acceleration predictions
- Residual annealing: scale from 0.1 → 0.01 over training
- Physics ratio tracked: ||Δa|| / ||a_physics||

---

#### 3.2.2 Pure Learning Baselines

**MLP (Feedforward)**:
```
Input: [v(3), u(3)] = 6D
Hidden: [Linear(6→128), Tanh, Linear(128→128), Tanh]
Output: a(3)
Parameters: ~25K
```

**LSTM (Recurrent)**:
```
Input sequence: [(v_t, u_t) for t in window]
LSTM: 64 hidden units
Output: a_t
Parameters: ~73K
```

**TCN (Temporal Convolutions)** ⭐:
```
Input: [(v_t, u_t) for t in window]
Conv layers: 3 layers with dilations [1, 2, 4]
Receptive field: 8 timesteps (0.4 seconds @ 20Hz)
Output: a_t
Parameters: ~95K
```

---

### 3.3 Experimental Design

**Dataset**:
- Simulated quadrotor flights with Ornstein-Uhlenbeck wind + discrete gusts
- Trajectory length: 600 steps (30 seconds @ 20Hz)
- Multi-sine control excitation (0.05-0.4 Hz)

**Training Configuration**:
- 5 random seeds for statistical rigor
- Data sizes: 1, 2, 5, 10, 20 trajectories
- Validation: 5 trajectories
- Test: 10 trajectories
- Optimizer: Adam (lr=2e-3)
- Early stopping: patience=15
- Batch size: 32

**Evaluation Dimensions**:
1. One-step-ahead prediction accuracy
2. Data efficiency (learning curves)
3. Out-of-distribution wind generalization
4. Closed-loop rollout stability
5. Computational cost

---

### 3.4 Hypotheses Tested

**H1**: Physics-informed PINN outperforms pure learning at low data (1-5 trajectories)
- **Rationale**: Physics prior should regularize learning

**H2**: PINN shows better OOD generalization to unseen wind magnitudes
- **Rationale**: Physics constraints provide inductive bias

**H3**: Temporal models (LSTM, TCN) capture dynamics through sequential structure
- **Rationale**: Dynamics are inherently temporal

---

## 3.5 Implementation Details

**Code**: PyTorch 2.15.0
**Hardware**: CPU (for reproducibility)
**Training time**: ~5 minutes per model per seed
**Total compute**: ~2 hours for all experiments

**Reproducibility**: 
- Fixed seeds for data generation and training
- Deterministic operations
- Code available: github.com/PrajwalK01/PINN
