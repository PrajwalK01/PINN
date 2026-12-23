# 🎬 Quick Start - Mini Project Presentation

## Open 4 Terminals and Run These Commands:

### Terminal 1: Gazebo + PX4 (Ubuntu 24.04)
```bash
wsl -d Ubuntu-24.04
cd ~/PX4-Autopilot
make px4_sitl gz_x500
```
**Keep this running - Gazebo window will open**

---

### Terminal 2: FlightLab Dashboard (Windows PowerShell)
```powershell
cd "C:\Users\Prajwal K\OneDrive\Desktop\PINN_project_package"
python dashboard.py
```
**Open browser:** http://localhost:5000/px4-validation

---

### Terminal 3: Inject Wind (Ubuntu 24.04)
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"
python3 scripts/inject_wind.py --wind-n 5.0 --wind-e 2.0 --host 127.0.0.1
```
**Note:** Use `python3`, not `python` on Ubuntu 24.04
**Keep running - sends continuous wind data**

---

### Terminal 4: Automated Flight (Ubuntu 24.04)
```bash
wsl -d Ubuntu-24.04
cd "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package"
python3 scripts/move_drone.py --pattern circle --size 15 --altitude 3.0 --loop
```
**Watch the drone fly in circles!**

---

## ✅ Success Checklist

- [ ] Gazebo window showing 3D quadcopter
- [ ] Dashboard at http://localhost:5000/px4-validation shows telemetry
- [ ] Wind Dynamics graphs updating
- [ ] Drone flying circular pattern in Gazebo
- [ ] All terminals running without errors

---

## 🎯 What to Show During Presentation

1. **Gazebo Window** - "Industry-standard 3D simulator"
2. **Dashboard Telemetry** - "Real-time position, velocity, attitude"
3. **Wind Estimates** - "PINN neural network estimating wind from sensors"
4. **Autonomous Flight** - "Automated patterns under turbulent conditions"
5. **Applications** - "Drone delivery, search & rescue, inspection"

---

## 🛑 To Stop Everything

Press **Ctrl+C** in each terminal (order doesn't matter)

---

**Full Details:** See `GAZEBO_PRESENTATION_GUIDE.md`
