"""inject_wind.py — Inject WIND_COV MAVLink messages into the dashboard.

Since SIH simulator does not publish WIND_COV, this script sends
HEARTBEAT + LOCAL_POSITION_NED + ATTITUDE + WIND_COV packets directly 
to the Flask MAVLink listener for demonstration purposes.

Run: python inject_wind.py
 python inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
"""
import argparse
import math
import socket
import struct
import time

MAV_SYSTEM_ID = 1
MAV_COMPONENT_ID = 1


def crc16_mcrf4xx(data):
    crc = 0xFFFF
    for b in data:
        tmp = b ^ (crc & 0xFF)
        tmp = (tmp ^ (tmp << 4)) & 0xFF
        crc = ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF
    return crc


def update_crc(crc, b):
    tmp = b ^ (crc & 0xFF)
    tmp = (tmp ^ (tmp << 4)) & 0xFF
    crc = ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF
    return crc


def pack_mavlink1(msg_id, payload, crc_extra, seq):
    payload_len = len(payload)
    header = struct.pack('BBBBBB',
                         0xFE, payload_len, seq & 0xFF,
                         MAV_SYSTEM_ID, MAV_COMPONENT_ID, msg_id & 0xFF)
    crc_data = bytes([payload_len, seq & 0xFF,
                      MAV_SYSTEM_ID, MAV_COMPONENT_ID, msg_id & 0xFF]) + payload
    crc = crc16_mcrf4xx(crc_data)
    crc = update_crc(crc, crc_extra)
    return header + payload + struct.pack('<H', crc)


def pack_heartbeat(seq):
    # HEARTBEAT id=0 crc_extra=50
    # For PX4: custom_mode format is (sub_mode << 24) | (main_mode << 16)
    # Let's use PX4_CUSTOM_MAIN_MODE_POSCTL (3) = Position Control mode
    main_mode = 3  # Position Control
    sub_mode = 0
    custom_mode = (sub_mode << 24) | (main_mode << 16)
    
    # MAV_TYPE_QUADROTOR=2, MAV_AUTOPILOT_PX4=12, MAV_MODE_FLAG_CUSTOM_MODE_ENABLED=1
    # MAV_STATE_ACTIVE=4, MAVLink version=3
    payload = struct.pack('<IBBBBB', 
                          custom_mode,  # custom_mode (uint32)
                          2,           # type (MAV_TYPE_QUADROTOR)
                          12,          # autopilot (MAV_AUTOPILOT_PX4)
                          193,         # base_mode (CUSTOM_MODE_ENABLED + ARMED + GUIDED)
                          4,           # system_status (MAV_STATE_ACTIVE)
                          3)           # mavlink_version
    return pack_mavlink1(0, payload, 50, seq)


def pack_wind_cov(wind_x, wind_y, wind_z, seq):
    # WIND_COV id=231 crc_extra=105
    t = int(time.time() * 1e6) & 0xFFFFFFFFFFFFFFFF
    payload = struct.pack('<Qffffffff',
                          t, float(wind_x), float(wind_y), float(wind_z),
                          0.0, 0.0, 0.0, 0.0, 0.0)
    return pack_mavlink1(231, payload, 105, seq)


def pack_local_position_ned(x, y, z, vx, vy, vz, seq):
    # LOCAL_POSITION_NED id=32 crc_extra=185
    # Format: time_boot_ms, x, y, z, vx, vy, vz
    t = int(time.time() * 1e3) & 0xFFFFFFFF  # milliseconds
    payload = struct.pack('<Iffffff',
                          t, float(x), float(y), float(z),
                          float(vx), float(vy), float(vz))
    return pack_mavlink1(32, payload, 185, seq)


def pack_attitude(roll, pitch, yaw, rollspeed, pitchspeed, yawspeed, seq):
    # ATTITUDE id=30 crc_extra=39
    # Format: time_boot_ms, roll, pitch, yaw, rollspeed, pitchspeed, yawspeed
    t = int(time.time() * 1e3) & 0xFFFFFFFF  # milliseconds
    payload = struct.pack('<Iffffff',
                          t, float(roll), float(pitch), float(yaw),
                          float(rollspeed), float(pitchspeed), float(yawspeed))
    return pack_mavlink1(30, payload, 39, seq)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--wind-n', type=float, default=3.0)
    ap.add_argument('--wind-e', type=float, default=1.5)
    ap.add_argument('--wind-u', type=float, default=0.0)
    ap.add_argument('--host', default='172.30.0.1',
                    help='Listener IP (use 172.30.0.1 for WSL, 127.0.0.1 for local)')
    ap.add_argument('--port', type=int, default=14540)
    ap.add_argument('--rate', type=float, default=5.0)
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    interval = 1.0 / args.rate
    dest = (args.host, args.port)

    print(f"Injecting WIND_COV -> N={args.wind_n} E={args.wind_e} U={args.wind_u} m/s")
    print(f"Sending to {dest[0]}:{dest[1]} at {args.rate} Hz")
    print("Sending heartbeats first...")

    seq = 0
    # Send 5 heartbeats so listener registers our system_id
    for _ in range(5):
        sock.sendto(pack_heartbeat(seq), dest)
        seq += 1
        time.sleep(0.2)

    print("Now injecting wind data. Press Ctrl+C to stop.\n")
    count = 0
    t_start = time.time()
    
    while True:
        try:
            # Heartbeat every 10 packets
            if count % 10 == 0:
                sock.sendto(pack_heartbeat(seq), dest)
                seq += 1
            
            # Simulate a simple circular flight path for demonstration
            t = time.time() - t_start
            radius = 10.0
            x = radius * math.cos(0.2 * t)
            y = radius * math.sin(0.2 * t)
            z = 5.0 + 2.0 * math.sin(0.1 * t)  # Altitude varies
            vx = -radius * 0.2 * math.sin(0.2 * t)
            vy = radius * 0.2 * math.cos(0.2 * t)
            vz = 2.0 * 0.1 * math.cos(0.1 * t)
            
            # Attitude (roll, pitch, yaw in radians)
            roll = 0.1 * math.sin(0.3 * t)
            pitch = 0.1 * math.cos(0.25 * t)
            yaw = 0.2 * t  # Rotating
            
            # Send position, attitude, and wind data
            sock.sendto(pack_local_position_ned(x, y, -z, vx, vy, -vz, seq), dest)
            seq += 1
            sock.sendto(pack_attitude(roll, pitch, yaw, 0.0, 0.0, 0.1, seq), dest)
            seq += 1
            sock.sendto(pack_wind_cov(args.wind_n, args.wind_e, args.wind_u, seq), dest)
            seq += 1
            
            count += 1
            if count % 25 == 0:
                print(f" {count} packets sent · pos=({x:.1f}, {y:.1f}, {z:.1f}) wind=({args.wind_n:.1f}, {args.wind_e:.1f}, {args.wind_u:.1f}) m/s")
            time.sleep(interval)
        except KeyboardInterrupt:
            print(f"\nStopped after {count} packets.")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(1)


if __name__ == '__main__':
 main()
