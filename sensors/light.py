import random
from config import SENSORS


def generate_value() -> float:
    """Return a simulated light level in lux within the configured range."""
    settings = SENSORS["sensor_03"]
    return round(random.uniform(settings["min"], settings["max"]), 2)