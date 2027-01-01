"""px4_telemetry.py â€” LiveMavlinkTelemetry + /api/px4/* routes."""
import ipaddress
import math
import threading
import time

from flask import Blueprint, jsonify, request
from pymavlink import mavutil

PX4_HISTORY_LIMIT = 600


class LiveMavlinkTelemetry:
    HEARTBEAT_TIMEOUT = 3.0
    
    # PX4 flight mode mapping (custom_mode field)
    PX4_CUSTOM_MAIN_MODE_MANUAL = 1
    PX4_CUSTOM_MAIN_MODE_ALTCTL = 2
    PX4_CUSTOM_MAIN_MODE_POSCTL = 3
    PX4_CUSTOM_MAIN_MODE_AUTO = 4
    PX4_CUSTOM_MAIN_MODE_ACRO = 5
    PX4_CUSTOM_MAIN_MODE_OFFBOARD = 6
    PX4_CUSTOM_MAIN_MODE_STABILIZED = 7
    PX4_CUSTOM_MAIN_MODE_RATTITUDE = 8
    
    PX4_CUSTOM_SUB_MODE_AUTO_READY = 1
    PX4_CUSTOM_SUB_MODE_AUTO_TAKEOFF = 2
    PX4_CUSTOM_SUB_MODE_AUTO_LOITER = 3
    PX4_CUSTOM_SUB_MODE_AUTO_MISSION = 4
    PX4_CUSTOM_SUB_MODE_AUTO_RTL = 5
    PX4_CUSTOM_SUB_MODE_AUTO_LAND = 6
    
    @staticmethod
    def _decode_px4_mode(custom_mode):
        """Decode PX4 custom_mode to human-readable flight mode."""
        main_mode = (custom_mode >> 16) & 0xFF
        sub_mode = (custom_mode >> 24) & 0xFF
        
        mode_map = {
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_MANUAL: "Manual",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_ALTCTL: "Altitude",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_POSCTL: "Position",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_ACRO: "Acro",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_OFFBOARD: "Offboard",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_STABILIZED: "Stabilized",
            LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_RATTITUDE: "Rattitude",
        }
        
        if main_mode == LiveMavlinkTelemetry.PX4_CUSTOM_MAIN_MODE_AUTO:
            auto_sub_modes = {
                0: "Auto: Ready",  # Default when sub_mode is 0
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_READY: "Auto: Ready",
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_TAKEOFF: "Auto: Takeoff",
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_LOITER: "Auto: Hold",
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_MISSION: "Auto: Mission",
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_RTL: "Auto: RTL",
                LiveMavlinkTelemetry.PX4_CUSTOM_SUB_MODE_AUTO_LAND: "Auto: Land",
            }
            return auto_sub_modes.get(sub_mode, f"Auto: {sub_mode}")
        
        return mode_map.get(main_mode, f"Unknown ({main_mode})")

    def __init__(self):
        self.lock               = threading.RLock()
        self._generation        = 0
        self._thread            = None
        self._stop_event        = None
        self._heartbeat_at      = None
        self._history_started_at= None
        self._state             = self._empty_state()

    @staticmethod
    def _empty_state():
        return {
            "listening":    False,
            "status":       "Disconnected",
            "error":        None,
            "host":         None,
            "port":         None,
            "autopilot":    None,
            "system_id":    None,
            "armed":        None,
            "mode":         None,
            "position":     None,
            "velocity":     None,
            "attitude_deg": None,
            "wind":         None,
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
            connection = mavutil.mavlink_connection(f"udpin:{host}:{port}", robust_parsing=True)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Could not listen on {host}:{port}: {exc}") from exc

        with self.lock:
            self._generation += 1
            generation   = self._generation
            stop_event   = threading.Event()
            self._stop_event           = stop_event
            self._heartbeat_at         = None
            self._history_started_at   = time.monotonic()
            self._state = self._empty_state()
            self._state.update({
                "listening": True,
                "status":    "Listening; waiting for PX4 heartbeat",
                "host":      host,
                "port":      port,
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
            thread     = self._thread
            stop_event = self._stop_event
            if stop_event is not None:
                stop_event.set()
            self._thread             = None
            self._stop_event         = None
            self._heartbeat_at       = None
            self._history_started_at = None
            self._state              = self._empty_state()
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        return self.snapshot()

    def snapshot(self):
        with self.lock:
            state = dict(self._state)
            state["history"] = {
                name: {
                    "time":   list(ch["time"]),
                    "values": [list(v) for v in ch["values"]],
                }
                for name, ch in self._state["history"].items()
            }
            heartbeat_age = (
                time.monotonic() - self._heartbeat_at
                if self._heartbeat_at is not None else None
            )
            state["connected"] = heartbeat_age is not None and heartbeat_age <= self.HEARTBEAT_TIMEOUT
            if state["connected"]:
                state["status"]          = f"Connected Â· {state['autopilot'] or 'MAVLink autopilot'}"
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
                        "status":    "MAVLink receiver error",
                        "error":     str(exc),
                    })
        finally:
            connection.close()

    @staticmethod
    def _finite_vector(values):
        vector = [float(v) for v in values]
        if len(vector) != 3 or not all(math.isfinite(v) for v in vector):
            return None
        return vector

    def _record_history(self, name, values):
        if self._history_started_at is None:
            return
        ch = self._state["history"][name]
        ch["time"].append(round(time.monotonic() - self._history_started_at, 3))
        ch["values"].append(values)
        del ch["time"][:-PX4_HISTORY_LIMIT]
        del ch["values"][:-PX4_HISTORY_LIMIT]

    def _handle_message(self, message, generation):
        msg_type  = message.get_type()
        system_id = message.get_srcSystem()
        with self.lock:
            if generation != self._generation:
                return
            if msg_type == "HEARTBEAT":
                if self._state["system_id"] is None:
                    self._state["system_id"] = system_id
                if system_id != self._state["system_id"]:
                    return
                if message.autopilot == mavutil.mavlink.MAV_AUTOPILOT_PX4:
                    autopilot = "PX4"
                    # Decode PX4-specific flight mode
                    flight_mode = self._decode_px4_mode(message.custom_mode)
                elif message.autopilot == mavutil.mavlink.MAV_AUTOPILOT_ARDUPILOTMEGA:
                    autopilot = "ArduPilot"
                    flight_mode = mavutil.mode_string_v10(message)
                else:
                    autopilot = f"MAVLink autopilot {message.autopilot}"
                    flight_mode = mavutil.mode_string_v10(message)
                self._heartbeat_at = time.monotonic()
                self._state.update({
                    "autopilot": autopilot,
                    "armed":     bool(message.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
                    "mode":      flight_mode,
                })
                return
            if system_id != self._state["system_id"]:
                return
            if msg_type == "LOCAL_POSITION_NED":
                pos = self._finite_vector((message.x,  message.y,  -message.z))
                vel = self._finite_vector((message.vx, message.vy, -message.vz))
                if pos is not None:
                    self._state["position"] = pos; self._record_history("position", pos)
                if vel is not None:
                    self._state["velocity"] = vel; self._record_history("velocity", vel)
            elif msg_type == "ATTITUDE":
                att = self._finite_vector((
                    math.degrees(message.roll),
                    math.degrees(message.pitch),
                    math.degrees(message.yaw),
                ))
                if att is not None:
                    self._state["attitude_deg"] = att; self._record_history("attitude_deg", att)
            elif msg_type == "WIND_COV":
                wind = self._finite_vector((message.wind_x, message.wind_y, -message.wind_z))
                if wind is not None:
                    self._state["wind"] = wind; self._record_history("wind", wind)


# â”€â”€ Blueprint â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
px4_bp      = Blueprint("px4_telemetry", __name__)
_telemetry  = LiveMavlinkTelemetry()


@px4_bp.get("/api/px4/state")
def px4_state():
    return jsonify(_telemetry.snapshot())


@px4_bp.post("/api/px4/connect")
def px4_connect():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"port", "host"} or "port" not in payload:
        return jsonify({"error": "Request body must contain an integer 'port' and optional IP 'host'"}), 400
    try:
        state = _telemetry.start(payload["port"], payload.get("host", "127.0.0.1"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(state)


@px4_bp.post("/api/px4/disconnect")
def px4_disconnect():
    return jsonify(_telemetry.stop())
