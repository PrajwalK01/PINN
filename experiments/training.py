"""Training exports from the reproducible paper experiment pipeline."""

from experiments.paper_experiments import (
    fit_model,
    make_windows,
    run_synthetic,
    set_seed,
)

__all__ = ["fit_model", "make_windows", "run_synthetic", "set_seed"]


if __name__ == "__main__":
    run_synthetic()
