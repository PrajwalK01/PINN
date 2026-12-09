# FlightLab dashboard guide

## Start the dashboard

Open PowerShell in the project folder. This workspace already has the `pinn-env`
environment; start the dashboard with:

```powershell
.\pinn-env\Scripts\python.exe dashboard.py --port 5050
```

Open [http://127.0.0.1:5050](http://127.0.0.1:5050). Keep the PowerShell
process running while presenting. If port 5050 is already in use, stop the
other dashboard process or choose another port and use that port in the URL.

If setting up the environment on another machine:

```powershell
py -3.11 -m venv pinn-env
.\pinn-env\Scripts\python.exe -m pip install -r requirements.txt
.\pinn-env\Scripts\python.exe dashboard.py --port 5050
```

## Live simulation

The Live simulation tab is a synthetic, reduced-order point-mass demo. It does
not run PX4, the trained model in `pinn_quadrotor.py`, or a real aircraft.
Wind is a steady +X vector; the wind slider changes its magnitude and the gust
button briefly adds speed in that same direction.

- **Flight time** is the simulator clock in seconds.
- **Wind magnitude** is the simulated reference wind speed in m/s.
- **Wind estimate RMSE** compares the filtered observer with that known
  simulated reference over the recent time window. It is not a real-flight
  accuracy score.
- **Waypoint distance** is the distance from the simulated position to the
  active waypoint in metres.
- **Altitude** is the simulated world-frame Z position in metres.
- **Waypoint flight path** shows the recorded trajectory and waypoint route.
  The view fits the points currently in the simulation history.
- **Wind estimate** plots the +X reference, raw observer, and filtered
  observer in m/s over simulation time.
- **Altitude tracking** compares actual altitude with the fixed 5 m target.
- **Waypoint tracking error** plots total distance to the active target and
  absolute vertical error in metres.
- **Attitude response** shows estimated roll and pitch on the horizon, plus
  roll and pitch histories in degrees. These are instantaneous thrust-
  direction estimates from the point-mass controller, not integrated
  rigid-body attitude. Heading is estimated from horizontal velocity.

The **Drone mass** slider is for the dashboard point-mass model only. It
changes the model's drag coefficient and thrust-acceleration limit over
0.5–3.0 kg; it does not change the Gazebo X500 model or any hardware.

## Wind & flight dynamics

- **Current state** reports values from the latest simulation step, including
  mass and the resulting thrust-acceleration limit.
- **3D wind field** visualizes qualitative fixed-direction airflow and the
  simulated aircraft response. Drag to orbit and scroll to zoom. This is not
  computational fluid dynamics (CFD).
- **Wind components** overlays reference and filtered estimated X, Y, and Z
  wind in m/s. In the demo, the reference is known and points along +X.
- **Acceleration components** shows simulated world-frame X, Y, and Z
  acceleration in m/s².
- **Air-relative speed → drag response** plots drag-acceleration magnitude
  against air-relative speed. The model line is the expected linear drag
  relationship for the selected demo mass; the points are recent simulated
  samples.

These charts describe the demo equations, not a validated aerodynamic or
flight-control model.

## PX4 telemetry (optional)

PX4 telemetry is a separate, read-only view. The dashboard does not send
vehicle commands. For a Windows dashboard with PX4 SITL in WSL2:

1. In PowerShell, start the dashboard as described above.
2. In a separate PowerShell window, enter the PX4 Ubuntu distribution:

   ```powershell
   wsl -d Ubuntu-24.04
   ```

3. In the Ubuntu terminal, start the windy X500 SITL:

   ```bash
   cd ~/PX4-Autopilot
   export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/lib/wsl/lib
   make px4_sitl gz_x500_windy
   ```

   Keep this terminal open. If PX4 is already running, do not start a second
   SITL instance.

4. With default WSL2 NAT networking, find the Windows host gateway from the
   Ubuntu terminal:

   ```bash
   ip route show default
   ```

   In the dashboard's **PX4 telemetry** tab, enter the gateway's private IPv4
   address as **Local bind IP**, keep UDP port `14540`, and choose **Listen
   for PX4**.

5. In the PX4 MAVLink console, direct a stream to that same Windows gateway IP:

   ```text
   mavlink start -u 14581 -o 14540 -t  -m onboard
   mavlink start -u 14581 -o 14540 -t 172.30.0.1 -m onboard
   ```

   Replace the placeholder with the gateway IP. The PX4 SITL may already use
   local port `14580`, so this example uses `14581` for the extra stream. If
   Windows Firewall blocks the stream, allow the dashboard on the private WSL
   virtual network only.
   Do not bind to `0.0.0.0` or expose the UDP port publicly.

The PX4 cards show values only after corresponding MAVLink messages arrive:
autopilot and mode from heartbeat, local position and velocity converted from
NED to north/east/up, attitude in degrees, and wind only when PX4 sends
`WIND_COV`. A disconnected status means the dashboard has not received a
heartbeat; it does not mean the synthetic simulation has stopped. Previously
received samples remain visible for diagnosis, but the PX4 track is marked
**STALE** and its telemetry pulse stops until heartbeats resume. Keep SITL
disarmed for a demonstration.

The **Live PX4 motion** panel is an interactive WebGL 3D visualization, not a
second physics simulator. Its quadrotor model orientation follows received
PX4 roll/pitch/yaw and its glowing trail follows received local-position
samples. Drag to orbit, scroll to zoom, and use **Reset camera** to restore the
view. The trail is relative to the most recent position so the vehicle stays
framed; absolute north/east/up coordinates remain in the readout above. The
altitude chart uses local up; velocity uses north/east/up from
`LOCAL_POSITION_NED`; attitude uses roll/pitch/yaw from `ATTITUDE`; and the
wind plot uses `WIND_COV` when available. Chart time is seconds since the
dashboard started listening. Samples are held in bounded in-memory history and
reset when the listener is disconnected. The receiver remains read-only and
does not offer arm, takeoff, or other vehicle-command controls. If PX4 reports
a large roll or pitch while disarmed, the panel warns to check the simulator
pose and estimator instead of treating the track as validated motion.

## Flight replay

In **Flight replay**, select one `.ulg`, `.tlog`, `.npz`, or supported `.csv`
flight. Uploads are parsed locally. Press **Play**, pause, or drag the seek
control to move through the log.

- **Recorded 3D flight path** shows the track and moving playback marker.
- **Altitude profile** plots recorded Z position over the log's timestamps.
- **Velocity components** plots the three recorded velocity channels in m/s.
- **Wind channels** overlays recorded reference and EKF wind components when
  present. Missing wind is shown as unavailable, not fabricated.
- **Acceleration components** plots recorded channels as supplied; for CSV
  and NPZ, the dashboard does not convert units or coordinate frames.

ULog and TLOG position/velocity use north/east/up after conversion. CSV and NPZ
retain their supplied coordinate frame. The replay graphs use sample
timestamps (including uneven intervals), not an assumed constant sample rate.
The upload limit is 16 MB and plotted logs are downsampled to at most 1,200
points.

## Safety and interpretation

This dashboard is a research/demo interface, not a flight-certified system.
The mass and attitude controls affect only the synthetic point-mass demo.
PX4 telemetry is read-only, but do not use the dashboard to control a real
aircraft. For real-flight wind-estimation accuracy, independent ground-truth
wind measurements are required.
