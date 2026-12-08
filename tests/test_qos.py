import argparse
import csv
from pathlib import Path

from config import DATA_DIR, SENSORS
from sensors.humidity import generate_value

BROKER_CONF_PATH = Path(__file__).resolve().parent.parent / "broker" / "mosquitto.conf"
EXPECTED_SENT_COLUMNS = [
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "qos",
    "send_status",
]
EXPECTED_RECEIVED_COLUMNS = [
    "run_id",
    "message_id",
    "sensor_id",
    "sequence",
    "sent_at",
    "received_at",
    "qos",
]


def test_humidity_generate_value_range():
    settings = SENSORS["sensor_02"]
    for _ in range(100):
        val = generate_value()
        assert isinstance(val, (int, float)) and not isinstance(val, bool)
        assert settings["min"] <= val <= settings["max"]


def test_mosquitto_conf_required_settings():
    assert BROKER_CONF_PATH.exists(), "broker/mosquitto.conf bulunamadi"
    lines = [
        line.strip()
        for line in BROKER_CONF_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert any(line.startswith("listener 1883") for line in lines)
    assert "allow_anonymous true" in lines
    assert "persistence false" in lines
    assert "queue_qos0_messages false" in lines


def validate_experiment_logs(run_id: str) -> dict:
    exp_dir = Path(DATA_DIR) / "experiments" / run_id
    result = {"exp_dir": str(exp_dir), "sent_files": [], "received_ok": False, "errors": []}

    if not exp_dir.exists():
        result["errors"].append(f"Deney klasoru yok: {exp_dir}")
        return result

    for sent_file in sorted(exp_dir.glob("sent_sensor_*.csv")):
        with sent_file.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header != EXPECTED_SENT_COLUMNS:
                result["errors"].append(f"Hatali baslik ({sent_file.name}): {header}")
            else:
                result["sent_files"].append(sent_file.name)

    if not result["sent_files"]:
        result["errors"].append("Hic sent_sensor_*.csv dosyasi bulunamadi.")

    received_file = exp_dir / "received.csv"
    if not received_file.exists():
        result["errors"].append("received.csv bulunamadi.")
    else:
        with received_file.open("r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header != EXPECTED_RECEIVED_COLUMNS:
                result["errors"].append(f"Hatali received.csv basligi: {header}")
            else:
                result["received_ok"] = True

    return result


def main():
    parser = argparse.ArgumentParser(description="QoS (T3/T4) deney hazirlik ve CSV dogrulama araci")
    parser.add_argument("--qos", type=int, choices=[0, 1], required=True, help="Test QoS seviyesi (0 veya 1)")
    parser.add_argument("--run-id", required=True, help="Deney run_id etiketi (or. t3_qos1_r1)")
    parser.add_argument(
        "--scenario",
        choices=["normal", "offline_subscriber", "broker_outage"],
        default="normal",
        help="Deney senaryosu",
    )
    parser.add_argument("--check", action="store_true", help="Deney sonrasi olusan CSV dosyalarini dogrula")
    args = parser.parse_args()

    print(f"=== QoS Deney Plani | run_id={args.run_id} | qos={args.qos} | scenario={args.scenario} ===")
    print("1) Broker:     mosquitto -c broker/mosquitto.conf -v")
    print(f"2) Subscriber: python -m backend.subscriber --run-id {args.run_id}")
    print(f"3) Publishers: python -m sensors.run_sensors --qos {args.qos} --interval 2 --run-id {args.run_id}")
    if args.scenario == "offline_subscriber":
        print("4) Kesinti:    30. sn'de SADECE subscriber'i durdur, 20 sn bekle, ayni run-id ile baslat.")
    elif args.scenario == "broker_outage":
        print("4) Kesinti:    30. sn'de SADECE broker'i durdur, 20 sn bekle, yeniden baslat (istemcilere dokunma).")
    print(f"5) Analiz:     python -m tests.analyze_results --run-id {args.run_id}")

    if args.check:
        report = validate_experiment_logs(args.run_id)
        print("\n--- CSV Dogrulama Sonucu ---")
        print(report)


if __name__ == "__main__":
    main()