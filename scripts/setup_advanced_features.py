"""Check optional FlightLab dependencies and helper files."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    print("FlightLab advanced-feature readiness check\n")
    if not (3, 9) <= sys.version_info[:2] < (3, 12):
        print(
            f"Python {sys.version_info.major}.{sys.version_info.minor} found; "
            "pinned dependencies support Python 3.9-3.11."
        )
        return 1
    print(f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")

    dependencies = {
        "numpy": "numpy",
        "torch": "torch",
        "scipy": "scipy",
        "matplotlib": "matplotlib",
        "pymavlink": "pymavlink",
        "pyulog": "pyulog",
    }
    missing = []
    print("\nDependencies:")
    for package, module in dependencies.items():
        installed = importlib.util.find_spec(module) is not None
        print(f"  {'OK' if installed else 'MISSING'} {package}")
        if not installed:
            missing.append(package)

    required_files = (
        "turbulence_model.py",
        "scripts/gazebo_bridge.py",
        "scripts/integrate_turbulence.py",
        "scripts/move_drone.py",
        "scripts/ulg_to_dataset.py",
    )
    file_issues = []
    print("\nProject files:")
    for relative_path in required_files:
        path = ROOT / relative_path
        try:
            source = path.read_text(encoding="utf-8")
            compile(source, str(path), "exec")
        except FileNotFoundError:
            print(f"  MISSING {relative_path}")
            file_issues.append(relative_path)
        except (SyntaxError, UnicodeDecodeError) as exc:
            print(f"  INVALID {relative_path}: {exc}")
            file_issues.append(relative_path)
        else:
            print(f"  OK {relative_path}")

    if missing or file_issues:
        print("\nReadiness check failed.")
        if missing:
            print("Install missing project dependencies with: pip install -r requirements.txt")
        return 1

    print("\nDependencies and files are present. This check does not validate SITL or flight readiness.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
