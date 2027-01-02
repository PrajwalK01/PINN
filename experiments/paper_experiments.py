"""Reproducible, trajectory-separated experiments used by the paper."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from experiments.config import CFG
from experiments.data_generation import build_features, make_dataset_split
from experiments.models import (
    ImprovedResidualPINN,
    LSTMBaseline,
    MLPBaseline,
    TCNBaseline,
)
from experiments.physics import physics_acceleration_t

DEVICE = CFG.DEVICE
MODEL_NAMES = ("pinn", "mlp", "lstm", "tcn")


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def make_windows(
    velocity: np.ndarray,
    controls: np.ndarray,
    acceleration: np.ndarray,
) -> TensorDataset:
    """Make histories ending at each target sample, without crossing trajectories."""
    if velocity.ndim != 3 or controls.ndim != 3 or acceleration.ndim != 3:
        raise ValueError("velocity, controls, and acceleration must be [trajectory, time, feature]")
    if velocity.shape[0] == 0:
        raise ValueError("at least one trajectory is required")
    if velocity.shape[:2] != controls.shape[:2] or velocity.shape[:2] != acceleration.shape[:2]:
        raise ValueError("velocity, controls, and acceleration must share trajectory/time dimensions")
    if velocity.shape[-1] != 3 or controls.shape[-1] != 3 or acceleration.shape[-1] != 3:
        raise ValueError("expected three velocity, control, and acceleration components")
    if velocity.shape[1] < CFG.K:
        raise ValueError(f"each trajectory needs at least CFG.K={CFG.K} samples")

    velocity_tensor = torch.as_tensor(velocity, dtype=torch.float32)
    control_tensor = torch.as_tensor(controls, dtype=torch.float32)
    acceleration_tensor = torch.as_tensor(acceleration, dtype=torch.float32)
    features = build_features(velocity_tensor, control_tensor)
    windows = features.unfold(1, CFG.K, 1).permute(0, 1, 3, 2).contiguous()
    targets = acceleration_tensor[:, CFG.K - 1 :]
    current_velocity = velocity_tensor[:, CFG.K - 1 :]
    current_controls = control_tensor[:, CFG.K - 1 :]

    n_trajectories, n_windows = windows.shape[:2]
    return TensorDataset(
        windows.reshape(n_trajectories * n_windows, CFG.K, 6),
        current_velocity.reshape(-1, 3),
        current_controls.reshape(-1, 3),
        targets.reshape(-1, 3),
    )


def _new_model(model_name: str) -> nn.Module:
    if model_name == "pinn":
        return ImprovedResidualPINN(h=128)
    if model_name == "mlp":
        return MLPBaseline(h=128)
    if model_name == "lstm":
        return LSTMBaseline(h=64)
    if model_name == "tcn":
        return TCNBaseline(num_channels=[64, 128, 128], kernel_size=3)
    raise ValueError(f"unknown model: {model_name}")


def _predict(
    model: nn.Module,
    model_name: str,
    features: torch.Tensor,
    velocity: torch.Tensor,
    controls: torch.Tensor,
    kd: float,
    kq: float,
) -> torch.Tensor:
    if model_name == "pinn":
        wind, residual = model(features.flatten(start_dim=1))
        physics = physics_acceleration_t(
            controls.unsqueeze(1),
            velocity.unsqueeze(1),
            wind.unsqueeze(1),
            kd,
            kq,
        ).squeeze(1)
        return physics + residual
    if model_name == "mlp":
        return model(features.flatten(start_dim=1))
    if model_name == "lstm":
        prediction, _ = model(features)
        return prediction[:, -1]
    if model_name == "tcn":
        return model(features)
    raise ValueError(f"unknown model: {model_name}")


def _loader(
    dataset: TensorDataset,
    batch_size: int,
    shuffle: bool,
    seed: int,
) -> DataLoader:
    generator = torch.Generator()
    generator.manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        generator=generator,
    )


def fit_model(
    model_name: str,
    train_data: TensorDataset,
    seed: int,
    kd: float,
    kq: float,
    epochs: int,
    batch_size: int = 128,
    val_data: TensorDataset | None = None,
    patience: int = 12,
) -> tuple[nn.Module, int]:
    if epochs < 1:
        raise ValueError("epochs must be positive")
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if patience < 1:
        raise ValueError("patience must be positive")
    set_seed(seed)
    model = _new_model(model_name).to(DEVICE)
    train_loader = _loader(train_data, batch_size, True, seed)
    val_loader = (
        _loader(val_data, batch_size, False, seed)
        if val_data is not None
        else None
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)
    best_loss = float("inf")
    best_state: dict[str, torch.Tensor] | None = None
    epochs_without_improvement = 0
    epochs_run = 0

    for epoch in range(epochs):
        if model_name == "pinn":
            progress = epoch / max(epochs - 1, 1)
            model.set_residual_scale(
                CFG.RESIDUAL_SCALE_INIT
                + progress * (CFG.RESIDUAL_SCALE_FINAL - CFG.RESIDUAL_SCALE_INIT)
            )
        model.train()
        for features, velocity, controls, target in train_loader:
            features = features.to(DEVICE)
            velocity = velocity.to(DEVICE)
            controls = controls.to(DEVICE)
            target = target.to(DEVICE)
            optimizer.zero_grad(set_to_none=True)
            prediction = _predict(model, model_name, features, velocity, controls, kd, kq)
            loss = torch.mean((prediction - target) ** 2)
            if not torch.isfinite(loss):
                raise FloatingPointError(f"{model_name} training loss became non-finite")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()

        epochs_run = epoch + 1
        if val_loader is None:
            continue

        model.eval()
        squared_error = 0.0
        value_count = 0
        with torch.no_grad():
            for features, velocity, controls, target in val_loader:
                prediction = _predict(
                    model_name=model_name,
                    model=model,
                    features=features.to(DEVICE),
                    velocity=velocity.to(DEVICE),
                    controls=controls.to(DEVICE),
                    kd=kd,
                    kq=kq,
                )
                target = target.to(DEVICE)
                squared_error += torch.sum((prediction - target) ** 2).item()
                value_count += target.numel()
        val_mse = squared_error / value_count
        if val_mse < best_loss:
            best_loss = val_mse
            best_state = {
                name: tensor.detach().cpu().clone()
                for name, tensor in model.state_dict().items()
            }
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= patience:
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    return model, epochs_run


def evaluate_rmse(
    model: nn.Module,
    model_name: str,
    dataset: TensorDataset,
    kd: float,
    kq: float,
    batch_size: int = 256,
) -> float:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if len(dataset) == 0:
        raise ValueError("cannot evaluate an empty dataset")
    model.eval()
    loader = _loader(dataset, batch_size, False, 0)
    squared_error = 0.0
    value_count = 0
    with torch.no_grad():
        for features, velocity, controls, target in loader:
            target = target.to(DEVICE)
            prediction = _predict(
                model,
                model_name,
                features.to(DEVICE),
                velocity.to(DEVICE),
                controls.to(DEVICE),
                kd,
                kq,
            )
            squared_error += torch.sum((prediction - target) ** 2).item()
            value_count += target.numel()
    return float(np.sqrt(squared_error / value_count))


def _summary(values: list[float]) -> dict[str, float]:
    if not values:
        raise ValueError("cannot summarize an empty result set")
    return {
        "mean": float(np.mean(values)),
        "population_std": float(np.std(values)),
        "n": len(values),
    }


def _synthetic_split_manifest(n_seeds: int) -> list[dict[str, Any]]:
    return [
        {
            "seed": seed,
            "trajectory_counts": {
                "train": 20,
                "validation": 5,
                "test": 10,
            },
            "generation_seeds": {
                "train": seed,
                "validation": seed + 10000,
                "test": seed + 20000,
            },
            "model_seeds": {
                name: seed * 100 + index
                for index, name in enumerate(MODEL_NAMES)
            },
        }
        for seed in range(n_seeds)
    ]


def _training_config() -> dict[str, Any]:
    return {
        "optimizer": "Adam",
        "learning_rate": 1e-3,
        "weight_decay": 1e-5,
        "gradient_clip_norm": 1.0,
        "loss": "mean squared error",
        "pinn_residual_scale": [
            CFG.RESIDUAL_SCALE_INIT,
            CFG.RESIDUAL_SCALE_FINAL,
        ],
        "model_architectures": {
            "pinn": "60-128-128-6 tanh; physics acceleration plus residual",
            "mlp": "60-128-128-3 tanh",
            "lstm": "input 6, hidden 64, one layer",
            "tcn": "channels [64, 128, 128], kernel 3, dilations [1, 2, 4]",
        },
    }


def run_synthetic(
    n_seeds: int = 5,
    epochs: int = 50,
    output_path: str = "results_new/synthetic_paper_reproduced.json",
) -> dict[str, Any]:
    """Run a new five-seed synthetic comparison using the checked-in model code."""
    if n_seeds < 1:
        raise ValueError("n_seeds must be positive")
    if epochs < 1:
        raise ValueError("epochs must be positive")
    per_model: dict[str, list[dict[str, float | int]]] = {
        name: [] for name in MODEL_NAMES
    }
    for seed in range(n_seeds):
        print(f"Synthetic seed {seed + 1}/{n_seeds}")
        split = make_dataset_split(
            n_train=20,
            n_val=5,
            n_test=10,
            seed=seed,
        )
        x_train, u_train, a_train, x_val, u_val, a_val, x_test, u_test, a_test = split[:9]
        train_data = make_windows(x_train, u_train, a_train)
        val_data = make_windows(x_val, u_val, a_val)
        test_data = make_windows(x_test, u_test, a_test)
        for model_index, model_name in enumerate(MODEL_NAMES):
            model, epochs_run = fit_model(
                model_name,
                train_data,
                seed=seed * 100 + model_index,
                kd=CFG.KD_TRUE,
                kq=CFG.KQ_TRUE,
                epochs=epochs,
                val_data=val_data,
            )
            rmse = evaluate_rmse(model, model_name, test_data, CFG.KD_TRUE, CFG.KQ_TRUE)
            per_model[model_name].append(
                {"seed": seed, "rmse": rmse, "epochs_run": epochs_run}
            )
            print(f"  {model_name}: RMSE={rmse:.5f} m/s^2 ({epochs_run} epochs)")

    output: dict[str, Any] = {
        "experiment": "synthetic_windowed_acceleration",
        "metric": "global RMSE over all predicted acceleration components",
        "summary": {
            name: _summary([float(row["rmse"]) for row in rows])
            for name, rows in per_model.items()
        },
        "runs": per_model,
        "config": {
            "seeds": n_seeds,
            "train_trajectories": 20,
            "validation_trajectories": 5,
            "test_trajectories": 10,
            "steps_per_trajectory": CFG.N_STEPS,
            "window_size": CFG.K,
            "epochs_max": epochs,
            "batch_size": 128,
            "nominal_kd": CFG.KD_TRUE,
            "nominal_kq": CFG.KQ_TRUE,
            **_training_config(),
            "early_stopping_patience": 12,
            "device": str(DEVICE),
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "torch": str(torch.__version__),
        },
        "split_manifest": _synthetic_split_manifest(n_seeds),
    }
    _write_json(output_path, output)
    return output


def _load_real_data(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    with np.load(path, allow_pickle=False) as data:
        required = ("vm", "u", "am")
        missing = [key for key in required if key not in data.files]
        if missing:
            raise KeyError(f"real-flight archive is missing required arrays: {missing}")
        velocity, controls, acceleration = (np.asarray(data[key]) for key in required)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if velocity.shape != (11, 600, 3):
        raise ValueError(f"unexpected real-flight velocity shape: {velocity.shape}")
    return velocity, controls, acceleration, digest


def run_real_loo(
    data_path: str = "data/real/combined.npz",
    n_seeds: int = 3,
    epochs: int = 30,
    output_path: str = "results_new/real_data_loo_reproduced.json",
) -> dict[str, Any]:
    """Run outer leave-one-trajectory-out prediction without using PX4 wind estimates."""
    if n_seeds < 1:
        raise ValueError("n_seeds must be positive")
    if epochs < 1:
        raise ValueError("epochs must be positive")
    path = Path(data_path)
    velocity, controls, acceleration, data_sha256 = _load_real_data(path)
    fold_results: dict[str, list[dict[str, Any]]] = {
        name: [] for name in MODEL_NAMES
    }
    for fold in range(len(velocity)):
        print(f"Real-flight LOO fold {fold + 1}/{len(velocity)}")
        train_indices = [i for i in range(len(velocity)) if i != fold]
        train_data = make_windows(
            velocity[train_indices],
            controls[train_indices],
            acceleration[train_indices],
        )
        test_data = make_windows(
            velocity[fold : fold + 1],
            controls[fold : fold + 1],
            acceleration[fold : fold + 1],
        )
        for model_index, model_name in enumerate(MODEL_NAMES):
            seed_values = []
            epoch_values = []
            model_seeds = []
            for seed in range(n_seeds):
                model_seed = fold * 1000 + seed * 10 + model_index
                model_seeds.append(model_seed)
                model, epochs_run = fit_model(
                    model_name,
                    train_data,
                    seed=model_seed,
                    kd=CFG.KD_TRUE,
                    kq=CFG.KQ_TRUE,
                    epochs=epochs,
                )
                seed_values.append(
                    evaluate_rmse(model, model_name, test_data, CFG.KD_TRUE, CFG.KQ_TRUE)
                )
                epoch_values.append(epochs_run)
            fold_results[model_name].append(
                {
                    "fold": fold,
                    "test_trajectory_index": fold,
                    "train_trajectory_indices": train_indices,
                    "training_seeds": model_seeds,
                    "seed_rmse": seed_values,
                    "mean_rmse": float(np.mean(seed_values)),
                    "epochs_run": epoch_values,
                }
            )
            print(
                f"  {model_name}: {np.mean(seed_values):.5f} "
                f"+/- {np.std(seed_values):.5f} m/s^2"
            )

    output: dict[str, Any] = {
        "experiment": "real_flight_outer_leave_one_trajectory_out",
        "metric": "global acceleration RMSE over held-out trajectory and all three axes",
        "wind_array_used_as_target_or_input": False,
        "summary": {
            name: _summary([float(row["mean_rmse"]) for row in rows])
            for name, rows in fold_results.items()
        },
        "folds": fold_results,
        "config": {
            "data_path": str(path),
            "data_sha256": data_sha256,
            "n_trajectories": len(velocity),
            "n_seeds_per_fold": n_seeds,
            "epochs": epochs,
            "window_size": CFG.K,
            "batch_size": 128,
            "nominal_kd": CFG.KD_TRUE,
            "nominal_kq": CFG.KQ_TRUE,
            **_training_config(),
            "early_stopping": False,
            "note": "The data archive's PX4 wind estimates are not treated as ground truth.",
            "device": str(DEVICE),
        },
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "torch": str(torch.__version__),
        },
    }
    _write_json(output_path, output)
    return output


def _write_json(path: str, data: dict[str, Any]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Saved results to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=("synthetic", "real"), required=True)
    parser.add_argument("--seeds", type=int, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--data", default="data/real/combined.npz")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    if args.experiment == "synthetic":
        run_synthetic(
            n_seeds=args.seeds if args.seeds is not None else 5,
            epochs=args.epochs if args.epochs is not None else 50,
            output_path=args.output or "results_new/synthetic_paper_reproduced.json",
        )
    else:
        run_real_loo(
            data_path=args.data,
            n_seeds=args.seeds if args.seeds is not None else 3,
            epochs=args.epochs if args.epochs is not None else 30,
            output_path=args.output or "results_new/real_data_loo_reproduced.json",
        )


if __name__ == "__main__":
    main()
