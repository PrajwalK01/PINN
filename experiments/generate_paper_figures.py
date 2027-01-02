"""Generate manuscript figures from system architecture and saved results."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def load_json(relative_path):
    with (ROOT / relative_path).open(encoding="utf-8") as file:
        return json.load(file)


def add_box(ax, xy, width, height, label, color):
    box = FancyBboxPatch(
        xy,
        width,
        height,
        boxstyle="round,pad=0.02,rounding_size=0.04",
        facecolor=color,
        edgecolor="#334155",
        linewidth=1.2,
    )
    ax.add_patch(box)
    ax.text(
        xy[0] + width / 2,
        xy[1] + height / 2,
        label,
        ha="center",
        va="center",
        fontsize=8,
        wrap=True,
    )


def add_arrow(ax, start, end):
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=11,
            linewidth=1.1,
            color="#475569",
        )
    )


def architecture_figure():
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    ax.axis("off")

    top = [
        (0.25, 2.45, "Data sources\nPX4 logs: ULog/TLog\nCSV and NPZ", "#dbeafe"),
        (2.65, 2.45, "Preprocessing\nState/control parsing\nWindowing and datasets", "#e0f2fe"),
        (5.05, 2.45, "Learning models\nPINN / MLP\nLSTM / TCN / GNN", "#ede9fe"),
        (7.45, 2.45, "Evaluation\nAcceleration and wind\nOOD / rollout", "#dcfce7"),
    ]
    for x, y, label, color in top:
        add_box(ax, (x, y), 2.05, 1.0, label, color)
    for x in (2.30, 4.70, 7.10):
        add_arrow(ax, (x, 2.95), (x + 0.28, 2.95))

    add_box(
        ax,
        (2.65, 0.55),
        2.05,
        0.9,
        "Flight replay and\nPX4 telemetry dashboards",
        "#fef3c7",
    )
    add_box(
        ax,
        (5.05, 0.55),
        2.05,
        0.9,
        "Wind, trajectory, and\nmodel-result views",
        "#ffedd5",
    )
    add_arrow(ax, (0.95, 2.40), (3.10, 1.48))
    add_arrow(ax, (8.45, 2.40), (6.10, 1.48))
    ax.text(
        5.0,
        0.15,
        "System capabilities shown; individual experiments have different validation status.",
        ha="center",
        fontsize=7,
        color="#475569",
    )
    fig.tight_layout()
    fig.savefig(OUT / "system_architecture.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def high_data_figure():
    result = load_json("results_new/high_data_results.json")
    sizes = [int(size) for size in result["data_sizes"]]
    fig, ax = plt.subplots(figsize=(5.4, 3.2))
    for key, label, color in (
        ("mlp", "MLP", "#2563eb"),
        ("pinn", "Strong residual model", "#dc2626"),
    ):
        means = [np.mean(result[key][str(size)]) for size in sizes]
        stds = [np.std(result[key][str(size)]) for size in sizes]
        ax.errorbar(
            sizes,
            means,
            yerr=stds,
            marker="o",
            capsize=3,
            linewidth=1.5,
            label=label,
            color=color,
        )
    ax.set_xlabel("Training trajectories")
    ax.set_ylabel("Mean batch RMSE (m/s$^2$)")
    ax.set_xticks(sizes)
    ax.set_title("Archived high-data experiment (3 seeds)")
    ax.set_ylim(bottom=0)
    ax.grid(True, alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "high_data_results.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def rollout_figure():
    result = load_json("results_new/improved_rollout_results.json")
    models = ["lstm", "mlp", "pinn", "tcn"]
    labels = ["LSTM", "MLP", "PINN", "TCN"]
    means = [np.mean(result[name]["pos_rmse"]) for name in models]
    stds = [np.std(result[name]["pos_rmse"]) for name in models]

    fig, ax = plt.subplots(figsize=(5.4, 3.2))
    ax.bar(labels, means, yerr=stds, capsize=4, color=[
        "#4c78a8",
        "#f58518",
        "#54a24b",
        "#e45756",
    ])
    ax.set_ylabel("Position RMSE (m)")
    ax.set_title("Archived rollout results (horizon undocumented; excluded)")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUT / "rollout_30s_position_rmse.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    architecture_figure()
    high_data_figure()
    print(f"Generated manuscript figures in {OUT}")
