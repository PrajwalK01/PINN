"""inject_wind.py — Inject WIND_COV MAVLink messages into the dashboard.

Since SIH simulator does not publish WIND_COV, this script sends
HEARTBEAT + WIND_COV packets directly to the Flask MAVLink listener.

Run:  python inject_wind.py
      python inject_wind.py --wind-n 3.0 --wind-e 1.5 --host 172.30.0.1
"""
import argparse
import socket
import struct
import time

MAV_SYSTEM_ID    = 1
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
    payload = struct.pack('<IBBBBB', 0, 2, 12, 192, 4, 3)
    return pack_mavlink1(0, payload, 50, seq)


def pack_wind_cov(wind_x, wind_y, wind_z, seq):
    # WIND_COV id=231 crc_extra=105
    t = int(time.time() * 1e6) & 0xFFFFFFFFFFFFFFFF
    payload = struct.pack('<Qffffffff',
        t, float(wind_x), float(wind_y), float(wind_z),
        0.0, 0.0, 0.0, 0.0, 0.0)
    return pack_mavlink1(231, payload, 105, seq)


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
    while True:
        try:
            # Heartbeat every 10 packets
            if count % 10 == 0:
                sock.sendto(pack_heartbeat(seq), dest)
                seq += 1
            sock.sendto(pack_wind_cov(args.wind_n, args.wind_e, args.wind_u, seq), dest)
            seq += 1
            count += 1
            if count % 25 == 0:
                print(f"  {count} wind packets sent  wind=({args.wind_n:.1f}, {args.wind_e:.1f}, {args.wind_u:.1f}) m/s")
            time.sleep(interval)
        except KeyboardInterrupt:
            print(f"\nStopped after {count} packets.")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(1)


if __name__ == '__main__':
    main()
