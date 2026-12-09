"""live_simulator.py — FlightDemo simulator + /api/state and /api/control routes."""
import math
import threading

import numpy as np
from flask import Blueprint, jsonify, request

# ── Constants ────────────────────────────────────────────────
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


# ── Simulator ────────────────────────────────────────────────
class FlightDemo:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        with getattr(self, "lock", threading.Lock()):
            wind_speed = getattr(self, "wind_speed", 1.5)
            mass_kg    = getattr(self, "mass_kg",    REFERENCE_MASS_KG)
            self.rng          = np.random.default_rng()
            self.wind_speed   = wind_speed
            self.mass_kg      = mass_kg
            self.comp         = False
            self.sim_t        = 0.0
            self.position     = np.array([0.0, 0.0, 0.0])
            self.velocity     = np.zeros(3)
            self.wind         = np.array([wind_speed, 0.0, 0.0])
            self.wind_filtered = self.wind.copy()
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
            self.acceleration_history  = []
            self.drag_acceleration_history    = []
            self.relative_air_speed_history   = []
            self.drag_magnitude_history       = []
            self.altitudes = []
            self.tracking  = []

    def set_controls(self, controls):
        if not isinstance(controls, dict):
            raise ValueError("Request body must be a JSON object")
        unknown = set(controls) - {"reset", "wind_speed", "mass_kg", "comp", "gust"}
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
            if "gust" in controls and not isinstance(controls["gust"], bool):
                raise ValueError("gust must be a boolean")
            if controls.get("gust"):
                self.gust_vector  = np.array([1.5 * max(self.wind_speed, 0.5), 0.0, 0.0])
                self.gust_elapsed = 0.0

    def advance(self):
        self.sim_t += DT
        gust = np.zeros(3)
        if self.gust_elapsed < 1.5:
            phase = self.gust_elapsed / 1.5
            gust  = self.gust_vector * math.sin(math.pi * phase)
            self.gust_elapsed += DT
        true_wind        = self.wind + gust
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
        observer_wind     = self.velocity + (measured_accel - self.commanded_acceleration) / drag_coefficient
        self.wind_filtered = 0.8 * self.wind_filtered + 0.2 * observer_wind

        self.path.append(self.position.tolist())
        self.true_winds.append(true_wind.tolist())
        self.filtered_winds.append(self.wind_filtered.tolist())
        self.observer_winds.append(observer_wind.tolist())
        self.acceleration_history.append(self.acceleration.tolist())
        self.drag_acceleration_history.append(self.drag_acceleration.tolist())
        self.relative_air_speed_history.append(float(np.linalg.norm(self.relative_air_velocity)))
        self.drag_magnitude_history.append(float(np.linalg.norm(self.drag_acceleration)))
        self.altitudes.append(self.position[2])
        self.tracking.append([self.sim_t, float(np.linalg.norm(error)), abs(float(error[2]))])

        for hist in (self.path, self.true_winds, self.filtered_winds, self.observer_winds,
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
            window   = min(len(true), 100)
            return {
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
                "metrics": {
                    "wind_mag":        float(np.linalg.norm(true[-1])),
                    "filtered_rmse":   float(np.sqrt(np.mean((filtered[-window:] - true[-window:]) ** 2))),
                    "obs_rmse":        float(np.sqrt(np.mean((observer[-window:] - true[-window:]) ** 2))),
                    "speed":           float(np.linalg.norm(self.velocity)),
                    "relative_air_speed": float(np.linalg.norm(self.relative_air_velocity)),
                    "drag_acceleration":  float(np.linalg.norm(self.drag_acceleration)),
                    "dist":            float(np.linalg.norm(
                                           np.asarray(WAYPOINTS[self.waypoint_index]) - self.position)),
                },
                "p":              self.path,
                "wt":             self.true_winds,
                "wn":             self.filtered_winds,
                "wo":             self.observer_winds,
                "accels":         self.acceleration_history,
                "drag_accels":    self.drag_acceleration_history,
                "air_speeds":     self.relative_air_speed_history,
                "drag_magnitudes":self.drag_magnitude_history,
                "altitudes":      self.altitudes,
                "waypoints":      WAYPOINTS,
                "wp":             self.waypoint_index,
                "tracking":       self.tracking,
            }


# ── Blueprint ────────────────────────────────────────────────
live_bp = Blueprint("live_simulator", __name__)
_demo   = FlightDemo()


@live_bp.get("/api/state")
def state():
    return jsonify(_demo.snapshot())


@live_bp.post("/api/control")
def control():
    controls = request.get_json(silent=True)
    try:
        _demo.set_controls(controls)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True})
