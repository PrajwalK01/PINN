import csv
import io
import socket
import struct
import time
import unittest
from unittest.mock import patch

import numpy as np
from pymavlink.dialects.v20 import common as mavlink2

import dashboard


def _make_tlog(samples):
    encoder = mavlink2.MAVLink(None, srcSystem=1)
    records = []
    for index, (time_ms, latitude, longitude) in enumerate(samples):
        message = encoder.global_position_int_encode(
            time_ms,
            latitude,
            longitude,
            150000,
            50000,
            100,
            -200,
            300,
            0,
        )
        records.append(
            struct.pack(">Q", (1_700_000_000 + index) * 1_000_000)
            + message.pack(encoder)
        )
    return b"".join(records)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        dashboard.demo.reset()
        dashboard.px4_telemetry.stop()
        self.client = dashboard.app.test_client()

    def test_page_and_static_assets_are_served(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Live flight overview", page.data)
        self.assertIn(b"wind-tunnel-scene", page.data)
        self.assertIn(b"drag-response-chart", page.data)
        self.assertIn(b"px4-view", page.data)
        self.assertIn(b"px4-udp-host", page.data)
        self.assertIn(b"replay-scene", page.data)
        self.assertIn(b"drone-mass", page.data)
        self.assertIn(b"attitude-chart", page.data)
        self.assertIn(b"px4-flight-scene", page.data)
        self.assertIn(b"px4-camera-reset", page.data)
        self.assertIn(b".ulg", page.data)
        css = self.client.get("/static/css/app.css")
        js = self.client.get("/static/js/app.js")
        wind_js = self.client.get("/static/js/wind3d.js")
        self.assertEqual(css.status_code, 200)
        self.assertEqual(js.status_code, 200)
        self.assertEqual(wind_js.status_code, 200)
        self.assertIn(b"FlightLabWind3D", wind_js.data)
        self.assertIn(b"wind-camera-reset", page.data)
        page.close()
        css.close()
        js.close()
        wind_js.close()

    def test_simulation_state_and_controls(self):
        state = self.client.get("/api/state").get_json()
        self.assertEqual(state["status"], "flying")
        self.assertEqual(len(state["position"]), 3)
        self.assertEqual(len(state["accels"]), 1)
        self.assertEqual(len(state["attitudes"]), 1)
        self.assertAlmostEqual(
            state["metrics"]["drag_acceleration"],
            0.5 * state["metrics"]["relative_air_speed"],
        )
        for drag, relative_velocity in zip(state["drag_acceleration"], state["relative_air_velocity"]):
            self.assertAlmostEqual(drag, -0.5 * relative_velocity)

        response = self.client.post("/api/control", json={"comp": True, "gust": True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.client.get("/api/state").get_json()["compensation_enabled"])
        response = self.client.post("/api/control", json={"mass_kg": 2.0})
        self.assertEqual(response.status_code, 200)
        state = self.client.get("/api/state").get_json()
        self.assertEqual(state["mass_kg"], 2.0)
        self.assertAlmostEqual(state["drag_coefficient"], 0.375)
        invalid = self.client.post("/api/control", json={"wind_speed": 5})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("0 to 4", invalid.get_json()["error"])
        invalid = self.client.post("/api/control", json={"unknown": True})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("Unknown control", invalid.get_json()["error"])
        invalid = self.client.post("/api/control", json={"reset": "yes"})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("reset must be a boolean", invalid.get_json()["error"])

    def test_mass_changes_drag_and_thrust_limits_in_demo_model(self):
        baseline = dashboard.FlightDemo()
        heavy = dashboard.FlightDemo()
        heavy.set_controls({"mass_kg": 3.0})

        baseline_state = baseline.snapshot()
        heavy_state = heavy.snapshot()

        self.assertEqual(baseline_state["mass_kg"], 1.5)
        self.assertEqual(heavy_state["mass_kg"], 3.0)
        self.assertAlmostEqual(baseline_state["drag_coefficient"], 0.5)
        self.assertAlmostEqual(heavy_state["drag_coefficient"], 0.25)
        self.assertAlmostEqual(
            baseline_state["max_thrust_acceleration"],
            2.5 * dashboard.GRAVITY,
        )
        self.assertAlmostEqual(
            heavy_state["max_thrust_acceleration"],
            1.25 * dashboard.GRAVITY,
        )
        self.assertLess(heavy_state["position"][2], baseline_state["position"][2])
        for _ in range(5):
            baseline_state = baseline.snapshot()
        self.assertNotEqual(baseline_state["attitude_deg"], [0.0, 0.0, 0.0])
        self.assertEqual(len(baseline_state["attitudes"]), 6)

    def test_mass_control_rejects_out_of_range_and_non_numeric_values(self):
        for value in (0.4, 3.1, True, float("nan"), "heavy"):
            with self.subTest(value=value):
                response = self.client.post("/api/control", json={"mass_kg": value})
                self.assertEqual(response.status_code, 400)
                self.assertIn("mass_kg", response.get_json()["error"])

    def test_simulated_wind_stays_on_fixed_axis_and_gust_only_changes_speed(self):
        demo = dashboard.FlightDemo()
        demo.set_controls({"wind_speed": 2.0})

        for _ in range(8):
            state = demo.snapshot()
            np.testing.assert_allclose(state["wt"][-1], [2.0, 0.0, 0.0])

        demo.set_controls({"gust": True})
        for _ in range(20):
            state = demo.snapshot()

        wind_history = np.asarray(state["wt"])
        self.assertTrue(np.any(wind_history[:, 0] > 2.0))
        np.testing.assert_allclose(wind_history[:, 1:], 0.0)
        np.testing.assert_allclose(wind_history[-1], [2.0, 0.0, 0.0])

    def test_waypoint_advances_when_steady_wind_causes_expected_tracking_offset(self):
        demo = dashboard.FlightDemo()
        demo.set_controls({"wind_speed": 4.0})

        for _ in range(100):
            demo.advance()
            if demo.waypoint_index != 0:
                break

        self.assertEqual(demo.waypoint_index, 1)
        self.assertGreater(float(np.ptp(np.asarray(demo.path)[:, 0])), 0.5)

    def test_csv_upload_returns_replay_series(self):
        content = (
            "time_s,pos_x,pos_y,pos_z,vel_x,vel_y,vel_z,accel_x,accel_y,accel_z,"
            "true_wind_x,true_wind_y,true_wind_z\n"
            "0,0,1,2,1,0,0,0,0,9.8,2,0,0\n"
            "0.1,0.1,1,2.1,1,0,1,0,0,9.7,2.1,0,0\n"
        )
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(content.encode()), "flight.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        payload = response.get_json()
        self.assertEqual(payload["sample_count"], 2)
        self.assertEqual(payload["available"], ["pos", "vel", "accel", "true_wind"])
        self.assertEqual(payload["series"]["pos"][1], [0.1, 1.0, 2.1])

    def test_npz_upload_accepts_collector_fields(self):
        archive = io.BytesIO()
        np.savez(
            archive,
            t=np.array([0.0, 0.1]),
            pos=np.zeros((2, 3)),
            vel=np.ones((2, 3)),
            accel_body=np.zeros((2, 3)),
            true_wind=np.ones((2, 3)),
            ekf_wind=np.full((2, 3), 0.5),
        )
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(archive.getvalue()), "flight.npz")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["format"], "ArduPilot NPZ")
        self.assertIn("ekf_wind", response.get_json()["available"])

    def test_mission_planner_tlog_upload_converts_ned_to_local_neu(self):
        content = _make_tlog([
            (1000, 377749000, -1224194000),
            (1200, 377749010, -1224193980),
        ])
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(content), "flight.tlog")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        payload = response.get_json()
        self.assertEqual(payload["format"], "Mission Planner TLOG")
        self.assertEqual(payload["series"]["pos"][0], [0.0, 0.0, 50.0])
        self.assertAlmostEqual(payload["series"]["pos"][1][0], 0.1113, places=3)
        self.assertAlmostEqual(payload["series"]["pos"][1][1], 0.1760, places=3)
        self.assertEqual(payload["series"]["vel"][0], [1.0, -2.0, -3.0])
        self.assertEqual(payload["metadata"]["Frame"], "Local north/east/up")
        self.assertEqual(payload["available"], ["pos", "vel"])

    def test_mission_planner_tlog_rejects_vehicle_clock_reset(self):
        content = _make_tlog([
            (2000, 377749000, -1224194000),
            (1000, 377749010, -1224193980),
        ])
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(content), "reset.tlog")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("clock reset", response.get_json()["error"])

    def test_mission_planner_tlog_requires_position_telemetry(self):
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(b"not a tlog"), "empty.tlog")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("GLOBAL_POSITION_INT", response.get_json()["error"])

    def test_px4_ulg_replay_converts_ned_and_aligns_estimator_wind(self):
        datasets = {
            "vehicle_local_position": {
                "timestamp": np.array([1_000_000, 1_100_000, 1_200_000]),
                "x": np.array([1.0, 2.0, 3.0]),
                "y": np.array([2.0, 3.0, 4.0]),
                "z": np.array([-3.0, -2.0, -1.0]),
                "vx": np.array([4.0, 5.0, 6.0]),
                "vy": np.array([5.0, 6.0, 7.0]),
                "vz": np.array([-6.0, -5.0, -4.0]),
                "ax": np.array([0.1, 0.2, 0.3]),
                "ay": np.array([0.2, 0.3, 0.4]),
                "az": np.array([-0.3, -0.4, -0.5]),
            },
            "estimator_wind": {
                "timestamp": np.array([900_000, 1_100_000, 1_300_000]),
                "windspeed_north": np.array([0.0, 1.0, 2.0]),
                "windspeed_east": np.array([2.0, 0.0, -2.0]),
            },
        }

        class FakeDataset:
            def __init__(self, data):
                self.data = data

        class FakeULog:
            def __init__(self, _path, message_name_filter_list=None):
                self.datasets = datasets

            def get_dataset(self, name):
                if name not in self.datasets:
                    raise KeyError(name)
                return FakeDataset(self.datasets[name])

        with patch.object(dashboard, "ULog", FakeULog):
            response = self.client.post(
                "/api/replay/upload",
                data={"file": (io.BytesIO(b"fixture"), "flight.ulg")},
                content_type="multipart/form-data",
            )
        self.assertEqual(response.status_code, 200, response.get_json())
        payload = response.get_json()

        self.assertEqual(payload["format"], "PX4 ULog")
        for actual, expected in zip(payload["series"]["time"], (0.0, 0.1, 0.2)):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(payload["series"]["pos"][0], [1.0, 2.0, 3.0])
        self.assertEqual(payload["series"]["vel"][0], [4.0, 5.0, 6.0])
        self.assertEqual(payload["series"]["accel"][0], [0.1, 0.2, 0.3])
        for actual, expected in zip(payload["series"]["ekf_wind"][0], (0.5, 1.0, 0.0)):
            self.assertAlmostEqual(actual, expected)
        self.assertIn("vertical wind is not reported", payload["metadata"]["Wind estimate"])

    def test_px4_ulg_requires_local_position_topic(self):
        class FakeULog:
            def __init__(self, _path, message_name_filter_list=None):
                pass

            def get_dataset(self, _name):
                raise KeyError("topic not found")

        with patch.object(dashboard, "ULog", FakeULog):
            with self.assertRaisesRegex(ValueError, "vehicle_local_position"):
                dashboard._load_ulg(b"fixture")

    def test_px4_ulg_without_wind_keeps_position_and_velocity(self):
        position_data = {
            "timestamp": np.array([1_000_000, 1_100_000]),
            "x": np.array([0.0, 1.0]),
            "y": np.array([0.0, 1.0]),
            "z": np.array([0.0, -1.0]),
            "vx": np.array([0.0, 1.0]),
            "vy": np.array([0.0, 1.0]),
            "vz": np.array([0.0, -1.0]),
        }

        class FakeDataset:
            data = position_data

        class FakeULog:
            def __init__(self, _file, message_name_filter_list=None):
                pass

            def get_dataset(self, name):
                if name == "vehicle_local_position":
                    return FakeDataset()
                raise IndexError(name)

        with patch.object(dashboard, "ULog", FakeULog):
            payload = dashboard._load_ulg(b"fixture")

        self.assertEqual(payload["available"], ["pos", "vel"])
        self.assertIn("Not available", payload["metadata"]["Wind estimate"])

    def test_invalid_px4_ulg_returns_actionable_error(self):
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(b"not a ULog file"), "broken.ulg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Could not read PX4 ULog", response.get_json()["error"])

    def test_px4_live_udp_receives_read_only_telemetry(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()

        sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            response = self.client.post("/api/px4/connect", json={"port": port})
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(
                response.get_json()["status"],
                "Listening; waiting for PX4 heartbeat",
            )

            encoder = mavlink2.MAVLink(None, srcSystem=7)
            heartbeat = encoder.heartbeat_encode(
                mavlink2.MAV_TYPE_QUADROTOR,
                mavlink2.MAV_AUTOPILOT_PX4,
                mavlink2.MAV_MODE_FLAG_SAFETY_ARMED,
                0,
                mavlink2.MAV_STATE_ACTIVE,
                3,
            )
            sender.sendto(heartbeat.pack(encoder), ("127.0.0.1", port))
            position = encoder.local_position_ned_encode(
                1000, 1.0, 2.0, -3.0, 0.1, 0.2, -0.3
            )
            sender.sendto(position.pack(encoder), ("127.0.0.1", port))
            attitude = encoder.attitude_encode(
                1000,
                np.deg2rad(1.0),
                np.deg2rad(-2.0),
                np.deg2rad(90.0),
                0.0,
                0.0,
                0.0,
            )
            sender.sendto(attitude.pack(encoder), ("127.0.0.1", port))
            wind = encoder.wind_cov_encode(1_000_000, 1.5, -2.5, 0.5, 0, 0, 0, 0, 0)
            sender.sendto(wind.pack(encoder), ("127.0.0.1", port))

            deadline = time.monotonic() + 2.0
            state = self.client.get("/api/px4/state").get_json()
            while (
                time.monotonic() < deadline
                and (state["position"] is None or state["attitude_deg"] is None or state["wind"] is None)
            ):
                time.sleep(0.02)
                state = self.client.get("/api/px4/state").get_json()
            self.assertTrue(state["connected"])
            self.assertEqual(state["autopilot"], "PX4")
            self.assertTrue(state["armed"])
            self.assertEqual(state["position"], [1.0, 2.0, 3.0])
            self.assertEqual(len(state["history"]["position"]["values"]), 1)
            self.assertEqual(state["history"]["position"]["values"][0], [1.0, 2.0, 3.0])
            self.assertEqual(len(state["history"]["velocity"]["values"]), 1)
            self.assertEqual(len(state["history"]["attitude_deg"]["values"]), 1)
            self.assertEqual(len(state["history"]["wind"]["values"]), 1)
            self.assertGreaterEqual(state["history"]["position"]["time"][0], 0.0)
            for actual, expected in zip(state["velocity"], (0.1, 0.2, 0.3)):
                self.assertAlmostEqual(actual, expected)
            for actual, expected in zip(state["attitude_deg"], (1.0, -2.0, 90.0)):
                self.assertAlmostEqual(actual, expected, places=4)
            for actual, expected in zip(state["wind"], (1.5, -2.5, -0.5)):
                self.assertAlmostEqual(actual, expected)
        finally:
            sender.close()
            self.client.post("/api/px4/disconnect")

    def test_px4_connect_rejects_invalid_udp_port(self):
        response = self.client.post("/api/px4/connect", json={"port": 80})
        self.assertEqual(response.status_code, 400)
        self.assertIn("1024 to 65535", response.get_json()["error"])

    def test_px4_connect_accepts_specific_private_bind_address(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()

        response = self.client.post(
            "/api/px4/connect",
            json={"host": "127.0.0.1", "port": port},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["host"], "127.0.0.1")
        self.client.post("/api/px4/disconnect")

    def test_px4_connect_rejects_public_or_wildcard_bind_addresses(self):
        for host in ("0.0.0.0", "8.8.8.8", "invalid"):
            response = self.client.post(
                "/api/px4/connect",
                json={"host": host, "port": 14540},
            )
            self.assertEqual(response.status_code, 400, response.get_json())
            self.assertIn("listen address", response.get_json()["error"].lower())

    def test_invalid_flight_logs_return_actionable_errors(self):
        csv_content = "t,pos_x,pos_y,vel_x,vel_y,vel_z\n0,0,0,0,0,0\n1,1,1,1,1,1\n"
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(csv_content.encode()), "incomplete.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("pos x/y/z", response.get_json()["error"])

        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(b"not a zip"), "broken.npz")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("NPZ", response.get_json()["error"])

    def test_csv_requires_increasing_timestamps(self):
        rows = [
            {"t": "0", "pos_x": "0", "pos_y": "0", "pos_z": "0", "vel_x": "0", "vel_y": "0", "vel_z": "0"},
            {"t": "0", "pos_x": "1", "pos_y": "1", "pos_z": "1", "vel_x": "1", "vel_y": "1", "vel_z": "1"},
        ]
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
        response = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(stream.getvalue().encode()), "unordered.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("strictly increasing", response.get_json()["error"])

    def test_multi_episode_csv_can_select_one_episode(self):
        content = (
            "episode,time,pos_x,pos_y,pos_z,vel_x,vel_y,vel_z\n"
            "A,0,0,0,1,1,0,0\n"
            "A,1,1,0,2,1,0,1\n"
            "B,0,5,0,3,2,0,0\n"
            "B,1,6,0,4,2,0,1\n"
        ).encode()
        options = self.client.post(
            "/api/replay/upload",
            data={"file": (io.BytesIO(content), "episodes.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(options.status_code, 200, options.get_json())
        self.assertEqual(options.get_json()["episode_options"], ["A", "B"])

        selected = self.client.post(
            "/api/replay/upload",
            data={
                "file": (io.BytesIO(content), "episodes.csv"),
                "episode": "B",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(selected.status_code, 200, selected.get_json())
        self.assertEqual(selected.get_json()["episode"], "B")
        self.assertEqual(selected.get_json()["series"]["pos"][0], [5.0, 0.0, 3.0])

    def test_long_logs_are_downsampled_without_losing_endpoints(self):
        sample_count = 2501
        replay = dashboard._prepare_replay(
            np.arange(sample_count, dtype=np.float64) * 0.1,
            {
                "pos": np.zeros((sample_count, 3)),
                "vel": np.ones((sample_count, 3)),
            },
        )
        self.assertEqual(replay["sample_count"], sample_count)
        self.assertLessEqual(replay["displayed_samples"], dashboard.MAX_REPLAY_POINTS)
        self.assertEqual(replay["series"]["time"][0], 0.0)
        self.assertAlmostEqual(replay["series"]["time"][-1], 250.0)


if __name__ == "__main__":
    unittest.main()
