
"""Simulated temperature sensor module (sensor_01).

Generates synthetic temperature values in degrees Celsius within the bounds
defined in config.SENSORS["sensor_01"]. Does not represent physical hardware.
"""

import random

from config import SENSORS

SENSOR_ID = "sensor_01"


def generate_value() -> float:
    """Return a simulated temperature value in °C within configured bounds."""
    settings = SENSORS[SENSOR_ID]
    low = float(settings["min"])
    high = float(settings["max"])
    return round(random.uniform(low, high), 2)