# FlightLab - How to Run 🚁

Simple commands to run the complete project.

---

## Terminal 1: FlightLab Dashboard (Windows)

```powershell
python app.py
```

Open browser: **http://127.0.0.1:5000**

---

## Terminal 2: PX4 Simulation (Ubuntu WSL2)

**Check available targets:**
```bash
cd ~/PX4-Autopilot
make list_config_targets
```

---

### Option A: SIH (Lightweight - No GUI)

**Recommended for validation - works without Gazebo**

```bash
cd ~/PX4-Autopilot

# Kill any existing PX4 instance
pkill -9 px4

# Clean build (if needed)
make clean

# Launch SIH
make px4_sitl none_iris
```

After PX4 starts, in `pxh>` prompt:

```bash
# Configure MAVLink
mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
mavlink stream -u 14551 -s WIND_COV -r 10
mavlink stream -u 14551 -s LOCAL_POSITION_NED -r 50
mavlink stream -u 14551 -s ATTITUDE -r 50
mavlink stream -u 14551 -s GLOBAL_POSITION_INT -r 10

# Set wind parameters
param set SIH_WIND_N 3.0
param set SIH_WIND_E 1.5
param set SIH_WIND_D 0.0

# Save and fly
param save
commander arm
commander takeoff
```

---

### Option B: Gazebo (3D Visualization)

**Only if Gazebo is installed**

First, setup X11 display:
```bash
export DISPLAY=$(ip route | grep default | awk '{print $3}'):0
```

Then check what Gazebo target your PX4 version supports:
```bash
cd ~/PX4-Autopilot
make list_config_targets | grep -i gazebo
```

Common targets to try:
```bash
# Try these one by one until one works:
make px4_sitl_default gazebo
# or
make px4_sitl gazebo_iris
# or  
make posix_sitl_default gazebo
```

If none work, **stick with Option A (SIH)** - it works perfectly for validation!

After Gazebo/PX4 starts, use same `pxh>` commands as Option A.

---

## Terminal 3: Wind Injection (Windows)

```powershell
python scripts/inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

---

## Make the Drone Move! 🎮

After takeoff, choose your control method:

---

### Option A: Manual Commands (Simple)

In `pxh>` prompt:

```bash
# Basic flight
commander land             # Land at current position
commander rtl              # Return to launch point
commander disarm           # Disarm motors (after landing)

# Change flight mode
commander mode posctl      # Position control (easiest for manual)
commander mode altctl      # Altitude control
commander mode manual      # Full manual control
```

---

### Option B: Automated Patterns (Python)

**Square Pattern:**
```powershell
python scripts/move_drone.py --pattern square --size 10 --altitude 2.5
```

**Circle Pattern:**
```powershell
python scripts/move_drone.py --pattern circle --size 10 --altitude 2.5
```

**Figure-Eight:**
```powershell
python scripts/move_drone.py --pattern eight --size 10 --altitude 2.5
```

**Manual Control (Interactive):**
```powershell
python scripts/move_drone.py --pattern manual
```

Then in Python console:
```python
drone.goto_position(10, 0, -2.5)   # Move 10m North
drone.goto_position(0, 10, -2.5)   # Move 10m East  
drone.goto_position(0, 0, -2.5)    # Return home
```

---

### Option C: QGroundControl (GUI)

1. Download: https://qgroundcontrol.com
2. Auto-connects to UDP 14550
3. Click map to set waypoints
4. Drone follows mission

---

## Monitor Flight

### Check Status in `pxh>`:
```bash
listener vehicle_local_position    # Position updates
listener wind_estimate             # Wind data
listener vehicle_status            # Flight status
mavlink status                     # MAVLink connections
```

### In FlightLab Dashboard:
- **PX4 Telemetry:** http://127.0.0.1:5000/px4 (real-time position, velocity, attitude)
- **PX4 Validation:** http://127.0.0.1:5000/px4-validation (PINN vs ground truth)

---

## Quick Links

- **Main Dashboard:** http://127.0.0.1:5000
- **PX4 Telemetry:** http://127.0.0.1:5000/px4
- **PX4 Validation:** http://127.0.0.1:5000/px4-validation
- **Live Simulator:** http://127.0.0.1:5000/live
- **Wind Dynamics:** http://127.0.0.1:5000/wind
- **Flight Replay:** http://127.0.0.1:5000/replay

---

## Troubleshooting

### "PX4 server already running" error
```bash
# Kill existing PX4 instance
pkill -9 px4

# Or kill all px4 processes
killall -9 px4

# Then retry
make px4_sitl none_iris
```

### Find correct PX4 target
```bash
cd ~/PX4-Autopilot
make list_config_targets

# Look for lines with "iris" or "sitl"
# Common working targets:
# - px4_sitl_default
# - px4_sitl
# - none_iris
```

### Gazebo won't start
Install VcXsrv on Windows:
1. Download: https://sourceforge.net/projects/vcxsrv/
2. Run XLaunch: Multiple windows, Display 0, Disable access control
3. In Ubuntu: `export DISPLAY=$(ip route | grep default | awk '{print $3}'):0`

### Gazebo black screen
Run headless (no GUI):
```bash
export HEADLESS=1
make px4_sitl gazebo-classic_iris_windy
```

### Can't connect to PX4
Check IP:
```bash
ip route show default | grep default | awk '{print $3}
# Should show: 172.30.0.1
```

---

## That's It! 🎉

3 terminals, full flight control, real-time validation!
