"""live_simulator.py â€” FlightDemo simulator + /api/state and /api/control routes."""
import math
import threading
import os
from collections import deque

import numpy as np
import torch
import torch.nn as nn
from flask import Blueprint, jsonify, request

# Import turbulence model
try:
    from turbulence_model import TurbulenceSimulator, TurbulenceParams
    TURBULENCE_AVAILABLE = True
except ImportError:
    TURBULENCE_AVAILABLE = False
    print("Warning: turbulence_model not available")

# â”€â”€ Constants â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
DT                   = 0.1
KD                   = 0.5
POSITION_GAIN        = 1.2
WAYPOINT_ARRIVAL_RADIUS = 0.45
GRAVITY              = 9.81
REFERENCE_MASS_KG    = 1.5
MAX_THRUST_TO_WEIGHT = 2.5
MIN_MASS_KG          = 0.5
MAX_MASS_KG          = 3.0
WAYPOINTS            = ((0.0, 0.0, 5.0), (8.0, 0.0, 5.0), (8.0, 8.0, 5.0), (0.0, 8.0, 5.0))
HISTORY_LIMIT        = 600


# â”€â”€ PINN Model â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class PINNNet(nn.Module):
    """PINN architecture from pinn_quadrotor.py"""
    def __init__(self, nout=6, h=128):
        super().__init__()
        self.f = nn.Sequential(
            nn.Linear(6 * 10, h),  # 10 is the window size K from training
            nn.Tanh(),
            nn.Linear(h, h),
            nn.Tanh(),
            nn.Linear(h, nout)
        )

    def forward(self, x):
        return self.f(x)


def load_pinn_model():
    """Load trained PINN model if available."""
    model_path = "results/pinn_model.pt"
    if not os.path.exists(model_path):
        print(f"âš  PINN model not found at {model_path}. Run 'python pinn_quadrotor.py' to train it.")
        return None, None
    
    try:
        checkpoint = torch.load(model_path, map_location='cpu')
        model = PINNNet(nout=6, h=128)
        model.load_state_dict(checkpoint['model_state_dict'])
        model.eval()
        
        # Extract normalization scales
        norm = checkpoint.get('normalization', {})
        scales = {
            'velocity': norm.get('velocity_scale', 3.0),
            'accel': norm.get('accel_scale', 5.0),
            'wind': norm.get('wind_scale', 3.0)
        }
        
        print(f"âœ“ PINN model loaded from {model_path}")
        print(f"  Trained on {checkpoint['training_config']['n_trajectories']} trajectories")
        print(f"  Window size: {checkpoint['model_config']['window_size']}")
        return model, scales
    except Exception as e:
        print(f"âœ— Failed to load PINN model: {e}")
        return None, None


# Load PINN model at module level
_pinn_model, _pinn_scales = load_pinn_model()


# â”€â”€ Simulator â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
class FlightDemo:
    def __init__(self):
        self.lock = threading.RLock()
        self.use_pinn = _pinn_model is not None  # Enable PINN if available
        self.pinn_model = _pinn_model
        self.pinn_scales = _pinn_scales
        self.window_size = 10  # Must match training K
        self.feature_buffer = deque(maxlen=self.window_size)  # Store last K features
        self.pinn_inference_times = []  # Track PINN latency
        
        # Turbulence integration
        self.use_turbulence = False
        self.turbulence_type = "dryden"
        if TURBULENCE_AVAILABLE:
            try:
                turb_params = TurbulenceParams(
                    wind_speed_20ft=15.0,
                    altitude_ft=50.0,
                    wingspan_m=0.65
                )
                self.turbulence_sim = TurbulenceSimulator(self.turbulence_type, turb_params, dt=DT)
            except Exception as e:
                print(f"Warning: Failed to initialize turbulence: {e}")
                self.turbulence_sim = None
        else:
            self.turbulence_sim = None
        
        self.reset()

    def reset(self):
        with getattr(self, "lock", threading.Lock()):
            wind_speed = getattr(self, "wind_speed", 1.5)
            mass_kg    = getattr(self, "mass_kg",    REFERENCE_MASS_KG)
            use_pinn   = getattr(self, "use_pinn", _pinn_model is not None)
            use_turbulence = getattr(self, "use_turbulence", False)
            turbulence_type = getattr(self, "turbulence_type", "dryden")
            
            self.rng          = np.random.default_rng()
            self.wind_speed   = wind_speed
            self.mass_kg      = mass_kg
            self.use_pinn     = use_pinn
            self.use_turbulence = use_turbulence
            self.turbulence_type = turbulence_type
            self.comp         = False
            self.sim_t        = 0.0
            self.position     = np.array([0.0, 0.0, 0.0])
            self.velocity     = np.zeros(3)
            self.wind         = np.array([wind_speed, 0.0, 0.0])
            self.wind_filtered = self.wind.copy()
            self.pinn_wind    = self.wind.copy()  # PINN estimate
            self.acceleration          = np.zeros(3)
            self.drag_acceleration     = np.zeros(3)
            self.commanded_acceleration= np.zeros(3)
            self.attitude_deg          = np.zeros(3)
            self.attitude_history      = []
            self.relative_air_velocity = np.zeros(3)
            self.waypoint_index        = 0
            self.gust_elapsed          = 2.0
            self.gust_vector           = np.zeros(3)
            self.path                  = []
            self.true_winds            = []
            self.filtered_winds        = []
            self.observer_winds        = []
            self.pinn_winds            = []  # PINN estimates
            self.error_log             = []  # (time, wind_error, pinn_error, classical_error)
            self.acceleration_history  = []
            self.drag_acceleration_history    = []
            self.relative_air_speed_history   = []
            self.drag_magnitude_history       = []
            self.altitudes = []
            self.tracking  = []
            if hasattr(self, 'feature_buffer'):
                self.feature_buffer.clear()
                # Pre-fill buffer with zeros
                for _ in range(self.window_size):
                    self.feature_buffer.append(np.zeros(6))
            self.pinn_inference_times = []
            
            # Reset turbulence simulator
            if hasattr(self, 'turbulence_sim') and self.turbulence_sim is not None:
                try:
                    self.turbulence_sim.reset()
                    self.turbulence_sim.set_mean_wind(self.wind)
                except Exception as e:
                    print(f"Warning: Failed to reset turbulence: {e}")
    
    def compute_features(self, velocity, thrust_control):
        """Compute 6D feature vector matching PINN training format.
        Feature = [v_x/VS, v_y/VS, v_z/VS, (T-G)/G*5, roll*5, pitch*5]
        """
        if self.pinn_scales is None:
            return np.zeros(6)
        
        VS = self.pinn_scales['velocity']
        # Approximate thrust from commanded acceleration
        thrust_mag = np.linalg.norm(self.commanded_acceleration + np.array([0, 0, GRAVITY]))
        
        # Extract approximate roll/pitch from attitude
        roll_rad = np.radians(self.attitude_deg[0])
        pitch_rad = np.radians(self.attitude_deg[1])
        
        feature = np.array([
            velocity[0] / VS,
            velocity[1] / VS,
            velocity[2] / VS,
            (thrust_mag - GRAVITY) / GRAVITY * 5.0,
            roll_rad * 5.0,
            pitch_rad * 5.0
        ])
        return feature
    
    def estimate_wind_pinn(self):
        """PINN-based wind estimation using feature window."""
        if self.pinn_model is None or len(self.feature_buffer) < self.window_size:
            return self.wind.copy()  # Fallback
        
        try:
            import time
            t_start = time.perf_counter()
            
            # Flatten window: [K, 6] -> [60]
            window = np.array(list(self.feature_buffer)).flatten()
            x_tensor = torch.tensor(window, dtype=torch.float32).unsqueeze(0)
            
            with torch.no_grad():
                output = self.pinn_model(x_tensor)
                # Output: [accel_x, accel_y, accel_z, wind_x, wind_y, wind_z]
                # Extract wind estimates (last 3) and denormalize
                wind_est = output[0, 3:6].numpy() * self.pinn_scales['wind']
            
            t_end = time.perf_counter()
            inference_time_ms = (t_end - t_start) * 1000
            self.pinn_inference_times.append(inference_time_ms)
            
            return wind_est
        except Exception as e:
            print(f"PINN inference error: {e}")
            return self.wind.copy()
    
    def estimate_wind_classical(self, measured_accel, drag_coefficient):
        """Classical algebraic observer."""
        observer_wind = self.velocity + (measured_accel - self.commanded_acceleration) / drag_coefficient
        return observer_wind

    def set_controls(self, controls):
        if not isinstance(controls, dict):
            raise ValueError("Request body must be a JSON object")
        unknown = set(controls) - {"reset", "wind_speed", "mass_kg", "comp", "gust", "use_pinn", "use_turbulence", "turbulence_type"}
        if unknown:
            raise ValueError(f"Unknown control field(s): {', '.join(sorted(unknown))}")
        if "reset" in controls and not isinstance(controls["reset"], bool):
            raise ValueError("reset must be a boolean")
        with self.lock:
            if controls.get("reset"):
                self.reset()
            if "wind_speed" in controls:
                try:
                    value = float(controls["wind_speed"])
                except (TypeError, ValueError) as exc:
                    raise ValueError("wind_speed must be a number from 0 to 4") from exc
                if not math.isfinite(value) or not 0.0 <= value <= 4.0:
                    raise ValueError("wind_speed must be a number from 0 to 4")
                self.wind_speed = value
                self.wind = np.array([value, 0.0, 0.0])
            if "mass_kg" in controls:
                try:
                    value = float(controls["mass_kg"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"mass_kg must be a number from {MIN_MASS_KG:g} to {MAX_MASS_KG:g} kg"
                    ) from exc
                if isinstance(controls["mass_kg"], bool) or not math.isfinite(value) \
                        or not MIN_MASS_KG <= value <= MAX_MASS_KG:
                    raise ValueError(
                        f"mass_kg must be a number from {MIN_MASS_KG:g} to {MAX_MASS_KG:g} kg"
                    )
                self.mass_kg = value
            if "comp" in controls:
                if not isinstance(controls["comp"], bool):
                    raise ValueError("comp must be a boolean")
                self.comp = controls["comp"]
            if "use_pinn" in controls:
                if not isinstance(controls["use_pinn"], bool):
                    raise ValueError("use_pinn must be a boolean")
                if controls["use_pinn"] and self.pinn_model is None:
                    raise ValueError("PINN model not available. Train it with: python pinn_quadrotor.py")
                self.use_pinn = controls["use_pinn"]
            if "gust" in controls and not isinstance(controls["gust"], bool):
                raise ValueError("gust must be a boolean")
            if controls.get("gust"):
                if self.use_turbulence and hasattr(self, 'turbulence_sim') and self.turbulence_sim is not None:
                    # Inject gust through turbulence model
                    try:
                        self.turbulence_sim.inject_gust(amplitude=3.0, duration=2.0)
                    except Exception as e:
                        print(f"Warning: Failed to inject gust via turbulence: {e}")
                        # Fallback to traditional gust
                        self.gust_vector  = np.array([1.5 * max(self.wind_speed, 0.5), 0.0, 0.0])
                        self.gust_elapsed = 0.0
                else:
                    # Traditional gust
                    self.gust_vector  = np.array([1.5 * max(self.wind_speed, 0.5), 0.0, 0.0])
                    self.gust_elapsed = 0.0
            
            # Turbulence controls
            if "use_turbulence" in controls:
                if not isinstance(controls["use_turbulence"], bool):
                    raise ValueError("use_turbulence must be a boolean")
                self.use_turbulence = controls["use_turbulence"]
            
            if "turbulence_type" in controls:
                if controls["turbulence_type"] not in ["dryden", "vonkarman"]:
                    raise ValueError("turbulence_type must be 'dryden' or 'vonkarman'")
                self.turbulence_type = controls["turbulence_type"]
                # Reinitialize turbulence model with new type
                if TURBULENCE_AVAILABLE:
                    try:
                        turb_params = TurbulenceParams(
                            wind_speed_20ft=15.0,
                            altitude_ft=50.0,
                            wingspan_m=0.65
                        )
                        self.turbulence_sim = TurbulenceSimulator(self.turbulence_type, turb_params, dt=DT)
                        self.turbulence_sim.set_mean_wind(self.wind)
                    except Exception as e:
                        print(f"Warning: Failed to switch turbulence model: {e}")


    def advance(self):
        self.sim_t += DT
        
        # Wind model - traditional or turbulence
        if self.use_turbulence and hasattr(self, 'turbulence_sim') and self.turbulence_sim is not None:
            # Use advanced turbulence model
            try:
                true_wind = self.turbulence_sim.step()
            except Exception as e:
                print(f"Warning: Turbulence step failed: {e}")
                # Fallback to traditional gust model
                gust = np.zeros(3)
                if self.gust_elapsed < 1.5:
                    phase = self.gust_elapsed / 1.5
                    gust  = self.gust_vector * math.sin(math.pi * phase)
                    self.gust_elapsed += DT
                true_wind = self.wind + gust
        else:
            # Traditional gust model
            gust = np.zeros(3)
            if self.gust_elapsed < 1.5:
                phase = self.gust_elapsed / 1.5
                gust  = self.gust_vector * math.sin(math.pi * phase)
                self.gust_elapsed += DT
            true_wind = self.wind + gust
            
        drag_coefficient = KD * REFERENCE_MASS_KG / self.mass_kg

        target = np.asarray(WAYPOINTS[self.waypoint_index])
        error  = target - self.position
        wind_offset    = drag_coefficient * float(np.linalg.norm(self.wind[:2])) / POSITION_GAIN
        arrival_radius = WAYPOINT_ARRIVAL_RADIUS + wind_offset
        if np.linalg.norm(error[:2]) < arrival_radius and abs(error[2]) < 0.35:
            self.waypoint_index = (self.waypoint_index + 1) % len(WAYPOINTS)
            target = np.asarray(WAYPOINTS[self.waypoint_index])
            error  = target - self.position

        desired_accel = np.array([
            POSITION_GAIN * error[0] - 1.6 * self.velocity[0],
            POSITION_GAIN * error[1] - 1.6 * self.velocity[1],
            1.8  * error[2]          - 2.0 * self.velocity[2],
        ])
        desired_accel = np.clip(desired_accel, -4.0, 4.0)
        self.commanded_acceleration = desired_accel.copy()
        if self.comp:
            self.commanded_acceleration -= drag_coefficient * self.wind_filtered

        self.relative_air_velocity = self.velocity - true_wind
        self.drag_acceleration     = -drag_coefficient * self.relative_air_velocity
        thrust_acceleration        = self.commanded_acceleration + np.array([0.0, 0.0, GRAVITY])
        max_thrust = MAX_THRUST_TO_WEIGHT * REFERENCE_MASS_KG / self.mass_kg * GRAVITY
        thrust_mag = float(np.linalg.norm(thrust_acceleration))
        if thrust_mag > max_thrust:
            thrust_acceleration *= max_thrust / thrust_mag
        self.commanded_acceleration = thrust_acceleration - np.array([0.0, 0.0, GRAVITY])
        self.attitude_deg = np.degrees(np.array([
            -math.atan2(thrust_acceleration[1], thrust_acceleration[2]),
             math.atan2(thrust_acceleration[0], thrust_acceleration[2]),
            (math.atan2(self.velocity[1], self.velocity[0])
             if np.linalg.norm(self.velocity[:2]) > 0.1
             else math.radians(self.attitude_deg[2])),
        ]))
        self.attitude_history.append(self.attitude_deg.tolist())
        self.acceleration  = self.commanded_acceleration + self.drag_acceleration
        self.velocity     += self.acceleration * DT
        self.position     += self.velocity     * DT

        measured_accel    = self.acceleration + self.rng.normal(0.0, 0.05, 3)
        
        # Update feature buffer for PINN
        current_feature = self.compute_features(self.velocity, thrust_acceleration)
        if hasattr(self, 'feature_buffer'):
            self.feature_buffer.append(current_feature)
        
        # Wind estimation: PINN or Classical
        if self.use_pinn and self.pinn_model is not None:
            self.pinn_wind = self.estimate_wind_pinn()
            observer_wind = self.pinn_wind  # Use PINN estimate
        else:
            observer_wind = self.estimate_wind_classical(measured_accel, drag_coefficient)
            self.pinn_wind = observer_wind  # Store for comparison
        
        self.wind_filtered = 0.8 * self.wind_filtered + 0.2 * observer_wind
        
        # Error logging (last 100 steps)
        wind_error = float(np.linalg.norm(true_wind - self.wind_filtered))
        self.error_log.append({
            'time': self.sim_t,
            'wind_error': wind_error,
            'true_wind': true_wind.tolist(),
            'estimated_wind': self.wind_filtered.tolist(),
            'mode': 'PINN' if self.use_pinn else 'Classical'
        })
        if len(self.error_log) > 100:
            self.error_log.pop(0)

        self.path.append(self.position.tolist())
        self.true_winds.append(true_wind.tolist())
        self.filtered_winds.append(self.wind_filtered.tolist())
        self.observer_winds.append(observer_wind.tolist())
        self.pinn_winds.append(self.pinn_wind.tolist())
        self.acceleration_history.append(self.acceleration.tolist())
        self.drag_acceleration_history.append(self.drag_acceleration.tolist())
        self.relative_air_speed_history.append(float(np.linalg.norm(self.relative_air_velocity)))
        self.drag_magnitude_history.append(float(np.linalg.norm(self.drag_acceleration)))
        self.altitudes.append(self.position[2])
        self.tracking.append([self.sim_t, float(np.linalg.norm(error)), abs(float(error[2]))])

        for hist in (self.path, self.true_winds, self.filtered_winds, self.observer_winds, self.pinn_winds,
                     self.acceleration_history, self.drag_acceleration_history,
                     self.relative_air_speed_history, self.drag_magnitude_history,
                     self.altitudes, self.tracking, self.attitude_history):
            del hist[:-HISTORY_LIMIT]

    def snapshot(self):
        with self.lock:
            self.advance()
            true     = np.asarray(self.true_winds)
            filtered = np.asarray(self.filtered_winds)
            observer = np.asarray(self.observer_winds)
            pinn_arr = np.asarray(self.pinn_winds)
            window   = min(len(true), 100)
            
            # Compute latency statistics
            avg_latency = 0.0
            if self.pinn_inference_times:
                avg_latency = float(np.mean(self.pinn_inference_times[-100:]))
            
            result = {
                "status": "flying",
                "sim_t":   self.sim_t,
                "progress": 1.0,
                "position":             self.position.tolist(),
                "velocity":             self.velocity.tolist(),
                "acceleration":         self.acceleration.tolist(),
                "drag_acceleration":    self.drag_acceleration.tolist(),
                "relative_air_velocity":self.relative_air_velocity.tolist(),
                "commanded_acceleration":self.commanded_acceleration.tolist(),
                "attitude_deg":         self.attitude_deg.tolist(),
                "attitudes":            self.attitude_history,
                "mass_kg":              self.mass_kg,
                "drag_coefficient":     KD * REFERENCE_MASS_KG / self.mass_kg,
                "max_thrust_acceleration": MAX_THRUST_TO_WEIGHT * REFERENCE_MASS_KG / self.mass_kg * GRAVITY,
                "compensation_enabled": self.comp,
                "use_pinn":             self.use_pinn,
                "pinn_available":       self.pinn_model is not None,
                "turbulence_enabled":   self.use_turbulence,
                "turbulence_type":      self.turbulence_type,
                "turbulence_intensity": float(np.linalg.norm(true[-1] - self.wind)) if len(true) > 0 else 0.0,
                "metrics": {
                    "wind_mag":        float(np.linalg.norm(true[-1])),
                    "filtered_rmse":   float(np.linalg.norm((filtered[-window:] - true[-window:])) / np.sqrt(window)) if window > 0 else 0.0,
                    "obs_rmse":        float(np.linalg.norm((observer[-window:] - true[-window:])) / np.sqrt(window)) if window > 0 else 0.0,
                    "pinn_rmse":       float(np.linalg.norm((pinn_arr[-window:] - true[-window:])) / np.sqrt(window)) if window > 0 else 0.0,
                    "speed":           float(np.linalg.norm(self.velocity)),
                    "relative_air_speed": float(np.linalg.norm(self.relative_air_velocity)),
                    "drag_acceleration":  float(np.linalg.norm(self.drag_acceleration)),
                    "dist":            float(np.linalg.norm(
                                           np.asarray(WAYPOINTS[self.waypoint_index]) - self.position)),
                    "pinn_latency_ms": avg_latency,
                },
                "p":              self.path,
                "wt":             self.true_winds,
                "wn":             self.filtered_winds,
                "wo":             self.observer_winds,
                "wp_pinn":        self.pinn_winds,
                "accels":         self.acceleration_history,
                "drag_accels":    self.drag_acceleration_history,
                "air_speeds":     self.relative_air_speed_history,
                "drag_magnitudes":self.drag_magnitude_history,
                "altitudes":      self.altitudes,
                "waypoints":      WAYPOINTS,
                "wp":             self.waypoint_index,
                "tracking":       self.tracking,
                "error_log":      self.error_log,
            }
            
            # Debug: Print to verify
            print(f"DEBUG: use_pinn={result['use_pinn']}, pinn_available={result['pinn_available']}")
            
            return result


# â”€â”€ Blueprint â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
live_bp = Blueprint("live_simulator", __name__)
_demo   = FlightDemo()


@live_bp.get("/api/state")
def state():
    print("DEBUG: /api/state endpoint called!")
    result = _demo.snapshot()
    print(f"DEBUG: Returning keys: {list(result.keys())}")
    print(f"DEBUG: use_pinn in result: {'use_pinn' in result}")
    return jsonify(result)


@live_bp.post("/api/control")
def control():
    controls = request.get_json(silent=True)
    try:
        _demo.set_controls(controls)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    # Return current turbulence state in response
    with _demo.lock:
        return jsonify({
            "ok": True,
            "turbulence_enabled": _demo.use_turbulence,
            "turbulence_type": _demo.turbulence_type
        })


@live_bp.get("/api/errors/export")
def export_errors():
    """Export error log as CSV."""
    import csv
    import io
    from flask import make_response
    from datetime import datetime
    
    with _demo.lock:
        if not _demo.error_log:
            return jsonify({"error": "No error data available"}), 404
        
        # Create CSV in memory
        output = io.StringIO()
        fieldnames = ['time', 'wind_error', 'mode', 'true_wind_x', 'true_wind_y', 'true_wind_z', 
                      'estimated_wind_x', 'estimated_wind_y', 'estimated_wind_z']
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        
        for entry in _demo.error_log:
            writer.writerow({
                'time': entry['time'],
                'wind_error': entry['wind_error'],
                'mode': entry['mode'],
                'true_wind_x': entry['true_wind'][0],
                'true_wind_y': entry['true_wind'][1],
                'true_wind_z': entry['true_wind'][2],
                'estimated_wind_x': entry['estimated_wind'][0],
                'estimated_wind_y': entry['estimated_wind'][1],
                'estimated_wind_z': entry['estimated_wind'][2],
            })
        
        # Create response with CSV
        response = make_response(output.getvalue())
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = \
            f'attachment; filename=wind_errors_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        return response


@live_bp.get("/api/performance")
def performance_stats():
    """Get PINN performance statistics."""
    with _demo.lock:
        if not _demo.pinn_inference_times:
            return jsonify({
                "available": False,
                "message": "No PINN inference data yet"
            })
        
        times = _demo.pinn_inference_times[-1000:]  # Last 1000 inferences
        return jsonify({
            "available": True,
            "count": len(times),
            "avg_ms": float(np.mean(times)),
            "min_ms": float(np.min(times)),
            "max_ms": float(np.max(times)),
            "p50_ms": float(np.percentile(times, 50)),
            "p95_ms": float(np.percentile(times, 95)),
            "p99_ms": float(np.percentile(times, 99)),
            "target_ms": 10.0,
            "meets_target": float(np.percentile(times, 95)) < 10.0
        })
