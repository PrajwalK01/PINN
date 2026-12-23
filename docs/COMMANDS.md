# FlightLab Startup Commands — Complete Guide

This file contains **all commands** needed to run the complete FlightLab dashboard system with PX4 SITL and wind estimation.

---

## Prerequisites

- **Windows 10/11** with PowerShell
- **Ubuntu 24.04** (WSL2 or native)
- **Python 3.8+** with virtual environment
- **PX4-Autopilot** installed in `~/PX4-Autopilot`

---

## Step 1 — Start Dashboard (Windows PowerShell)

Open **Windows PowerShell #1** and run:

```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
.\pinn-env\Scripts\python.exe app.py
```

**Expected output:**
```
✓ PINN model loaded from results/pinn_model.pt
FlightLab running at  http://127.0.0.1:5000
 * Running on http://127.0.0.1:5000
```

**Dashboard URLs:**
- Home: http://127.0.0.1:5000
- Live Simulator: http://127.0.0.1:5000/live
- Wind Dynamics: http://127.0.0.1:5000/wind
- PX4 Telemetry: http://127.0.0.1:5000/px4
- Flight Replay: http://127.0.0.1:5000/replay
- PX4 Validation: http://127.0.0.1:5000/px4-validation

---

## Step 2 — Inject Wind Data (Windows PowerShell)

**Why needed:** SIH simulator doesn't publish WIND_COV messages. This script injects synthetic wind telemetry.

Open **Windows PowerShell #2** and run:

```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
.\pinn-env\Scripts\python.exe inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

**Expected output:**
```
Injecting WIND_COV -> N=3.0 E=1.5 U=0.0 m/s
Sending to 172.30.0.1:14540 at 5.0 Hz
Sending heartbeats first...
Now injecting wind data. Press Ctrl+C to stop.

  25 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
  50 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
```

**Keep this running.** The dashboard needs continuous wind packets.

---

## Step 3 — Start PX4 SITL (Ubuntu Terminal)

Open **Ubuntu terminal** and run:

```bash
# Stop any existing PX4 instance
pkill -f px4

# Navigate to PX4-Autopilot
cd ~/PX4-Autopilot

# Build and run SIH quadcopter simulator
make px4_sitl sihsim_quadx
```

**Expected output:**
```
______  __   __    ___
| ___ \ \ \ / /   /   |
| |_/ /  \ V /   / /| |
|  __/   /   \  / /_| |
| |     / /^\ \ \___  |
\_|     \/   \/     |_/

px4 starting.

INFO  [simulator_sih] Simulation loop with 250 Hz
pxh>
```

---

## Step 4 — Configure PX4 (pxh> console)

In the `pxh>` prompt, **paste all commands at once**:

```bash
param set SIH_WIND_N 3.0
param set SIH_WIND_E 1.5
param set EKF2_MAG_TYPE 5
param set COM_ARM_MAG_ANG -1
param save
mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
mavlink stream -u 14551 -s WIND_COV -r 10
commander arm --force
commander takeoff
```

**What each command does:**
- `SIH_WIND_N/E`: Set simulated wind (North=3.0 m/s, East=1.5 m/s)
- `EKF2_MAG_TYPE 5`: Disable magnetometer (SIH doesn't simulate it)
- `COM_ARM_MAG_ANG -1`: Disable magnetometer arming check
- `mavlink start`: Start MAVLink on UDP port 14551 → Windows IP 172.30.0.1:14540
- `mavlink stream`: Enable WIND_COV message at 10 Hz
- `commander arm/takeoff`: Arm motors and takeoff to 2.5m

---

## Step 5 — Connect Dashboard to PX4

1. Open browser → http://127.0.0.1:5000/px4
2. Set connection parameters:
   - **Local bind IPv4:** `172.30.0.1`
   - **UDP port:** `14540`
3. Click **"Listen for PX4"**
4. Wait for **"Connected · PX4"** status (green dot)

---

## Step 6 — Use PX4 Validation Dashboard

1. Go to: http://127.0.0.1:5000/px4-validation
2. Toggle **"Record Data"** to **ON**
3. Watch live comparison:
   - **PX4 Ground Truth**: Wind from inject_wind.py (3.0, 1.5, 0.0) m/s
   - **PINN Estimate**: Neural network wind estimate from kinematics
   - **Classical Observer**: Drag-based wind estimate
4. Charts show real-time comparison over time

---

## Network Configuration Notes

### WSL2 Network

- **Windows IP (gateway):** `172.30.0.1` (check with `ipconfig` in Windows)
- **Ubuntu gateway:** Find with `ip route show default | grep default | awk '{print $3}'`
- PX4 sends MAVLink from Ubuntu → Windows on this IP
- Dashboard listens on `172.30.0.1:14540`
- inject_wind.py also sends to `172.30.0.1:14540`

### Port Map

| Port | Direction | Purpose |
|------|-----------|---------|
| 5000 | Windows localhost | Flask dashboard HTTP server |
| 14540 | Ubuntu → Windows | PX4 MAVLink telemetry to dashboard |
| 14551 | PX4 internal | MAVLink output port |

---

## Troubleshooting

### Dashboard shows "Waiting for PX4"
- Check inject_wind.py is running
- Verify PX4 Telemetry page shows "Connected · PX4"
- Confirm gateway IP: `ip route show default` in Ubuntu

### Wind telemetry shows "PX4 has not reported WIND_COV"
- Restart inject_wind.py with correct `--host 172.30.0.1`
- Check firewall allows UDP 14540

### PX4 Validation shows `--` values
- Ensure "Record Data" toggle is ON
- Wait 10 seconds for first data points
- Check server console for errors

### PX4 won't arm
```bash
# In pxh>
param set COM_ARM_MAG_ANG -1
param set EKF2_MAG_TYPE 5
param save
commander arm --force
```

---

## Stopping Everything

**Stop in this order:**

1. **Ubuntu:** Press `Ctrl+C` in PX4 terminal
2. **Windows PowerShell #2:** Press `Ctrl+C` to stop inject_wind.py
3. **Windows PowerShell #1:** Press `Ctrl+C` to stop Flask app

**Force kill if needed:**
```powershell
# Windows
Stop-Process -Name python -Force
```

```bash
# Ubuntu
pkill -f px4
```

---

## Quick Reference — Single Copy-Paste

### Windows PowerShell #1 (Dashboard)
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"; .\pinn-env\Scripts\python.exe app.py
```

### Windows PowerShell #2 (Wind Injection)
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"; .\pinn-env\Scripts\python.exe inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

### Ubuntu (PX4 SITL)
```bash
pkill -f px4; cd ~/PX4-Autopilot; make px4_sitl sihsim_quadx
```

### PX4 Console (pxh>)
```bash
param set SIH_WIND_N 3.0; param set SIH_WIND_E 1.5; param set EKF2_MAG_TYPE 5; param set COM_ARM_MAG_ANG -1; param save; mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard; mavlink stream -u 14551 -s WIND_COV -r 10; commander arm --force; commander takeoff
```

---

## Alternative: Gazebo Classic Simulation (TODO)

For Ubuntu systems with Gazebo Classic (not gz-ionic):

```bash
# Not yet implemented — requires Gazebo wind plugin setup
```

---

## Git Commit Commands

### Check status
```bash
git status
```

### Stage and commit all changes
```bash
git add .
git commit -m "feat: add PX4 validation dashboard with PINN wind estimation"
```

### Push to remote
```bash
git push origin main
```

---

**Last updated:** 2026-12-18


---

## Alternative: Gazebo Classic Simulation with Wind

### Prerequisites (Ubuntu 24.04 / WSL2)

```bash
# Install Gazebo Classic (not gz-ionic)
sudo apt-get update
sudo apt-get install gazebo11 libgazebo11-dev
```

### PX4 Setup with Wind Model

```bash
cd ~/PX4-Autopilot

# Check if wind patch exists
ls -la ~/PINN_project_package/simulation/px4/flightlab-windy.patch

# Apply wind patch (modifies wind from 5 m/s to 1.5 m/s steady +X)
git apply --ignore-space-change --ignore-whitespace \
  ~/PINN_project_package/simulation/px4/flightlab-windy.patch

# Build with Gazebo + wind model
HEADLESS=1 make px4_sitl gazebo_windy

# Or with GUI:
make px4_sitl gazebo_windy
```

### Launch Gazebo Simulation

```bash
cd ~/PX4-Autopilot

# Method 1: Headless (faster)
HEADLESS=1 make px4_sitl gazebo_windy

# Method 2: With Gazebo GUI
make px4_sitl gazebo_windy

# Method 3: Custom world
make px4_sitl gazebo_windy_world__iris
```

### Configure PX4 for Gazebo

In `pxh>` console:

```bash
# Enable wind estimation
param set EKF2_WIND_NSD 0.05
param set EKF2_ARSP_THR 0.1

# Configure MAVLink
mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
mavlink stream -u 14551 -s WIND_COV -r 10
mavlink stream -u 14551 -s LOCAL_POSITION_NED -r 50
mavlink stream -u 14551 -s ATTITUDE -r 50

# Arm and takeoff
commander arm
commander takeoff
```

### Record Flight Data

```bash
# After flight, find ULog in:
cd ~/PX4-Autopilot/build/px4_sitl_default/logs/

# Latest log
ls -lt | head -n 5

# Copy to Windows for dashboard replay
cp [date_time].ulg /mnt/c/Users/Prajwal\ K/OneDrive/Desktop/
```

### Gazebo Wind Plugin

The `flightlab-windy.patch` modifies:
- `Tools/simulation/gazebo/sitl_gazebo/models/iris_obs_avoid/iris_obs_avoid.sdf`
- Sets wind model velocity to `1.5 0 0` (1.5 m/s North)
- Enables wind force on `base_link`

**Check patch applied:**
```bash
cd ~/PX4-Autopilot
git diff Tools/simulation/gazebo/sitl_gazebo/models/
```

### Troubleshooting Gazebo

**Gazebo won't start:**
```bash
# Kill existing instances
killall gzserver gzclient

# Reset Gazebo
rm -rf ~/.gazebo/models
mkdir -p ~/.gazebo/models
```

**Wind not affecting drone:**
```bash
# Verify wind plugin loaded
gz topic -l | grep wind

# Check model SDF
cat Tools/simulation/gazebo/sitl_gazebo/models/iris_obs_avoid/iris_obs_avoid.sdf | grep wind
```

**PX4 not estimating wind:**
```bash
# In pxh> enable EKF2 wind
param set EKF2_WIND_NSD 0.05
param save
reboot
```

---

## Gazebo vs SIH Comparison

| Feature | Gazebo Classic | SIH (Current) |
|---------|----------------|---------------|
| **Wind Model** | Full aerodynamic drag | Simplified force model |
| **Physics** | Full 6-DOF rigid body | Simplified dynamics |
| **Performance** | Heavy (GUI) | Lightweight |
| **Wind Ground Truth** | Available via topics | Set by params (SIH_WIND_N/E) |
| **EKF2 Wind Estimation** | Works with airspeed | Works without airspeed |
| **Dashboard Support** | ULog replay | Live MAVLink + inject_wind.py |

**Recommendation**: Use SIH for quick testing, Gazebo for realistic aerodynamics research.

---

## 🚀 Gazebo Harmonic (gz-sim) — RECOMMENDED FOR PRESENTATIONS

### Ubuntu 24.04 Setup (Already Installed!)

```bash
# Check Gazebo version
wsl -d Ubuntu-24.04
gz sim --version
# Output: Gazebo Sim, version 8.16.0
```

### Start PX4 with Gazebo Harmonic

```bash
wsl -d Ubuntu-24.04
cd ~/PX4-Autopilot
make px4_sitl gz_x500
```

**What happens:**
- Gazebo Harmonic GUI opens with 3D quadcopter
- PX4 firmware starts and connects to simulation
- All sensors initialized (IMU, GPS, Magnetometer, Barometer)
- Camera follows drone automatically

### Inject Wind (Ubuntu 24.04)

**Terminal 2:**
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"
python3 scripts/inject_wind.py --wind-n 5.0 --wind-e 2.0 --host 127.0.0.1
```

### Automated Flight Patterns (Ubuntu 24.04)

**Terminal 3:**
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"

# Circular pattern (best for demos)
python3 scripts/move_drone.py --pattern circle --size 15 --altitude 3.0 --loop

# Square pattern
python3 scripts/move_drone.py --pattern square --size 20 --altitude 5.0

# Figure-8 pattern
python3 scripts/move_drone.py --pattern figure8 --size 10 --altitude 2.5 --loop
```

### Connect FlightLab Dashboard

**Windows PowerShell:**
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python dashboard.py
```

**Open in browser:**
- PX4 Validation: http://localhost:5000/px4-validation
- Wind Dynamics: http://localhost:5000/wind-dynamics

### Complete Demo Setup (4 Terminals)

| Terminal | Command | Purpose |
|----------|---------|---------|
| **1 - Ubuntu** | `make px4_sitl gz_x500` | Gazebo + PX4 |
| **2 - Windows** | `python dashboard.py` | FlightLab UI |
| **3 - Ubuntu** | `python3 scripts/inject_wind.py` | Wind data |
| **4 - Ubuntu** | `python3 scripts/move_drone.py --loop` | Automated flight |

**Visual Result:**
- 3D Gazebo window showing drone flying
- Real-time telemetry on dashboard
- PINN wind estimates updating live
- Fully autonomous demonstration

### Gazebo Commands Reference

```bash
# Check Gazebo status
gz sim --version
gz topic --list

# View available models
ls ~/PX4-Autopilot/Tools/simulation/gz/models/

# Kill Gazebo if stuck
pkill -f gz
```

---

## 🎯 For Mini Project Presentation

**Use Gazebo Harmonic (gz-sim) on Ubuntu 24.04 for:**
- Professional 3D visualization
- Industry-standard simulator
- Real-time physics engine
- Best visual impact

**Complete guide:** See `GAZEBO_PRESENTATION_GUIDE.md`

