# Canlı MQTT deney kanıtları

11 Aralık 2026, Windows, Python 3.11.9, Mosquitto 2.0.22. Tüm MQTT süreçleri aynı bilgisayarda `127.0.0.1:1883` üzerinde çalıştı. Uygulama sürümü `b21f74f`. Her koşumun CSV ve logları kendi klasöründedir. Dashboard doğrulaması, arayüzün veri okuma işlevini canlı SQLite üzerinde çağırarak yapıldı. `pytest.log` canlı broker açıkken koşulan otomatik testleri içerir.

- `t1-normal-2s` ilk ve son üretim zamanı `2026-12-11T14:06:18.558858+00:00` ve `2026-12-11T14:08:16.569499+00:00`.
- `t2-load-2s` ilk ve son üretim zamanı `2026-12-11T14:08:33.891872+00:00` ve `2026-12-11T14:10:31.917943+00:00`.
- `t2-load-1s` ilk ve son üretim zamanı `2026-12-11T14:10:49.163341+00:00` ve `2026-12-11T14:12:48.202561+00:00`.
- `t2-load-025s` ilk ve son üretim zamanı `2026-12-11T14:13:04.407092+00:00` ve `2026-12-11T14:15:04.164919+00:00`.
