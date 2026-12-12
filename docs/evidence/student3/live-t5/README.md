# T5 canlı deney kanıtları

12 Aralık 2026’da `d041c6f` sürümüyle yapılan `t5-live-5cd9168a` koşumunda MQTT 3.1.1 ve QoS 1 kullanıldı. Broker, publisher ve subscriber aynı Windows bilgisayarında `127.0.0.1:1883` üzerinden iletişim kurdu. Deney yeni bir SQLite dosyasıyla başladı.

| Dosya | İçerik |
|---|---|
| [`published.jsonl`](published.jsonl) | Gerçekte gönderilen altı gövde, MQTT konusu ve PUBACK bilgisi |
| [`received.csv`](received.csv) | Tekilleştirme öncesindeki üç geçerli alım |
| [`subscriber_errors.log`](subscriber_errors.log) | Üç geçersiz mesajın ret nedeni |
| [`subscriber.log`](subscriber.log) | SUBACK, iki başarılı kayıt, bir tekrar ve üç ret |
| [`mosquitto.log`](mosquitto.log) | T5 sırasında broker ve MQTT olayları |
| [`steps.csv`](steps.csv) | Her adımdan sonra alım, ret ve SQLite satır sayıları |
| [`sqlite_check.sql`](sqlite_check.sql) ve [`sqlite_results.csv`](sqlite_results.csv) | Tekilleştirme sorgusu ve gerçek sorgu çıktısı |
| [`pytest.log`](pytest.log) | Broker açıkken `python -m pytest -p no:cacheprovider -q` çıktısı |

Süreç loglarında yerel çalışma klasörünün ön eki çıkarıldı. Mesaj kimlikleri, zaman damgaları ve sonuçlar korundu.
