"""px4_validation.py â€” PX4 + PINN Validation Dashboard Backend."""
import json
import math
import os
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
import torch
from flask import Blueprint, jsonify, render_template, request, send_file

# Import PINN model
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from pinn_quadrotor import Net as PINNNet

# Import PX4 telemetry â€” MUST use the same module path as app.py to share the instance.
# app.py uses: from dashboards.px4_telemetry.px4_telemetry import px4_bp
# Using sys.path trick creates a SECOND disconnected instance â€” wrong.
from dashboards.px4_telemetry.px4_telemetry import _telemetry as px4_telemetry


def load_pinn_model():
    """Load the trained PINN model from results/pinn_model.pt"""
    model_path = Path(__file__).parent.parent.parent / "results" / "pinn_model.pt"
    
    if not model_path.exists():
        print(f"WARNING: PINN model not found at {model_path}")
        return None, None
    
    try:
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
        
        # Extract model and scaling parameters
        model = PINNNet(nout=6, h=128)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()
        
        scales = checkpoint.get("scales", {
            "state_mean": torch.zeros(12),
            "state_std": torch.ones(12),
            "control_mean": torch.zeros(4),
            "control_std": torch.ones(4),
            "wind_mean": torch.zeros(3),
            "wind_std": torch.ones(3),
        })
        
        print(f"âœ“ PINN model loaded successfully from {model_path}")
        return model, scales
    
    except Exception as e:
        print(f"ERROR loading PINN model: {e}")
        return None, None


class ValidationSession:
    """Manages PX4 validation session with PINN comparison."""
    
    MAX_HISTORY = 500  # Maximum data points to store
    
    def __init__(self):
        self.lock = threading.RLock()
        self.pinn_model = None
        self.pinn_scales = None
        self.reset()
        
        # Load PINN model on initialization
        self.pinn_model, self.pinn_scales = load_pinn_model()
    
    def reset(self):
        """Reset all validation data."""
        with self.lock:
            self.start_time = time.time()
            self.recording = False
            self.use_pinn = True
            
            # Time series data
            self.timestamps = deque(maxlen=self.MAX_HISTORY)
            self.px4_wind = deque(maxlen=self.MAX_HISTORY)
            self.pinn_wind = deque(maxlen=self.MAX_HISTORY)
            self.classical_wind = deque(maxlen=self.MAX_HISTORY)
            self.errors = deque(maxlen=self.MAX_HISTORY)
            
            # Latest values
            self.latest_px4_wind = None
            self.latest_pinn_wind = None
            self.latest_classical_wind = None
            self.latest_state = None
            self.latest_control = None
            
            # Statistics
            self.total_samples = 0
            self.pinn_inference_time_ms = 0
    
    def update(self, px4_state):
        """Update with new PX4 telemetry data and compute PINN estimate."""
        with self.lock:
            # Extract data from PX4
            px4_wind_vec = px4_state.get("wind")
            velocity = px4_state.get("velocity")
            attitude = px4_state.get("attitude_deg")
            
            # Need at least velocity and attitude to run
            if velocity is None or attitude is None:
                return  # Not enough data yet

            # Current timestamp
            elapsed = time.time() - self.start_time

            # Use PX4 wind if available, otherwise use zeros as placeholder
            px4_wind_vec = px4_state.get("wind") or [0.0, 0.0, 0.0]
            
            # Store PX4 ground truth wind
            self.latest_px4_wind = px4_wind_vec
            
            # Build state vector [x, y, z, vx, vy, vz, roll, pitch, yaw, p, q, r]
            # We don't have angular rates from ATTITUDE message, so set to 0
            state = np.array([
                0, 0, 0,  # position (not used in wind estimation)
                velocity[0], velocity[1], velocity[2],
                math.radians(attitude[0]), math.radians(attitude[1]), math.radians(attitude[2]),
                0, 0, 0  # angular rates (not available)
            ], dtype=np.float32)
            
            # Dummy control input (we don't have servo data yet)
            control = np.array([0.5, 0.5, 0.5, 0.5], dtype=np.float32)
            
            self.latest_state = state.tolist()
            self.latest_control = control.tolist()
            
            # Compute PINN wind estimate
            pinn_wind_vec = None
            if self.use_pinn and self.pinn_model is not None:
                start_time = time.perf_counter()
                pinn_wind_vec = self._compute_pinn_wind(state, control)
                inference_ms = (time.perf_counter() - start_time) * 1000
                self.pinn_inference_time_ms = inference_ms
                self.latest_pinn_wind = pinn_wind_vec
            
            # Compute classical observer estimate using drag model
            classical_wind_vec = self._compute_classical_wind(velocity)
            self.latest_classical_wind = classical_wind_vec
            
            # Store history if recording
            if self.recording:
                self.timestamps.append(elapsed)
                self.px4_wind.append(px4_wind_vec)
                
                if pinn_wind_vec is not None:
                    self.pinn_wind.append(pinn_wind_vec)
                    # Compute error (RMSE across 3 components)
                    error = np.sqrt(np.mean((np.array(pinn_wind_vec) - np.array(px4_wind_vec))**2))
                    self.errors.append(error)
                else:
                    self.pinn_wind.append([0, 0, 0])
                    self.errors.append(0)
                
                self.classical_wind.append(classical_wind_vec)
                self.total_samples += 1
    
    def _compute_pinn_wind(self, state, control):
        """Run PINN inference to estimate wind using correct input format."""
        try:
            with torch.no_grad():
                # Build the 6-feature vector: [vx/VS, vy/VS, vz/VS, (T-g)/g*5, roll*5, pitch*5]
                VS, G = 3.0, 9.81
                vx, vy, vz = state[3], state[4], state[5]
                roll, pitch = state[6], state[7]
                # Use collective thrust from control (average motor signal â†’ hover thrust)
                T = G * (1.0 + 0.0)  # assume hover thrust â‰ˆ g for unit mass
                
                feat = np.array([
                    vx / VS, vy / VS, vz / VS,
                    (T - G) / G * 5,
                    roll * 5,
                    pitch * 5
                ], dtype=np.float32)
                
                # Replicate feature K=10 times to fill history window (60 dims)
                K = 10
                win = np.tile(feat, K)  # [60]
                win_tensor = torch.tensor(win, dtype=torch.float32).unsqueeze(0)  # [1, 60]
                
                output = self.pinn_model(win_tensor)  # [1, 6]
                WS = 3.0
                wind_norm = output[0, 3:6]
                wind = wind_norm.cpu().numpy() * WS
                
                return wind.tolist()
        
        except Exception as e:
            print(f"ERROR in PINN inference: {e}")
            return [0.0, 0.0, 0.0]

    def _compute_classical_wind(self, velocity):
        """Classical low-pass filtered disturbance observer."""
        # Simple: estimate wind as low-pass of velocity deviation from expected hover
        # During flight, horizontal velocity is mostly wind-driven at steady state
        alpha = 0.05
        if not hasattr(self, '_classical_estimate'):
            self._classical_estimate = [0.0, 0.0, 0.0]
        # Update low-pass filter
        self._classical_estimate[0] = (1 - alpha) * self._classical_estimate[0] + alpha * velocity[0]
        self._classical_estimate[1] = (1 - alpha) * self._classical_estimate[1] + alpha * velocity[1]
        self._classical_estimate[2] = 0.0
        return list(self._classical_estimate)
    
    def get_snapshot(self):
        """Get current validation state snapshot."""
        with self.lock:
            # Compute statistics
            stats = self._compute_statistics()
            
            # Convert deques to lists
            return {
                "recording": bool(self.recording),
                "use_pinn": bool(self.use_pinn),
                "pinn_available": bool(self.pinn_model is not None),
                "total_samples": int(self.total_samples),
                "elapsed_time": float(time.time() - self.start_time),
                "pinn_inference_ms": round(float(self.pinn_inference_time_ms), 2),
                
                # Latest values
                "latest": {
                    "px4_wind": self.latest_px4_wind,
                    "pinn_wind": self.latest_pinn_wind,
                    "classical_wind": self.latest_classical_wind,
                },
                
                # Time series
                "history": {
                    "timestamps": list(self.timestamps),
                    "px4_wind": list(self.px4_wind),
                    "pinn_wind": list(self.pinn_wind),
                    "classical_wind": list(self.classical_wind),
                    "errors": list(self.errors),
                },
                
                # Statistics
                "statistics": stats,
            }
    
    def _compute_statistics(self):
        """Compute comprehensive validation statistics."""
        if len(self.errors) < 2:
            return {
                "rmse": None,
                "mae": None,
                "max_error": None,
                "r_squared": None,
                "per_component": None,
                "percentiles": None,
                "statistical_tests": None,
            }
        
        errors_array = np.array(list(self.errors))
        px4_array = np.array(list(self.px4_wind))
        pinn_array = np.array(list(self.pinn_wind))
        classical_array = np.array(list(self.classical_wind))
        
        # Overall metrics
        rmse = float(np.sqrt(np.mean(errors_array**2)))
        mae = float(np.mean(errors_array))
        max_error = float(np.max(errors_array))
        
        # Compute RÂ² for each wind component
        r_squared = []
        for i in range(3):
            px4_comp = px4_array[:, i]
            pinn_comp = pinn_array[:, i]
            ss_res = np.sum((px4_comp - pinn_comp)**2)
            ss_tot = np.sum((px4_comp - np.mean(px4_comp))**2)
            r2 = 1 - (ss_res / (ss_tot + 1e-8))
            r_squared.append(float(r2))
        
        # Per-component analysis
        per_component = []
        for i, comp_name in enumerate(['x', 'y', 'z']):
            px4_comp = px4_array[:, i]
            pinn_comp = pinn_array[:, i]
            comp_errors = np.abs(px4_comp - pinn_comp)
            
            per_component.append({
                "component": comp_name,
                "rmse": float(np.sqrt(np.mean((px4_comp - pinn_comp)**2))),
                "mae": float(np.mean(comp_errors)),
                "max_error": float(np.max(comp_errors)),
                "bias": float(np.mean(pinn_comp - px4_comp)),  # Positive = overestimate
                "std": float(np.std(pinn_comp - px4_comp)),
                "r_squared": r_squared[i],
            })
        
        # Error percentiles
        percentiles = {
            "p50": float(np.percentile(errors_array, 50)),  # Median
            "p75": float(np.percentile(errors_array, 75)),
            "p90": float(np.percentile(errors_array, 90)),
            "p95": float(np.percentile(errors_array, 95)),
            "p99": float(np.percentile(errors_array, 99)),
        }
        
        # Statistical tests (if enough samples)
        statistical_tests = None
        if len(errors_array) >= 30:  # Minimum for t-test
            # Compute PINN vs Classical errors
            pinn_errors = np.sqrt(np.sum((px4_array - pinn_array)**2, axis=1))
            classical_errors = np.sqrt(np.sum((px4_array - classical_array)**2, axis=1))
            
            # Paired t-test
            try:
                from scipy import stats
                t_stat, p_value = stats.ttest_rel(pinn_errors, classical_errors)
                
                # Effect size (Cohen's d)
                mean_diff = np.mean(classical_errors - pinn_errors)
                pooled_std = np.sqrt((np.var(pinn_errors) + np.var(classical_errors)) / 2)
                cohens_d = mean_diff / (pooled_std + 1e-8)
                
                statistical_tests = {
                    "pinn_mean_error": float(np.mean(pinn_errors)),
                    "classical_mean_error": float(np.mean(classical_errors)),
                    "t_statistic": float(t_stat),
                    "p_value": float(p_value),
                    "cohens_d": float(cohens_d),
                    "significant": bool(p_value < 0.05),
                    "pinn_better": bool(np.mean(pinn_errors) < np.mean(classical_errors)),
                }
            except ImportError:
                # scipy not available
                pinn_mean = float(np.mean(pinn_errors))
                classical_mean = float(np.mean(classical_errors))
                statistical_tests = {
                    "pinn_mean_error": pinn_mean,
                    "classical_mean_error": classical_mean,
                    "pinn_better": bool(pinn_mean < classical_mean),
                    "note": "Install scipy for statistical tests",
                }
        
        return {
            "rmse": round(rmse, 4),
            "mae": round(mae, 4),
            "max_error": round(max_error, 4),
            "r_squared": [round(r, 4) for r in r_squared],
            "per_component": per_component,
            "percentiles": percentiles,
            "statistical_tests": statistical_tests,
        }
    
    def export_csv(self):
        """Export validation data to CSV."""
        with self.lock:
            if len(self.timestamps) == 0:
                return None
            
            # Create CSV data
            lines = ["time,px4_wx,px4_wy,px4_wz,pinn_wx,pinn_wy,pinn_wz,class_wx,class_wy,class_wz,error"]
            
            for i in range(len(self.timestamps)):
                t = self.timestamps[i]
                px4 = self.px4_wind[i]
                pinn = self.pinn_wind[i]
                classical = self.classical_wind[i]
                err = self.errors[i]
                
                lines.append(
                    f"{t:.3f},{px4[0]:.4f},{px4[1]:.4f},{px4[2]:.4f},"
                    f"{pinn[0]:.4f},{pinn[1]:.4f},{pinn[2]:.4f},"
                    f"{classical[0]:.4f},{classical[1]:.4f},{classical[2]:.4f},{err:.4f}"
                )
            
            return "\n".join(lines)


# â”€â”€ Global session instance â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_validation_session = ValidationSession()

# Note: Background sync thread removed to prevent lag
# Data is synced on-demand when API is called


# â”€â”€ Blueprint â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
px4_validation_bp = Blueprint("px4_validation", __name__)


@px4_validation_bp.route("/")
def index():
    return render_template("px4_validation.html")


@px4_validation_bp.get("/api/validation/state")
def validation_state():
    """Get current validation state."""
    # Sync with PX4 on-demand (only when API is called)
    try:
        px4_state = px4_telemetry.snapshot()
        connected = px4_state.get("connected", False)
        velocity  = px4_state.get("velocity")
        wind      = px4_state.get("wind")
        attitude  = px4_state.get("attitude_deg")
        print(f"DEBUG validation: connected={connected} vel={velocity is not None} "
              f"wind={wind} att={attitude is not None}")
        if connected:
            _validation_session.update(px4_state)
        elif velocity is not None and attitude is not None:
            # Still update even if heartbeat timed out but we have recent data
            _validation_session.update(px4_state)
    except Exception as e:
        print(f"WARNING: validation sync error: {e}")
        print(f"WARNING: Could not sync with PX4: {e}")
    
    return jsonify(_validation_session.get_snapshot())


@px4_validation_bp.post("/api/validation/control")
def validation_control():
    """Control validation session."""
    data = request.get_json() or {}
    
    with _validation_session.lock:
        if "recording" in data:
            _validation_session.recording = bool(data["recording"])
        
        if "use_pinn" in data:
            _validation_session.use_pinn = bool(data["use_pinn"])
        
        if "reset" in data and data["reset"]:
            _validation_session.reset()
    
    return jsonify(_validation_session.get_snapshot())


@px4_validation_bp.get("/api/validation/export")
def validation_export():
    """Export validation data as CSV."""
    csv_data = _validation_session.export_csv()
    
    if csv_data is None:
        return jsonify({"error": "No data to export"}), 400
    
    # Write to temporary file
    import tempfile
    fd, path = tempfile.mkstemp(suffix=".csv", prefix="px4_validation_")
    
    try:
        with os.fdopen(fd, "w") as f:
            f.write(csv_data)
        
        return send_file(
            path,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"px4_validation_{int(time.time())}.csv"
        )
    finally:
        try:
            os.unlink(path)
        except:
            pass


@px4_validation_bp.get("/api/validation/detailed_stats")
def validation_detailed_stats():
    """Get detailed statistical analysis."""
    snapshot = _validation_session.get_snapshot()
    
    if snapshot["total_samples"] < 2:
        return jsonify({"error": "Not enough data for statistical analysis"}), 400
    
    stats = snapshot["statistics"]
    
    # Format for display
    return jsonify({
        "overview": {
            "total_samples": snapshot["total_samples"],
            "recording_time": snapshot["elapsed_time"],
            "pinn_inference_ms": snapshot["pinn_inference_ms"],
        },
        "overall_metrics": {
            "rmse": stats["rmse"],
            "mae": stats["mae"],
            "max_error": stats["max_error"],
            "r_squared_avg": sum(stats["r_squared"]) / 3 if stats["r_squared"] else None,
        },
        "per_component": stats.get("per_component"),
        "percentiles": stats.get("percentiles"),
        "statistical_tests": stats.get("statistical_tests"),
    })


# â”€â”€ Automated Experiment Runner â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class ExperimentRunner:
    """Manages automated validation experiments."""
    
    EXPERIMENTS = {
        "hover": {
            "name": "Hover Stability Test",
            "description": "60s hover in steady wind",
            "duration": 60,
            "commands": [
                {"delay": 0, "command": "INFO: Experiment started - hover for 60s"},
            ],
        },
        "waypoint": {
            "name": "Waypoint Mission",
            "description": "Square pattern with 4 waypoints",
            "duration": 120,
            "commands": [
                {"delay": 0, "command": "INFO: Experiment started - waypoint mission"},
                {"delay": 10, "command": "Fly to waypoint 1: (10, 0, -5)"},
                {"delay": 30, "command": "Fly to waypoint 2: (10, 10, -5)"},
                {"delay": 50, "command": "Fly to waypoint 3: (0, 10, -5)"},
                {"delay": 70, "command": "Fly to waypoint 4: (0, 0, -5)"},
                {"delay": 90, "command": "Return to home"},
            ],
        },
        "aggressive": {
            "name": "Aggressive Maneuvers",
            "description": "Fast accelerations and turns",
            "duration": 90,
            "commands": [
                {"delay": 0, "command": "INFO: Experiment started - aggressive maneuvers"},
                {"delay": 10, "command": "Fast forward: (20, 0, -5)"},
                {"delay": 30, "command": "Sharp turn: (0, 20, -5)"},
                {"delay": 50, "command": "Fast backward: (-20, 0, -5)"},
                {"delay": 70, "command": "Return to origin"},
            ],
        },
        "figure8": {
            "name": "Figure-8 Pattern",
            "description": "Continuous direction changes",
            "duration": 150,
            "commands": [
                {"delay": 0, "command": "INFO: Experiment started - figure-8 pattern"},
                {"delay": 10, "command": "Point 1: (10, 5, -5)"},
                {"delay": 25, "command": "Point 2: (5, 10, -5)"},
                {"delay": 40, "command": "Point 3: (0, 5, -5)"},
                {"delay": 55, "command": "Point 4: (-5, 0, -5)"},
                {"delay": 70, "command": "Point 5: (0, -5, -5)"},
                {"delay": 85, "command": "Point 6: (5, -10, -5)"},
                {"delay": 100, "command": "Point 7: (10, -5, -5)"},
                {"delay": 115, "command": "Point 8: (5, 0, -5)"},
                {"delay": 130, "command": "Complete loop"},
            ],
        },
    }
    
    def __init__(self):
        self.lock = threading.RLock()
        self.current_experiment = None
        self.start_time = None
        self.experiment_log = []
    
    def start_experiment(self, experiment_id):
        """Start an automated experiment."""
        with self.lock:
            if experiment_id not in self.EXPERIMENTS:
                return {"error": f"Unknown experiment: {experiment_id}"}
            
            if self.current_experiment is not None:
                return {"error": "An experiment is already running"}
            
            experiment = self.EXPERIMENTS[experiment_id]
            self.current_experiment = experiment_id
            self.start_time = time.time()
            self.experiment_log = []
            
            # Enable recording automatically
            _validation_session.reset()
            _validation_session.recording = True
            
            self._log(f"Started experiment: {experiment['name']}")
            self._log(f"Description: {experiment['description']}")
            self._log(f"Expected duration: {experiment['duration']}s")
            
            return {
                "status": "started",
                "experiment": experiment_id,
                "name": experiment["name"],
                "description": experiment["description"],
                "duration": experiment["duration"],
            }
    
    def stop_experiment(self):
        """Stop the current experiment."""
        with self.lock:
            if self.current_experiment is None:
                return {"error": "No experiment is running"}
            
            experiment_id = self.current_experiment
            duration = time.time() - self.start_time
            
            # Get final statistics
            snapshot = _validation_session.get_snapshot()
            stats = snapshot["statistics"]
            
            self._log(f"Stopped experiment: {experiment_id}")
            self._log(f"Actual duration: {duration:.1f}s")
            self._log(f"Total samples: {snapshot['total_samples']}")
            if stats and stats["rmse"]:
                self._log(f"Final RMSE: {stats['rmse']:.4f} m/s")
            
            # Save log to file
            log_path = self._save_experiment_log(experiment_id, duration, stats)
            
            self.current_experiment = None
            self.start_time = None
            
            return {
                "status": "stopped",
                "experiment": experiment_id,
                "duration": duration,
                "samples": snapshot["total_samples"],
                "rmse": stats.get("rmse") if stats else None,
                "log_path": log_path,
            }
    
    def get_status(self):
        """Get current experiment status."""
        with self.lock:
            if self.current_experiment is None:
                return {
                    "running": False,
                    "available_experiments": list(self.EXPERIMENTS.keys()),
                }
            
            experiment = self.EXPERIMENTS[self.current_experiment]
            elapsed = time.time() - self.start_time
            progress = min(100, (elapsed / experiment["duration"]) * 100)
            
            # Get current command
            current_command = None
            for cmd in experiment["commands"]:
                if elapsed >= cmd["delay"]:
                    current_command = cmd["command"]
            
            return {
                "running": True,
                "experiment": self.current_experiment,
                "name": experiment["name"],
                "elapsed": round(elapsed, 1),
                "duration": experiment["duration"],
                "progress": round(progress, 1),
                "current_command": current_command,
                "log": list(self.experiment_log),
            }
    
    def _log(self, message):
        """Add message to experiment log."""
        timestamp = time.strftime("%H:%M:%S")
        self.experiment_log.append(f"[{timestamp}] {message}")
        print(f"EXPERIMENT: {message}")
    
    def _save_experiment_log(self, experiment_id, duration, stats):
        """Save experiment log to file."""
        log_dir = Path(__file__).parent.parent.parent / "results" / "experiments"
        log_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = int(time.time())
        log_path = log_dir / f"{experiment_id}_{timestamp}.txt"
        
        with open(log_path, "w") as f:
            f.write(f"Experiment: {experiment_id}\n")
            f.write(f"Name: {self.EXPERIMENTS[experiment_id]['name']}\n")
            f.write(f"Duration: {duration:.1f}s\n")
            f.write(f"\n")
            f.write(f"Statistics:\n")
            if stats:
                f.write(f"  RMSE: {stats.get('rmse', 'N/A')}\n")
                f.write(f"  MAE: {stats.get('mae', 'N/A')}\n")
                f.write(f"  Max Error: {stats.get('max_error', 'N/A')}\n")
                f.write(f"  RÂ²: {stats.get('r_squared', 'N/A')}\n")
            f.write(f"\n")
            f.write(f"Log:\n")
            for line in self.experiment_log:
                f.write(f"{line}\n")
        
        return str(log_path)


_experiment_runner = ExperimentRunner()


@px4_validation_bp.get("/api/experiments/list")
def experiments_list():
    """List available experiments."""
    experiments = []
    for exp_id, exp_data in ExperimentRunner.EXPERIMENTS.items():
        experiments.append({
            "id": exp_id,
            "name": exp_data["name"],
            "description": exp_data["description"],
            "duration": exp_data["duration"],
        })
    return jsonify({"experiments": experiments})


@px4_validation_bp.post("/api/experiments/start")
def experiments_start():
    """Start an automated experiment."""
    data = request.get_json() or {}
    experiment_id = data.get("experiment")
    
    if not experiment_id:
        return jsonify({"error": "Missing experiment ID"}), 400
    
    result = _experiment_runner.start_experiment(experiment_id)
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)


@px4_validation_bp.post("/api/experiments/stop")
def experiments_stop():
    """Stop the current experiment."""
    result = _experiment_runner.stop_experiment()
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)


@px4_validation_bp.get("/api/experiments/status")
def experiments_status():
    """Get current experiment status."""
    return jsonify(_experiment_runner.get_status())
