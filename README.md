# FlightLab: Physics-Informed Neural Networks for Quadrotor Wind Estimation

**Bachelor of Engineering project - Prajwal K**
**Status: Research prototype; manuscript results under reproducibility review**

FlightLab is a research prototype for quadrotor dynamics and wind estimation. It combines physics-informed and data-driven models, flight-log tools, visualization dashboards, and exploratory multi-vehicle graph-learning code. Some saved experiments are not reproducible from the current source; do not treat every archived metric as a validated result.

---

## 🎯 Key Contributions

### 1. Exploratory Multi-Vehicle GNN
- The repository includes a three-vehicle graph-learning prototype.
- An archived result reports 0.6234 m/s²; its mixed sample files do not establish trajectory-independent splits, so that result remains invalid for comparison.
- The current pipeline generates seeded per-trajectory archives and holds out entire trajectories. A smoke test passed, but the full multi-seed comparison has not yet been run and no GNN performance claim is made.

Recreate the trajectory archives and run a single-seed comparison:

```powershell
python -m experiments.generate_multi_vehicle_data
python -m experiments.train_gnn --seed 0 --epochs 50
```

### 2. Research and Visualization Tools
- 5 interactive dashboards with professional aerospace UI
- Model inference and wind-estimation visualization
- PX4 MAVLink integration for live telemetry
- Multiple replay formats: ULog, TLOG, NPZ, CSV
- Web-based visualization with WebGL 3D rendering

### 3. Real-Flight Data
- The repository contains 11 real flight trajectories and multiple evaluation archives.
- Saved RMSE summaries (0.321/0.373 and 0.5472/0.5538 m/s²) come from different protocols and are not interchangeable.
- A corrected full-acceleration LOO runner is available; a fresh complete run is still pending, so no consolidated real-flight comparison is claimed.

### 4. Archived Synthetic Experiments
- Multiple architectures tested: MLP, PINN, Residual PINN, GNN
- Five-seed synthetic comparison and a separate three-seed high-data experiment
- Results and their limitations are described in [the manuscript draft](paper/Prajwal_PINN_IEEE_ICRA.tex)

---

## 📊 Honest Performance Summary

**What Is Supported:**
- ✅ Archived five-seed synthetic comparison: TCN 0.924±0.458, PINN 1.290±0.593, MLP 1.296±0.605 m/s² (not yet reproduced with the current runner)
- ✅ The manuscript figures are generated from saved experiment JSON files
- ✅ Flight-log parsing, dashboard, and model prototypes are present

**What We Learned:**
- ⚖️ PINN achieves **comparable** performance to MLP (not consistently better)
- ⚖️ These archives do not establish a general advantage from physics priors
- ⚖️ High variance across random seeds requires careful evaluation
- ⚠️ The GNN pilot result remains unvalidated until a multi-seed run is completed on the corrected pipeline

**Academic Positioning:**
Publication readiness is not established. The manuscript is a generic IEEE-style draft, not a confirmed venue submission. See [the submission checklist](paper/SUBMISSION_CHECKLIST.md) for unresolved experiment, authorship, similarity-check, and venue requirements.
---

## Recent Updates (Jan 2027)

### Current Validation Status
- The current synthetic, real-flight, and graph-learning runners have passed bounded smoke tests, not complete research evaluations.
- Earlier archives have unresolved provenance and are not confirmed comparative results.
- See [the project status](FINAL_STATUS.md) and [the tests](tests/test_experiment_pipelines.py) for current evidence.

### System Features
- **5 Interactive Dashboards:** Live simulation, wind dynamics, PX4 telemetry, flight replay, validation
- **Model Inference:** Wind-estimation inference prototype
- **Professional UI:** Aerospace-themed glass-morphism design
- **Multi-Format Support:** ULog, TLOG, NPZ, CSV flight logs
- **Real-Flight Logs:** Data loading and offline analysis tools are included

## Key Features

- **PINN Inference**: Trained neural network estimates wind in the dashboard prototype
- **Professional UI**: Sky-blue aerospace theme with responsive glass-morphism design
- **Error Tracking**: 100-step rolling RMSE with CSV export for analysis
- **Toggle Comparison**: Switch between PINN and classical algebraic observer
- **Live 3D Visualization**: WebGL flight path with wind field rendering
- **Multi-Format Replay**: ULog, TLOG, NPZ, and CSV flight log support
- **Performance Monitoring**: Latency tracking and inference benchmarks
- **PX4 Integration**: Real-time validation against PX4 SITL ground truth

## Quick Start

### Installation

From the project directory:

```powershell
# Create virtual environment (Python 3.11)
py -3.11 -m venv pinn-env
.\pinn-env\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### Train PINN Model

```powershell
# Quick training (400 iterations, ~66 seconds)
python pinn_quadrotor.py --quick

# Full training (1500 iterations, multiple seeds)
python pinn_quadrotor.py
```

**Output**: Trained model saved to `results/pinn_model.pt` (101 KB)

### Launch Dashboard

```powershell
# Default port 5000
python app.py

# Custom port
python app.py --port 8080
```

**Access**: [http://127.0.0.1:5000](http://127.0.0.1:5000)

## Dashboard Views

### 1. **Live Simulator** (`/live`)
Real-time flight simulation with PINN wind estimation:
- Waypoint tracking in steady +X wind field
- **PINN Toggle**: Switch between neural network and classical observer
- **Error Metrics**: Wind RMSE, position tracking, altitude
- **Performance**: PINN inference latency display (<10ms target)
- **CSV Export**: Download error logs for offline analysis
- Controls: Wind speed, drone mass, compensation toggle, gust injection

### 2. **Wind Dynamics** (`/wind`)
Interactive 3D wind field visualization:
- WebGL orbit/zoom controls
- Procedural air tracers showing flow
- Live equations and component histories
- Drag response analysis

### 3. **PX4 Telemetry** (`/px4`)
Read-only MAVLink monitoring:
- UDP listener on loopback/private interface
- Live position tracking and attitude
- Wind estimation from `WIND_COV` messages
- No commands transmitted (read-only)

The movement-pattern utility is preview-only and does not connect to a vehicle:

```powershell
python scripts\move_drone.py --pattern circle --size 10 --altitude 2.5
```

### 4. **Flight Replay** (`/replay`)
Offline flight log analysis:
- Formats: `.ulg` (PX4), `.tlog` (Mission Planner), `.npz`, `.csv`
- 3D trajectory visualization
- Timestamped channel plots
- Multi-episode CSV support

To create model-evaluation NPZ files from raw PX4 logs, pass the input directory explicitly:

```powershell
python scripts\ulg_to_dataset.py --log-dir C:\path\to\ulg-logs
```

Existing output files are preserved unless `--overwrite` is supplied.

## PINN Model Performance

**Architecture**: 3-layer MLP with 10-step feature window
- Input: 60D (10 steps × 6 features: velocity, thrust, attitude)
- Output: 6D (3 acceleration + 3 wind components)
- Physics loss + smoothness regularization

### Benchmark Results Summary

**Five-seed synthetic comparison (archived outputs):**
- TCN: 0.924 ± 0.458 m/s²
- LSTM: 1.275 ± 0.554 m/s²
- PINN: 1.290 ± 0.593 m/s²
- MLP: 1.296 ± 0.605 m/s²
- The archived JSON omits run IDs, so paired inference cannot be verified. Unpaired Welch sensitivity tests give TCN vs PINN p=0.359 and PINN vs MLP p=0.990 (five values per model; exploratory only).

**Separate high-data sweep (three seeds):** 10, 20, and 50 trajectories; the archived strong-residual model does not consistently outperform the MLP and has high variance.

The real-flight files report different protocols, and the repaired GNN runner still needs a full multi-seed evaluation. Neither is presented here as a confirmed model comparison. See the [submission checklist](paper/SUBMISSION_CHECKLIST.md) for publication blockers.

## API Endpoints

### Live Simulator

```bash
# Get current state (includes PINN data)
GET /api/state

# Control simulator
POST /api/control
{
 "wind_speed": 2.5, # 0-4 m/s
 "mass_kg": 1.5, # 0.5-3.0 kg
 "comp": true, # Wind compensation
 "use_pinn": true, # Toggle PINN estimator
 "gust": false, # Inject gust
 "reset": false # Reset simulation
}

# Export error log as CSV
GET /api/errors/export

# Get performance statistics
GET /api/performance
```

## Error Tracking & Export

The dashboard automatically logs wind estimation errors:

**Tracked Metrics**:
- Wind estimation error (RMSE)
- True vs estimated wind vectors
- Estimator mode (PINN or Classical)
- Inference latency

**Export Format** (CSV):
```csv
time,wind_error,mode,true_wind_x,true_wind_y,true_wind_z,estimated_wind_x,estimated_wind_y,estimated_wind_z
0.1,0.234,PINN,1.5,0.0,0.0,1.734,0.012,-0.023
0.2,0.189,PINN,1.5,0.0,0.0,1.689,0.008,-0.015
...
```

**Usage**: Click " Export Error Log (CSV)" button in Live Simulator dashboard

## Professional Design

## Professional Design

**Color Scheme**: Aerospace-inspired with sky-blue primary and parrot-green accents
- Sky Blue Gradient: `#00B4DB → #0083B0` (primary actions, PINN data)
- Parrot Green: `#00D084` (success states, flight path, filtered estimates)
- Warning Amber: `#F59E0B` (waypoints, distance metrics)
- Deep Navy: `#0F172A` (professional background)

**UI Features**:
- Glass-morphism panels with backdrop blur
- Smooth gradient transitions and hover effects
- Responsive grid layouts (desktop, tablet, mobile)
- Real-time chart updates with WebGL acceleration
- Tabular metrics with color-coded values

## Testing

Run unit tests:

```powershell
python -m unittest discover -s tests -v
```

## Advanced: Gazebo + PX4 Integration

### Setup PX4 with Wind Plugin

Install PX4 on Ubuntu 24.04 (WSL or native):

```bash
# Clone PX4
cd ~
git clone --recursive https://github.com/PX4/PX4-Autopilot.git
cd PX4-Autopilot

# Apply FlightLab wind patch
git apply --ignore-space-change --ignore-whitespace \
 "/mnt/c/Users/Prajwal K/OneDrive/Desktop/PINN_project_package/simulation/px4/flightlab-windy.patch"

# Build with Gazebo + wind model
make px4_sitl gz_x500_windy
```

**Patch Details**: Modifies Gazebo wind from 5 m/s to 1.5 m/s steady +X, enables wind on X500 body link

### Record ULog with Wind Data

```bash
# Launch PX4 SITL with Gazebo
make px4_sitl gz_x500_windy

# In QGroundControl: Plan mission, arm, takeoff
# Wind forces will affect flight trajectory

# After flight, find ULog in:
# ~/PX4-Autopilot/build/px4_sitl_default/logs/
```

### Replay in Dashboard

1. Navigate to Flight Replay: `http://127.0.0.1:5000/replay`
2. Upload `.ulg` file
3. Dashboard extracts `vehicle_local_position` and `estimator_wind`
4. Run PINN inference on historical data (future feature)
5. Compare PINN vs PX4 EKF wind estimates

## PX4 Live Telemetry

**Optional**: Monitor live PX4 MAVLink stream

```bash
# In PX4 console (after SITL starts)
mavlink start -u 14581 -o 14540 -t <dashboard-ip> -m onboard
```

**Dashboard Setup**:
1. Go to PX4 Telemetry view
2. Set Local bind IP (127.0.0.1 for local, or WSL gateway IP)
3. Click "Listen on UDP 14540"
4. View live position, attitude, and wind data

**Safety**: Read-only listener, never sends commands

## ArduPilot SITL Integration

### Setup (WSL2 Ubuntu)

```bash
# One-time setup
cd ~
git clone --recurse-submodules https://github.com/ArduPilot/ardupilot
cd ardupilot
Tools/environment_install/install-prereqs-ubuntu.sh -y
. ~/.profile
./waf configure --board sitl
./waf copter
```

### Run Simulation

```bash
# Start SITL
cd ~/ardupilot
./Tools/autotest/sim_vehicle.py -v ArduCopter -f quad --no-mavproxy -w

# In Mission Planner (Windows):
# - Connect to TCP 127.0.0.1:5760
# - Plan mission, record .tlog
```

### Replay TLOG

Upload `.tlog` files in Flight Replay dashboard for offline analysis

## Flight Log Formats

### Supported Formats

| Format | Extension | Source | Features |
|--------|-----------|--------|----------|
| PX4 ULog | `.ulg` | PX4 Autopilot | Position, velocity, wind estimate |
| Mission Planner | `.tlog` | ArduPilot | GPS telemetry, converted to local frame |
| NumPy Archive | `.npz` | Custom | Full control over data arrays |
| CSV | `.csv` | Generic | Multi-episode support |

### CSV Format Requirements

**Required columns**:
```csv
time,pos_x,pos_y,pos_z,vel_x,vel_y,vel_z
0.0,0.0,0.0,0.0,0.0,0.0,0.0
0.1,0.05,0.0,0.05,0.5,0.0,0.5
...
```

**Optional columns**:
- `accel_x, accel_y, accel_z` - Acceleration
- `true_wind_x, true_wind_y, true_wind_z` - Reference wind
- `ekf_wind_x, ekf_wind_y, ekf_wind_z` - Estimated wind
- `episode` - Multi-flight identifier

**Limits**: 16 MB upload, 128 MB expanded, 1200 points per plot

## Safety & Limitations

**Use Responsibly**:
- Dashboard observer/controller are research demonstrations only
- Do not use for real aircraft operation
- PX4 telemetry is read-only (never sends commands)
- Wind estimation requires independent ground truth for validation

**Research Limitations (Honest Assessment)**:
- PINN does not consistently outperform MLP baseline on single-vehicle data
- High variance across random seeds observed in some experiments
- Physics constraints have not shown a consistent accuracy advantage in the archived comparisons
- 6-DOF translational dynamics (rotation simplified via thrust direction)
- Steady wind model (turbulence models available but not extensively validated)
- **Recommendation:** No flight-model recommendation is supported by the current validation.

**System Capabilities:**
- Inference latency has not been independently benchmarked in a documented setup
- Dashboard is a research prototype
- Multi-format flight log replay working
- Real-flight logs are present; this does not establish hardware-in-the-loop or closed-loop flight validation

## Documentation

- **Dashboard Guide**: [DASHBOARD_GUIDE.md](./DASHBOARD_GUIDE.md) - Detailed UI walkthrough
- **PINN Architecture**: See `pinn_quadrotor.py` docstrings
- **API Reference**: Endpoint documentation above
- **PX4 Setup**: [PX4 Ubuntu Guide](https://docs.px4.io/main/en/dev_setup/dev_env_linux_ubuntu.html)
- **Gazebo Simulation**: [PX4 Gazebo Guide](https://docs.px4.io/main/en/sim_gazebo_gz/)

## Contributing

This is a research demonstration. For questions or collaboration:
1. Review existing benchmark results in `results/`
2. Check figures in `figures/` for performance visualizations
3. Extend PINN architecture in `pinn_quadrotor.py`
4. Add new dashboard views as Flask Blueprints

## License

Research software provided as-is for educational purposes.

---

** Ready to fly?** Train your PINN model and launch the dashboard!

```powershell
python pinn_quadrotor.py --quick # Train model (66s)
python app.py # Launch dashboard
# Open http://127.0.0.1:5000
```
