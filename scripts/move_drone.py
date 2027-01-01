"""Preview PX4-style waypoint patterns without connecting to or controlling a vehicle."""

from __future__ import annotations

import argparse
import json
import math
from typing import Any


def generate_waypoints(
    pattern: str,
    size: float = 10.0,
    altitude: float = 2.5,
    points: int | None = None,
) -> list[dict[str, float]]:
    """Return local-NED waypoint dictionaries for a non-operational preview."""
    if not math.isfinite(size) or size <= 0:
        raise ValueError("size must be a positive finite number")
    if not math.isfinite(altitude) or altitude <= 0:
        raise ValueError("altitude must be a positive finite number")

    down = -altitude
    if pattern == "square":
        return [
            {"north": north, "east": east, "down": down}
            for north, east in ((size, 0), (size, size), (0, size), (0, 0))
        ]
    if pattern not in {"circle", "eight"}:
        raise ValueError(f"unknown pattern: {pattern}")

    n_points = points if points is not None else (12 if pattern == "circle" else 24)
    if n_points < 3:
        raise ValueError("points must be at least 3")

    waypoints = []
    for index in range(n_points):
        angle = 2 * math.pi * index / n_points
        if pattern == "circle":
            north = size * math.cos(angle)
            east = size * math.sin(angle)
            yaw = angle + math.pi / 2
        else:
            north = size * math.sin(angle)
            east = size * math.sin(2 * angle) / 2
            yaw = 0.0
        waypoints.append(
            {
                "north": north,
                "east": east,
                "down": down,
                "yaw": yaw,
            }
        )
    return waypoints


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pattern", choices=("square", "circle", "eight"), default="square"
    )
    parser.add_argument(
        "--size", type=float, default=10.0, help="Pattern size in meters"
    )
    parser.add_argument(
        "--altitude", type=float, default=2.5, help="Preview altitude in meters"
    )
    parser.add_argument(
        "--points",
        type=int,
        help="Number of points for circle/eight patterns (defaults: 12/24)",
    )
    args = parser.parse_args()
    try:
        waypoints = generate_waypoints(
            args.pattern,
            size=args.size,
            altitude=args.altitude,
            points=args.points,
        )
    except ValueError as exc:
        parser.error(str(exc))

    output: dict[str, Any] = {
        "mode": "preview_only",
        "mavlink_connected": False,
        "commands_sent": False,
        "frame": "local_ned",
        "pattern": args.pattern,
        "waypoints": waypoints,
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
