"""
Gazebo MAVLink Bridge - Real-time PINN Integration
Receives telemetry from PX4 Gazebo SITL and runs PINN inference
"""

import asyncio
import numpy as np
import torch
from pymavlink import mavutil
from collections import deque
from datetime import datetime
import json

class GazeboPINNBridge:
    def __init__(self, model_path='results/pinn_model.pt', connection='udpin:0.0.0.0:14540'):
        """
        Initialize Gazebo-PINN bridge
        
        Args:
            model_path: Path to trained PINN model
            connection: MAVLink connection string
        """
        self.connection_string = connection
        self.master = None
        
        # Load PINN model
        print(f"Loading PINN model from {model_path}")
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.model = torch.load(model_path, map_location=self.device)
        self.model.eval()
        print(f"PINN model loaded on {self.device}")
        
        # State buffers
        self.window_size = 10
        self.velocity_buffer = deque(maxlen=self.window_size)
        self.thrust_buffer = deque(maxlen=self.window_size)
        self.attitude_buffer = deque(maxlen=self.window_size)
        
        # Current state
        self.position = np.zeros(3)
        self.velocity = np.zeros(3)
        self.attitude = np.zeros(3)  # roll, pitch, yaw
        self.thrust = 0.0
        
        # PINN estimates
        self.wind_estimate = np.zeros(3)
        self.accel_estimate = np.zeros(3)
        
        # Statistics
        self.inference_count = 0
        self.last_inference_time = None
        self.inference_latency_ms = 0.0
        
        # Logging
        self.log_data = []
        
    def connect(self):
        """Establish MAVLink connection"""
        print(f"Connecting to {self.connection_string}")
        self.master = mavutil.mavlink_connection(self.connection_string)
        print("Waiting for heartbeat...")
        self.master.wait_heartbeat()
        print(f"Connected to system {self.master.target_system}, component {self.master.target_component}")
        
        # Request data streams
        self.request_data_streams()
        
    def request_data_streams(self):
        """Request telemetry streams from PX4"""
        self.master.mav.request_data_stream_send(
            self.master.target_system,
            self.master.target_component,
            mavutil.mavlink.MAV_DATA_STREAM_ALL,
            10,  # 10 Hz
            1    # Start
        )
        
    def process_messages(self):
        """Process incoming MAVLink messages"""
        msg = self.master.recv_match(blocking=False)
        
        if msg is None:
            return False
            
        msg_type = msg.get_type()
        
        if msg_type == 'LOCAL_POSITION_NED':
            self.position = np.array([msg.x, msg.y, msg.z])
            self.velocity = np.array([msg.vx, msg.vy, msg.vz])
            
        elif msg_type == 'ATTITUDE':
            self.attitude = np.array([msg.roll, msg.pitch, msg.yaw])
            
        elif msg_type == 'ACTUATOR_CONTROL_TARGET':
            # Approximate thrust from controls[2] (throttle channel)
            if hasattr(msg, 'controls'):
                self.thrust = msg.controls[2] * 24.5  # Scale to m/s² (max thrust)
                
        return True
        
    def prepare_pinn_input(self):
        """Prepare input tensor for PINN from buffered data"""
        if len(self.velocity_buffer) < self.window_size:
            return None
            
        # Stack windowed features [velocity(3), thrust(1), attitude(2)]
        features = []
        for i in range(self.window_size):
            vel = self.velocity_buffer[i]
            thr = self.thrust_buffer[i]
            att = self.attitude_buffer[i][:2]  # roll, pitch only
            features.extend([*vel, thr, *att])
            
        # Convert to tensor [1, 60]
        x = torch.tensor(features, dtype=torch.float32).unsqueeze(0).to(self.device)
        return x
        
    def run_pinn_inference(self):
        """Run PINN inference on current state"""
        x = self.prepare_pinn_input()
        
        if x is None:
            return False
            
        start_time = datetime.now()
        
        with torch.no_grad():
            output = self.model(x)
            
        end_time = datetime.now()
        self.inference_latency_ms = (end_time - start_time).total_seconds() * 1000
        
        # Parse output [accel(3), wind(3)]
        output_np = output.cpu().numpy()[0]
        self.accel_estimate = output_np[:3]
        self.wind_estimate = output_np[3:]
        
        self.inference_count += 1
        self.last_inference_time = datetime.now()
        
        return True
        
    def update_buffers(self):
        """Update state buffers with current measurements"""
        self.velocity_buffer.append(self.velocity.copy())
        self.thrust_buffer.append(self.thrust)
        self.attitude_buffer.append(self.attitude.copy())
        
    def log_state(self):
        """Log current state and estimates"""
        self.log_data.append({
            'timestamp': datetime.now().isoformat(),
            'position': self.position.tolist(),
            'velocity': self.velocity.tolist(),
            'attitude': self.attitude.tolist(),
            'thrust': float(self.thrust),
            'wind_estimate': self.wind_estimate.tolist(),
            'accel_estimate': self.accel_estimate.tolist(),
            'inference_latency_ms': float(self.inference_latency_ms),
        })
        
    def print_status(self):
        """Print current status"""
        print(f"\n{'='*70}")
        print(f"Position: [{self.position[0]:6.2f}, {self.position[1]:6.2f}, {self.position[2]:6.2f}] m")
        print(f"Velocity: [{self.velocity[0]:6.2f}, {self.velocity[1]:6.2f}, {self.velocity[2]:6.2f}] m/s")
        print(f"Attitude: [{np.degrees(self.attitude[0]):6.1f}°, {np.degrees(self.attitude[1]):6.1f}°, {np.degrees(self.attitude[2]):6.1f}°]")
        print(f"Thrust:   {self.thrust:6.2f} m/s²")
        print(f"Wind Est: [{self.wind_estimate[0]:6.2f}, {self.wind_estimate[1]:6.2f}, {self.wind_estimate[2]:6.2f}] m/s")
        print(f"Inferences: {self.inference_count}, Latency: {self.inference_latency_ms:.2f} ms")
        print(f"{'='*70}")
        
    def save_log(self, filename='gazebo_pinn_log.json'):
        """Save logged data to file"""
        with open(filename, 'w') as f:
            json.dump(self.log_data, f, indent=2)
        print(f"\nSaved {len(self.log_data)} data points to {filename}")
        
    async def run(self, duration_seconds=None):
        """
        Main loop - receive telemetry and run PINN inference
        
        Args:
            duration_seconds: Run for specified duration (None = infinite)
        """
        self.connect()
        
        start_time = datetime.now()
        loop_count = 0
        
        print("\n🚀 Starting PINN inference loop...")
        print("Press Ctrl+C to stop\n")
        
        try:
            while True:
                # Check duration
                if duration_seconds:
                    elapsed = (datetime.now() - start_time).total_seconds()
                    if elapsed >= duration_seconds:
                        break
                        
                # Process MAVLink messages
                while self.process_messages():
                    pass
                    
                # Update buffers
                self.update_buffers()
                
                # Run PINN inference
                if self.run_pinn_inference():
                    self.log_state()
                    
                    # Print status every 10 inferences
                    if self.inference_count % 10 == 0:
                        self.print_status()
                        
                loop_count += 1
                await asyncio.sleep(0.1)  # 10 Hz
                
        except KeyboardInterrupt:
            print("\n\n⏹️  Stopped by user")
            
        finally:
            self.save_log()
            print(f"\nTotal inferences: {self.inference_count}")
            print(f"Average latency: {np.mean([d['inference_latency_ms'] for d in self.log_data]):.2f} ms")


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Gazebo-PINN Bridge')
    parser.add_argument('--model', default='results/pinn_model.pt', help='Path to PINN model')
    parser.add_argument('--connection', default='udpin:0.0.0.0:14540', help='MAVLink connection string')
    parser.add_argument('--duration', type=int, help='Run duration in seconds')
    
    args = parser.parse_args()
    
    bridge = GazeboPINNBridge(model_path=args.model, connection=args.connection)
    
    asyncio.run(bridge.run(duration_seconds=args.duration))


if __name__ == '__main__':
    main()
