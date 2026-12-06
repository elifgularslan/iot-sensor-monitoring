# Öğrenci 1 – Çevrimdışı Modül Doğrulama Kanıtları

- **Tarih (UTC+3):** 2026-12-06
- **Branch / Commit:** `feature/publisher` (`e539097`)
- **Ağ Koşulu:** Çevrimdışı modül doğrulaması (Mosquitto broker ve `sensors/humidity.py` henüz `main` dalında birleştirilmediği için canlı broker çalıştırılmamıştır).

## 1. Sıcaklık Simülasyonu (`sensors/temperature.py`)
- **Amaç:** `generate_value()` fonksiyonunun import sırasında döngü başlatmadığını ve `config.SENSORS["sensor_01"]` sınırları (`18–35 °C`) içinde sayı ürettiğini doğrulamak.
- **Komut:**
  ```powershell
  python -c "from sensors.temperature import generate_value; print([generate_value() for _ in range(10)])"
  ```
- **Gözlenen Gerçek Çıktı:**
  ```text
  [34.53, 21.88, 29.27, 32.91, 34.62, 30.95, 31.33, 25.81, 34.31, 33.33]
  ```
- **Yorum:** Üretilen 10 değerin tamamı `18.0` ile `35.0` aralığındadır ve iki ondalık basamaklı `float` tipindedir.

## 2. Protokol Uyumlu Örnek JSON (`sample_message_sensor_01.json`)
- **Amaç:** `docs/protocol.md` sözleşmesine uygun `message_id`, `sensor_id`, `type`, `timestamp` (UTC), `value`, `unit` ve `sequence` alanlarını doğrulamak ve Öğrenci 3 ile paylaşmak.
- **Hedef Topic:** `sensors/sensor_01/telemetry`
- **Üretilen Gerçek JSON (`sample_message_sensor_01.json`):**
  ```json
  {"message_id": "6d2099d643954ffc95fea3bb3a211ba3-1", "sensor_id": "sensor_01", "type": "temperature", "timestamp": "2026-12-06T12:43:18.794643+00:00", "value": 20.67, "unit": "°C", "sequence": 1}
  ```
- **Yorum:** Alan adları, `°C` birimi ve `+00:00` UTC zaman damgası `docs/protocol.md` ile birebir uyumludur. Süreç başına üretilen UUID (`6d2099d643954ffc95fea3bb3a211ba3`) ve artan `sequence` (`1`) birleşimi sayesinde yeniden başlatmalar arasında `message_id` çakışması önlenmiştir.

## 3. Bağlantısız Durumda Gönderici Logu ve CSV Kaydı (`sample_sent_sensor_01.csv`)
- **Amaç:** Broker kapalıyken publisher uygulamasının çökmediğini ve gönderilemeyen ölçümlerin deney paydasını korumak üzere `skipped_disconnected` olarak kaydedildiğini doğrulamak.
- **Komut:**
  ```powershell
  python -m sensors.publisher --id sensor_01 --qos 1 --interval 0.5 --run-id evidence_offline_sample --count 5
  ```
- **Gözlenen Gerçek Terminal Logu:**
  ```text
  2026-12-06 15:43:19,227 [INFO] Starting publisher | run_id=evidence_offline_sample sensor=sensor_01 client_id=publisher-sensor_01 broker=127.0.0.1:1883 topic=sensors/sensor_01/telemetry qos=1 interval=0.5s
  2026-12-06 15:43:22,238 [WARNING] No CONNACK within 3.0s from 127.0.0.1:1883; continuing measurement loop (unsent readings will be logged as skipped_disconnected while retrying).
  2026-12-06 15:43:22,248 [INFO] run=evidence_offline_sample | seq=1 | id=18a0aae1fa914b6994a903d3157d5a08-1 | ts=2026-12-06T12:43:22.238562+00:00 | val=22.15 °C | qos=1 | status=skipped_disconnected
  2026-12-06 15:43:22,742 [INFO] run=evidence_offline_sample | seq=2 | id=18a0aae1fa914b6994a903d3157d5a08-2 | ts=2026-12-06T12:43:22.738882+00:00 | val=20.69 °C | qos=1 | status=skipped_disconnected
  2026-12-06 15:43:23,240 [INFO] run=evidence_offline_sample | seq=3 | id=18a0aae1fa914b6994a903d3157d5a08-3 | ts=2026-12-06T12:43:23.239071+00:00 | val=25.69 °C | qos=1 | status=skipped_disconnected
  2026-12-06 15:43:23,741 [INFO] run=evidence_offline_sample | seq=4 | id=18a0aae1fa914b6994a903d3157d5a08-4 | ts=2026-12-06T12:43:23.738744+00:00 | val=23.91 °C | qos=1 | status=skipped_disconnected
  2026-12-06 15:43:24,243 [INFO] run=evidence_offline_sample | seq=5 | id=18a0aae1fa914b6994a903d3157d5a08-5 | ts=2026-12-06T12:43:24.239039+00:00 | val=27.77 °C | qos=1 | status=skipped_disconnected
  2026-12-06 15:43:24,244 [INFO] Completed 5 measurement(s). CSV: C:\Users\arsla\Projects\iot-sensor-monitoring\data\experiments\evidence_offline_sample\sent_sensor_01.csv
  2026-12-06 15:43:24,278 [INFO] Publisher stopped cleanly (sensor_01).
  ```
- **Üretilen Gerçek CSV (`sample_sent_sensor_01.csv`):**
  ```csv
  run_id,message_id,sensor_id,sequence,sent_at,qos,send_status
  evidence_offline_sample,18a0aae1fa914b6994a903d3157d5a08-1,sensor_01,1,2026-12-06T12:43:22.238562+00:00,1,skipped_disconnected
  evidence_offline_sample,18a0aae1fa914b6994a903d3157d5a08-2,sensor_01,2,2026-12-06T12:43:22.738882+00:00,1,skipped_disconnected
  evidence_offline_sample,18a0aae1fa914b6994a903d3157d5a08-3,sensor_01,3,2026-12-06T12:43:23.239071+00:00,1,skipped_disconnected
  evidence_offline_sample,18a0aae1fa914b6994a903d3157d5a08-4,sensor_01,4,2026-12-06T12:43:23.738744+00:00,1,skipped_disconnected
  evidence_offline_sample,18a0aae1fa914b6994a903d3157d5a08-5,sensor_01,5,2026-12-06T12:43:24.239039+00:00,1,skipped_disconnected
  ```
- **Yorum:**
  1. İlk `CONNACK` bekleme süresi (`3.0 sn`) sonunda bağlantı kurulamamasına rağmen süreç çökmemiş ve 5 ölçüm eksiksiz üretilip `skipped_disconnected` durumuyla kaydedilmiştir.
  2. Yeni süreç başlatıldığında yeni bir oturum kimliği (`18a0aae1fa914b6994a903d3157d5a08`) oluşmuş ve önceki çalıştırmadaki `6d2099d643954ffc95fea3bb3a211ba3` kimliğiyle tekrar etmemiştir.
  3. `sent_at` zaman damgaları (`22.2385s` -> `22.7388s` -> `23.2390s` -> `23.7387s` -> `24.2390s`) `time.monotonic()` zamanlayıcısı sayesinde `0.5 s` üretim aralığının milisaniye altı hassasiyetle korunduğunu göstermektedir.

## 4. Birim Testleri (`tests/test_publisher.py`)
- **Komut:**
  ```powershell
  python -m pytest tests/test_publisher.py -v
  ```
- **Gözlenen Sonuç:** 7/7 birim testi başarılı (`passed`). Canlı Mosquitto broker testleri (QoS 0/1, reconnect) ve T1/T2 deneyleri Öğrenci 2'nin broker PR'ı birleştirildikten sonra eklenecektir.