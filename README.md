# FlightLab: Quadrotor PINN Research Demo

A local research dashboard for a simulated quadrotor, wind-observer visualization, optional read-only PX4 MAVLink telemetry, and single-flight log replay. Mission Planner `.tlog` and PX4 `.ulg` files can be replayed offline. The synthetic live dashboard uses a reduced-order simulator and filtered algebraic wind observer; it does **not** run the trained PINN in `pinn_quadrotor.py`.

## Run locally (Windows)

From the project directory, create and activate a virtual environment, then install dependencies:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python dashboard.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The server binds to loopback only. The live simulation advances while the dashboard is open. If port 5000 is already in use, run `python dashboard.py --port 5050` and open `http://127.0.0.1:5050`.

For step-by-step startup commands and graph explanations, see the [Dashboard guide](./DASHBOARD_GUIDE.md).

Run the existing synthetic PINN benchmark separately:

```powershell
python pinn_quadrotor.py --quick
```

Omit `--quick` for the full experiment. Results are written to `results/` and `figures/`. The full benchmark can take significantly longer than the dashboard startup.

Run tests:

```powershell
python -m unittest discover -s tests -v
```

## Optional ArduPilot SITL + Mission Planner

Run ArduPilot SITL in WSL2 and Mission Planner in Windows as separate programs; Mission Planner can plan missions and record telemetry logs for offline dashboard replay. This workflow is simulation-only; live read-only MAVLink telemetry is documented separately under the optional PX4 path.

One-time setup in the Ubuntu WSL terminal:

```bash
cd ~
git clone --recurse-submodules https://github.com/ArduPilot/ardupilot
cd ~/ardupilot
Tools/environment_install/install-prereqs-ubuntu.sh -y
. ~/.profile
./waf configure --board sitl
./waf copter
```

Start the simulated Copter:

```bash
cd ~/ardupilot
./Tools/autotest/sim_vehicle.py -v ArduCopter -f quad --no-mavproxy -w
```

In Mission Planner, select **TCP**, connect to `127.0.0.1` on port `5760`, and keep the SITL terminal running. `-w` resets the simulator's virtual parameters to defaults; omit it on later runs if you want to preserve SITL parameter changes. To stop SITL, press **Ctrl+C** in its terminal. Mission Planner `.tlog` files can then be loaded in the dashboard's Flight replay view.

### Separate PX4 SITL + Gazebo + QGroundControl simulation

PX4's current Gazebo instructions support Ubuntu 22.04 and 24.04. The WSL Ubuntu 26.04 environment used for ArduPilot is not listed as supported; keep it unchanged and use a separate Ubuntu 24.04 WSL distribution for PX4. If needed, install that distribution from PowerShell with `wsl --install -d Ubuntu-24.04` (Windows may ask you to restart). Follow the [PX4 Ubuntu setup guide](https://docs.px4.io/main/en/dev_setup/dev_env_linux_ubuntu.html), then from a PX4-Autopilot checkout run:

```bash
cd ~/PX4-Autopilot
git apply --ignore-space-change --ignore-whitespace "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package/simulation/px4/flightlab-windy.patch"
make px4_sitl gz_x500_windy
```

The [project patch](./simulation/px4/flightlab-windy.patch) changes the [upstream windy world](https://github.com/PX4/PX4-gazebo-models/blob/main/worlds/windy.sdf) from `<linear_velocity>5 2 0</linear_velocity>` to a steady 1.5 m/s +X wind and enables wind on the X500 body link. The upstream model otherwise has no wind-enabled body link, so its world wind may not affect the vehicle. If the patch does not apply to your PX4 checkout, stop and check its model/world files rather than forcing it. Restart SITL after applying. Gazebo's wind force is an approximation, not CFD.

The official [Gazebo simulation guide](https://docs.px4.io/main/en/sim_gazebo_gz/) describes supported vehicles and worlds. QGroundControl should automatically connect to the PX4 SITL vehicle. In the dashboard's **PX4 telemetry** view, listen on UDP port `14540`; PX4 must send a MAVLink stream to the selected dashboard address and port. The listener defaults to `127.0.0.1`, never sends MAVLink commands, and only accepts a specific loopback or private IP (not a wildcard or public address).

For Windows + WSL2, the simplest options are to run PX4 and the dashboard in the same WSL distribution or enable WSL mirrored networking. Under default WSL2 NAT, Linux `127.0.0.1` is not the Windows loopback: in the PX4 WSL terminal, get the Windows host gateway with `ip route show default`. Enter that private gateway IP in the dashboard's **Local bind IP** field. Configure a PX4 MAVLink stream to target the same Windows IP and dashboard port (for example, from the PX4 console: `mavlink start -u 14581 -o 14540 -t <windows-host-ip> -m onboard`). SITL may already use local port `14580`, so this example uses `14581` for an additional stream. If Windows Firewall blocks that private-interface UDP traffic, allow the dashboard on the WSL virtual network only. Do not bind to `0.0.0.0` or expose the telemetry port to public networks.

The PX4 telemetry view reports mode, arming state, local position/velocity (converted from NED to north/east/up), attitude, and `WIND_COV` wind when the autopilot sends that message. Its read-only WebGL quadrotor view follows received PX4 position and attitude and includes a trailing path; altitude, velocity, attitude, and optional wind charts use received MAVLink samples. No wind is fabricated when it is absent. This view is a visualization, not another physics simulator. It is separate from the synthetic Live simulation; the WebGL wind scene remains synthetic and is not driven by PX4 telemetry.

## Dashboard views

- **Live simulation:** wind-aware waypoint progression, path plot that fits the recorded route, steady +X wind-speed and same-direction gust controls, wind compensation toggle, altitude, tracking error, and recent wind/observer plots.
- **Wind & dynamics:** an interactive WebGL 3D scene with orbit/zoom controls, a procedural winged multirotor, longer moving air tracers, and a qualitative obstacle/wake field aligned with the fixed world-frame wind. It also shows live state/equations, component histories, and drag response.
- **PX4 telemetry:** optional read-only MAVLink UDP monitoring with a live local-position track and telemetry charts on a selected loopback/private interface; no flight commands are sent.
- **Flight replay:** validated upload and playback for one PX4 `.ulg`, Mission Planner `.tlog`, NPZ, or CSV flight at a time, including a 3D track and timestamped channel plots.

All live simulation values are synthetic. The simulator's wind is a fixed +X world-frame vector; the speed slider changes its magnitude, and the gust button briefly increases speed along the same axis. The wind-tunnel aircraft tilts from the simulator's horizontal control demand, but does not solve rigid-body attitude or rotor dynamics. The 3D wind scene is a qualitative visualization, not CFD or a validated aerodynamic model. The current controller, observer, and dynamics are demonstration components and are not flight-certified.

## Flight-log formats

Uploads are processed locally and are not persisted by the app or sent to an external service. Maximum upload size is 16 MB; NPZ expanded content is limited to 128 MB. Plot data is downsampled to at most 1,200 points while retaining the original sample count and duration. Multi-episode CSVs show an episode selector; each episode is loaded independently for replay.

### Mission Planner TLOG

Select a `.tlog` recorded by Mission Planner. The replay parser uses `GLOBAL_POSITION_INT` telemetry and selects the first system with position messages. It converts GPS coordinates to a local north/east frame relative to the first sample, uses altitude relative to home as up, and converts MAVLink NED velocity to north/east/up in metres per second. Wind and acceleration are not inferred when those channels are absent. Upload one continuous flight; a vehicle clock reset is reported rather than silently joining separate flights. DataFlash `.bin` logs are not supported.

### PX4 ULog

Select a PX4 `.ulg` file. Replay uses `vehicle_local_position`; position, velocity, and optional acceleration are converted from north/east/down into north/east/up. If `estimator_wind` covers the full position-log time range, its horizontal north/east estimate is aligned to the position samples; the vertical wind component is not reported by PX4 and is displayed as zero with that limitation called out in replay metadata. Missing or partial wind data is not filled in.

### NPZ

Required arrays:

- `t` (or `time` / `time_s`): finite, strictly increasing timestamps in seconds.
- `pos`: N-by-3 position in metres.
- `vel`: N-by-3 velocity in metres per second.

Optional N-by-3 arrays:

- `accel`, `accel_body`, or `acceleration`
- `true_wind` or `wind`
- `ekf_wind`

Arrays must contain one flight, have matching sample counts, and use three components per sample. The app preserves component order and values; it does not infer coordinate frames or convert units. For example, `accel_body` is displayed as recorded and is not transformed into a world frame.

### CSV

Required columns (aliases shown):

- Time in seconds: `t`, `time`, `time_s`, or `timestamp_s`
- Optional episode identifier: `episode` or `episode_id`
- Position in metres: `pos_x,pos_y,pos_z` (also `position_x,...` or `x,y,z`)
- Velocity in metres per second: `vel_x,vel_y,vel_z` (also `velocity_x,...` or `vx,vy,vz`)

Optional complete x/y/z groups:

- Acceleration in metres per second squared: `accel_x,accel_y,accel_z` (also `acceleration_x,...` or `ax,ay,az`)
- Reference wind in metres per second: `true_wind_x,true_wind_y,true_wind_z` (also `wind_x,wind_y,wind_z`)
- EKF wind estimate: `ekf_wind_x,ekf_wind_y,ekf_wind_z`

CSV position and velocity must be in a consistent world frame. Optional acceleration and wind channels are displayed in their supplied component frame; no coordinate transformation is performed. Convert units and frames before upload when comparing channels.

## Safety and interpretation

- The PX4 telemetry receiver is optional, local-loopback, and read-only; it never transmits MAVLink commands. TLOG and ULog support is offline file parsing.
- Do not use the dashboard observer or controller to operate a real aircraft.
- Simulated reference wind is available for demo error metrics. Real-flight wind scoring requires independent ground truth.
- Existing benchmark results are synthetic and should not be presented as real-flight validation.
