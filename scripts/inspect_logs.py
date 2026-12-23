"""Inspect all downloaded .ulg files for usable content."""
import pyulog, os, numpy as np

log_dir = r'C:\Users\Prajwal K\flight_review\data\quadrotor_logs'
files = sorted(f for f in os.listdir(log_dir) if f.endswith('.ulg'))

print(f"{'File':<44} {'Dur(s)':>7} {'VelHz':>6} {'AccHz':>6} {'Wind?':>6} {'Params'}")
print('-' * 90)

usable = []
for fname in files:
    path = os.path.join(log_dir, fname)
    try:
        log  = pyulog.ULog(path)
        tmap = {}
        for d in log.data_list:
            tmap.setdefault(d.name, []).append(d)

        # Duration + velocity Hz from vehicle_local_position
        dur, hz_v = 0.0, 0.0
        if 'vehicle_local_position' in tmap:
            t = tmap['vehicle_local_position'][0].data['timestamp']
            dur  = (t[-1] - t[0]) / 1e6
            hz_v = len(t) / dur if dur > 0 else 0.0

        # Acceleration Hz
        hz_a = 0.0
        if 'vehicle_acceleration' in tmap:
            ta   = tmap['vehicle_acceleration'][0].data['timestamp']
            if len(ta) > 1:
                hz_a = len(ta) / ((ta[-1] - ta[0]) / 1e6)

        # Wind topic available?
        has_wind = any(n in tmap for n in ('wind', 'wind_estimate'))

        # Actuator motors available?
        has_act = 'actuator_motors' in tmap or 'actuator_outputs' in tmap

        # Vehicle attitude available?
        has_att = 'vehicle_attitude' in tmap

        status = "OK" if (dur > 20 and hz_v > 5 and has_att and has_act) else "skip"
        if status == "OK":
            usable.append(fname)

        print(f"{fname:<44}  {dur:>6.1f}  {hz_v:>6.0f}  {hz_a:>6.0f}  {str(has_wind):>6}  {status}")

    except Exception as e:
        print(f"{fname:<44}  ERROR: {e}")

print(f"\nUsable files: {len(usable)}/{len(files)}")
for f in usable:
    print(f"  {f}")
