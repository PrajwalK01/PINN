# FlightLab - Professional Project Structure

## 📁 Organized Folders

```
PINN_project_package/
├── 📄 Core Application
│   ├── app.py                    # Main Flask server
│   ├── pinn_quadrotor.py         # PINN model training
│   ├── turbulence_model.py       # Advanced turbulence simulation
│   └── dashboard.py              # Legacy dashboard (keep for tests)
│
├── 📂 scripts/                   # Utility scripts
│   ├── inject_wind.py            # MAVLink wind injection
│   ├── move_drone.py             # Automated flight patterns
│   ├── gazebo_bridge.py          # Gazebo integration
│   ├── ulg_to_dataset.py         # ULog converter
│   ├── inspect_logs.py           # Log inspection
│   ├── integrate_turbulence.py   # Turbulence setup
│   └── setup_advanced_features.py # Feature installer
│
├── 📂 dashboards/                # Dashboard modules
│   ├── live_simulator/           # Real-time PINN simulation
│   ├── wind_dynamics/            # Wind analysis
│   ├── px4_telemetry/            # PX4 MAVLink telemetry
│   ├── px4_validation/           # PINN validation vs PX4
│   └── flight_replay/            # Flight log replay
│
├── 📂 docs/                      # Documentation
│   ├── PX4_SETUP_GUIDE.md        # PX4 SITL setup
│   ├── ADVANCED_FEATURES.md      # Turbulence models
│   └── COMMANDS.md               # Command reference
│
├── 📂 tests/                     # Test scripts
│   ├── test_api.py               # API tests
│   ├── test_turbulence_integration.py
│   └── test_turbulence_live.py
│
├── 📂 static/                    # Frontend assets
│   ├── css/                      # Stylesheets
│   ├── js/                       # JavaScript
│   └── index.html                # Landing page
│
├── 📂 results/                   # Training & experiment results
│   ├── pinn_model.pt             # Trained PINN weights
│   ├── results.json              # Training metrics
│   └── experiments/              # Experiment logs
│
├── 📂 data/                      # Training datasets
│   ├── sim/                      # Simulation data
│   └── real/                     # Real flight logs
│
├── 📂 figures/                   # Paper figures
│   ├── architecture.png
│   ├── wind_estimate.png
│   └── ...
│
└── 📄 Documentation
    ├── README.md                 # Project overview
    ├── RUN.md                    # Quick start guide
    └── requirements.txt          # Python dependencies
```

---

## 🚀 How to Run (Updated Paths)

### Terminal 1: FlightLab Server
```powershell
python app.py
```

### Terminal 2: PX4 Simulation (Ubuntu)
```bash
cd ~/PX4-Autopilot
make px4_sitl none_iris
```

### Terminal 3: Wind Injection
```powershell
python scripts/inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
```

### Terminal 4: Drone Movement (Optional)
```powershell
python scripts/move_drone.py --pattern circle --size 10 --loop
```

---

## 📊 PX4 Validation Dashboard Workflow

### Step 1: Start Validation
1. Open: http://127.0.0.1:5000/px4-validation
2. Click **"Listen for PX4"** button
3. Wait for "PX4: Connected" status
4. Toggle **"Record Data"** switch ON

### Step 2: Collect Data
- Dashboard automatically records:
  - **PX4 Ground Truth** (WIND_COV messages from simulator)
  - **PINN Estimate** (your trained neural network)
  - **Classical Observer** (drag-based wind estimation)
- Real-time metrics update:
  - RMSE, MAE, Max Error
  - R² Score (coefficient of determination)
  - Per-component analysis (x, y, z)
  - Sample count

### Step 3: Monitor Real-Time
**Charts show:**
- Wind components over time (3 lines: PX4, PINN, Classical)
- Error trends
- Statistical validation

**Metrics displayed:**
- Overall RMSE, MAE, R²
- Per-component errors (x, y, z)
- Error percentiles (50th, 75th, 90th, 95th, 99th)
- Statistical significance tests (if >30 samples)

### Step 4: Export Data
- Click **"Export CSV"** button
- Downloads: `px4_validation_YYYYMMDD_HHMMSS.csv`

**CSV contains:**
```csv
timestamp,px4_wind_x,px4_wind_y,px4_wind_z,pinn_wind_x,pinn_wind_y,pinn_wind_z,classical_wind_x,classical_wind_y,classical_wind_z,error_magnitude
1.234,3.0,1.5,0.0,2.98,1.52,0.01,2.85,1.48,0.02,0.025
1.334,3.0,1.5,0.0,3.01,1.49,0.01,2.87,1.47,0.03,0.018
...
```

### Step 5: Analyze Results
Use exported CSV for:
- Python analysis (pandas, matplotlib)
- Excel charts
- Research paper figures
- Statistical validation
- Model comparison

---

## 🧹 Removed Files

**Deleted (unnecessary):**
- ✅ verify_fixes.py
- ✅ test_px4_validation_fix.py
- ✅ verify_dashboard.py
- ✅ start_gazebo.sh
- ✅ start_flightlab.bat
- ✅ launch_gazebo_terminal.bat
- ✅ px4_commands.txt
- ✅ All duplicate/temporary docs

**Kept (important):**
- ✅ dashboard.py (used by tests)
- ✅ All core modules
- ✅ All dashboards
- ✅ Training results

---

## 📦 Clean Project Status

**Total folders:** 11  
**Core Python files:** 4  
**Scripts:** 7  
**Dashboards:** 5  
**Tests:** 3  
**Documentation:** 5  

**Everything organized and professional!** ✨

---

## 🎯 Next Steps

1. Run validation tests with PX4
2. Export CSV data
3. Analyze PINN accuracy
4. Generate paper figures
5. Write research paper!

🚁✨
