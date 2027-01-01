#!/usr/bin/env python3
"""Local, software-only quadrotor simulation and flight-log dashboard."""
import argparse
import csv
import io
import ipaddress
import math
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from pymavlink import mavutil
from pyulog import ULog
from pyulog.exceptions import ULogException

# Advanced turbulence modeling
from turbulence_model import TurbulenceParams, TurbulenceSimulator

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DT = 0.1
KD = 0.5
POSITION_GAIN = 1.2
WAYPOINT_ARRIVAL_RADIUS = 0.45
GRAVITY = 9.81
REFERENCE_MASS_KG = 1.5
MAX_THRUST_TO_WEIGHT = 2.5
MIN_MASS_KG = 0.5
MAX_MASS_KG = 3.0
WAYPOINTS = ((0.0, 0.0, 5.0), (8.0, 0.0, 5.0), (8.0, 8.0, 5.0), (0.0, 8.0, 5.0))
HISTORY_LIMIT = 600
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_NPZ_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_REPLAY_POINTS = 1200
PX4_HISTORY_LIMIT = 600


class FlightDemo:
    def __init__(self):
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        with getattr(self, "lock", threading.Lock()):
            wind_speed = getattr(self, "wind_speed", 1.5)
            mass_kg = getattr(self, "mass_kg", REFERENCE_MASS_KG)
            self.rng = np.random.default_rng()
            self.wind_speed = wind_speed
            self.mass_kg = mass_kg
            self.comp = False
            self.sim_t = 0.0
            self.position = np.array([0.0, 0.0, 0.0])
            self.velocity = np.zeros(3)
            self.wind = np.array([wind_speed, 0.0, 0.0])
            self.wind_filtered = self.wind.copy()
            self.acceleration = np.zeros(3)
            self.drag_acceleration = np.zeros(3)
            self.commanded_acceleration = np.zeros(3)
            self.attitude_deg = np.zeros(3)
            self.attitude_history = []
            self.relative_air_velocity = np.zeros(3)
            self.waypoint_index = 0
            self.gust_elapsed = 2.0
            self.gust_vector = np.zeros(3)
            self.path = []
            self.true_winds = []
            self.filtered_winds = []
            self.observer_winds = []
            self.acceleration_history = []
            self.drag_acceleration_history = []
            self.relative_air_speed_history = []
            self.drag_magnitude_history = []
            self.altitudes = []
            self.tracking = []
            
            # Turbulence model initialization
            self.use_turbulence = getattr(self, "use_turbulence", False)
            self.turbulence_type = getattr(self, "turbulence_type", "dryden")
            turb_params = TurbulenceParams(
                wind_speed_20ft=15.0,  # 15 knots wind (light turbulence)
                altitude_ft=50.0,
                wingspan_m=0.65
            )
            try:
                self.turbulence_sim = TurbulenceSimulator(self.turbulence_type, turb_params, dt=DT)
                self.turbulence_sim.set_mean_wind(self.wind)
            except (TypeError, ValueError, RuntimeError) as e:
                print(f"Warning: Failed to initialize turbulence model: {e}")
                self.use_turbulence = False
                self.turbulence_sim = TurbulenceSimulator("dryden", turb_params, dt=DT)
                self.turbulence_sim.set_mean_wind(self.wind)

    def set_controls(self, controls):
        if not isinstance(controls, dict):
            raise TypeError("Request body must be a JSON object")
        unknown = set(controls) - {"reset", "wind_speed", "mass_kg", "comp", "gust", "use_turbulence", "turbulence_type", "use_pinn"}
        if unknown:
            raise ValueError(f"Unknown control field(s): {', '.join(sorted(unknown))}")
        if "reset" in controls and not isinstance(controls["reset"], bool):
            raise TypeError("reset must be a boolean")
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
                # Update turbulence mean wind
                if hasattr(self, 'turbulence_sim'):
                    self.turbulence_sim.set_mean_wind(self.wind)
            if "mass_kg" in controls:
                try:
                    value = float(controls["mass_kg"])
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"mass_kg must be a number from {MIN_MASS_KG:g} to {MAX_MASS_KG:g} kg"
                    ) from exc
                if isinstance(controls["mass_kg"], bool) or not math.isfinite(value) or not MIN_MASS_KG <= value <= MAX_MASS_KG:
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
                if self.use_turbulence:
                    # Inject gust through turbulence model
                    self.turbulence_sim.inject_gust(amplitude=3.0, duration=2.0)
                else:
                    # Traditional gust
                    self.gust_vector = np.array([1.5 * max(self.wind_speed, 0.5), 0.0, 0.0])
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
                turb_params = TurbulenceParams(
                    wind_speed_20ft=15.0,
                    altitude_ft=50.0,
                    wingspan_m=0.65
                )
                try:
                    self.turbulence_sim = TurbulenceSimulator(self.turbulence_type, turb_params, dt=DT)
                    self.turbulence_sim.set_mean_wind(self.wind)
                except (TypeError, ValueError, RuntimeError) as e:
                    print(f"Warning: Failed to switch turbulence model: {e}")
                    # Keep existing model

    def advance(self):
        self.sim_t += DT
        
        # Wind model - traditional or turbulence
        if self.use_turbulence:
            # Use advanced turbulence model
            true_wind = self.turbulence_sim.step()
        else:
            # Traditional gust model
            gust = np.zeros(3)
            if self.gust_elapsed < 1.5:
                phase = self.gust_elapsed / 1.5
                gust = self.gust_vector * math.sin(math.pi * phase)
                self.gust_elapsed += DT
            true_wind = self.wind + gust
        
        drag_coefficient = KD * REFERENCE_MASS_KG / self.mass_kg

        target = np.asarray(WAYPOINTS[self.waypoint_index])
        error = target - self.position
        wind_offset = drag_coefficient * float(np.linalg.norm(self.wind[:2])) / POSITION_GAIN
        arrival_radius = WAYPOINT_ARRIVAL_RADIUS + wind_offset
        if np.linalg.norm(error[:2]) < arrival_radius and abs(error[2]) < 0.35:
            self.waypoint_index = (self.waypoint_index + 1) % len(WAYPOINTS)
            target = np.asarray(WAYPOINTS[self.waypoint_index])
            error = target - self.position

        desired_accel = np.array([
            POSITION_GAIN * error[0] - 1.6 * self.velocity[0],
            POSITION_GAIN * error[1] - 1.6 * self.velocity[1],
            1.8 * error[2] - 2.0 * self.velocity[2],
        ])
        desired_accel = np.clip(desired_accel, -4.0, 4.0)
        self.commanded_acceleration = desired_accel.copy()
        if self.comp:
            self.commanded_acceleration -= drag_coefficient * self.wind_filtered

        self.relative_air_velocity = self.velocity - true_wind
        self.drag_acceleration = -drag_coefficient * self.relative_air_velocity
        thrust_acceleration = self.commanded_acceleration + np.array([0.0, 0.0, GRAVITY])
        max_thrust_acceleration = (
            MAX_THRUST_TO_WEIGHT * REFERENCE_MASS_KG / self.mass_kg * GRAVITY
        )
        thrust_magnitude = float(np.linalg.norm(thrust_acceleration))
        if thrust_magnitude > max_thrust_acceleration:
            thrust_acceleration *= max_thrust_acceleration / thrust_magnitude
        self.commanded_acceleration = thrust_acceleration - np.array([0.0, 0.0, GRAVITY])
        self.attitude_deg = np.degrees(np.array([
            -math.atan2(thrust_acceleration[1], thrust_acceleration[2]),
            math.atan2(thrust_acceleration[0], thrust_acceleration[2]),
            math.atan2(self.velocity[1], self.velocity[0])
            if np.linalg.norm(self.velocity[:2]) > 0.1
            else math.radians(self.attitude_deg[2]),
        ]))
        self.attitude_history.append(self.attitude_deg.tolist())
        self.acceleration = self.commanded_acceleration + self.drag_acceleration
        self.velocity += self.acceleration * DT
        self.position += self.velocity * DT

        measured_accel = self.acceleration + self.rng.normal(0.0, 0.05, 3)
        observer_wind = self.velocity + (
            measured_accel - self.commanded_acceleration
        ) / drag_coefficient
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
        for history in (self.path, self.true_winds, self.filtered_winds,
                        self.observer_winds, self.acceleration_history,
                        self.drag_acceleration_history, self.relative_air_speed_history,
                        self.drag_magnitude_history, self.altitudes, self.tracking,
                        self.attitude_history):
            del history[:-HISTORY_LIMIT]

    def snapshot(self):
        with self.lock:
            self.advance()
            true = np.asarray(self.true_winds)
            filtered = np.asarray(self.filtered_winds)
            observer = np.asarray(self.observer_winds)
            window = min(len(true), 100)
            return {
                "status": "flying",
                "sim_t": self.sim_t,
                "progress": 1.0,
                "position": self.position.tolist(),
                "velocity": self.velocity.tolist(),
                "acceleration": self.acceleration.tolist(),
                "drag_acceleration": self.drag_acceleration.tolist(),
                "relative_air_velocity": self.relative_air_velocity.tolist(),
                "commanded_acceleration": self.commanded_acceleration.tolist(),
                "attitude_deg": self.attitude_deg.tolist(),
                "attitudes": self.attitude_history,
                "mass_kg": self.mass_kg,
                "drag_coefficient": KD * REFERENCE_MASS_KG / self.mass_kg,
                "max_thrust_acceleration": (
                    MAX_THRUST_TO_WEIGHT * REFERENCE_MASS_KG / self.mass_kg * GRAVITY
                ),
                "compensation_enabled": self.comp,
                "turbulence_enabled": self.use_turbulence,
                "turbulence_type": self.turbulence_type,
                "turbulence_intensity": {
                    "sigma_u": float(self.turbulence_sim.params.sigma_u) if self.use_turbulence else 0.0,
                    "sigma_v": float(self.turbulence_sim.params.sigma_v) if self.use_turbulence else 0.0,
                    "sigma_w": float(self.turbulence_sim.params.sigma_w) if self.use_turbulence else 0.0,
                },
                "metrics": {
                    "wind_mag": float(np.linalg.norm(true[-1])),
                    "filtered_rmse": float(np.sqrt(np.mean((filtered[-window:] - true[-window:]) ** 2))),
                    "obs_rmse": float(np.sqrt(np.mean((observer[-window:] - true[-window:]) ** 2))),
                    "speed": float(np.linalg.norm(self.velocity)),
                    "relative_air_speed": float(np.linalg.norm(self.relative_air_velocity)),
                    "drag_acceleration": float(np.linalg.norm(self.drag_acceleration)),
                    "dist": float(np.linalg.norm(np.asarray(WAYPOINTS[self.waypoint_index]) - self.position)),
                },
                "p": self.path,
                "wt": self.true_winds,
                "wn": self.filtered_winds,
                "wo": self.observer_winds,
                "accels": self.acceleration_history,
                "drag_accels": self.drag_acceleration_history,
                "air_speeds": self.relative_air_speed_history,
                "drag_magnitudes": self.drag_magnitude_history,
                "altitudes": self.altitudes,
                "waypoints": WAYPOINTS,
                "wp": self.waypoint_index,
                "tracking": self.tracking,
            }


class LiveMavlinkTelemetry:
    HEARTBEAT_TIMEOUT = 3.0

    def __init__(self):
        self.lock = threading.RLock()
        self._generation = 0
        self._thread = None
        self._stop_event = None
        self._heartbeat_at = None
        self._history_started_at = None
        self._state = self._empty_state()

    @staticmethod
    def _empty_state():
        return {
            "listening": False,
            "status": "Disconnected",
            "error": None,
            "host": None,
            "port": None,
            "autopilot": None,
            "system_id": None,
            "armed": None,
            "mode": None,
            "position": None,
            "velocity": None,
            "attitude_deg": None,
            "wind": None,
            "history": {
                name: {"time": [], "values": []}
                for name in ("position", "velocity", "attitude_deg", "wind")
            },
        }

    def start(self, port, host="127.0.0.1"):
        if isinstance(port, bool) or not isinstance(port, int):
            raise TypeError("UDP port must be an integer")
        if not 1024 <= port <= 65535:
            raise ValueError("UDP port must be an integer from 1024 to 65535")
        if not isinstance(host, str):
            raise TypeError("Listen address must be an IP address")
        try:
            address = ipaddress.ip_address(host.strip())
        except ValueError as exc:
            raise ValueError("Listen address must be a valid local IPv4 address") from exc
        if not isinstance(address, ipaddress.IPv4Address):
            raise TypeError("Listen address must be IPv4")
        if address.is_unspecified or address.is_multicast or address.is_reserved:
            raise ValueError("Listen address must be a specific loopback or private IP address")
        if not address.is_loopback and not address.is_private:
            raise ValueError("Non-loopback listen addresses must be private")
        host = str(address)
        self.stop()
        try:
            connection = mavutil.mavlink_connection(
                f"udpin:{host}:{port}",
                robust_parsing=True,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"Could not listen on {host}:{port}: {exc}") from exc

        with self.lock:
            self._generation += 1
            generation = self._generation
            stop_event = threading.Event()
            self._stop_event = stop_event
            self._heartbeat_at = None
            self._history_started_at = time.monotonic()
            self._state = self._empty_state()
            self._state.update({
                "listening": True,
                "status": "Listening; waiting for PX4 heartbeat",
                "host": host,
                "port": port,
            })
            self._thread = threading.Thread(
                target=self._receive,
                args=(connection, generation, stop_event),
                name="px4-mavlink-reader",
                daemon=True,
            )
            self._thread.start()
        return self.snapshot()

    def stop(self):
        with self.lock:
            self._generation += 1
            thread = self._thread
            stop_event = self._stop_event
            if stop_event is not None:
                stop_event.set()
            self._thread = None
            self._stop_event = None
            self._heartbeat_at = None
            self._history_started_at = None
            self._state = self._empty_state()
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            state = dict(self._state)
            state["history"] = {
                name: {
                    "time": list(channel["time"]),
                    "values": [list(values) for values in channel["values"]],
                }
                for name, channel in self._state["history"].items()
            }
            heartbeat_age = (
                time.monotonic() - self._heartbeat_at
                if self._heartbeat_at is not None
                else None
            )
            state["connected"] = heartbeat_age is not None and heartbeat_age <= self.HEARTBEAT_TIMEOUT
            if state["connected"]:
                state["status"] = f"Connected Â· {state['autopilot'] or 'MAVLink autopilot'}"
                state["heartbeat_age_s"] = round(heartbeat_age, 2)
            elif state["listening"]:
                state["status"] = (
                    "PX4 heartbeat timed out; still listening"
                    if heartbeat_age is not None
                    else "Listening; waiting for PX4 heartbeat"
                )
                state["heartbeat_age_s"] = None
            return state

    def _receive(self, connection, generation, stop_event):
        try:
            while not stop_event.is_set():
                message = connection.recv_match(blocking=True, timeout=0.5)
                if message is not None:
                    self._handle_message(message, generation)
        except (OSError, RuntimeError, ValueError) as exc:
            with self.lock:
                if generation == self._generation:
                    self._state.update({
                        "listening": False,
                        "status": "MAVLink receiver error",
                        "error": str(exc),
                    })
        finally:
            connection.close()

    @staticmethod
    def _finite_vector(values):
        vector = [float(value) for value in values]
        if len(vector) != 3 or not all(math.isfinite(value) for value in vector):
            return None
        return vector

    def _record_history(self, name, values):
        if self._history_started_at is None:
            return
        channel = self._state["history"][name]
        channel["time"].append(round(time.monotonic() - self._history_started_at, 3))
        channel["values"].append(values)
        del channel["time"][:-PX4_HISTORY_LIMIT]
        del channel["values"][:-PX4_HISTORY_LIMIT]

    def _handle_message(self, message, generation):
        message_type = message.get_type()
        system_id = message.get_srcSystem()
        with self.lock:
            if generation != self._generation:
                return
            if message_type == "HEARTBEAT":
                if self._state["system_id"] is None:
                    self._state["system_id"] = system_id
                if system_id != self._state["system_id"]:
                    return
                if message.autopilot == mavutil.mavlink.MAV_AUTOPILOT_PX4:
                    autopilot = "PX4"
                elif message.autopilot == mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA:
                    autopilot = "ArduPilot"
                else:
                    autopilot = f"MAVLink autopilot {message.autopilot}"
                self._heartbeat_at = time.monotonic()
                self._state.update({
                    "autopilot": autopilot,
                    "armed": bool(message.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
                    "mode": mavutil.mode_string_v10(message),
                })
                return

            if system_id != self._state["system_id"]:
                return
            if message_type == "LOCAL_POSITION_NED":
                position = self._finite_vector((message.x, message.y, -message.z))
                velocity = self._finite_vector((message.vx, message.vy, -message.vz))
                if position is not None:
                    self._state["position"] = position
                    self._record_history("position", position)
                if velocity is not None:
                    self._state["velocity"] = velocity
                    self._record_history("velocity", velocity)
            elif message_type == "ATTITUDE":
                attitude = self._finite_vector((
                    math.degrees(message.roll),
                    math.degrees(message.pitch),
                    math.degrees(message.yaw),
                ))
                if attitude is not None:
                    self._state["attitude_deg"] = attitude
                    self._record_history("attitude_deg", attitude)
            elif message_type == "WIND_COV":
                wind = self._finite_vector((message.wind_x, message.wind_y, -message.wind_z))
                if wind is not None:
                    self._state["wind"] = wind
                    self._record_history("wind", wind)


def _vector(data, key, required=False):
    if key not in data:
        if required:
            raise ValueError(f"Flight log is missing required field '{key}'")
        return None
    value = np.asarray(data[key], dtype=np.float64)
    if value.ndim != 2 or value.shape[1] != 3:
        raise ValueError(f"'{key}' must have shape (samples, 3)")
    if not np.isfinite(value).all():
        raise ValueError(f"'{key}' contains non-finite values")
    return value


def _prepare_replay(time_values, raw):
    times = np.asarray(time_values, dtype=np.float64).reshape(-1)
    if len(times) < 2:
        raise ValueError("Flight log must contain at least two samples")
    if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
        raise ValueError("Time values must be finite and strictly increasing")

    vectors = {key: _vector(raw, key, required=key in ("pos", "vel"))
               for key in ("pos", "vel", "accel", "true_wind", "ekf_wind")}
    for key, values in vectors.items():
        if values is not None and len(values) != len(times):
            raise ValueError(f"'{key}' must have the same number of samples as time")

    stride = max(1, math.ceil(len(times) / MAX_REPLAY_POINTS))
    end = len(times) - 1
    indices = list(range(0, len(times), stride))
    if indices[-1] != end:
        indices.append(end)
    series = {"time": times[indices].tolist()}
    for key, values in vectors.items():
        if values is not None:
            series[key] = values[indices].tolist()
    result = {
        "format": raw.get("format", "flight log"),
        "sample_count": len(times),
        "displayed_samples": len(indices),
        "duration_s": float(times[-1] - times[0]),
        "series": series,
        "available": [key for key, values in vectors.items() if values is not None],
    }
    if "metadata" in raw:
        result["metadata"] = raw["metadata"]
    return result


def _load_npz(file_bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as compressed:
            uncompressed_size = sum(member.file_size for member in compressed.infolist())
            if uncompressed_size > MAX_NPZ_UNCOMPRESSED_BYTES:
                raise ValueError("NPZ expands beyond the 128 MB safety limit")
        with np.load(io.BytesIO(file_bytes), allow_pickle=False) as archive:
            keys = set(archive.files)
            time_key = next((name for name in ("t", "time", "time_s") if name in keys), None)
            if time_key is None:
                raise ValueError("NPZ is missing time array ('t', 'time', or 'time_s')")
            raw = {"format": "ArduPilot NPZ"}
            for dest, candidates in {
                "pos": ("pos", "position"),
                "vel": ("vel", "velocity"),
                "accel": ("accel", "accel_body", "acceleration"),
                "true_wind": ("true_wind", "wind"),
                "ekf_wind": ("ekf_wind",),
            }.items():
                source = next((name for name in candidates if name in keys), None)
                if source is not None:
                    raw[dest] = archive[source]
            return _prepare_replay(archive[time_key], raw)
    except (OSError, EOFError, ValueError, zipfile.BadZipFile) as exc:
        raise ValueError(f"Could not read NPZ flight log: {exc}") from exc


def _load_tlog(file_bytes):
    log_path = None
    connection = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".tlog", delete=False) as log_file:
            log_path = Path(log_file.name)
            log_file.write(file_bytes)
        connection = mavutil.mavlink_connection(
            str(log_path),
            robust_parsing=True,
        )
        times = []
        positions = []
        velocities = []
        source_system = None
        previous_time_ms = None
        elapsed = 0.0
        origin_lat = None
        origin_lon = None
        earth_radius = 6_378_137.0

        while True:
            message = connection.recv_match(blocking=False)
            if message is None:
                break
            if message.get_type() != "GLOBAL_POSITION_INT":
                continue
            message_system = message.get_srcSystem()
            if source_system is None:
                source_system = message_system
            if message_system != source_system:
                continue

            time_ms = int(message.time_boot_ms) & 0xFFFFFFFF
            if previous_time_ms is not None:
                delta_ms = (time_ms - previous_time_ms) & 0xFFFFFFFF
                if delta_ms >= 0x80000000:
                    raise ValueError("TLOG contains a vehicle clock reset; upload one continuous flight")
                if delta_ms == 0:
                    continue
                elapsed += delta_ms / 1000.0
            previous_time_ms = time_ms

            latitude = float(message.lat) * 1e-7
            longitude = float(message.lon) * 1e-7
            if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
                raise ValueError("TLOG contains invalid GPS coordinates")
            if origin_lat is None:
                origin_lat = math.radians(latitude)
                origin_lon = longitude

            north = earth_radius * math.radians(latitude) - earth_radius * origin_lat
            longitude_delta = (longitude - origin_lon + 180.0) % 360.0 - 180.0
            east = earth_radius * math.cos(origin_lat) * math.radians(longitude_delta)
            times.append(elapsed)
            positions.append([north, east, float(message.relative_alt) / 1000.0])
            velocities.append([
                float(message.vx) / 100.0,
                float(message.vy) / 100.0,
                -float(message.vz) / 100.0,
            ])

        if not positions:
            raise ValueError("TLOG contains no GLOBAL_POSITION_INT telemetry")
        raw = {
            "format": "Mission Planner TLOG",
            "pos": np.asarray(positions, dtype=np.float64),
            "vel": np.asarray(velocities, dtype=np.float64),
            "metadata": {
                "Frame": "Local north/east/up",
                "Source system": str(source_system),
                "Position origin": "First GPS sample; altitude relative to home",
            },
        }
        return _prepare_replay(times, raw)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Could not read Mission Planner TLOG: {exc}") from exc
    finally:
        if connection is not None:
            connection.close()
        if log_path is not None:
            log_path.unlink(missing_ok=True)


def _load_ulg(file_bytes):
    log_stream = io.BytesIO(file_bytes)
    try:
        ulog = ULog(
            log_stream,
            message_name_filter_list=["vehicle_local_position", "estimator_wind"],
        )
        try:
            position_data = ulog.get_dataset("vehicle_local_position").data
        except (IndexError, KeyError, ValueError) as exc:
            raise ValueError("ULog contains no vehicle_local_position topic") from exc

        required_fields = ("timestamp", "x", "y", "z", "vx", "vy", "vz")
        missing_fields = [field for field in required_fields if field not in position_data]
        if missing_fields:
            raise ValueError(
                "vehicle_local_position is missing required fields: "
                + ", ".join(missing_fields)
            )
        absolute_times = np.asarray(position_data["timestamp"], dtype=np.float64) / 1_000_000.0
        if not len(absolute_times):
            raise ValueError("vehicle_local_position contains no samples")
        time_origin = absolute_times[0]
        times = absolute_times - time_origin
        raw = {
            "format": "PX4 ULog",
            "pos": np.column_stack((
                position_data["x"],
                position_data["y"],
                -np.asarray(position_data["z"]),
            )),
            "vel": np.column_stack((
                position_data["vx"],
                position_data["vy"],
                -np.asarray(position_data["vz"]),
            )),
            "metadata": {
                "Frame": "Local north/east/up (converted from NED)",
                "Position origin": "PX4 local position origin",
            },
        }
        acceleration_fields = ("ax", "ay", "az")
        if all(field in position_data for field in acceleration_fields):
            raw["accel"] = np.column_stack((
                position_data["ax"],
                position_data["ay"],
                -np.asarray(position_data["az"]),
            ))

        try:
            wind_data = ulog.get_dataset("estimator_wind").data
        except (IndexError, KeyError, ValueError):
            wind_data = None
        wind_fields = ("timestamp", "windspeed_north", "windspeed_east")
        if wind_data is not None and all(field in wind_data for field in wind_fields):
            wind_times = (
                np.asarray(wind_data["timestamp"], dtype=np.float64) / 1_000_000.0
                - time_origin
            )
            if (
                len(wind_times) >= 2
                and np.isfinite(wind_times).all()
                and np.all(np.diff(wind_times) > 0)
                and wind_times[0] <= times[0]
                and wind_times[-1] >= times[-1]
            ):
                north = np.interp(times, wind_times, wind_data["windspeed_north"])
                east = np.interp(times, wind_times, wind_data["windspeed_east"])
                raw["ekf_wind"] = np.column_stack((north, east, np.zeros(len(times))))
                raw["metadata"]["Wind estimate"] = (
                    "PX4 horizontal estimate; vertical wind is not reported and shown as 0"
                )
        if "ekf_wind" not in raw:
            raw["metadata"]["Wind estimate"] = "Not available for the full position-log time range"
        return _prepare_replay(times, raw)
    except (OSError, RuntimeError, ValueError, EOFError, ULogException) as exc:
        raise ValueError(f"Could not read PX4 ULog: {exc}") from exc
    finally:
        log_stream.close()


def _csv_component(headers, candidates):
    for name in candidates:
        if name in headers:
            return name
    return None


def _load_csv(file_bytes, selected_episode=None):
    try:
        text = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row")
    headers = {name.strip().lower(): name for name in reader.fieldnames if name}
    time_key = _csv_component(headers, ("t", "time", "time_s", "timestamp_s"))
    if time_key is None:
        raise ValueError("CSV needs a time column: t, time, time_s, or timestamp_s")
    episode_key = _csv_component(headers, ("episode", "episode_id"))
    if selected_episode is not None and episode_key is None:
        raise ValueError("This CSV has no episode column to select")

    columns = {
        "pos": (("pos_x", "position_x", "x"), ("pos_y", "position_y", "y"), ("pos_z", "position_z", "z")),
        "vel": (("vel_x", "velocity_x", "vx"), ("vel_y", "velocity_y", "vy"), ("vel_z", "velocity_z", "vz")),
        "accel": (("accel_x", "acceleration_x", "ax"), ("accel_y", "acceleration_y", "ay"), ("accel_z", "acceleration_z", "az")),
        "true_wind": (("true_wind_x", "wind_x"), ("true_wind_y", "wind_y"), ("true_wind_z", "wind_z")),
        "ekf_wind": (("ekf_wind_x",), ("ekf_wind_y",), ("ekf_wind_z",)),
    }
    selected = {}
    for key, axes in columns.items():
        matches = [_csv_component(headers, names) for names in axes]
        if key in ("pos", "vel") and not all(matches):
            raise ValueError(f"CSV needs {key} x/y/z columns")
        if any(matches) and not all(matches):
            raise ValueError(f"CSV {key} columns must include all x/y/z components")
        if all(matches):
            selected[key] = matches

    episodes = {}
    for row_number, row in enumerate(reader, start=2):
        if episode_key:
            episode = row[episode_key].strip() if row[episode_key] else ""
            if not episode:
                raise ValueError(f"CSV has an empty episode value at row {row_number}")
        else:
            episode = "Flight 1"
        episodes.setdefault(episode, []).append((row_number, row))

    episode_ids = list(episodes)
    if not episode_ids:
        raise ValueError("CSV must contain at least two flight samples")
    if selected_episode is None and len(episode_ids) > 1:
        return {
            "format": "Quadrotor CSV",
            "episode_options": episode_ids,
            "total_samples": sum(len(rows) for rows in episodes.values()),
        }
    if selected_episode is not None and selected_episode not in episodes:
        raise ValueError("Selected episode does not exist in this CSV")
    selected_id = selected_episode or episode_ids[0]

    times = []
    values = {key: [] for key in selected}
    try:
        for row_number, row in episodes[selected_id]:
            times.append(float(row[time_key]))
            for key, names in selected.items():
                values[key].append([float(row[name]) for name in names])
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError(f"CSV contains an invalid numeric value at row {row_number}") from exc
    raw = {"format": "Quadrotor CSV"}
    raw.update({key: np.asarray(value, dtype=np.float64) for key, value in values.items()})
    result = _prepare_replay(times, raw)
    if episode_key:
        result["episode"] = selected_id
    return result


app = Flask(__name__, static_folder=str(STATIC))
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
demo = FlightDemo()
px4_telemetry = LiveMavlinkTelemetry()


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit"}), 413


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/state")
def state():
    return jsonify(demo.snapshot())


@app.post("/api/control")
def control():
    controls = request.get_json(silent=True)
    try:
        demo.set_controls(controls)
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True})


@app.get("/api/px4/state")
def px4_state():
    return jsonify(px4_telemetry.snapshot())


@app.post("/api/px4/connect")
def px4_connect():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"port", "host"} or "port" not in payload:
        return jsonify({"error": "Request body must contain an integer 'port' and optional IP 'host'"}), 400
    try:
        state = px4_telemetry.start(payload["port"], payload.get("host", "127.0.0.1"))
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(state)


@app.post("/api/px4/disconnect")
def px4_disconnect():
    return jsonify(px4_telemetry.stop())


@app.post("/api/replay/upload")
def upload_replay():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Choose a PX4 ULog, NPZ, CSV, or Mission Planner TLOG file"}), 400
    extension = Path(uploaded.filename).suffix.lower()
    content = uploaded.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        return jsonify({"error": f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit"}), 413
    try:
        if extension == ".npz":
            result = _load_npz(content)
        elif extension == ".csv":
            result = _load_csv(content, request.form.get("episode"))
        elif extension == ".tlog":
            result = _load_tlog(content)
        elif extension == ".ulg":
            result = _load_ulg(content)
        else:
            raise ValueError("Unsupported file type. Upload an .ulg, .npz, .csv, or .tlog file")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5000, help="Local web-server port (default: 5000)")
    args = parser.parse_args()
    app.run(host="127.0.0.1", port=args.port, threaded=True)
