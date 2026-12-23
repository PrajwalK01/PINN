#!/usr/bin/env python3
"""
FlightLab - Drone Movement Script
Control PX4 drone position using MAVLink commands
"""

from pymavlink import mavutil
import time
import math
import argparse


class DroneController:
    def __init__(self, connection_string='udp:172.30.0.1:14540'):
        """Connect to PX4 via MAVLink"""
        print(f"Connecting to {connection_string}...")
        self.mav = mavutil.mavlink_connection(connection_string)
        
        # Wait for heartbeat
        print("Waiting for heartbeat...")
        self.mav.wait_heartbeat()
        print(f"✓ Connected to system {self.mav.target_system}, component {self.mav.target_component}")
        
    def goto_position(self, north, east, down, yaw=0):
        """
        Move drone to position relative to home
        
        Args:
            north: North position in meters
            east: East position in meters  
            down: Down position in meters (negative = up)
            yaw: Yaw angle in radians (0 = North)
        """
        self.mav.mav.set_position_target_local_ned_send(
            0,  # time_boot_ms (not used)
            self.mav.target_system,
            self.mav.target_component,
            mavutil.mavlink.MAV_FRAME_LOCAL_NED,
            0b0000111111111000,  # type_mask (position only, ignore velocity/acceleration)
            north, east, down,  # position (m)
            0, 0, 0,  # velocity (m/s) - ignored
            0, 0, 0,  # acceleration (m/s^2) - ignored
            yaw, 0  # yaw (rad), yaw_rate (rad/s)
        )
        print(f"→ Moving to: North={north}m, East={east}m, Altitude={-down}m, Yaw={math.degrees(yaw)}°")
    
    def goto_position_global(self, lat, lon, alt):
        """
        Move drone to global GPS position
        
        Args:
            lat: Latitude in degrees
            lon: Longitude in degrees
            alt: Altitude in meters (AMSL)
        """
        self.mav.mav.set_position_target_global_int_send(
            0,  # time_boot_ms
            self.mav.target_system,
            self.mav.target_component,
            mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
            0b0000111111111000,  # type_mask
            int(lat * 1e7),  # lat in degrees * 1e7
            int(lon * 1e7),  # lon in degrees * 1e7
            alt,  # altitude (m)
            0, 0, 0,  # velocity
            0, 0, 0,  # acceleration
            0, 0  # yaw, yaw_rate
        )
        print(f"→ Moving to: Lat={lat}°, Lon={lon}°, Alt={alt}m")
    
    def set_velocity(self, vx, vy, vz, yaw_rate=0):
        """
        Set drone velocity
        
        Args:
            vx: Velocity North (m/s)
            vy: Velocity East (m/s)
            vz: Velocity Down (m/s, negative = up)
            yaw_rate: Yaw rate (rad/s)
        """
        self.mav.mav.set_position_target_local_ned_send(
            0,
            self.mav.target_system,
            self.mav.target_component,
            mavutil.mavlink.MAV_FRAME_LOCAL_NED,
            0b0000111111000111,  # type_mask (velocity only)
            0, 0, 0,  # position - ignored
            vx, vy, vz,  # velocity (m/s)
            0, 0, 0,  # acceleration - ignored
            0, yaw_rate  # yaw, yaw_rate
        )
        print(f"→ Velocity: Vn={vx}m/s, Ve={vy}m/s, Vd={vz}m/s")


def square_pattern(drone, size=10, altitude=2.5, duration=5):
    """Fly a square pattern"""
    print(f"\n🔲 Flying square pattern: {size}m sides at {altitude}m altitude")
    
    positions = [
        (size, 0),      # North
        (size, size),   # North-East
        (0, size),      # East
        (0, 0),         # Home
    ]
    
    for i, (north, east) in enumerate(positions):
        print(f"\n[{i+1}/4] Corner...")
        drone.goto_position(north, east, -altitude)
        time.sleep(duration)
    
    print("\n✓ Square pattern complete!")


def circle_pattern(drone, radius=10, altitude=2.5, points=12, duration=2):
    """Fly a circular pattern"""
    print(f"\n⭕ Flying circle: radius={radius}m, altitude={altitude}m")
    
    for i in range(points):
        angle = (360 / points) * i
        north = radius * math.cos(math.radians(angle))
        east = radius * math.sin(math.radians(angle))
        yaw = math.radians(angle + 90)  # Face tangent to circle
        
        print(f"\n[{i+1}/{points}] Angle={angle}°...")
        drone.goto_position(north, east, -altitude, yaw)
        time.sleep(duration)
    
    print("\n✓ Circle pattern complete!")


def figure_eight(drone, radius=10, altitude=2.5, points=24, duration=1):
    """Fly a figure-eight pattern"""
    print(f"\n∞ Flying figure-eight: radius={radius}m, altitude={altitude}m")
    
    for i in range(points):
        t = (2 * math.pi / points) * i
        north = radius * math.sin(t)
        east = radius * math.sin(2 * t) / 2
        
        print(f"\n[{i+1}/{points}]...")
        drone.goto_position(north, east, -altitude)
        time.sleep(duration)
    
    print("\n✓ Figure-eight complete!")


def waypoint_mission(drone, waypoints, altitude=2.5, duration=5):
    """Fly through custom waypoints"""
    print(f"\n📍 Flying waypoint mission: {len(waypoints)} points")
    
    for i, (north, east) in enumerate(waypoints):
        print(f"\n[{i+1}/{len(waypoints)}] Waypoint: N={north}m, E={east}m...")
        drone.goto_position(north, east, -altitude)
        time.sleep(duration)
    
    print("\n✓ Waypoint mission complete!")


def main():
    parser = argparse.ArgumentParser(description="Control PX4 drone movement")
    parser.add_argument("--host", default="172.30.0.1", help="PX4 host IP")
    parser.add_argument("--port", type=int, default=14540, help="MAVLink port")
    parser.add_argument("--pattern", choices=['square', 'circle', 'eight', 'waypoint', 'manual'],
                        default='manual', help="Flight pattern")
    parser.add_argument("--size", type=float, default=10, help="Pattern size (meters)")
    parser.add_argument("--altitude", type=float, default=2.5, help="Flight altitude (meters)")
    parser.add_argument("--loop", action='store_true', help="Loop pattern continuously (Ctrl+C to stop)")
    
    args = parser.parse_args()
    
    # Connect to drone
    connection = f"udp:{args.host}:{args.port}"
    drone = DroneController(connection)
    
    print("\n" + "="*60)
    print("  FlightLab - Drone Movement Controller")
    print("="*60)
    
    # Loop control
    loop_count = 0
    try:
        while True:
            if args.loop:
                loop_count += 1
                print(f"\n{'='*60}")
                print(f"  Loop #{loop_count}")
                print(f"{'='*60}")
            
            if args.pattern == 'square':
                square_pattern(drone, size=args.size, altitude=args.altitude)
            
            elif args.pattern == 'circle':
                circle_pattern(drone, radius=args.size, altitude=args.altitude)
            
            elif args.pattern == 'eight':
                figure_eight(drone, radius=args.size, altitude=args.altitude)
            
            elif args.pattern == 'waypoint':
                waypoints = [
                    (10, 0),
                    (10, 10),
                    (5, 15),
                    (0, 10),
                    (0, 0),
                ]
                waypoint_mission(drone, waypoints, altitude=args.altitude)
            
            elif args.pattern == 'manual':
                print("\n📍 Manual Control Mode")
                print("Available commands:")
                print("  drone.goto_position(north, east, -altitude)")
                print("  drone.set_velocity(vx, vy, vz)")
                print("\nExample:")
                print("  drone.goto_position(10, 5, -2.5)  # Move 10m North, 5m East, 2.5m altitude")
                print("  drone.goto_position(0, 0, -2.5)   # Return to home at 2.5m")
                
                # Interactive mode
                import code
                code.interact(local=locals(), banner="")
                break
            
            # If not looping, exit after one pattern
            if not args.loop:
                break
            
            # Small delay between loops
            print("\n⏳ Waiting 3 seconds before next loop...")
            time.sleep(3)
            
    except KeyboardInterrupt:
        print("\n\n⏹️  Stopped by user (Ctrl+C)")
        print(f"Completed {loop_count} loops")
        print("\n✓ Done!")


if __name__ == "__main__":
    main()
