"""
Quick setup script for advanced features
Verifies dependencies and provides next steps
"""

import sys
import subprocess
import os

def check_dependency(package, import_name=None):
    """Check if a Python package is installed"""
    if import_name is None:
        import_name = package
    
    try:
        __import__(import_name)
        print(f"✅ {package}")
        return True
    except ImportError:
        print(f"❌ {package} - NOT INSTALLED")
        return False

def main():
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║     FlightLab PINN - Advanced Features Setup Checker        ║")
    print("╚══════════════════════════════════════════════════════════════╝\n")
    
    # Check Python version
    print("🐍 Python Version:")
    version = sys.version_info
    if version.major == 3 and version.minor >= 8:
        print(f"✅ Python {version.major}.{version.minor}.{version.micro}")
    else:
        print(f"❌ Python {version.major}.{version.minor}.{version.micro} - Need 3.8+")
        return 1
    
    print("\n📦 Core Dependencies:")
    core_deps = {
        'numpy': 'numpy',
        'torch': 'torch',
        'scipy': 'scipy',
        'matplotlib': 'matplotlib',
    }
    
    all_installed = True
    for package, import_name in core_deps.items():
        if not check_dependency(package, import_name):
            all_installed = False
    
    print("\n🔗 Advanced Features Dependencies:")
    advanced_deps = {
        'pymavlink': 'pymavlink',
        'asyncio': 'asyncio',
    }
    
    for package, import_name in advanced_deps.items():
        if not check_dependency(package, import_name):
            all_installed = False
    
    print("\n📁 Files Created:")
    files = [
        'gazebo_bridge.py',
        'turbulence_model.py',
        'integrate_turbulence.py',
        'ADVANCED_FEATURES.md',
        'setup_advanced_features.py'
    ]
    
    all_files_exist = True
    for file in files:
        if os.path.exists(file):
            print(f"✅ {file}")
        else:
            print(f"❌ {file} - MISSING")
            all_files_exist = False
    
    print("\n" + "="*64)
    
    if not all_installed:
        print("\n⚠️  Missing Dependencies! Install with:")
        print("   pip install pymavlink scipy matplotlib")
        return 1
    
    if not all_files_exist:
        print("\n⚠️  Some files are missing!")
        return 1
    
    print("\n✅ All dependencies installed!")
    print("✅ All files present!")
    
    print("\n" + "="*64)
    print("📖 NEXT STEPS:")
    print("="*64)
    
    print("\n1️⃣  Test Turbulence Models:")
    print("    python turbulence_model.py")
    
    print("\n2️⃣  Review Integration Guide:")
    print("    python integrate_turbulence.py")
    
    print("\n3️⃣  Set up Gazebo (Ubuntu/WSL):")
    print("    cd ~/PX4-Autopilot")
    print("    make px4_sitl gz_x500_windy")
    
    print("\n4️⃣  Run Gazebo Bridge:")
    print("    python gazebo_bridge.py --duration 60")
    
    print("\n5️⃣  Read Full Documentation:")
    print("    Open ADVANCED_FEATURES.md")
    
    print("\n" + "="*64)
    print("🚀 Ready to implement advanced features!")
    print("="*64 + "\n")
    
    return 0

if __name__ == '__main__':
    sys.exit(main())
