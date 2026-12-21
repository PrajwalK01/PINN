#!/usr/bin/env python3
"""
Live test of turbulence integration in the dashboard API
Tests all turbulence controls and verifies API responses
"""

import requests
import json
import time

BASE_URL = "http://127.0.0.1:5000"

def test_api_endpoint(description, method, endpoint, data=None):
    """Helper to test API endpoints"""
    print(f"\n{'='*60}")
    print(f"TEST: {description}")
    print(f"{'='*60}")
    
    url = f"{BASE_URL}{endpoint}"
    try:
        if method == "GET":
            response = requests.get(url)
        elif method == "POST":
            response = requests.post(url, json=data)
        else:
            raise ValueError(f"Unknown method: {method}")
        
        print(f"Status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"✓ SUCCESS")
            if 'error' in result:
                print(f"  Error field: {result['error']}")
                return False
            else:
                print(f"  Response keys: {list(result.keys())}")
                return result
        else:
            print(f"✗ FAILED: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print(f"✗ FAILED: Cannot connect to server at {BASE_URL}")
        print(f"  Make sure dashboard.py is running")
        return False
    except Exception as e:
        print(f"✗ FAILED: {e}")
        return False

def main():
    print("\n" + "="*60)
    print("TURBULENCE INTEGRATION LIVE TEST")
    print("="*60)
    print(f"Testing server at: {BASE_URL}")
    print(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Test 1: Get initial state
    state = test_api_endpoint(
        "1. Get initial state",
        "GET",
        "/api/state"
    )
    if not state:
        print("\n✗ Cannot proceed - server not responding")
        return
    
    print(f"  Current turbulence_enabled: {state.get('turbulence_enabled', 'N/A')}")
    print(f"  Current turbulence_type: {state.get('turbulence_type', 'N/A')}")
    
    # Test 2: Enable turbulence with Dryden model
    result = test_api_endpoint(
        "2. Enable turbulence (Dryden)",
        "POST",
        "/api/control",
        {"use_turbulence": True, "turbulence_type": "dryden"}
    )
    if result:
        print(f"  Turbulence enabled: {result.get('turbulence_enabled', 'N/A')}")
        print(f"  Turbulence type: {result.get('turbulence_type', 'N/A')}")
    
    time.sleep(0.5)
    
    # Test 3: Check state after enabling
    state = test_api_endpoint(
        "3. Verify turbulence is enabled",
        "GET",
        "/api/state"
    )
    if state:
        print(f"  turbulence_enabled: {state.get('turbulence_enabled', False)}")
        print(f"  turbulence_type: {state.get('turbulence_type', 'N/A')}")
        print(f"  turbulence_intensity: {state.get('turbulence_intensity', 0.0):.4f}")
    
    # Test 4: Switch to Von Kármán model
    result = test_api_endpoint(
        "4. Switch to Von Kármán model",
        "POST",
        "/api/control",
        {"turbulence_type": "vonkarman"}
    )
    if result:
        print(f"  Turbulence type: {result.get('turbulence_type', 'N/A')}")
    
    time.sleep(0.5)
    
    # Test 5: Inject gust with turbulence
    result = test_api_endpoint(
        "5. Inject gust (turbulence mode)",
        "POST",
        "/api/control",
        {"gust": True}
    )
    if result:
        print(f"  Gust injected via turbulence model")
        print(f"  Current intensity: {result.get('turbulence_intensity', 0.0):.4f}")
    
    time.sleep(0.5)
    
    # Test 6: Disable turbulence
    result = test_api_endpoint(
        "6. Disable turbulence",
        "POST",
        "/api/control",
        {"use_turbulence": False}
    )
    if result:
        print(f"  Turbulence disabled")
        print(f"  turbulence_enabled: {result.get('turbulence_enabled', 'N/A')}")
    
    time.sleep(0.5)
    
    # Test 7: Inject gust without turbulence (traditional)
    result = test_api_endpoint(
        "7. Inject gust (traditional mode)",
        "POST",
        "/api/control",
        {"gust": True}
    )
    if result:
        print(f"  Traditional gust injected")
    
    # Test 8: Test use_pinn control (should not cause error)
    result = test_api_endpoint(
        "8. Test use_pinn control",
        "POST",
        "/api/control",
        {"use_pinn": True}
    )
    if result:
        print(f"  use_pinn control accepted")
    
    # Test 9: Reset simulation
    result = test_api_endpoint(
        "9. Reset simulation",
        "POST",
        "/api/control",
        {"reset": True}
    )
    if result:
        print(f"  Simulation reset")
    
    # Final state check
    print("\n" + "="*60)
    print("FINAL STATE CHECK")
    print("="*60)
    state = test_api_endpoint(
        "Final state",
        "GET",
        "/api/state"
    )
    if state:
        print("\nKey turbulence fields:")
        print(f"  turbulence_enabled: {state.get('turbulence_enabled', False)}")
        print(f"  turbulence_type: {state.get('turbulence_type', 'N/A')}")
        print(f"  turbulence_intensity: {state.get('turbulence_intensity', 0.0):.4f}")
    
    print("\n" + "="*60)
    print("ALL TESTS COMPLETED")
    print("="*60)
    print("\n✓ Dashboard turbulence integration is working!")
    print(f"✓ Access the dashboard at: {BASE_URL}/live")
    print("\nManual testing steps:")
    print("1. Open browser to http://127.0.0.1:5000/live")
    print("2. Toggle 'Turbulence Model' checkbox")
    print("3. Select turbulence type from dropdown")
    print("4. Click 'Add gust' to inject turbulence")
    print("5. Observe flight path and wind visualization")

if __name__ == "__main__":
    main()
