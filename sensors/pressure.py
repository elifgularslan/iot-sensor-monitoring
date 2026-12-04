"""Simulated atmospheric pressure sensor (sensor_04).

Produces bounded, smoothly varying pressure readings in hPa using the range
configured in ``config.SENSORS["sensor_04"]``. These values are simulated for
testing and do not come from physical hardware.
"""

import random

from config import SENSORS

SENSOR_ID = "sensor_04"
MAX_STEP_HPA = 1.5
_current_value: float | None = None


def generate_value() -> float:
    """Return a single simulated pressure measurement within config bounds."""
    global _current_value

    settings = SENSORS[SENSOR_ID]
    low = float(settings["min"])
    high = float(settings["max"])

    if _current_value is None:
        # Start near standard sea-level pressure (1013.25 hPa) if inside bounds.
        midpoint = (low + high) / 2.0
        start = 1013.25 if low <= 1013.25 <= high else midpoint
        _current_value = start + random.uniform(-3.0, 3.0)
    else:
        _current_value += random.uniform(-MAX_STEP_HPA, MAX_STEP_HPA)

    _current_value = max(low, min(high, _current_value))
    return round(_current_value, 2)
