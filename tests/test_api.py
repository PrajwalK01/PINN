import requests
import json

response = requests.get('http://127.0.0.1:5000/api/state')
data = response.json()

print(f"Status: {data.get('status')}")
print(f"PINN Available: {data.get('pinn_available')}")
print(f"Using PINN: {data.get('use_pinn')}")
print(f"Sim Time: {data.get('sim_t', 0):.2f}")

# Check if keys exist
if 'pinn_available' in data:
    print(f"✓ 'pinn_available' key exists: {data['pinn_available']}")
else:
    print("✗ 'pinn_available' key missing!")
    
if 'use_pinn' in data:
    print(f"✓ 'use_pinn' key exists: {data['use_pinn']}")
else:
    print("✗ 'use_pinn' key missing!")

# Show metrics
print(f"\nMetrics available: {list(data.get('metrics', {}).keys())}")
