# Canlı T6 Deney Kanıtları (Tek Sensör Kesintisi ve Yeniden Bağlanma)

- **Tarih:** 11 Aralık 2026
- **Ortam:** Windows, Python 3.13.12, Mosquitto 2.0.22 (`broker/mosquitto.conf`, `127.0.0.1:1883`, MQTT 3.1.1)
- **Uygulama Sürümü (Commit):** `bea9ae8`
- **Run ID:** `t6-sensor04-stop-reconnect`
- **Parametreler:** 4 bağımsız yayıncı süreci (`sensor_01..04`), `QoS = 1`, `interval = 2.0 s`, dashboard yoklama aralığı `2.0 s`, `OFFLINE_TIMEOUT = 10 s`, toplam 85 sn aktif yayın + 15 sn kuyruk boşalma penceresi.

## Özet Bulgular

- **Canlı `pytest` (`pytest.log`):** Mosquitto açıkken **`38 passed in 3.61s`** (4 modülün tüm birim testleri ve canlı MQTT testi geçti).
- **Normal faz (0–30 sn):** Dört sensör de `ONLINE` olarak düzenli veri gönderdi.
- **Kesinti fazı (30–55 sn):** Yalnızca `sensor_04` süreci `18:21:51.321 UTC` anında durduruldu (son benzersiz alım: `18:21:49.414 UTC`).
  - Dashboard (`load_dashboard_data`, 2 sn yoklama) `sensor_04` kartını **`18:22:01.305 UTC`** anında **`OFFLINE`** olarak işaretledi (**son alımdan `+11.891 s`**, durdurma komutundan `+9.984 s` sonra — beklenen `10–12 s` penceresi içinde).
  - `sensor_01`, `sensor_02` ve `sensor_03` deney boyunca kesintisiz **`ONLINE`** kaldı (`43/43` ölçüm).
- **Toparlanma fazı (55–85 sn):** `sensor_04` aynı `--run-id` ile `18:22:16.338 UTC` anında yeniden başlatıldı.
  - Yeni süreç benzersiz yeni bir oturum UUID'si (`65d29ba3afcc445995df25f8c85f69a0` — önceki: `f47a82a8a7a248559ee897a27538923f`) ürettiği için `message_id` çakışması yaşanmadı.
  - İlk yeni alım `18:22:16.482 UTC` anında geldi; dashboard `18:22:17.345 UTC` anında **`ONLINE`** durumuna döndü (**yeniden başlatmadan `+1.007 s`** sonra).
- **`tests/analyze_results.py` (`summary.csv`):** Toplam `159/159` benzersiz ölçüm (`%100.00` teslimat), `0` duplicate, medyan gecikme **`0.90 ms`**, p95 **`2.67 ms`**. SQLite satır sayıları (`sensor_01: 43`, `sensor_02: 43`, `sensor_03: 43`, `sensor_04: 30`) `received.csv` ile birebir doğrulandı.

## Klasör İçeriği
- `pytest.log`, `mosquitto.log`, `subscriber.log`, `sensor_01..04.log`
- `sent_sensor_01..04.csv`, `received.csv`, `summary.csv`, `analyze_output.txt`
- `dashboard_timeline.csv`, `t6_events.json`
- `plots/t6_sensor04_timeline.png`, `plots/delivery_breakdown.png`, `plots/latency_distribution.png`
