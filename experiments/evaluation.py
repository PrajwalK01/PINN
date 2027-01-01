"""Evaluation exports from the reproducible paper experiment pipeline."""

import argparse

from experiments.paper_experiments import evaluate_rmse, run_real_loo

__all__ = ["evaluate_rmse", "run_real_loo"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/real/combined.npz")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--output", default="results_new/real_data_loo_reproduced.json")
    args = parser.parse_args()
    run_real_loo(
        data_path=args.data,
        n_seeds=args.seeds,
        epochs=args.epochs,
        output_path=args.output,
    )


if __name__ == "__main__":
    main()
