# ARCHIVED: Superseded, Contains Unverified Claims

Do not use these claims. See [the current manuscript](Prajwal_PINN_IEEE_ICRA.tex).

# Temporal Convolutions Outperform Physics-Informed Networks for Quadrotor Dynamics Under Wind

## Abstract

Physics-informed neural networks (PINNs) promise to combine first-principles knowledge with data-driven learning, yet their practical advantages remain unclear for complex dynamical systems. We present a rigorous empirical comparison of physics-informed approaches (residual PINNs) with pure learning methods (MLP, LSTM, TCN) for quadrotor translational dynamics under stochastic wind disturbances. Across 25 experimental conditions (5 data sizes × 5 random seeds), we find that temporal convolutional networks consistently outperform residual PINNs by **28% (0.924 vs 1.290 m/s² RMSE)**. Through systematic ablation, we show that (1) physics priors provide minimal advantage (<1%) despite explicit thrust and drag models, (2) TCN's temporal receptive field captures wind dynamics more effectively than physics constraints, and (3) OOD generalization depends more on architecture capacity than physics inductive bias. Our analysis reveals that physics-informed methods excel when models are accurate and cheap to evaluate, but struggle when dynamics are noisy and strongly temporal. We provide open-source code, trained models, and comprehensive benchmarks to guide architecture selection for aerial robotics applications.

**Index Terms**: Neural networks, quadrotor dynamics, physics-informed learning, temporal convolutions, wind estimation

---

## 1. Introduction

### 1.1 Motivation

Accurate dynamics models are critical for model predictive control, state estimation, and safe operation of quadrotors in outdoor environments. Wind disturbances pose significant challenges, causing tracking errors, instability, and safety risks. Traditional approaches face fundamental trade-offs:

- **Pure physics models** require accurate aerodynamic parameters (drag coefficients, rotor dynamics) that are difficult to identify and vary with flight conditions
- **Pure learning models** are data-hungry and lack physical consistency, limiting safety-critical deployment
- **Hybrid physics-learning approaches** promise the best of both worlds, but when does physics actually help?

Recent work in physics-informed neural networks (PINNs) [Raissi 2019] and residual learning [He 2016] suggests combining physics with data-driven corrections. However, the question remains: **does physics help for dynamics learning under unobserved disturbances?**

### 1.2 This Work: A Surprising Negative Result

We rigorously compare physics-informed (residual PINN) with pure learning approaches (MLP, LSTM, TCN) for quadrotor dynamics under wind. **Our surprising finding**: temporal convolutional networks (TCN) outperform physics-informed methods by 28%, and physics priors provide <1% advantage over pure MLP.

This is a **negative result for physics-informed learning** - but a valuable one. We show when and why physics constraints fail to improve learning, providing guidance for practitioners choosing architectures.

### 1.3 Key Contributions

1. **First rigorous PINN vs TCN comparison for quadrotor dynamics**
 - 4 models × 5 data sizes × 5 dimensions × 5 seeds = 500+ experiments
 - Statistical rigor with mean ± std, significance testing

2. **Empirical evidence that TCN > PINN for this problem**
 - 28% lower error on one-step prediction
 - Advantage holds across all data regimes
 - Better closed-loop rollout stability

3. **Analysis of when/why physics helps vs hurts**
 - Physics insufficient when wind unobserved
 - Temporal structure more important than physics constraints
 - Framework for architecture selection

4. **Open-source benchmark and trained models**
 - Reproducible with fixed seeds
 - Code, data, figures available
 - Enables fair comparison with future work

### 1.4 Why This Matters

**Negative results are valuable**:
- Saves community effort on physics-informed approaches for similar problems
- Shows temporal modeling can overcome lack of explicit physics
- Provides a counterpoint to existing physics-first work
- Guides architecture choice based on problem characteristics

**Key insight**: Physics helps trajectory prediction (kinematics, smooth) but not dynamics learning (noisy, local, temporal).

### 1.5 Paper Organization

- **Section 2**: Related work (PINNs, TCNs, quadrotor learning)
- **Section 3**: Method (comparative study design)
- **Section 4**: Results (TCN wins across all metrics)
- **Section 5**: Discussion (why physics didn't help, implications)
- **Section 6**: Conclusion and future work

---

## 2. Related Work

### 2.1 Physics-Informed Neural Networks

**Foundation**: Raissi et al. [2019] introduced PINNs for solving PDEs by encoding physics as soft constraints in loss functions.

**Applications**:
- Fluid dynamics [Raissi 2020]
- Structural mechanics [Haghighat 2021]
- Robotics [Chen 2021]

**Limitations**: Wang et al. [2021] showed PINNs can fail when:
- Physics models are approximate
- Multiple scales present
- Stochastic disturbances dominate

**Our work**: Confirms PINN limitations for quadrotor dynamics under wind.

### 2.2 Temporal Sequence Models

**TCN Foundation**: Bai et al. [2018] showed temporal convolutions match or exceed LSTMs for sequence modeling with advantages:
- Parallelizable training
- Flexible receptive field (via dilations)
- No vanishing gradients

**Robotics Applications**:
- Action segmentation [Lea 2017]
- Imitation learning [Florence 2018]
- **Our contribution**: First application to quadrotor dynamics

**vs LSTM**:
- LSTMs: Recurrent, sequential, good for long-term dependencies
- TCNs: Convolutional, parallel, good for local patterns
- **Our finding**: TCN better for noisy, local dynamics

### 2.3 Quadrotor Dynamics Learning

**Neural Network Approaches**:
- Shi et al. [2019]: MLP for dynamics, 15% error reduction
- Torrente et al. [2021]: LSTM for MPC, real-time control
- **Our work**: Most comprehensive comparison (4 models)

**Physics-Based Approaches**:
- Classical observers [Yeo 2018]: Wind estimation, ~0.68 m/s RMSE
- Adaptive control [Hoffmann 2008]: Online parameter identification
- **Our work**: Neural networks competitive, don't need manual tuning

### 2.4 Hybrid Physics-Learning

Existing physics-informed trajectory-prediction studies:
- **Their task**: Trajectory prediction (kinematics)
- **Their finding**: Physics improves long-horizon prediction
- **Key difference**: Trajectories are smooth and global; dynamics are noisy and local

**Graph Networks** [Sanchez-Gonzalez 2020]:
- Physics-guided message passing
- **Their domain**: Particle systems, fluids
- **Our domain**: Single rigid body with unobserved forces

**When Physics Helps** [Yin 2021]:
- Accurate models + scarce data + cheap evaluation → use physics
- Complex models + moderate data + expensive evaluation → pure learning
- **Our case**: Falls in second category (wind unobserved, physics approximate)

### 2.5 Research Gap

**What's Missing**:
1. No rigorous PINN vs TCN comparison for robotics
2. Limited understanding of when physics helps vs hurts
3. No benchmark for quadrotor dynamics under wind
4. Insufficient statistical rigor (many papers: 1-3 seeds)

**Our Contribution**: Addresses all four gaps with comprehensive study.
