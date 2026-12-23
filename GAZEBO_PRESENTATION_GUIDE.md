# 🎯 Gazebo Presentation Setup Guide

## ✅ Prerequisites Check
- Ubuntu 24.04 WSL2 with Gazebo Harmonic 8.16.0 ✓
- PX4-Autopilot in ~/PX4-Autopilot ✓
- FlightLab PINN project ready ✓

---

## 🚀 Complete Presentation Setup

### Terminal 1: Start Gazebo + PX4
```bash
wsl -d Ubuntu-24.04
cd ~/PX4-Autopilot
make px4_sitl gz_x500
```

**What you'll see:**
- Gazebo 3D window opens with quadcopter
- PX4 console shows sensor initialization
- Warnings about "No GCS connection" are normal

---

### Terminal 2: Start FlightLab Dashboard (Windows PowerShell)
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python dashboard.py
```

**Then open in browser:**
- Main Dashboard: http://localhost:5000
- PX4 Validation: http://localhost:5000/px4-validation
- Wind Dynamics: http://localhost:5000/wind-dynamics

---

### Terminal 3: Inject Wind (Ubuntu 24.04)
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"
python3 scripts/inject_wind.py --wind-n 5.0 --wind-e 2.0 --host 127.0.0.1
```

**What it does:**
- Sends continuous wind data to PX4 via MAVLink
- Wind North: 5.0 m/s, Wind East: 2.0 m/s
- Updates every 1 second

---

### Terminal 4: Automated Flight Patterns (Ubuntu 24.04)
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"
python3 scripts/move_drone.py --pattern circle --size 15 --altitude 3.0 --loop
```

**Available patterns:**
- `square` - Fly square pattern
- `circle` - Fly circular pattern
- `figure8` - Fly figure-8 pattern
- Add `--loop` for continuous flight

---

## 🎬 Presentation Flow

### Demo Sequence:
1. **Show Gazebo Window**
   - Point out 3D environment
   - Show quadcopter model with spinning rotors
   - Mention: "Using Gazebo Harmonic, industry-standard simulator"

2. **Show FlightLab Dashboard**
   - Open PX4 Validation dashboard
   - Show real-time telemetry: position, velocity, attitude
   - Point out flight mode (Manual → Position → Auto)

3. **Inject Wind**
   - Start wind injection in Terminal 3
   - Show Wind Dynamics dashboard updating in real-time
   - Explain: "PINN model estimating wind from IMU + GPS data"

4. **Automated Flight**
   - Start circular pattern in Terminal 4
   - Watch drone takeoff and fly in Gazebo
   - Show dashboard tracking position and wind estimates
   - Mention: "Autonomous flight under turbulent conditions"

5. **Key Points to Highlight:**
   - Physics-informed neural network learning wind dynamics
   - Real-time estimation during flight
   - Integration with industry-standard tools (PX4 + Gazebo)
   - Potential applications: drone delivery, search & rescue

---

## 🎨 Tips for Best Visual Impact

### Gazebo Window:
- Position camera to follow drone (already set up)
- Keep GUI visible showing physics engine
- Zoom level: medium distance for best view

### Browser Windows:
- Split screen: Gazebo left, Dashboard right
- Use full-screen browser (F11) for clean look
- Keep Wind Dynamics dashboard visible for real-time graphs

### Timing:
- Let each demo run 30-60 seconds before switching
- Circular pattern looks most impressive
- Wind injection shows clear effect on trajectory

---

## 📊 What Each Dashboard Shows

### PX4 Validation Dashboard
- **Position Plot**: North/East coordinates (shows flight path)
- **Altitude**: Real-time height tracking
- **Velocity**: Speed in 3D space
- **Attitude**: Roll, pitch, yaw angles
- **Flight Mode**: Manual/Position/Auto/Offboard
- **Connection Status**: MAVLink heartbeat indicator

### Wind Dynamics Dashboard
- **Wind Estimate**: PINN-predicted wind North/East
- **Wind History**: Time series of wind estimates
- **Turbulence Intensity**: Statistical analysis
- **Correlation**: Wind vs Position deviation

---

## 🔧 Troubleshooting

### "No connection to the GCS"
- **Normal!** This warning appears until dashboard connects
- Disappears once you open http://localhost:5000/px4-validation

### "bind failed: Address already in use"
- **Normal!** PX4 already has MAVLink ports open
- Doesn't affect functionality

### Gazebo window not showing
- Check if Gazebo GUI opened in background
- Try: `wsl -d Ubuntu-24.04 bash -c "gz sim --version"`
- Restart: Close all terminals and start fresh

### Dashboard shows "Waiting for data..."
- Ensure PX4 is running (Terminal 1)
- Check MAVLink connection: port 14550
- Verify gateway IP if needed: 172.30.0.1

### Wind injection not working
- Confirm PX4 is receiving data: check PX4 console
- Try alternate host: `--host 172.30.0.1`
- Check pymavlink installed: `python3 -m pip show pymavlink`

---

## 🎓 Key Technical Points for Q&A

**Q: Why use PINN instead of traditional wind estimation?**
A: PINNs incorporate physics equations directly into the loss function, requiring less training data and providing physically consistent predictions.

**Q: How accurate is the wind estimation?**
A: We achieve <0.5 m/s error on simulated data with limited training samples (see results/table.md)

**Q: Can this work on real drones?**
A: Yes! The model is trained on simulation but designed to transfer to real hardware. We use PX4 firmware which runs on actual flight controllers.

**Q: What sensors are needed?**
A: Standard IMU (accelerometer + gyroscope) + GPS. No additional wind sensors required.

**Q: What's the computational cost?**
A: Neural network inference runs at 10-20 Hz on embedded systems like Raspberry Pi or Jetson Nano.

---

## 📝 Commands Quick Reference

```bash
# Start Gazebo + PX4
wsl -d Ubuntu-24.04
cd ~/PX4-Autopilot && make px4_sitl gz_x500

# Start Dashboard (Windows)
python dashboard.py

# Inject Wind
python3 scripts/inject_wind.py --wind-n 5.0 --wind-e 2.0 --host 127.0.0.1

# Fly Pattern
python3 scripts/move_drone.py --pattern circle --size 15 --altitude 3.0 --loop

# Different wind speeds
python3 scripts/inject_wind.py --wind-n 8.0 --wind-e 3.0 --host 127.0.0.1  # Strong
python3 scripts/inject_wind.py --wind-n 2.0 --wind-e 1.0 --host 127.0.0.1  # Light

# Different patterns
python3 scripts/move_drone.py --pattern square --size 20 --altitude 5.0
python3 scripts/move_drone.py --pattern figure8 --size 10 --altitude 2.5 --loop
```

---

## 🎯 Success Checklist

Before presentation:
- [ ] Gazebo opens and shows quadcopter
- [ ] Dashboard connects and shows telemetry
- [ ] Wind injection updates Wind Dynamics dashboard
- [ ] Automated flight works in Gazebo
- [ ] All graphs updating in real-time
- [ ] Understand key technical points above

Good luck with your mini project presentation! 🚀✨
