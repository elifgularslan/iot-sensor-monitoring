import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "sensors.db"
BROKER_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
BROKER_PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC_PREFIX = "sensors"
SUBSCRIBE_TOPIC = "sensors/+/telemetry"
PUBLISH_INTERVAL = 2
OFFLINE_TIMEOUT = 10
SENSORS = {
    "sensor_01": {"type": "temperature", "unit": "°C", "min": 18, "max": 35},
    "sensor_02": {"type": "humidity", "unit": "%", "min": 30, "max": 80},
    "sensor_03": {"type": "light", "unit": "lux", "min": 100, "max": 1000},
    "sensor_04": {"type": "pressure", "unit": "hPa", "min": 980, "max": 1040},
}
