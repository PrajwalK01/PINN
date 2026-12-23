# 🚁 PX4 + PINN Validation - Complete Startup Guide

## Overview

You'll connect your FlightLab dashboard to a **real PX4 autopilot simulator** running in Ubuntu/WSL2. This lets you:
- ✅ See your **PINN neural network** estimate wind in real-time
- ✅ Compare PINN vs Classical observer vs PX4 ground truth
- ✅ Test with realistic flight dynamics (Gazebo or SIH)
- ✅ Record flight logs for replay analysis

---

## Architecture

```
┌─────────────────────────────────────────────┐
│   Windows (FlightLab Dashboard)             │
│   http://127.0.0.1:5000                     │
│   ├─ Live Simulator (Python simulation)     │
│   ├─ PX4 Telemetry (Real MAVLink)          │
│   └─ PX4 Validation (PINN comparison)       │
│                                              │
│   Listening on: 172.30.0.1:14540           │
└──────────────┬──────────────────────────────┘
               │ UDP MAVLink
               │ (WIND_COV, POSITION, etc.)
               │
┌──────────────▼──────────────────────────────┐
│   Ubuntu / WSL2 (PX4 Simulator)             │
│   ├─ PX4 Autopilot (SITL)                  │
│   ├─ Gazebo (3D physics) OR                │
│   └─ SIH (Lightweight simulator)            │
│                                              │
│   Wind: 3.0 m/s North, 1.5 m/s East        │
└─────────────────────────────────────────────┘
```

---

## Prerequisites

### ✅ Check You Have These:

**Windows:**
- Python 3.8+ (you have this in `pinn-env`)
- PowerShell access
- Network access to WSL2

**Ubuntu / WSL2:**
- Ubuntu 24.04 (run `lsb_release -a` to check)
- PX4-Autopilot installed at `~/PX4-Autopilot`
- Either:
  - **SIH** (built-in, lightweight) - Recommended to start
  - **Gazebo Classic** (optional, more realistic)

### 🔍 Quick Check

```bash
# In Ubuntu terminal:
ls ~/PX4-Autopilot
# Should show: ROMFS, src, Tools, etc.

which gazebo
# Optional: /usr/bin/gazebo
```

---

## Step-by-Step Startup

### 🪟 STEP 1: Start FlightLab Dashboard (Windows)

**✅ ALREADY RUNNING!** Your dashboard is live at http://127.0.0.1:5000

If you need to restart it:

```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python app.py
```

**✅ Expected Output:**
```
✓ PINN model loaded from results/pinn_model.pt
  Trained on 20 trajectories
  Window size: 10
✓ PINN model loaded successfully from [...]/results/pinn_model.pt
  FlightLab running at  http://127.0.0.1:5000
 * Running on http://127.0.0.1:5000
```

**🌐 Test:** Open http://127.0.0.1:5000 — you should see the FlightLab home page

---

### 🪟 STEP 2: Inject Wind Data (Windows)

**Why?** The SIH simulator doesn't publish WIND_COV messages by default. This script injects synthetic wind telemetry so your dashboard can receive "ground truth" wind.

**Open NEW PowerShell Terminal (Window #2):**

First, find your Windows gateway IP (the IP Ubuntu will send data to):

```powershell
ipconfig
```

Look for **"Ethernet adapter vEthernet (WSL)"** or **"WiFi"** section, find the **IPv4 Address** that looks like:
- `172.x.x.x` (common for WSL2)
- `192.168.x.x` (common for WiFi)

**Example output:**
```
Ethernet adapter vEthernet (WSL):
   IPv4 Address. . . . . . . . . . . : 172.30.0.1
```

**Start wind injection with YOUR IP:**

```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

**⚠️ IMPORTANT:** Replace `172.30.0.1` with YOUR actual gateway IP from ipconfig!

**✅ Expected Output:**
```
Injecting WIND_COV -> N=3.0 E=1.5 U=0.0 m/s
Sending to 172.30.0.1:14540 at 5.0 Hz
Sending heartbeats first...
Now injecting wind data. Press Ctrl+C to stop.

  25 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
  50 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
  75 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
```

**Keep this running!** Don't close this window.

---

### 🐧 STEP 3: Start PX4 Simulator (Ubuntu / WSL2)

**Open Ubuntu Terminal (or WSL2):**

You can open Ubuntu by:
- Searching "Ubuntu" in Windows Start menu
- Or typing `wsl` in PowerShell

```bash
# Stop any old PX4 processes
pkill -f px4

# Navigate to PX4
cd ~/PX4-Autopilot

# Start SIH simulator (lightweight, recommended first)
make px4_sitl sihsim_quadx
```

**✅ Expected Output:**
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

**You'll see a `pxh>` prompt — this is the PX4 console.**

---

### 🐧 STEP 4: Configure PX4 (In pxh> console)

**IMPORTANT:** First, find your Windows IP from Ubuntu side:

```bash
# In a separate Ubuntu terminal (or before starting PX4):
ip route show default | grep default | awk '{print $3}'
# This shows the Windows gateway IP, e.g., 172.30.0.1
```

Now, in the **`pxh>` prompt**, copy-paste ALL of these commands at once:

```bash
param set SIH_WIND_N 3.0
param set SIH_WIND_E 1.5
param set EKF2_MAG_TYPE 5
param set COM_ARM_MAG_ANG -1
param save
mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
mavlink stream -u 14551 -s WIND_COV -r 10
mavlink stream -u 14551 -s LOCAL_POSITION_NED -r 50
mavlink stream -u 14551 -s ATTITUDE -r 50
commander arm --force
commander takeoff
```

**⚠️ REPLACE `172.30.0.1`** with YOUR Windows IP from the `ip route` command above!

**What this does:**
- Sets simulated wind (3 m/s North, 1.5 m/s East)
- Disables magnetometer (SIH doesn't simulate it)
- Starts MAVLink UDP → Windows dashboard
- Streams wind, position, attitude at high rate
- Arms motors and takes off to 2.5m altitude

**✅ Expected Output:**
```
pxh> param set SIH_WIND_N 3.0
pxh> param set SIH_WIND_E 1.5
pxh> param set EKF2_MAG_TYPE 5
pxh> param set COM_ARM_MAG_ANG -1
pxh> param save
Parameters saved
pxh> mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
INFO  [mavlink] mode: Onboard, data rate: 4000000 B/s on udp port 14551 remote port 14540
pxh> mavlink stream -u 14551 -s WIND_COV -r 10
pxh> mavlink stream -u 14551 -s LOCAL_POSITION_NED -r 50
pxh> mavlink stream -u 14551 -s ATTITUDE -r 50
pxh> commander arm --force
INFO  [commander] Armed by user command
pxh> commander takeoff
INFO  [commander] Taking off
```

The drone should arm and lift off!

---

### 🌐 STEP 5: Connect Dashboard to PX4

**Open your browser → http://127.0.0.1:5000/px4**

1. Set connection parameters:
   - **Local bind IPv4:** `172.30.0.1` (your Windows gateway IP)
   - **UDP port:** `14540`

2. Click the **"Listen for PX4"** button (it will turn green and say "Stop Listener")

3. Wait 2-5 seconds

4. **✅ Success indicators:**
   - Top right shows green dot **"Connected · PX4"**
   - Position section shows real values (not `--`)
   - Velocity updating
   - Attitude (roll, pitch, yaw) changing
   - Wind chart shows (3.0, 1.5, 0.0) m/s

**What you should see:**
```
Position: X=0.05 Y=-0.02 Z=-2.48 m
Velocity: X=0.01 Y=0.00 Z=0.02 m/s
Attitude: Roll=0.5° Pitch=-1.2° Yaw=89.3°
Wind: N=3.00 E=1.50 U=0.00 m/s
```

**❌ If still "Waiting for PX4":**
- Check inject_wind.py is running (PowerShell Window #2)
- Verify PX4 sent `mavlink start` command (look for "INFO [mavlink]" message)
- Confirm IP address matches in all three places:
  - inject_wind.py `--host 172.x.x.x`
  - PX4 `mavlink start -t 172.x.x.x`
  - Dashboard "Local bind IPv4: 172.x.x.x"
- Check Windows Firewall isn't blocking UDP port 14540

---

### 🧠 STEP 6: Open PX4 Validation Dashboard

**Open NEW browser tab → http://127.0.0.1:5000/px4-validation**

You'll see the **PX4 Validation Dashboard** with three main sections:

#### 📊 **1. Live Wind Comparison Charts**

Three colored lines on each chart (X, Y, Z axes):
- **🟦 Blue Line**: PX4 Ground Truth (from inject_wind.py)
  - Should be steady at: X=3.0, Y=1.5, Z=0.0 m/s
- **🟥 Red Line**: PINN Neural Network Estimate
  - Tracks blue line with small error
- **🟩 Green Line**: Classical Observer Estimate
  - Also tracks blue line, may be noisier

#### 🎛️ **2. Control Panel (Top Right)**

- **Record Data** toggle: 
  - OFF: Dashboard just displays but doesn't save
  - **ON: Turn this ON to start comparison!**
- **Use PINN** toggle: 
  - ON: Use neural network
  - OFF: Only classical observer (for comparison)
- **Reset** button: Clear all recorded data and restart

#### 📈 **3. Statistics Panel (Right Side)**

Shows real-time metrics:

```
PINN Estimate
├─ Wind X: 2.98 m/s  (should be close to 3.0)
├─ Wind Y: 1.52 m/s  (should be close to 1.5)
└─ Wind Z: 0.03 m/s  (should be close to 0.0)

Classical Estimate
├─ Wind X: 3.12 m/s
├─ Wind Y: 1.48 m/s
└─ Wind Z: -0.05 m/s

Performance
├─ PINN RMSE: 0.08 m/s     (lower is better)
├─ Classical RMSE: 0.15 m/s
├─ Samples: 142            (data points recorded)
└─ PINN Latency: 2.3 ms    (inference speed)
```

---

## What You Should See (Success Indicators)

### ✅ Everything Working Correctly:

**PowerShell Window #2 (inject_wind.py):**
```
  150 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
  175 wind packets sent  wind=(3.0, 1.5, 0.0) m/s
```

**Ubuntu Terminal (PX4):**
```
pxh> INFO  [simulator_sih] Position: (0.05, -0.02, -2.48)
INFO  [commander] ARMED by command
```

**Browser - PX4 Telemetry Page:**
- Green "Connected · PX4" badge (top right)
- Position Z around -2.5m (hovering)
- Wind showing (3.0, 1.5, 0.0) m/s

**Browser - PX4 Validation Page:**
- Blue line (ground truth) flat at 3.0, 1.5, 0.0
- Red line (PINN) closely follows blue
- Green line (classical) also tracks
- PINN RMSE < 0.3 m/s (good!)
- Classical RMSE maybe 0.3-0.5 m/s
- Samples counter incrementing every second

---

## Understanding the Results

### 🧠 How PINN Estimates Wind

Your PINN model is a neural network that learned physics from training data.

**What PINN receives every 0.1 seconds:**
```
State (12 values):
├─ Position: [x, y, z]           GPS/INS
├─ Velocity: [vx, vy, vz]        GPS/INS
├─ Euler angles: [φ, θ, ψ]       IMU
└─ Angular rates: [p, q, r]      IMU

Control (4 values):
└─ Motor commands: [T, τx, τy, τz]  Throttle + torques
```

**What PINN outputs:**
```
Prediction (6 values):
├─ Acceleration: [ax, ay, az]    (not used here)
└─ Wind: [wx, wy, wz]            ← This is what we want!
```

The neural network learned:
> *"If I see position P, velocity V, attitude A, and control C, the wind must be W to cause this motion"*

### 📐 Classical Observer (Comparison Baseline)

Uses Newton's second law + drag:

```python
# Simple algebraic equation
wind_estimate = velocity + (measured_accel - commanded_accel) / drag_coefficient
```

**Pros:** Fast, no training needed  
**Cons:** Assumes constant drag, sensitive to noise

### 📊 Ground Truth (What We're Comparing Against)

Comes from two sources:
1. **inject_wind.py**: Sends (3.0, 1.5, 0.0) m/s to dashboard
2. **PX4 params**: SIH_WIND_N=3.0, SIH_WIND_E=1.5 affects simulated dynamics

These should match! The dashboard compares PINN & Classical against this truth.

---

## Experiments to Try

### 🔬 1. Wind Step Change

Test how fast PINN adapts to sudden wind changes.

**In PowerShell Window #2:**
```powershell
# Press Ctrl+C to stop inject_wind.py
# Restart with strong wind:
python inject_wind.py --wind-n 5.0 --wind-e 2.5 --host 172.30.0.1
```

**In Ubuntu pxh>:**
```bash
param set SIH_WIND_N 5.0
param set SIH_WIND_E 2.5
```

**Watch PX4 Validation page:**
- Blue line jumps from 3.0 → 5.0 m/s
- How fast does red line (PINN) catch up?
- Does green line (classical) overshoot?

---

### 🔬 2. Gusty Conditions

Add random turbulence:

**PowerShell:**
```powershell
python inject_wind.py --wind-n 3.0 --wind-e 1.5 --gust --host 172.30.0.1
```

Wind will randomly vary ±1 m/s. Watch which estimator handles noise better!

---

### 🔬 3. Flight Maneuvers

Make the drone move while estimating wind.

**In pxh>:**
```bash
# Fly forward
commander mode offboard
commander velocity 1 0 0

# Fly in circle
commander mode loiter
```

Does wind estimation stay accurate during motion?

---

### 🔬 4. No PINN Comparison

Test classical-only performance.

**On PX4 Validation page:**
- Toggle **"Use PINN"** to OFF
- Click **Reset**
- Watch only green line (classical)

Compare RMSE with PINN enabled vs disabled.

---

## Troubleshooting

### ❌ "PINN model not found"

**Problem:** Dashboard can't find `results/pinn_model.pt`

**Fix:**
```powershell
# Check if model exists:
dir results\pinn_model.pt

# If missing, train it (takes 5-10 minutes):
python pinn_quadrotor.py
```

---

### ❌ "Waiting for PX4..." (Dashboard never connects)

**Problem:** MAVLink packets not reaching Windows from Ubuntu

**Checklist:**

1. **Verify inject_wind.py is running:**
   ```
   Should see: "X wind packets sent" incrementing
   ```

2. **Check IP address in ALL three places match:**
   
   **Windows (find your IP):**
   ```powershell
   ipconfig | findstr /C:"IPv4"
   ```
   
   **inject_wind.py:**
   ```powershell
   --host 172.30.0.1  ← Should match your IP
   ```
   
   **PX4 pxh>:**
   ```bash
   mavlink status
   # Look for: "transport protocol: UDP (172.30.0.1:14540)"
   ```
   
   **Dashboard:**
   ```
   Local bind IPv4: 172.30.0.1  ← Should match
   ```

3. **Windows Firewall:**
   ```powershell
   # Temporarily disable to test:
   netsh advfirewall set allprofiles state off
   
   # Re-enable after:
   netsh advfirewall set allprofiles state on
   ```

4. **Restart MAVLink in PX4:**
   ```bash
   # In pxh>
   mavlink stop -u 14551
   mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard
   mavlink stream -u 14551 -s WIND_COV -r 10
   ```

---

### ❌ "PX4 Validation shows `--` or no data"

**Problem:** Dashboard connected but validation not updating

**Fix:**

1. **Turn ON "Record Data" toggle** (top right of validation page)

2. **Wait 10-15 seconds** for data to accumulate

3. **Check PX4 Telemetry page first:**
   - Go to http://127.0.0.1:5000/px4
   - Verify "Connected · PX4" (green)
   - Wind should show (3.0, 1.5, 0.0)
   
   If telemetry page works but validation doesn't:
   - Refresh validation page (F5)
   - Click Reset button
   - Toggle Record Data OFF then ON

4. **Check browser console:**
   - Press F12 in browser
   - Look for errors in Console tab
   - Any red errors? Share them for debugging

---

### ❌ PX4 won't ARM

**Problem:** `commander arm --force` fails

**Common causes:**

**1. Magnetometer check failing:**
```bash
# In pxh>
param set EKF2_MAG_TYPE 5
param set COM_ARM_MAG_ANG -1
param save
reboot
```

**2. EKF not initialized:**
```bash
# Wait 30 seconds after PX4 starts, then:
commander arm --force
```

**3. Check arming status:**
```bash
commander status
# Look for "Arming: DENIED" and reason
```

---

### ❌ No wind telemetry / WIND_COV missing

**Problem:** Dashboard shows "PX4 has not reported WIND_COV"

**Fix:**

**1. Restart inject_wind.py with correct host:**
```powershell
# Press Ctrl+C
python inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

**2. Enable WIND_COV stream in PX4:**
```bash
# In pxh>
mavlink stream -u 14551 -s WIND_COV -r 10

# Verify it's streaming:
mavlink status
# Should list: "WIND_COV (rate: 10 Hz)"
```

**3. Check if MAVLink is running:**
```bash
mavlink status
# Should show: "instance #0: mode: Onboard, data rate: 4000 B/s"
```

---

### ❌ PINN estimates are way off (RMSE > 2.0 m/s)

**Problem:** PINN not trained properly or wrong model loaded

**Checklist:**

1. **Model trained correctly?**
   ```powershell
   # Check training log:
   cat results\results.json
   # Look for: "train_loss": 0.001  (should be < 0.01)
   ```

2. **Model dimensions match?**
   - PINN expects 10-step history (K=10)
   - If you changed training, may need to retrain

3. **Retrain from scratch:**
   ```powershell
   # Backup old model:
   move results\pinn_model.pt results\pinn_model_old.pt
   
   # Train new:
   python pinn_quadrotor.py --epochs 500
   ```

---

### ❌ Dashboard crashes / Python errors

**Problem:** Server throws exception

**Common fixes:**

```powershell
# 1. Check Python version (need 3.8+):
python --version

# 2. Reinstall dependencies:
pip install -r requirements.txt

# 3. Check for missing modules:
python -c "import torch; import flask; import numpy; import pymavlink"

# 4. Restart dashboard:
# Press Ctrl+C in dashboard window
python app.py
```

---

## Alternative: Use Gazebo (More Realistic Physics)

If you have Gazebo Classic installed, you can use full 3D physics simulation.

### Install Gazebo Classic (Ubuntu)

```bash
sudo apt-get update
sudo apt-get install gazebo11 libgazebo11-dev
```

### Apply Wind Patch

```bash
cd ~/PX4-Autopilot

# Apply FlightLab wind configuration
git apply --ignore-space-change --ignore-whitespace \
  ~/PINN_project_package/simulation/px4/flightlab-windy.patch
```

This patches the Gazebo model to include 1.5 m/s steady wind.

### Launch Gazebo

```bash
# Option 1: With GUI (can see drone flying)
make px4_sitl gazebo_windy

# Option 2: Headless (faster, no GUI)
HEADLESS=1 make px4_sitl gazebo_windy
```

Then follow same PX4 configuration steps (Step 4).

**Advantages of Gazebo:**
- Full aerodynamic drag model
- 3D visualization of drone
- More realistic physics
- Can add obstacles, terrain

**Disadvantages:**
- Slower than SIH
- Requires GPU for GUI
- More complex setup

---

## Stopping Everything Safely

**Always stop in this order to avoid orphan processes:**

### 1. Stop PX4 (Ubuntu)
```bash
# In PX4 terminal, press: Ctrl+C
# Or in pxh>:
shutdown
```

### 2. Stop inject_wind.py (Windows PowerShell #2)
```
Press: Ctrl+C
```

### 3. Stop Dashboard (Windows PowerShell #1)
```
Press: Ctrl+C
```

### Force Kill if Needed

**Windows:**
```powershell
Get-Process python | Stop-Process -Force
```

**Ubuntu:**
```bash
pkill -f px4
killall gzserver gzclient  # If using Gazebo
```

---

## Next Steps & Advanced Usage

### 📊 Export Data for Analysis

**On PX4 Validation page:**
1. Let recording run for 2-3 minutes
2. Click **"Export CSV"** button (if implemented)
3. Analyze in Excel/MATLAB/Python

### 🔬 Train PINN on Real PX4 Flights

Collect diverse flight data:

```bash
# Fly different patterns with different winds
# After each flight, find ULog:
cd ~/PX4-Autopilot/build/px4_sitl_default/logs/
ls -lt | head -n 5

# Copy to Windows:
cp [latest].ulg /mnt/c/Users/Prajwal\ K/OneDrive/Desktop/
```

Then retrain PINN with real data!

### 📈 Compare Multiple Models

Train different PINN architectures:
- Vary hidden layer size (h=64, 128, 256)
- Change window size (K=5, 10, 20)
- Add dropout for robustness

Compare all in PX4 Validation dashboard.

---

## Summary

**You now have a complete research testbed!**

✅ Real-time PX4 simulator connection  
✅ Live PINN neural network wind estimation  
✅ Ground truth comparison dashboard  
✅ Classical observer baseline  
✅ Flight data recording  
✅ Multiple wind conditions testing  

This is the same setup used in **published research papers** for validating learning-based estimators! 🎉

**Your PINN is now running against a real autopilot in real-time!**

---

## Quick Reference Commands

### Windows - Start Dashboard
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python app.py
```

### Windows - Inject Wind
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

### Ubuntu - Start PX4
```bash
cd ~/PX4-Autopilot
make px4_sitl sihsim_quadx
```

### PX4 Console (pxh>) - Full Setup
```bash
param set SIH_WIND_N 3.0; param set SIH_WIND_E 1.5; param set EKF2_MAG_TYPE 5; param set COM_ARM_MAG_ANG -1; param save; mavlink start -u 14551 -o 14540 -t 172.30.0.1 -m onboard; mavlink stream -u 14551 -s WIND_COV -r 10; mavlink stream -u 14551 -s LOCAL_POSITION_NED -r 50; mavlink stream -u 14551 -s ATTITUDE -r 50; commander arm --force; commander takeoff
```

### Dashboard URLs
- Home: http://127.0.0.1:5000
- PX4 Telemetry: http://127.0.0.1:5000/px4
- **PX4 Validation: http://127.0.0.1:5000/px4-validation** ← Main dashboard
- Live Simulator: http://127.0.0.1:5000/live

---

**Happy Testing! 🚁**
