"""
Advanced Turbulence Modeling - Dryden and Von KÃ¡rmÃ¡n Models
Implements realistic atmospheric turbulence for quadrotor simulation
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from scipy import signal


@dataclass
class TurbulenceParams:
    """Turbulence model parameters"""
    wind_speed_20ft: float = 15.0  # Wind speed at 20ft in knots
    altitude_ft: float = 50.0  # Altitude in feet
    wingspan_m: float = 0.65  # Aircraft wingspan/diameter in meters
    probability_of_exceedance: float = 0.5  # Light turbulence (50%)
    
    # MIL-F-8785C turbulence intensities (m/s)
    # POE: 10^-2 (severe), 10^-4 (moderate), 0.5 (light)
    sigma_w: Optional[float] = None  # Computed from wind_speed_20ft  # noqa: UP045
    sigma_u: Optional[float] = None  # noqa: UP045
    sigma_v: Optional[float] = None  # noqa: UP045
    
    # Dryden scale lengths (m)
    Lu: float = 1750.0  # Longitudinal
    Lv: float = 1750.0  # Lateral
    Lw: float = 1750.0  # Vertical


class DrydenTurbulenceModel:
    """
    Dryden turbulence model (MIL-F-8785C)
    Generates colored noise through shaping filters
    """
    
    def __init__(self, params: TurbulenceParams, dt: float = 0.01):
        """
        Initialize Dryden turbulence model
        
        Args:
            params: Turbulence parameters
            dt: Time step in seconds
        """
        self.params = params
        self.dt = dt
        
        # Compute turbulence intensities if not provided
        if params.sigma_w is None:
            self._compute_intensities()
            
        # Design shaping filters
        self.u_filter = self._design_u_filter()
        self.v_filter = self._design_v_filter()
        self.w_filter = self._design_w_filter()
        
        # Filter states
        self.u_state = signal.lfilter_zi(self.u_filter[0], self.u_filter[1]) * 0
        self.v_state = signal.lfilter_zi(self.v_filter[0], self.v_filter[1]) * 0
        self.w_state = signal.lfilter_zi(self.w_filter[0], self.w_filter[1]) * 0
        
    def _compute_intensities(self):
        """Compute turbulence intensities from wind speed (MIL-F-8785C)"""
        W20 = self.params.wind_speed_20ft  # knots
        h = self.params.altitude_ft  # feet
        
        # Convert to m/s
        W20_ms = W20 * 0.5144
        
        # Medium/high altitude model (h > 1000 ft typically uses this)
        # For low altitude, would use different formulas
        self.params.sigma_w = 0.1 * W20_ms  # Vertical
        self.params.sigma_u = self.params.sigma_w / (0.177 + 0.000823 * h) ** 0.4  # Longitudinal
        self.params.sigma_v = self.params.sigma_u  # Lateral
        
        # Clamp minimum intensity
        self.params.sigma_w = max(self.params.sigma_w, 0.1)
        self.params.sigma_u = max(self.params.sigma_u, 0.1)
        self.params.sigma_v = max(self.params.sigma_v, 0.1)
        
    def _design_u_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design longitudinal (u) turbulence shaping filter"""
        sigma = self.params.sigma_u
        L = self.params.Lu
        V = 10.0  # Approximate airspeed (m/s)
        
        # H(s) = Ïƒ_u * sqrt(2*L/Ï€V) / (1 + L*s/V)
        # Discretize using Tustin (bilinear transform)
        num = [sigma * np.sqrt(2 * L / (np.pi * V))]
        den = [L / V, 1]
        
        return signal.bilinear(num, den, fs=1/self.dt)
        
    def _design_v_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design lateral (v) turbulence shaping filter"""
        sigma = self.params.sigma_v
        L = self.params.Lv
        V = 10.0
        
        # H(s) = Ïƒ_v * sqrt(L/Ï€V) * (1 + sqrt(3)*L*s/V) / (1 + 2*L*s/V + LÂ²*sÂ²/VÂ²)
        num = [sigma * np.sqrt(L / (np.pi * V)) * np.sqrt(3) * L / V,
               sigma * np.sqrt(L / (np.pi * V))]
        den = [L**2 / V**2, 2 * L / V, 1]
        
        return signal.bilinear(num, den, fs=1/self.dt)
        
    def _design_w_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design vertical (w) turbulence shaping filter"""
        sigma = self.params.sigma_w
        L = self.params.Lw
        V = 10.0
        
        # Same form as v filter
        num = [sigma * np.sqrt(L / (np.pi * V)) * np.sqrt(3) * L / V,
               sigma * np.sqrt(L / (np.pi * V))]
        den = [L**2 / V**2, 2 * L / V, 1]
        
        return signal.bilinear(num, den, fs=1/self.dt)
        
    def step(self) -> np.ndarray:
        """
        Generate one timestep of turbulence
        
        Returns:
            turbulence: [u, v, w] velocity perturbations (m/s)
        """
        # White noise inputs
        white_u = np.random.randn()
        white_v = np.random.randn()
        white_w = np.random.randn()
        
        # Filter through shaping filters
        u_turb, self.u_state = signal.lfilter(
            self.u_filter[0], self.u_filter[1], [white_u], zi=self.u_state
        )
        v_turb, self.v_state = signal.lfilter(
            self.v_filter[0], self.v_filter[1], [white_v], zi=self.v_state
        )
        w_turb, self.w_state = signal.lfilter(
            self.w_filter[0], self.w_filter[1], [white_w], zi=self.w_state
        )
        
        return np.array([u_turb[0], v_turb[0], w_turb[0]])


class VonKarmanTurbulenceModel:
    """
    Von KÃ¡rmÃ¡n turbulence model
    More accurate power spectral density than Dryden for high frequencies
    """
    
    def __init__(self, params: TurbulenceParams, dt: float = 0.01):
        """
        Initialize Von KÃ¡rmÃ¡n turbulence model
        
        Args:
            params: Turbulence parameters
            dt: Time step in seconds
        """
        self.params = params
        self.dt = dt
        
        if params.sigma_w is None:
            self._compute_intensities()
            
        # Design higher-order filters for Von KÃ¡rmÃ¡n
        self.u_filter = self._design_vk_u_filter()
        self.v_filter = self._design_vk_v_filter()
        self.w_filter = self._design_vk_w_filter()
        
        # Filter states
        self.u_state = signal.lfilter_zi(self.u_filter[0], self.u_filter[1]) * 0
        self.v_state = signal.lfilter_zi(self.v_filter[0], self.v_filter[1]) * 0
        self.w_state = signal.lfilter_zi(self.w_filter[0], self.w_filter[1]) * 0
        
    def _compute_intensities(self):
        """Compute turbulence intensities (same as Dryden)"""
        W20 = self.params.wind_speed_20ft
        h = self.params.altitude_ft
        W20_ms = W20 * 0.5144
        
        self.params.sigma_w = 0.1 * W20_ms
        self.params.sigma_u = self.params.sigma_w / (0.177 + 0.000823 * h) ** 0.4
        self.params.sigma_v = self.params.sigma_u
        
        self.params.sigma_w = max(self.params.sigma_w, 0.1)
        self.params.sigma_u = max(self.params.sigma_u, 0.1)
        self.params.sigma_v = max(self.params.sigma_v, 0.1)
        
    def _design_vk_u_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design Von KÃ¡rmÃ¡n longitudinal filter (3rd order approximation)"""
        sigma = self.params.sigma_u
        L = self.params.Lu
        V = 10.0
        
        # H(s) = Ïƒ_u * sqrt(2*L/Ï€V) * (1 + 8/3*(1.339*L*s/V)) / 
        #        (1 + 2.7478*L*s/V + 2.9958*(L*s/V)Â² + (L*s/V)Â³)
        
        num = [sigma * np.sqrt(2*L/(np.pi*V)) * 8/3 * 1.339 * L/V,
               sigma * np.sqrt(2*L/(np.pi*V))]
        den = [(L/V)**3, 2.9958*(L/V)**2, 2.7478*L/V, 1]
        
        return signal.bilinear(num, den, fs=1/self.dt)
        
    def _design_vk_v_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design Von KÃ¡rmÃ¡n lateral filter"""
        sigma = self.params.sigma_v
        L = self.params.Lv
        V = 10.0
        
        # Similar to Dryden but with Von KÃ¡rmÃ¡n coefficients
        num = [sigma * np.sqrt(L/(np.pi*V)) * 1.5*L/V,
               sigma * np.sqrt(L/(np.pi*V))]
        den = [(L/V)**2, 2*L/V, 1]
        
        return signal.bilinear(num, den, fs=1/self.dt)
        
    def _design_vk_w_filter(self) -> tuple[np.ndarray, np.ndarray]:
        """Design Von KÃ¡rmÃ¡n vertical filter"""
        return self._design_vk_v_filter()  # Same structure as lateral
        
    def step(self) -> np.ndarray:
        """Generate one timestep of turbulence"""
        white_u = np.random.randn()
        white_v = np.random.randn()
        white_w = np.random.randn()
        
        u_turb, self.u_state = signal.lfilter(
            self.u_filter[0], self.u_filter[1], [white_u], zi=self.u_state
        )
        v_turb, self.v_state = signal.lfilter(
            self.v_filter[0], self.v_filter[1], [white_v], zi=self.v_state
        )
        w_turb, self.w_state = signal.lfilter(
            self.w_filter[0], self.w_filter[1], [white_w], zi=self.w_state
        )
        
        return np.array([u_turb[0], v_turb[0], w_turb[0]])


class TurbulenceSimulator:
    """High-level interface for turbulence simulation"""
    
    def __init__(
        self, model_type: str = 'dryden', params: Optional[TurbulenceParams] = None, dt: float = 0.01  # noqa: UP045
    ):
        """
        Initialize turbulence simulator
        
        Args:
            model_type: 'dryden' or 'vonkarman'
            params: Turbulence parameters (uses defaults if None)
            dt: Time step in seconds
        """
        self.dt = dt
        self.params = params or TurbulenceParams()
        
        if model_type.lower() == 'dryden':
            self.model = DrydenTurbulenceModel(self.params, dt)
        elif model_type.lower() == 'vonkarman':
            self.model = VonKarmanTurbulenceModel(self.params, dt)
        else:
            raise ValueError(f"Unknown model type: {model_type}")
            
        # Mean wind vector
        self.mean_wind = np.array([1.5, 0.0, 0.0])  # Default +X wind
        
        # Gust model
        self.gust_enabled = False
        self.gust_amplitude = 2.0  # m/s
        self.gust_duration = 2.0  # seconds
        self.gust_start_time = None
        self.gust_time_elapsed = 0.0
        
    def set_mean_wind(self, wind: np.ndarray):
        """Set mean wind vector"""
        self.mean_wind = np.array(wind)
    
    def reset(self):
        """Reset turbulence simulator state"""
        # Reset gust state
        self.gust_enabled = False
        self.gust_start_time = None
        self.gust_time_elapsed = 0.0
        
        # Reinitialize the turbulence model to reset filters
        model_type = 'dryden' if isinstance(self.model, DrydenTurbulenceModel) else 'vonkarman'
        if model_type == 'dryden':
            self.model = DrydenTurbulenceModel(self.params, self.dt)
        else:
            self.model = VonKarmanTurbulenceModel(self.params, self.dt)
        
    def inject_gust(self, amplitude: float = 2.0, duration: float = 2.0):
        """
        Inject a discrete gust
        
        Args:
            amplitude: Gust amplitude (m/s)
            duration: Gust duration (seconds)
        """
        self.gust_enabled = True
        self.gust_amplitude = amplitude
        self.gust_duration = duration
        self.gust_start_time = 0.0
        self.gust_time_elapsed = 0.0
        
    def _compute_gust(self) -> np.ndarray:
        """Compute discrete gust using 1-cosine shape"""
        if not self.gust_enabled:
            return np.zeros(3)
            
        t = self.gust_time_elapsed
        T = self.gust_duration
        
        if t >= T:
            self.gust_enabled = False
            return np.zeros(3)
            
        # 1-cosine gust shape
        gust_factor = 0.5 * (1 - np.cos(2 * np.pi * t / T))
        gust_vector = np.array([self.gust_amplitude * gust_factor, 0.0, 0.0])
        
        self.gust_time_elapsed += self.dt
        
        return gust_vector
        
    def step(self) -> np.ndarray:
        """
        Generate total wind vector
        
        Returns:
            wind: [u, v, w] total wind velocity (m/s)
        """
        # Turbulence component
        turbulence = self.model.step()
        
        # Gust component
        gust = self._compute_gust()
        
        # Total wind = mean + turbulence + gust
        return self.mean_wind + turbulence + gust


def demo_turbulence():
    """Demo turbulence models"""
    import matplotlib.pyplot as plt
    
    # Simulation parameters
    duration = 60.0  # seconds
    dt = 0.01
    steps = int(duration / dt)
    
    # Light turbulence at 50ft altitude
    params = TurbulenceParams(
        wind_speed_20ft=15.0,  # 15 knots
        altitude_ft=50.0,
        wingspan_m=0.65
    )
    
    # Create simulators
    dryden_sim = TurbulenceSimulator('dryden', params, dt)
    dryden_sim.set_mean_wind([2.0, 0.0, 0.0])
    
    vonkarman_sim = TurbulenceSimulator('vonkarman', params, dt)
    vonkarman_sim.set_mean_wind([2.0, 0.0, 0.0])
    
    # Inject gust at t=20s
    dryden_sim.inject_gust(amplitude=3.0, duration=4.0)
    vonkarman_sim.inject_gust(amplitude=3.0, duration=4.0)
    
    # Simulate
    time = np.arange(0, duration, dt)
    dryden_wind = np.zeros((steps, 3))
    vonkarman_wind = np.zeros((steps, 3))
    
    for i in range(steps):
        if i * dt >= 20.0 and not dryden_sim.gust_enabled:
            dryden_sim.inject_gust(amplitude=3.0, duration=4.0)
            vonkarman_sim.inject_gust(amplitude=3.0, duration=4.0)
            
        dryden_wind[i] = dryden_sim.step()
        vonkarman_wind[i] = vonkarman_sim.step()
        
    # Plot results
    fig, axes = plt.subplots(3, 2, figsize=(14, 10))
    fig.suptitle('Turbulence Models Comparison', fontsize=16)
    
    components = ['u (longitudinal)', 'v (lateral)', 'w (vertical)']
    
    for i in range(3):
        # Dryden
        axes[i, 0].plot(time, dryden_wind[:, i], 'b-', linewidth=0.5, alpha=0.7)
        axes[i, 0].set_ylabel(f'{components[i]} (m/s)')
        axes[i, 0].set_title(f'Dryden - {components[i]}')
        axes[i, 0].grid(True, alpha=0.3)
        axes[i, 0].axhline(y=2.0 if i == 0 else 0.0, color='r', linestyle='--', alpha=0.5, label='Mean')
        
        # Von KÃ¡rmÃ¡n
        axes[i, 1].plot(time, vonkarman_wind[:, i], 'g-', linewidth=0.5, alpha=0.7)
        axes[i, 1].set_ylabel(f'{components[i]} (m/s)')
        axes[i, 1].set_title(f'Von KÃ¡rmÃ¡n - {components[i]}')
        axes[i, 1].grid(True, alpha=0.3)
        axes[i, 1].axhline(y=2.0 if i == 0 else 0.0, color='r', linestyle='--', alpha=0.5, label='Mean')
        
    axes[2, 0].set_xlabel('Time (s)')
    axes[2, 1].set_xlabel('Time (s)')
    
    plt.tight_layout()
    plt.savefig('figures/turbulence_comparison.png', dpi=150)
    print("Saved figures/turbulence_comparison.png")
    plt.show()
    
    # Print statistics
    print("\n" + "="*70)
    print("TURBULENCE STATISTICS")
    print("="*70)
    print("\nDryden Model:")
    print(f"  Ïƒ_u = {params.sigma_u:.3f} m/s")
    print(f"  Ïƒ_v = {params.sigma_v:.3f} m/s")
    print(f"  Ïƒ_w = {params.sigma_w:.3f} m/s")
    print("\nActual Standard Deviations:")
    print(f"  Dryden:    u={np.std(dryden_wind[:,0]):.3f}, v={np.std(dryden_wind[:,1]):.3f}, w={np.std(dryden_wind[:,2]):.3f}")
    print(f"  Von KÃ¡rmÃ¡n: u={np.std(vonkarman_wind[:,0]):.3f}, v={np.std(vonkarman_wind[:,1]):.3f}, w={np.std(vonkarman_wind[:,2]):.3f}")


if __name__ == '__main__':
    demo_turbulence()
