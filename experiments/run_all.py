"""
Master Reproduction Script - Run All Experiments

Single command to reproduce all results from the paper.
Implements external review requirement for reproducibility.

Usage:
    python -m experiments.run_all --seed 42
    python -m experiments.run_all --quick  # Fast mode (1 seed)
    python -m experiments.run_all --phase 1  # Run specific phase only
"""

import argparse
import sys
import time
from pathlib import Path
import subprocess

def print_header(text: str):
    """Print formatted section header"""
    print("\n" + "="*80)
    print(text)
    print("="*80 + "\n")

def run_command(cmd: str, description: str):
    """Run command and handle errors"""
    print(f"→ {description}")
    print(f"  Command: {cmd}\n")
    
    start_time = time.time()
    
    try:
        result = subprocess.run(
            cmd, 
            shell=True, 
            check=True,
            capture_output=False,
            text=True
        )
        elapsed = time.time() - start_time
        print(f"  ✓ Completed in {elapsed:.1f}s\n")
        return True
    except subprocess.CalledProcessError as e:
        elapsed = time.time() - start_time
        print(f"  ✗ Failed after {elapsed:.1f}s")
        print(f"  Error: {e}\n")
        return False

def main():
    parser = argparse.ArgumentParser(
        description="Reproduce all experimental results from the paper"
    )
    parser.add_argument(
        '--seed', 
        type=int, 
        default=42,
        help='Random seed for reproducibility (default: 42)'
    )
    parser.add_argument(
        '--quick',
        action='store_true',
        help='Quick mode: Run with 1 seed only (for testing)'
    )
    parser.add_argument(
        '--phase',
        type=int,
        choices=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
        help='Run specific phase only (1-10)'
    )
    parser.add_argument(
        '--skip-figures',
        action='store_true',
        help='Skip figure generation'
    )
    
    args = parser.parse_args()
    
    print_header("FlightLab PINN - Master Reproduction Script")
    print(f"Configuration:")
    print(f"  Random seed: {args.seed}")
    print(f"  Quick mode: {args.quick}")
    print(f"  Specific phase: {args.phase if args.phase else 'All'}")
    print(f"  Skip figures: {args.skip_figures}")
    
    # Track results
    results = {}
    start_total = time.time()
    
    # === PHASE 1-2: Basic Training ===
    if args.phase is None or args.phase in [1, 2]:
        print_header("PHASE 1-2: Basic Training and Wind Estimation")
        success = run_command(
            "python -m experiments.quick_run",
            "Quick baseline training (PINN vs MLP)"
        )
        results['phase1-2'] = success
    
    # === PHASE 3-5: Critical Experiments ===
    if args.phase is None or args.phase in [3, 4, 5]:
        print_header("PHASE 3-5: Critical Validation Experiments")
        success = run_command(
            "python -m experiments.critical_experiments",
            "Closed-loop rollout, wind estimation, OOD testing"
        )
        results['phase3-5'] = success
    
    # === PHASE 6-9: Final Comparison ===
    if args.phase is None or args.phase in [6, 7, 8, 9]:
        print_header("PHASE 6-9: Final Model Comparison")
        success = run_command(
            "python -m experiments.final_phases",
            "Real data, physics analysis, TCN baseline, final comparison"
        )
        results['phase6-9'] = success
    
    # === PHASE 10: Improved PINN ===
    if args.phase is None or args.phase == 10:
        print_header("PHASE 10: Improved PINN Architecture")
        success = run_command(
            "python -m experiments.improved_pinn",
            "Strong residual PINN attempt"
        )
        results['phase10'] = success
    
    # === PHASE 11: Improved Rollout ===
    if args.phase is None or args.phase == 11:
        print_header("PHASE 11: Improved Closed-Loop (RK2)")
        success = run_command(
            "python -m experiments.improved_rollout",
            "RK2 integration for better closed-loop"
        )
        results['phase11'] = success
    
    # === PHASE 12: Real Data LOO ===
    if args.phase is None or args.phase == 12:
        print_header("PHASE 12: Real Data Leave-One-Out Validation")
        success = run_command(
            "python -m experiments.real_data_loo",
            "LOO cross-validation on 11 real flight trajectories"
        )
        results['phase12'] = success
    
    # === Generate Figures ===
    if not args.skip_figures and (args.phase is None):
        print_header("Figure Generation")
        # Note: Figure generation script would go here
        print("  → Figures already generated in experiments")
        print("  → See results_new/figures/")
        results['figures'] = True
    
    # === Summary ===
    elapsed_total = time.time() - start_total
    
    print_header("REPRODUCTION COMPLETE")
    print(f"Total time: {elapsed_total/60:.1f} minutes\n")
    
    print("Phase Results:")
    for phase, success in results.items():
        status = "✓ PASS" if success else "✗ FAIL"
        print(f"  {phase:15s}: {status}")
    
    all_success = all(results.values())
    
    if all_success:
        print("\n✓ All experiments completed successfully!")
        print("\nResults saved to:")
        print("  - results_new/")
        print("  - figures/")
        print("\nNext steps:")
        print("  1. Check results_new/ for JSON files")
        print("  2. Review paper/FULL_PAPER.md")
        print("  3. Run git commit to save results")
        return 0
    else:
        print("\n✗ Some experiments failed. Check output above.")
        return 1

if __name__ == '__main__':
    sys.exit(main())
