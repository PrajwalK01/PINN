"""Quick test script for turbulence integration"""

import sys

print("Testing turbulence integration...")
print("="*60)

# Test 1: Import turbulence model
try:
    from turbulence_model import TurbulenceSimulator, TurbulenceParams
    print("✅ Turbulence model imports successfully")
except ImportError as e:
    print(f"❌ Failed to import turbulence model: {e}")
    sys.exit(1)

# Test 2: Import dashboard
try:
    import dashboard
    print("✅ Dashboard imports successfully with turbulence")
except Exception as e:
    print(f"❌ Failed to import dashboard: {e}")
    sys.exit(1)

# Test 3: Create FlightDemo instance
try:
    demo = dashboard.FlightDemo()
    print("✅ FlightDemo created successfully")
    print(f"   - Turbulence enabled: {demo.use_turbulence}")
    print(f"   - Turbulence type: {demo.turbulence_type}")
    print(f"   - Turbulence σ_u: {demo.turbulence_sim.params.sigma_u:.3f} m/s")
except Exception as e:
    print(f"❌ Failed to create FlightDemo: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 4: Toggle turbulence
try:
    demo.set_controls({"use_turbulence": True})
    print("✅ Turbulence toggle works")
    print(f"   - Turbulence enabled: {demo.use_turbulence}")
except Exception as e:
    print(f"❌ Failed to toggle turbulence: {e}")
    sys.exit(1)

# Test 5: Switch turbulence type
try:
    demo.set_controls({"turbulence_type": "vonkarman"})
    print("✅ Turbulence type switch works")
    print(f"   - Turbulence type: {demo.turbulence_type}")
except Exception as e:
    print(f"❌ Failed to switch turbulence type: {e}")
    sys.exit(1)

# Test 6: Run simulation step
try:
    state = demo.snapshot()
    print("✅ Simulation step works with turbulence")
    print(f"   - Turbulence enabled in state: {state.get('turbulence_enabled', False)}")
    print(f"   - Wind magnitude: {state['metrics']['wind_mag']:.3f} m/s")
except Exception as e:
    print(f"❌ Failed simulation step: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 7: Inject gust with turbulence
try:
    demo.set_controls({"use_turbulence": True, "gust": True})
    print("✅ Gust injection works with turbulence")
except Exception as e:
    print(f"❌ Failed gust injection: {e}")
    sys.exit(1)

print("="*60)
print("🎉 All turbulence integration tests passed!")
print("\n✅ Ready to start dashboard:")
print("   python app.py")
print("\n📊 Then test in browser:")
print("   http://127.0.0.1:5000/live")
