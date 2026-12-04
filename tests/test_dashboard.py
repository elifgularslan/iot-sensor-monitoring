"""Unit tests for Student 4 deliverables (pressure sensor, dashboard, analysis)."""

import math

from config import SENSORS
from sensors.pressure import generate_value


def test_pressure_generate_value_type_and_bounds():
    settings = SENSORS["sensor_04"]
    low, high = settings["min"], settings["max"]

    values = [generate_value() for _ in range(500)]

    assert all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
    assert all(math.isfinite(v) for v in values)
    assert all(low <= v <= high for v in values)
    assert len(set(values)) > 1
