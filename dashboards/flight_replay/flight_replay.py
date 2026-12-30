"""flight_replay.py â€” Flight-log parsers + /api/replay/upload route."""
import csv
import io
import math
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from flask import Blueprint, jsonify, request
from pymavlink import mavutil
from pyulog import ULog
from pyulog.exceptions import ULogException

MAX_UPLOAD_BYTES           = 100 * 1024 * 1024   # 100 MB
MAX_NPZ_UNCOMPRESSED_BYTES= 128 * 1024 * 1024
MAX_REPLAY_POINTS         = 1200


# â”€â”€ Shared helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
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
    stride  = max(1, math.ceil(len(times) / MAX_REPLAY_POINTS))
    end     = len(times) - 1
    indices = list(range(0, len(times), stride))
    if indices[-1] != end:
        indices.append(end)
    series = {"time": times[indices].tolist()}
    for key, values in vectors.items():
        if values is not None:
            series[key] = values[indices].tolist()
    result = {
        "format":           raw.get("format", "flight log"),
        "sample_count":     len(times),
        "displayed_samples":len(indices),
        "duration_s":       float(times[-1] - times[0]),
        "series":           series,
        "available":        [k for k, v in vectors.items() if v is not None],
    }
    if "metadata" in raw:
        result["metadata"] = raw["metadata"]
    return result


# â”€â”€ Format parsers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def _load_npz(file_bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            if sum(m.file_size for m in zf.infolist()) > MAX_NPZ_UNCOMPRESSED_BYTES:
                raise ValueError("NPZ expands beyond the 128 MB safety limit")
        with np.load(io.BytesIO(file_bytes), allow_pickle=False) as archive:
            keys     = set(archive.files)
            time_key = next((n for n in ("t", "time", "time_s") if n in keys), None)
            if time_key is None:
                raise ValueError("NPZ is missing time array ('t', 'time', or 'time_s')")
            raw = {"format": "ArduPilot NPZ"}
            for dest, candidates in {
                "pos":       ("pos",       "position"),
                "vel":       ("vel",       "velocity"),
                "accel":     ("accel",     "accel_body", "acceleration"),
                "true_wind": ("true_wind", "wind"),
                "ekf_wind":  ("ekf_wind",),
            }.items():
                src = next((n for n in candidates if n in keys), None)
                if src is not None:
                    raw[dest] = archive[src]
            return _prepare_replay(archive[time_key], raw)
    except (OSError, EOFError, ValueError, zipfile.BadZipFile) as exc:
        raise ValueError(f"Could not read NPZ flight log: {exc}") from exc


def _load_tlog(file_bytes):
    log_path   = None
    connection = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".tlog", delete=False) as lf:
            log_path = Path(lf.name)
            lf.write(file_bytes)
        connection = mavutil.mavlink_connection(str(log_path), robust_parsing=True)
        times, positions, velocities = [], [], []
        source_system = None
        previous_time_ms = None
        elapsed = 0.0
        origin_lat = origin_lon = None
        earth_radius = 6_378_137.0

        while True:
            message = connection.recv_match(blocking=False)
            if message is None:
                break
            if message.get_type() != "GLOBAL_POSITION_INT":
                continue
            msg_sys = message.get_srcSystem()
            if source_system is None:
                source_system = msg_sys
            if msg_sys != source_system:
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
            lat = float(message.lat) * 1e-7
            lon = float(message.lon) * 1e-7
            if not -90.0 <= lat <= 90.0 or not -180.0 <= lon <= 180.0:
                raise ValueError("TLOG contains invalid GPS coordinates")
            if origin_lat is None:
                origin_lat = math.radians(lat)
                origin_lon = lon
            north  = earth_radius * math.radians(lat) - earth_radius * origin_lat
            lon_d  = (lon - origin_lon + 180.0) % 360.0 - 180.0
            east   = earth_radius * math.cos(origin_lat) * math.radians(lon_d)
            times.append(elapsed)
            positions.append([north, east, float(message.relative_alt) / 1000.0])
            velocities.append([float(message.vx)/100, float(message.vy)/100, -float(message.vz)/100])

        if not positions:
            raise ValueError("TLOG contains no GLOBAL_POSITION_INT telemetry")
        raw = {
            "format": "Mission Planner TLOG",
            "pos":    np.asarray(positions,  dtype=np.float64),
            "vel":    np.asarray(velocities, dtype=np.float64),
            "metadata": {
                "Frame":           "Local north/east/up",
                "Source system":   str(source_system),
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
        ulog = ULog(log_stream,
                    message_name_filter_list=["vehicle_local_position", "estimator_wind"])
        try:
            pos_data = ulog.get_dataset("vehicle_local_position").data
        except (IndexError, KeyError, ValueError) as exc:
            raise ValueError("ULog contains no vehicle_local_position topic") from exc
        required = ("timestamp", "x", "y", "z", "vx", "vy", "vz")
        missing  = [f for f in required if f not in pos_data]
        if missing:
            raise ValueError("vehicle_local_position is missing required fields: " + ", ".join(missing))
        abs_times  = np.asarray(pos_data["timestamp"], dtype=np.float64) / 1_000_000.0
        if not len(abs_times):
            raise ValueError("vehicle_local_position contains no samples")
        times = abs_times - abs_times[0]
        raw = {
            "format": "PX4 ULog",
            "pos": np.column_stack((pos_data["x"], pos_data["y"], -np.asarray(pos_data["z"]))),
            "vel": np.column_stack((pos_data["vx"], pos_data["vy"], -np.asarray(pos_data["vz"]))),
            "metadata": {
                "Frame":            "Local north/east/up (converted from NED)",
                "Position origin":  "PX4 local position origin",
            },
        }
        if all(f in pos_data for f in ("ax", "ay", "az")):
            raw["accel"] = np.column_stack((pos_data["ax"], pos_data["ay"], -np.asarray(pos_data["az"])))
        try:
            wind_data = ulog.get_dataset("estimator_wind").data
        except (IndexError, KeyError, ValueError):
            wind_data = None
        if wind_data is not None and all(f in wind_data for f in ("timestamp","windspeed_north","windspeed_east")):
            wt = np.asarray(wind_data["timestamp"], dtype=np.float64) / 1_000_000.0 - abs_times[0]
            if (len(wt) >= 2 and np.isfinite(wt).all() and np.all(np.diff(wt) > 0)
                    and wt[0] <= times[0] and wt[-1] >= times[-1]):
                north = np.interp(times, wt, wind_data["windspeed_north"])
                east  = np.interp(times, wt, wind_data["windspeed_east"])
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
    headers   = {n.strip().lower(): n for n in reader.fieldnames if n}
    time_key  = _csv_component(headers, ("t", "time", "time_s", "timestamp_s"))
    if time_key is None:
        raise ValueError("CSV needs a time column: t, time, time_s, or timestamp_s")
    episode_key = _csv_component(headers, ("episode", "episode_id"))
    if selected_episode is not None and episode_key is None:
        raise ValueError("This CSV has no episode column to select")
    columns = {
        "pos":       (("pos_x","position_x","x"),   ("pos_y","position_y","y"),   ("pos_z","position_z","z")),
        "vel":       (("vel_x","velocity_x","vx"),   ("vel_y","velocity_y","vy"),   ("vel_z","velocity_z","vz")),
        "accel":     (("accel_x","acceleration_x","ax"), ("accel_y","acceleration_y","ay"), ("accel_z","acceleration_z","az")),
        "true_wind": (("true_wind_x","wind_x"),      ("true_wind_y","wind_y"),      ("true_wind_z","wind_z")),
        "ekf_wind":  (("ekf_wind_x",),               ("ekf_wind_y",),               ("ekf_wind_z",)),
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
            "format":        "Quadrotor CSV",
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


# â”€â”€ Blueprint â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
replay_bp = Blueprint("flight_replay", __name__)


@replay_bp.post("/api/replay/upload")
def upload_replay():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Choose a PX4 ULog, NPZ, CSV, or Mission Planner TLOG file"}), 400
    extension = Path(uploaded.filename).suffix.lower()
    content   = uploaded.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        return jsonify({"error": f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024*1024)} MB limit"}), 413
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
