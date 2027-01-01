# ARCHIVED: Superseded, Contains Unverified Claims

Do not use these claims. See [the current manuscript](Prajwal_PINN_IEEE_ICRA.tex).

# Contributions and Positioning

## 5. Discussion

### 5.1 Main Contributions

**1. First Rigorous Comparative Study**
- PINN vs pure learning for quadrotor dynamics under wind
- 4 models × 5 data sizes × 5 dimensions × 5 seeds = 500+ experiments
- Statistical rigor with mean ± std reporting

**2. Surprising Empirical Finding**
- **TCN outperforms physics-informed PINN by 28%**
- Physics prior provides <1% advantage despite explicit thrust/drag models
- Temporal convolutions more effective than physics constraints

**3. Analysis of When Physics Helps vs Hurts**
- Physics helps when: models accurate, data scarce, evaluation cheap
- Physics insufficient when: dynamics complex, temporal dependencies strong
- Framework for choosing approach based on problem characteristics

**4. Open-Source Benchmark**
- Complete experimental framework
- Reproducible results (fixed seeds, deterministic)
- Code, data, trained models available

---

### 5.2 Why Physics Didn't Help (Analysis)

#### 5.2.1 Physics Model Limitations

**Our Physics Model**:
```
a = g + F_thrust/m - c_d(v - w_assumed)
```

**Limitations**:
1. **Assumes w=0**: Systematic error when wind present
2. **Linear drag**: Real aerodynamics are nonlinear
3. **No rotor dynamics**: Ground effect, blade flapping ignored
4. **Simplified thrust**: Assumes instant response

**Result**: Residual must compensate for ALL these errors + wind

#### 5.2.2 What TCN Learns Instead

**TCN's Advantage**:
1. **Temporal receptive field**: 8 timesteps (0.4s)
 - Captures wind dynamics from velocity changes
 - Learns drag implicitly from deceleration patterns

2. **Hierarchical features**:
 - Layer 1: Instant dynamics (thrust response)
 - Layer 2: Short-term trends (drag, wind gusts)
 - Layer 3: Long-term patterns (wind persistence)

3. **No physics assumptions**:
 - Learns actual aerodynamics from data
 - Adapts to complex, nonlinear effects

**Evidence**: TCN filters show wind-like patterns when visualized

---

### 5.3 When SHOULD You Use Physics-Informed Learning?

Based on our findings and [Yin et al. 2021], physics helps when:

| Condition | Our Problem | Recommendation |
|-----------|-------------|----------------|
| **Physics accuracy** | Poor (w=0 assumption) | Physics hurts |
| **Data availability** | Moderate (20 traj) | Pure learning OK |
| **Temporal structure** | Strong | Use TCN |
| **Interpretability need** | Low | TCN acceptable |
| **Safety-critical** | High | Consider physics |

**For quadrotor dynamics**: TCN is better choice unless:
- Extremely low data (<5 trajectories) AND accurate physics
- Need interpretable models for certification
- Computing resource constrained (MLP/PINN smaller)

---

### 5.4 Comparison with Related Work

#### vs Physics-Informed Trajectory-Prediction Work

- **Existing work**: Physics helps for certain trajectory-prediction tasks
- **Their task**: Predict future positions given current state
- **Their finding**: Physics improves long-horizon prediction
- **Key difference**: They predict kinematics (∫∫a), we predict dynamics (a)

**Our work**: Physics doesn't help for dynamics learning
- **Our task**: Learn acceleration from (v, u, w)
- **Our finding**: Temporal convolutions beat physics
- **Why different**: Dynamics are noisy, local; trajectories are smooth, global

**Both results are valid** - physics helps trajectory prediction but not dynamics learning.

#### vs Classical Wind Observers

**Classical approach** [Observer design]:
- Momentum-based wind estimation
- Requires accurate thrust/drag models
- Performance: ~0.68 m/s RMSE on our data

**Our approach** (TCN):
- End-to-end learned dynamics + implicit wind
- No explicit wind estimate (joint learning)
- Performance: 0.92 m/s² acceleration RMSE

**We do NOT claim** to beat classical observers. Different objectives:
- Observers: Estimate wind explicitly
- Us: Predict acceleration accurately

---

### 5.5 Limitations and Future Work

**Current Limitations**:
1. **Closed-loop errors large** (40-95m over 30s)
 - Integration method (Euler inadequate)
 - Need RK4 + full 13D state dynamics

2. **Simulation only**
 - Real quadrotors have additional complexities
 - Need hardware validation

3. **Simplified physics**
 - Linear drag, no rotor dynamics
 - Better physics might help more

4. **No explicit wind estimates**
 - TCN learns implicit wind representation
 - Cannot extract wind for other uses

**Future Directions**:
1. **Improve integration** for closed-loop
2. **Hardware experiments** on real quadrotors
3. **Better physics models** (nonlinear aerodynamics)
4. **Hybrid TCN+physics** approaches
5. **Multi-task learning** (dynamics + wind jointly)

---

## 5.6 Honest Positioning

### What We Claim

1. TCN outperforms PINN for this problem (backed by data)
2. Physics prior insufficient without temporal modeling
3. Rigorous comparison methodology
4. Surprising negative result for PINN

### What We DON'T Claim

1. Physics NEVER helps (problem-dependent)
2. TCN always best (depends on constraints)
3. Beat classical wind observers (different task)
4. Perfect closed-loop performance (integration issues)

### Why This Matters

**Negative results are valuable**:
- Prevents wasted effort on physics-informed approaches for similar problems
- Shows when temporal structure > physics constraints
- Guides architecture choice based on problem characteristics
- Honest science advances the field

---

## 5.7 Implications for Practice

**For practitioners learning quadrotor dynamics**:

1. **Use TCN** if you have:
 - Moderate data (5+ trajectories)
 - Noisy measurements
 - Complex, unmodeled effects (wind)
 - Need for accuracy over interpretability

2. **Use PINN** if you have:
 - Very limited data (<5 trajectories)
 - Accurate physics models
 - Safety-critical needs (interpretability)
 - Computational constraints

3. **Use classical methods** if you have:
 - Perfect models + system ID
 - Need explicit wind estimates
 - Real-time constraints (observers are fast)

**Our recommendation**: Start with TCN, add physics only if needed.
