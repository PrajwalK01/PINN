"""Summarize PX4 ULog files and identify logs with useful flight topics."""

import argparse
from pathlib import Path
from typing import TypedDict

from pyulog import ULog
from pyulog.exceptions import ULogException


class LogSummary(TypedDict):
    filename: str
    duration_s: float
    velocity_hz: float
    acceleration_hz: float
    has_wind: bool
    usable: bool


def inspect_log(path: Path) -> LogSummary:
    """Return duration, topic rates, and topic availability for one ULog."""
    log = ULog(str(path))
    topic_data: dict[str, list] = {}
    for dataset in log.data_list:
        topic_data.setdefault(dataset.name, []).append(dataset)

    duration = 0.0
    velocity_hz = 0.0
    if "vehicle_local_position" in topic_data:
        timestamps = topic_data["vehicle_local_position"][0].data["timestamp"]
        if len(timestamps) > 1:
            duration = float((timestamps[-1] - timestamps[0]) / 1e6)
            if duration > 0:
                velocity_hz = len(timestamps) / duration

    acceleration_hz = 0.0
    if "vehicle_acceleration" in topic_data:
        timestamps = topic_data["vehicle_acceleration"][0].data["timestamp"]
        if len(timestamps) > 1:
            acceleration_duration = (timestamps[-1] - timestamps[0]) / 1e6
            if acceleration_duration > 0:
                acceleration_hz = len(timestamps) / acceleration_duration

    has_actuators = any(
        name in topic_data for name in ("actuator_motors", "actuator_outputs")
    )
    usable = (
        duration > 20
        and velocity_hz > 5
        and "vehicle_attitude" in topic_data
        and has_actuators
    )
    return {
        "filename": path.name,
        "duration_s": duration,
        "velocity_hz": velocity_hz,
        "acceleration_hz": acceleration_hz,
        "has_wind": any(name in topic_data for name in ("wind", "wind_estimate")),
        "usable": usable,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "log_dir",
        type=Path,
        help="Directory containing PX4 .ulg files",
    )
    args = parser.parse_args()
    if not args.log_dir.is_dir():
        parser.error(f"not a directory: {args.log_dir}")

    paths = sorted(args.log_dir.glob("*.ulg"))
    print(
        f"{'File':<44} {'Dur(s)':>7} {'VelHz':>6} "
        f"{'AccHz':>6} {'Wind?':>6} {'Status'}"
    )
    print("-" * 90)
    usable = 0
    for path in paths:
        try:
            result = inspect_log(path)
        except (OSError, KeyError, ValueError, RuntimeError, ULogException) as exc:
            print(f"{path.name:<44} ERROR: {exc}")
            continue
        status = "OK" if result["usable"] else "skip"
        usable += result["usable"]
        print(
            f"{result['filename']:<44} {result['duration_s']:>6.1f} "
            f"{result['velocity_hz']:>6.0f} {result['acceleration_hz']:>6.0f} "
            f"{result['has_wind']!s:>6} {status}"
        )

    print(f"\nUsable files: {usable}/{len(paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
