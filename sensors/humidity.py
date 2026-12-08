import random
from config import SENSORS


def generate_value() -> float:
    settings = SENSORS["sensor_02"]
    return round(random.uniform(settings["min"], settings["max"]), 2)