"""
Integrate turbulence modeling into existing dashboard
Modifies dashboard.py to use Dryden/Von Kármán turbulence
"""

import sys
import os

# Instructions for integration
INTEGRATION_INSTRUCTIONS = """
╔══════════════════════════════════════════════════════════════════════════╗
║          TURBULENCE INTEGRATION GUIDE FOR dashboard.py                   ║
╚══════════════════════════════════════════════════════════════════════════╝

1. Add import at top of dashboard.py:
   
   from turbulence_model import TurbulenceSimulator, TurbulenceParams

2. In QuadrotorSimulator.__init__, add turbulence initialization:

   # Turbulence model
   turb_params = TurbulenceParams(
       wind_speed_20ft=15.0,  # 15 knots wind
       altitude_ft=50.0,
       wingspan_m=0.65
   )
   self.turbulence_sim = TurbulenceSimulator('dryden', turb_params, dt=self.dt)
   self.turbulence_sim.set_mean_wind(self.true_wind)
   self.use_turbulence = False  # Toggle

3. In QuadrotorSimulator.step(), replace wind model:

   # OLD:
   self.true_wind = self.wind_field + self.wind_gust
   
   # NEW:
   if self.use_turbulence:
       self.true_wind = self.turbulence_sim.step()
   else:
       self.true_wind = self.wind_field + self.wind_gust

4. Add turbulence toggle to /api/control endpoint:

   data = request.get_json()
   if 'use_turbulence' in data:
       sim.use_turbulence = data['use_turbulence']

5. Update frontend control panel (live_simulator.html):

   <label class="control-toggle">
     <input type="checkbox" id="use-turbulence">
     <span>Turbulence Model</span>
   </label>
   
   <div class="control-row">
     <label>Turbulence Type</label>
     <select id="turbulence-type">
       <option value="dryden">Dryden</option>
       <option value="vonkarman">Von Kármán</option>
     </select>
   </div>

6. Update /api/state to include turbulence info:

   return {
       ...
       'turbulence_enabled': sim.use_turbulence,
       'turbulence_sigma_u': sim.turbulence_sim.params.sigma_u if sim.use_turbulence else 0,
       ...
   }

═══════════════════════════════════════════════════════════════════════════

USAGE EXAMPLES:

# Light turbulence (default)
params = TurbulenceParams(wind_speed_20ft=15.0, altitude_ft=50.0)

# Moderate turbulence
params = TurbulenceParams(wind_speed_20ft=25.0, altitude_ft=100.0)

# Severe turbulence
params = TurbulenceParams(wind_speed_20ft=40.0, altitude_ft=200.0)

# With gust injection
sim.turbulence_sim.inject_gust(amplitude=5.0, duration=3.0)

═══════════════════════════════════════════════════════════════════════════
"""

def main():
    print(INTEGRATION_INSTRUCTIONS)
    
    # Check if files exist
    if not os.path.exists('turbulence_model.py'):
        print("\n❌ ERROR: turbulence_model.py not found!")
        return 1
        
    if not os.path.exists('dashboard.py'):
        print("\n⚠️  WARNING: dashboard.py not found in current directory")
        print("   Make sure to run this from the project root")
        return 1
        
    print("\n✅ Files found!")
    print("\n📝 Follow the integration steps above to add turbulence to your dashboard")
    print("\n🧪 Test turbulence model:")
    print("   python turbulence_model.py")
    
    return 0

if __name__ == '__main__':
    sys.exit(main())
