#!/usr/bin/env python3
"""app.py — FlightLab web application entry point.

Registers all four dashboard Blueprints and serves shared static files.

Run:
    python app.py              # default port 5000
    python app.py --port 8080  # custom port
"""
import argparse
from pathlib import Path

from flask import Flask, jsonify, redirect, send_from_directory

# ── Import Blueprints ────────────────────────────────────────
from dashboards.live_simulator.live_simulator import live_bp
from dashboards.wind_dynamics.wind_dynamics   import wind_bp
from dashboards.px4_telemetry.px4_telemetry   import px4_bp
from dashboards.flight_replay.flight_replay   import replay_bp
from dashboards.px4_validation.px4_validation import px4_validation_bp

# ── Flask app ────────────────────────────────────────────────
ROOT   = Path(__file__).resolve().parent
STATIC = ROOT / "static"

app = Flask(__name__, static_folder=str(STATIC))
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024   # 100 MB upload limit

# ── Register Blueprints ──────────────────────────────────────
app.register_blueprint(live_bp)
app.register_blueprint(wind_bp)
app.register_blueprint(px4_bp)
app.register_blueprint(replay_bp)
app.register_blueprint(px4_validation_bp, url_prefix="/px4-validation")

# ── Page routes ──────────────────────────────────────────────
DASHBOARD_DIR = ROOT / "dashboards"


@app.get("/")
def index():
    """Redirect root to the Live Simulator dashboard."""
    return redirect("/live")


@app.get("/live")
def live_page():
    return send_from_directory(str(DASHBOARD_DIR / "live_simulator"), "live_simulator.html")


@app.get("/wind")
def wind_page():
    return send_from_directory(str(DASHBOARD_DIR / "wind_dynamics"), "wind_dynamics.html")


@app.get("/px4")
def px4_page():
    return send_from_directory(str(DASHBOARD_DIR / "px4_telemetry"), "px4_telemetry.html")


@app.get("/replay")
def replay_page():
    return send_from_directory(str(DASHBOARD_DIR / "flight_replay"), "flight_replay.html")


@app.get("/px4-validation")
def px4_validation_page():
    return send_from_directory(str(DASHBOARD_DIR / "px4_validation"), "px4_validation.html")


# ── Error handlers ───────────────────────────────────────────
@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": "Upload exceeds the 100 MB limit"}), 413


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "Not found"}), 404


# ── Entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5000,
                        help="Local web-server port (default: 5000)")
    args = parser.parse_args()
    print(f"\n  FlightLab running at  http://127.0.0.1:{args.port}\n")
    app.run(host="127.0.0.1", port=args.port, threaded=True, debug=True)
