"""Check the turbulence components used by the dashboard integration guide."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    required_files = ("turbulence_model.py", "app.py", "dashboards/live_simulator/live_simulator.py")
    missing = [relative for relative in required_files if not (ROOT / relative).is_file()]
    if missing:
        print("Cannot verify turbulence integration; missing project files:")
        for path in missing:
            print(f"  {path}")
        return 1

    print("Turbulence model and dashboard source files are present.")
    print(
        "This utility does not modify the dashboard. Review "
        "turbulence_model.py and the live-simulator implementation before "
        "enabling a turbulence mode."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
