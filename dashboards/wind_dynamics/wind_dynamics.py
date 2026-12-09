"""wind_dynamics.py — Wind & dynamics view.

No dedicated API routes — this view polls /api/state from live_simulator.py.
The Blueprint is registered in app.py. The /wind page route is served by app.py.
"""
from flask import Blueprint

wind_bp = Blueprint("wind_dynamics", __name__)

# No routes defined here — app.py serves wind_dynamics.html directly.
# Add wind-specific API endpoints here if needed in the future.
