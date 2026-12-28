# How to Cite

If you use this code or find our work helpful, please cite:

## **BibTeX**

```bibtex
@article{flightlab2024pinn,
  title={Physics-Informed vs Temporal Convolutional Networks for Quadrotor Wind Estimation: A Comparative Study},
  author={Prajwal K},
  journal={arXiv preprint},
  year={2024},
  note={Code available at: https://github.com/PrajwalK01/PINN}
}
```

## **APA Format**

Prajwal K. (2024). Physics-Informed vs Temporal Convolutional Networks for Quadrotor Wind Estimation: A Comparative Study. *arXiv preprint*. https://github.com/PrajwalK01/PINN

## **IEEE Format**

Prajwal K, "Physics-Informed vs Temporal Convolutional Networks for Quadrotor Wind Estimation: A Comparative Study," *arXiv preprint*, 2024. [Online]. Available: https://github.com/PrajwalK01/PINN

---

## **Key Contributions to Cite**

If you use specific components:

### **1. TCN vs PINN Comparison**
Our main finding that temporal structure outperforms physics constraints for quadrotor wind estimation.

### **2. Negative Result Methodology**
Systematic comparison showing when physics-informed learning does NOT help (valuable for the community).

### **3. Real Data Validation**
Leave-One-Out cross-validation on 11 real PX4 flight trajectories.

### **4. Turbulence Models**
Implementation of Dryden and Von Kármán turbulence (MIL-F-8785C) for UAV simulation.

### **5. Improved Rollout Integration**
RK2/RK4 methods for closed-loop prediction with neural dynamics models.

---

## **Related Work to Cite**

Our work builds on:

1. **TCN Foundations**: Bai et al., "An Empirical Evaluation of Generic Convolutional and Recurrent Networks for Sequence Modeling" (arXiv:1803.01271)

2. **PINN Theory**: Raissi et al., "Physics-informed neural networks" (Journal of Computational Physics, 2019)

3. **When PINNs Fail**: Wang et al., "Understanding and mitigating gradient flow pathologies in physics-informed neural networks" (SIAM J. Scientific Computing, 2021)

4. **Quadrotor Learning**: Shi et al., "Neural Lander: Stable Drone Landing Control using Learned Dynamics" (ICRA 2019)

---

## **Dataset Citation**

If you use our real flight data (`data/real/`):

```bibtex
@dataset{flightlab2024data,
  title={Real Quadrotor Flight Trajectories for Wind Estimation},
  author={Prajwal K},
  year={2024},
  howpublished={Included in FlightLab PINN repository},
  url={https://github.com/PrajwalK01/PINN/tree/main/data/real}
}
```

---

## **Code Citation**

For the dashboard and visualization tools:

```bibtex
@software{flightlab2024dashboard,
  title={FlightLab: Interactive Quadrotor Wind Estimation Dashboard},
  author={Prajwal K},
  year={2024},
  url={https://github.com/PrajwalK01/PINN}
}
```

---

## **Acknowledgments in Your Paper**

Suggested acknowledgment text:

> "We thank the authors of FlightLab PINN for making their code and data publicly available, which facilitated [describe what you used it for]."

---

## **Questions?**

For citation-related questions or collaborations:
- **GitHub Issues**: https://github.com/PrajwalK01/PINN/issues
- **Pull Requests**: Contributions welcome!

---

**Last Updated**: December 28, 2024  
**Version**: 1.0  
**DOI**: [To be assigned upon publication]
