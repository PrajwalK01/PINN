"""Train graph and per-vehicle baselines with trajectory-level holdout."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import torch
from torch import nn

from experiments.gnn_quadrotor import QuadrotorGNN, build_graph


class IndependentMLP(nn.Module):
    def __init__(self, input_dim: int = 10, hidden_dim: int = 64) -> None:
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, 3),
        )

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.network(features)


def load_multi_vehicle_data(
    filename: str,
    sample_stride: int = 5,
) -> tuple[list[dict[str, torch.Tensor | int]], list[int]]:
    """Load trajectory records and derive samples without mixing archives."""
    path = Path(filename)
    if not path.is_file():
        raise FileNotFoundError(f"GNN trajectory archive not found: {path}")
    if sample_stride < 1:
        raise ValueError("sample_stride must be positive")

    samples: list[dict[str, torch.Tensor | int]] = []
    trajectory_ids: list[int] = []
    with np.load(path, allow_pickle=False) as archive:
        if "num_trajectories" not in archive.files:
            raise ValueError(f"archive is missing trajectory metadata: {path}")
        num_trajectories = int(archive["num_trajectories"])
        for trajectory_id in range(num_trajectories):
            prefix = f"trajectory_{trajectory_id:04d}_"
            required = [
                prefix + name
                for name in ("positions", "velocities", "controls", "accelerations")
            ]
            missing = [key for key in required if key not in archive.files]
            if missing:
                raise ValueError(
                    f"{path} lacks trajectory records ({', '.join(missing)}); "
                    "regenerate it with experiments.generate_multi_vehicle_data"
                )
            positions = archive[prefix + "positions"]
            velocities = archive[prefix + "velocities"]
            controls = archive[prefix + "controls"]
            accelerations = archive[prefix + "accelerations"]
            if not (
                positions.shape == velocities.shape == accelerations.shape
                and positions.ndim == 3
                and positions.shape[-1] == 3
                and controls.shape == (*positions.shape[:2], 4)
            ):
                raise ValueError(f"invalid arrays in trajectory {trajectory_id}")

            for timestep in range(10, len(positions), sample_stride):
                node_features = np.concatenate(
                    (positions[timestep], velocities[timestep], controls[timestep]),
                    axis=1,
                )
                edge_index, edge_features = build_graph(
                    positions[timestep], velocities[timestep]
                )
                samples.append(
                    {
                        "node_features": torch.as_tensor(node_features, dtype=torch.float32),
                        "edge_index": edge_index,
                        "edge_features": edge_features,
                        "target": torch.as_tensor(
                            accelerations[timestep], dtype=torch.float32
                        ),
                        "trajectory_id": trajectory_id,
                    }
                )
                trajectory_ids.append(trajectory_id)
    if not samples:
        raise ValueError(f"archive contains no usable samples: {path}")
    return samples, trajectory_ids


def _batch_graphs(
    samples: Sequence[dict[str, torch.Tensor | int]],
    indices: Sequence[int],
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    node_features = []
    edge_indices = []
    edge_features = []
    targets = []
    node_offset = 0
    for index in indices:
        sample = samples[index]
        nodes = sample["node_features"]
        edges = sample["edge_index"]
        node_features.append(nodes)
        edge_indices.append(edges + node_offset)
        edge_features.append(sample["edge_features"])
        targets.append(sample["target"])
        node_offset += len(nodes)
    return (
        torch.cat(node_features),
        torch.cat(edge_indices, dim=1),
        torch.cat(edge_features),
        torch.cat(targets),
    )


def _run_epoch(
    model: nn.Module,
    samples: list[dict[str, torch.Tensor | int]],
    indices: Sequence[int],
    batch_size: int,
    optimizer: torch.optim.Optimizer | None = None,
    generator: torch.Generator | None = None,
) -> float:
    training = optimizer is not None
    model.train(training)
    order = list(indices)
    if training:
        permutation = torch.randperm(len(order), generator=generator).tolist()
        order = [order[index] for index in permutation]

    squared_error = 0.0
    value_count = 0
    for start in range(0, len(order), batch_size):
        batch = _batch_graphs(samples, order[start : start + batch_size])
        nodes, edges, edge_features, targets = batch
        if training:
            optimizer.zero_grad(set_to_none=True)
        with torch.set_grad_enabled(training):
            if isinstance(model, QuadrotorGNN):
                prediction = model(nodes, edges, edge_features)
            else:
                prediction = model(nodes)
            loss = torch.mean((prediction - targets) ** 2)
            if training:
                if not torch.isfinite(loss):
                    raise FloatingPointError("GNN comparison training loss is non-finite")
                loss.backward()
                optimizer.step()
        squared_error += torch.sum((prediction.detach() - targets) ** 2).item()
        value_count += targets.numel()
    return float(np.sqrt(squared_error / value_count))


def _train_and_evaluate(
    model: nn.Module,
    samples: list[dict[str, torch.Tensor | int]],
    train_indices: list[int],
    test_indices: list[int],
    epochs: int,
    seed: int,
    batch_size: int = 32,
) -> tuple[float, list[float]]:
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    generator = torch.Generator().manual_seed(seed)
    train_rmse = []
    for _ in range(epochs):
        train_rmse.append(
            _run_epoch(
                model, samples, train_indices, batch_size, optimizer, generator
            )
        )
    test_rmse = _run_epoch(model, samples, test_indices, batch_size)
    return test_rmse, train_rmse


def run(
    data_path: str,
    seed: int = 0,
    epochs: int = 50,
    sample_stride: int = 5,
    output_path: str | None = None,
) -> dict[str, object]:
    if epochs < 1:
        raise ValueError("epochs must be positive")
    torch.manual_seed(seed)
    np.random.seed(seed)
    samples, sample_trajectory_ids = load_multi_vehicle_data(data_path, sample_stride)
    data_digest = hashlib.sha256(Path(data_path).read_bytes()).hexdigest()
    trajectory_ids = sorted(set(sample_trajectory_ids))
    if len(trajectory_ids) < 2:
        raise ValueError("at least two trajectories are required for a holdout split")
    shuffled_ids = np.random.default_rng(seed).permutation(trajectory_ids).tolist()
    n_train = max(1, int(0.8 * len(shuffled_ids)))
    n_train = min(n_train, len(shuffled_ids) - 1)
    train_trajectories = set(shuffled_ids[:n_train])
    test_trajectories = set(shuffled_ids[n_train:])
    train_indices = [
        i for i, trajectory_id in enumerate(sample_trajectory_ids)
        if trajectory_id in train_trajectories
    ]
    test_indices = [
        i for i, trajectory_id in enumerate(sample_trajectory_ids)
        if trajectory_id in test_trajectories
    ]

    models: dict[str, nn.Module] = {
        "gnn": QuadrotorGNN(node_feature_dim=10, hidden_dim=64, num_layers=3),
        "independent_mlp": IndependentMLP(input_dim=10, hidden_dim=64),
    }
    results: dict[str, object] = {
        "experiment": "trajectory_holdout_multi_vehicle_acceleration",
        "metric": "global RMSE over all held-out node acceleration components",
        "config": {
            "data_path": str(Path(data_path)),
            "data_sha256": data_digest,
            "seed": seed,
            "epochs": epochs,
            "sample_stride": sample_stride,
            "batch_size": 32,
            "train_trajectories": sorted(train_trajectories),
            "test_trajectories": sorted(test_trajectories),
            "n_samples": len(samples),
        },
        "models": {},
    }
    model_results = results["models"]
    assert isinstance(model_results, dict)
    for index, (name, model) in enumerate(models.items()):
        test_rmse, train_rmse = _train_and_evaluate(
            model,
            samples,
            train_indices,
            test_indices,
            epochs,
            seed + index,
        )
        model_results[name] = {
            "test_rmse": test_rmse,
            "train_rmse_by_epoch": train_rmse,
            "parameters": sum(parameter.numel() for parameter in model.parameters()),
        }
        print(f"{name}: held-out trajectory RMSE={test_rmse:.6f} m/s^2")

    destination = Path(
        output_path or f"results_new/gnn_reproduced_seed_{seed}.json"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved results to {destination}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data",
        default="data/multi_vehicle/multi_vehicle_3drones_15traj.npz",
    )
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--sample-stride", type=int, default=5)
    parser.add_argument("--output")
    args = parser.parse_args()
    run(args.data, args.seed, args.epochs, args.sample_stride, args.output)


if __name__ == "__main__":
    main()
