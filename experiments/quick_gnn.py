"""Short trajectory-holdout smoke run for the multi-vehicle graph model."""

from experiments.train_gnn import run


def main() -> None:
    run(
        data_path="data/multi_vehicle/multi_vehicle_3drones_15traj.npz",
        seed=0,
        epochs=5,
        sample_stride=10,
        output_path="results_new/gnn_quick_reproduced_seed_0.json",
    )


if __name__ == "__main__":
    main()
