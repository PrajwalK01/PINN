"""ulg_to_dataset.py - Extract and align PX4 .ulg flight logs into PINN training arrays.

Key design decisions:
  - Target rate: 20 Hz (DT = 0.05 s), matching the synthetic simulator
  - Velocity:    vehicle_local_position  vx, vy, vz  (NED to NEU: flip vz sign)
  - Acceleration: vehicle_acceleration   xyz  (body frame to world via attitude)
  - Attitude:    vehicle_attitude        quaternion to roll, pitch for thrust projection
  - Controls:    actuator_motors         control[0-3] to approximate collective T + roll + pitch
  - Wind:        NOT available in logs - estimated post-hoc via disturbance observer
  - Output:      one .npz per file, plus a combined dataset matching simulate() dict format

Usage:
    python scripts/ulg_to_dataset.py --log-dir PATH
    python scripts/ulg_to_dataset.py --log-dir PATH --show
    python scripts/ulg_to_dataset.py --log-dir PATH --overwrite

Output files:
    data/real/<log-name>.npz   per-flight numpy arrays
    data/real/combined.npz     aligned archive for the evaluation tools
"""

import argparse
import os
from pathlib import Path

import matplotlib
import numpy as np
import pyulog
from scipy.interpolate import interp1d
from scipy.spatial.transform import Rotation

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Target rate
DT_OUT = 0.05

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "data" / "real"

MIN_DUR = 20.0
MIN_HZ_V = 5.0

# ── Helpers ────────────────────────────────────────────────────


def get_topic(tmap, name):
    """Return first dataset for a topic name, or None."""
    return tmap[name][0] if name in tmap else None


def to_seconds(ts_us):
    """Convert microsecond timestamps to seconds, zero-based."""
    return (ts_us - ts_us[0]) / 1e6


def interp_to_grid(t_src, x_src, t_grid):
    """Linear interpolation of x_src to t_grid, clamped at boundaries."""
    f = interp1d(
        t_src,
        x_src,
        axis=0,
        kind="linear",
        bounds_error=False,
        fill_value=(x_src[0], x_src[-1]),
    )
    return f(t_grid).astype(np.float32)


def quat_to_rpy(q):
    """q: [N,4] wxyz → roll, pitch, yaw [N,3] in radians."""
    # pyulog stores q[0]=w, q[1]=x, q[2]=y, q[3]=z
    r = Rotation.from_quat(np.stack([q[:, 1], q[:, 2], q[:, 3], q[:, 0]], axis=1))
    return r.as_euler("xyz", degrees=False)  # roll, pitch, yaw


def rotate_body_to_world(acc_body, q_wxyz):
    """Rotate body-frame acceleration to world (NED) frame using attitude quaternion."""
    r = Rotation.from_quat(
        np.stack([q_wxyz[:, 1], q_wxyz[:, 2], q_wxyz[:, 3], q_wxyz[:, 0]], axis=1)
    )
    return r.apply(acc_body)  # world frame


def approximate_collective_thrust(motors):
    """Convert normalised motor outputs [0-1] to approximate collective thrust in Newtons.

    Assumes symmetric quadrotor. Maps [0,1] linearly to [0, 4*T_max_per_motor].
    We set T_max_total = 4 * mass_hover * g / hover_thr so the observer can later
    fit mass from hover segments.  Here we just return raw T (mass is fitted later).

    For common quadrotors: T_max ≈ 2 * hover_thrust ≈ 2 * mass * g
    With hover_thr ≈ 0.5 → T_max ≈ 4 * mass * g  (scales out when mass is fitted)
    """
    u_mean = np.mean(np.clip(motors, 0, 1), axis=1)  # [N]  average throttle 0-1
    # Return raw thrust proportional to throttle squared (typical motor curve)
    # We use linear approximation: T_raw = u_mean * T_ref where T_ref = 4 * g
    T_raw = u_mean * 4 * 9.81  # will be mass-normalised later
    return T_raw


def motors_to_roll_pitch(motors):
    """Extract approximate roll and pitch torque commands from motor differentials.

    For X-frame quadrotor (motors: FL=0, FR=1, RL=2, RR=3):
      roll  ~ (FL+RL) - (FR+RR)   (positive = roll left)
      pitch ~ (FL+FR) - (RL+RR)   (positive = pitch forward)
    Normalised to [-0.3, 0.3] rad range.
    """
    u = np.clip(motors, 0, 1)  # [N, 4]
    roll = ((u[:, 0] + u[:, 2]) - (u[:, 1] + u[:, 3])) * 0.3
    pitch = ((u[:, 0] + u[:, 1]) - (u[:, 2] + u[:, 3])) * 0.3
    return roll, pitch


def wind_observer(v, am, att_rpy, u_ctrl, kd=0.5, alpha=0.15):
    """Classical algebraic disturbance observer to estimate wind.

    am is kinematic acceleration in NEU world frame (gravity already removed).
    Dynamics: a = g_NEU + thrust(u) - kd*(v - w)
    => w = v + (g_NEU + thrust(u) - a) / kd

    Low-pass filter with alpha for smoothing.
    """
    T_col = u_ctrl[:, 0]
    roll = att_rpy[:, 0]
    pitch = att_rpy[:, 1]

    # Thrust vector in NEU world frame
    Tx = T_col * np.sin(pitch) * np.cos(roll)
    Ty = -T_col * np.sin(roll)
    Tz = T_col * np.cos(pitch) * np.cos(roll)
    thrust_w = np.stack([Tx, Ty, Tz], axis=1)

    # g in NEU = [0, 0, -9.81]
    g_NEU = np.array([0.0, 0.0, -9.81])

    # Algebraic: a = g + thrust - kd*(v-w)  =>  w = v + (g + thrust - a) / kd
    # u[:,0] is already mass-normalised thrust (per-unit-mass acceleration)
    w_alg = v + (g_NEU + thrust_w - am) / kd

    # Low-pass filter
    w_est = np.zeros_like(w_alg)
    w_est[0] = w_alg[0]
    for i in range(1, len(w_alg)):
        w_est[i] = (1 - alpha) * w_est[i - 1] + alpha * w_alg[i]

    return w_est.astype(np.float32)


# ── Main extraction ────────────────────────────────────────────


def extract_flight(ulg_path, show=False, output_dir=OUT_DIR):
    """Extract one .ulg file into a dict of arrays matching simulate() output.

    Returns None if the file does not meet quality criteria.
    """
    fname = os.path.basename(ulg_path)
    log = pyulog.ULog(str(ulg_path))
    tmap = {}
    for d in log.data_list:
        tmap.setdefault(d.name, []).append(d)

    # ── 1. Velocity from vehicle_local_position ──────────────
    lp = get_topic(tmap, "vehicle_local_position")
    if lp is None:
        print(f"  {fname}: SKIP — no vehicle_local_position")
        return None

    t_lp = to_seconds(lp.data["timestamp"])
    # NED frame: vz is downward, flip to get upward (NEU)
    vel = np.stack([lp.data["vx"], lp.data["vy"], -lp.data["vz"]], axis=1).astype(
        np.float64
    )

    dur = t_lp[-1]
    hz_v = len(t_lp) / dur if dur > 0 else 0

    if dur < MIN_DUR or hz_v < MIN_HZ_V:
        print(f"  {fname}: SKIP — dur={dur:.1f}s hz_v={hz_v:.1f}")
        return None

    # ── 2. Build uniform 20 Hz time grid ─────────────────────
    t_grid = np.arange(0.0, dur - DT_OUT, DT_OUT)
    n = len(t_grid)

    v_grid = interp_to_grid(t_lp, vel, t_grid)  # [n, 3]

    # ── 3. Attitude from vehicle_attitude ────────────────────
    att = get_topic(tmap, "vehicle_attitude")
    if att is None:
        print(f"  {fname}: SKIP — no vehicle_attitude")
        return None

    t_att = to_seconds(att.data["timestamp"])
    q_raw = np.stack(
        [att.data["q[0]"], att.data["q[1]"], att.data["q[2]"], att.data["q[3]"]], axis=1
    )  # wxyz
    rpy = quat_to_rpy(q_raw)  # [N_att, 3]
    q_grid = interp_to_grid(t_att, q_raw, t_grid)  # [n, 4]
    rpy_grid = interp_to_grid(t_att, rpy, t_grid)  # [n, 3]  roll,pitch,yaw

    # ── 4. Acceleration from vehicle_acceleration (body frame, specific force) ──
    # vehicle_acceleration = raw IMU specific force = a_true + g_body
    # To get true kinematic acceleration in world frame:
    #   1. Rotate specific force body→world (NED)
    #   2. Subtract gravity: a_world_NED = R * f_body - [0, 0, g]
    #   3. Flip z to NEU: a_world_NEU = [ax, ay, -az_NED]  but gravity is +z_NED
    #      In NED:  a_NED = R*f - [0,0,-g]  (gravity is -z in NED means g points down = +z)
    #   Simplest: a_NED = R*f_body - g_NED_vec  where g_NED = [0,0,+9.81]
    #   Then flip z: a_NEU = [a_NED_x, a_NED_y, -a_NED_z]

    ac = get_topic(tmap, "vehicle_acceleration")
    if ac is None:
        print(f"  {fname}: SKIP — no vehicle_acceleration")
        return None

    t_ac = to_seconds(ac.data["timestamp"])
    acc_b = np.stack(
        [ac.data["xyz[0]"], ac.data["xyz[1]"], ac.data["xyz[2]"]], axis=1
    ).astype(np.float64)
    acc_b_grid = interp_to_grid(t_ac, acc_b, t_grid)  # [n, 3] body frame specific force

    # Rotate specific force body → world (NED)
    acc_w_NED = rotate_body_to_world(acc_b_grid, q_grid)  # [n, 3] world NED

    # Subtract gravity in NED: g_NED = [0, 0, -9.81] (z points down)
    # a_kinematic = f_world - g_NED = f_world - [0,0,-9.81] = f_world + [0,0,9.81]
    acc_w_NED[:, 2] += 9.81  # remove gravity component (NED convention)

    # Convert NED → NEU (flip z)
    acc_w_grid = acc_w_NED.copy()
    acc_w_grid[:, 2] *= -1  # z_NEU = -z_NED

    # ── 5. Motor outputs → control vector ────────────────────
    mot = get_topic(tmap, "actuator_motors")
    if mot is None:
        mot = get_topic(tmap, "actuator_outputs")

    if mot is None:
        print(f"  {fname}: SKIP — no actuator_motors or actuator_outputs")
        return None

    t_mot = to_seconds(mot.data["timestamp"])

    # Try actuator_motors first (control[0-3]), else actuator_outputs (output[0-3])
    if "control[0]" in mot.data:
        m_raw = np.stack([mot.data[f"control[{i}]"] for i in range(4)], axis=1)
        # actuator_motors control is in [-1, 1] for multirotor, remap to [0,1]
        m_raw = np.clip((m_raw + 1) / 2, 0, 1)
    else:
        # actuator_outputs: PWM range ~1000-2000 → normalise to [0,1]
        m_raw = np.stack([mot.data[f"output[{i}]"] for i in range(4)], axis=1)
        m_raw = np.clip((m_raw - 1000) / 1000, 0, 1)

    m_grid = interp_to_grid(t_mot, m_raw, t_grid)  # [n, 4]

    # Approximate scalar control: (T, roll, pitch)
    T_col = approximate_collective_thrust(m_grid)  # [n]
    roll_cmd, pitch_cmd = motors_to_roll_pitch(m_grid)  # [n], [n]
    u_grid = np.stack([T_col, roll_cmd, pitch_cmd], axis=1).astype(np.float32)  # [n, 3]

    # ── 6. Fit effective mass from hover segments, then compute wind ─────────
    # At hover: a_z ≈ 0 and T_z = mass * g  =>  mass = T_z / g
    # Use median to be robust to maneuvers
    T_col_arr = u_grid[:, 0]
    az_arr = acc_w_grid[:, 2]
    # Hover condition: |v| < 1 m/s and |a_z| < 2 m/s²
    hover_mask = (np.abs(az_arr) < 2.0) & (np.linalg.norm(v_grid, axis=1) < 2.0)
    if hover_mask.sum() > 20:
        mass_est = float(np.median(T_col_arr[hover_mask] / 9.81))
        mass_est = np.clip(mass_est, 0.5, 10.0)
    else:
        mass_est = 1.5  # fallback

    # Recompute u with mass-normalised thrust (divide by mass so dynamics are per-unit-mass)
    u_grid[:, 0] = u_grid[:, 0] / mass_est  # now T is per-unit-mass acceleration

    # Fit kd from low-velocity segments: res_z = a_z - g_z - T_z_norm  = -kd * vz
    T_z_norm = u_grid[:, 0] * np.cos(rpy_grid[:, 1]) * np.cos(rpy_grid[:, 0])
    res_z = acc_w_grid[:, 2] - (-9.81) - T_z_norm  # should be -kd * vz
    vz_arr = v_grid[:, 2]
    low_v = np.abs(vz_arr) > 0.1
    if low_v.sum() > 50:
        kd_est = float(
            -np.dot(res_z[low_v], vz_arr[low_v])
            / (np.dot(vz_arr[low_v], vz_arr[low_v]) + 1e-6)
        )
        kd_est = np.clip(kd_est, 0.1, 2.0)
    else:
        kd_est = 0.5

    w_est = wind_observer(v_grid, acc_w_grid, rpy_grid, u_grid, kd=kd_est)
    # Clamp unrealistic wind estimates (> 20 m/s likely model error)
    w_est = np.clip(w_est, -15.0, 15.0)

    # ── 7. Add sensor noise matching simulator ────────────────
    rng = np.random.default_rng(42)
    vm = (v_grid + rng.normal(0, 0.005, v_grid.shape)).astype(np.float32)
    am = (acc_w_grid + rng.normal(0, 0.05, acc_w_grid.shape)).astype(np.float32)

    result = {
        "v": v_grid.astype(np.float32),
        "vm": vm,
        "u": u_grid,
        "a": acc_w_grid.astype(np.float32),
        "am": am,
        "w": w_est,
        "t": t_grid.astype(np.float32),
        "source": fname,
    }

    # ── 8. Optional plot ──────────────────────────────────────
    if show:
        fig, axes = plt.subplots(3, 1, figsize=(10, 6), sharex=True)
        for k, lbl in enumerate(["N (x)", "E (y)", "U (z)"]):
            axes[k].plot(t_grid, v_grid[:, k], label="vel")
            axes[k].plot(t_grid, w_est[:, k], label="wind est", alpha=0.6)
            axes[k].set_ylabel(lbl + " (m/s)")
        axes[0].set_title(fname)
        axes[0].legend()
        axes[2].set_xlabel("Time (s)")
        plt.tight_layout()
        plt.savefig(output_dir / fname.replace(".ulg", "_preview.png"), dpi=100)
        plt.close(fig)

    print(f"  {fname}: OK  n={n}  dur={dur:.1f}s  |w|={np.abs(w_est).mean():.2f} m/s")
    return result


def build_combined(trajectories):
    """Stack list of trajectory dicts into a single dict of [N_traj, n_steps, dim] tensors.

    Pads/trims each trajectory to exactly 600 steps (30s @ 20Hz) to match simulator.
    """
    STEPS = 600
    keys = ["v", "vm", "u", "a", "am", "w"]
    combined = {k: [] for k in keys}

    for traj in trajectories:
        n = len(traj["v"])
        for k in keys:
            arr = traj[k]
            if n >= STEPS:
                combined[k].append(arr[:STEPS])
            else:
                # Pad with last value
                pad = np.repeat(arr[-1:], STEPS - n, axis=0)
                combined[k].append(np.concatenate([arr, pad], axis=0))

    return {k: np.stack(v, axis=0) for k, v in combined.items()}


# ── Entry point ────────────────────────────────────────────────


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--show", action="store_true", help="Save preview plots")
    ap.add_argument(
        "--log-dir",
        type=Path,
        required=True,
        help="Directory containing source PX4 .ulg files",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=OUT_DIR,
        help="Directory for generated per-flight and combined NPZ files",
    )
    ap.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing per-flight or combined NPZ outputs",
    )
    args = ap.parse_args()

    if not args.log_dir.is_dir():
        ap.error(f"not a directory: {args.log_dir}")

    files = sorted(args.log_dir.glob("*.ulg"))
    if not files:
        ap.error(f"no .ulg files found in {args.log_dir}")
    output_paths = [args.output_dir / path.with_suffix(".npz").name for path in files]
    output_paths.append(args.output_dir / "combined.npz")
    existing_outputs = [path for path in output_paths if path.exists()]
    if existing_outputs and not args.overwrite:
        ap.error(
            "output files already exist; choose another --output-dir or pass "
            "--overwrite to replace them"
        )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Processing {len(files)} .ulg files from {args.log_dir}\n")

    trajectories = []
    sources = []

    for path in files:
        fname = path.name
        result = extract_flight(path, show=args.show, output_dir=args.output_dir)
        if result is None:
            continue

        # Save individual file
        out_path = args.output_dir / fname.replace(".ulg", ".npz")
        np.savez_compressed(
            out_path,
            **{k: v for k, v in result.items() if k not in ("source", "t")},
            t=result["t"],
            source=result["source"],
        )
        trajectories.append(result)
        sources.append(result["source"])

    if len(trajectories) == 0:
        print("\nERROR: No usable logs found.")
        return 1

    print(f"\nExtracted {len(trajectories)} usable trajectories")

    # Build combined dataset
    combined = build_combined(trajectories)
    out_combined = args.output_dir / "combined.npz"
    np.savez_compressed(out_combined, **combined, sources=np.array(sources))
    print(f"Saved combined dataset: {combined['v'].shape}  -> {out_combined}")

    # Print stats
    print("\nDataset statistics:")
    print(f"  Trajectories : {combined['v'].shape[0]}")
    print(
        f"  Steps each   : {combined['v'].shape[1]}  ({combined['v'].shape[1] * 0.05:.0f}s)"
    )
    print(f"  Velocity std : {combined['v'].std(axis=(0, 1)).round(3)}")
    print(f"  Wind |mean|  : {np.abs(combined['w']).mean(axis=(0, 1)).round(3)}")
    print(f"  Accel  std   : {combined['a'].std(axis=(0, 1)).round(3)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
