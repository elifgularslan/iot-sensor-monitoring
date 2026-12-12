# Öğrenci 3 – Subscriber, SQLite ve T5 Deneyi

## 2. Design

Merkezi subscriber, Mosquitto üzerinden `sensors/+/telemetry` konusuna QoS 1 ile abone olur. Dört sensörün verisini doğrulayıp tek bir SQLite tablosunda saklar. Işık sensörü (`sensor_03`) için `sensors/light.py`, yapılandırmadaki 100–1.000 lux aralığından iki ondalık basamaklı değerler üretir. Her geçerli mesajın `message_id` değeri hem alım günlüğünde hem veritabanında izlenebilir.

## 3. Implementation

`backend/subscriber.py`, MQTT gövdesini UTF-8 ve JSON olarak okur. Zorunlu alanları, sensör kimliğini, topic eşleşmesini, ölçüm türünü ve birimini, sayısal değerin sonlu olmasını, sıra numarasını ve saat dilimini doğrular. Zaman damgasını UTC’ye dönüştürür. Geçerli alımlar tekilleştirmeden önce `received.csv` dosyasına, reddedilen mesajların nedenleri `subscriber_errors.log` dosyasına yazılır.

`backend/database.py`, SQLite’ı WAL modunda kullanır. `measurements` tablosunda `message_id` birincil anahtardır. `INSERT … ON CONFLICT(message_id) DO NOTHING`, aynı kimlik tekrar geldiğinde ilk satırı korur. Subscriber, yeniden bağlandığında wildcard aboneliğini yeniden kurar.

## 4. Test methodology

T5, 12 Aralık 2026’da Windows üzerinde, `d041c6f` sürümünde çalıştırıldı. Mosquitto 2.0.22, MQTT 3.1.1, QoS 1 ve `127.0.0.1:1883` kullanıldı. Yeni SQLite dosyasıyla başlatılan subscriber’ın `SUBACK` kaydı görüldükten sonra bağımsız bir MQTT istemcisi altı mesajı sırasıyla yayınladı. Normal sensör yayıncıları kapalıydı. Koşum kimliği `t5-live-5cd9168a` idi.

Aynı geçerli ışık mesajı iki kez gönderildi. Ardından bozuk JSON, `unit` alanı eksik JSON ve gövdedeki `sensor_03` kimliğiyle uyuşmayan `sensors/sensor_02/telemetry` konusu denendi. Bu konu wildcard aboneliğine uyduğundan son hatalı mesaj broker tarafından subscriber’a iletildi ve uygulamanın topic doğrulamasına ulaştı. Son adımda yeni kimlikli geçerli bir ışık mesajı gönderildi.

Beklenti, ilk kimlik için iki geçerli alım ve bir SQLite satırı, her geçersiz örnek için bir ret kaydı ve son geçerli örnek için bir yeni SQLite satırıydı. Her gönderimden sonra subscriber çıktısı, alım ve hata günlükleri ile veritabanı sorgusu kontrol edildi.

## 5. Findings

| Gönderim | Subscriber sonucu | Birikimli geçerli alım | Birikimli ret | SQLite satırı |
|---|---|---:|---:|---:|
| İlk geçerli ölçüm | Kaydedildi | 1 | 0 | 1 |
| Aynı kimlik ve aynı gövde | Tekrar olarak işlendi | 2 | 0 | 1 |
| Bozuk JSON | `INVALID_JSON` | 2 | 1 | 1 |
| Eksik `unit` | `VALIDATION_ERROR` | 2 | 2 | 1 |
| Topic ile sensör kimliği uyumsuz | `VALIDATION_ERROR` | 2 | 3 | 1 |
| Yeni kimlikli geçerli ölçüm | Kaydedildi | 3 | 3 | 2 |

SQLite sorgusu `t5-live-5cd9168a-first` ve `t5-live-5cd9168a-recovery` kimliklerinin birer satırı olduğunu gösterdi. Altı yayın broker’dan PUBACK aldı. Mosquitto açıkken otomatik test paketi de çalıştırıldı ve **38 test geçti**. [T5 kanıt dosyaları](../evidence/student3/live-t5/README.md)

## 6. Evaluation

Broker’ın PUBACK yanıtı MQTT yayınını onaylar. Mesajın doğrulanarak SQLite’a yazıldığını görmek için subscriber günlüğü ve SQLite sorgusu birlikte kullanıldı. Aynı gövde iki ayrı yayınla gönderildiği için deney uygulamanın tekilleştirme davranışını doğrular. Kontrollü tekrar iletimi ve iki bilgisayar arasındaki LAN koşulları bu koşumun kapsamı dışındadır.

## 7. Contributions and resources

- Vildan Karaca’nın kod katkısı ışık sensörü, merkezi MQTT subscriber, SQLite veri katmanı ve backend testleridir. [Backend katkısı (`547fccd`)](https://github.com/elifgularslan/iot-sensor-monitoring/commit/547fccd)
- Canlı deney ve rapor hazırlığında Codex desteği kullanıldı. Deney Mosquitto, Eclipse Paho MQTT, Python `sqlite3` ve pytest ile yürütüldü. [Mosquitto](https://mosquitto.org/) · [Paho MQTT](https://eclipse.dev/paho/files/paho.mqtt.python/html/) · [Python sqlite3](https://docs.python.org/3/library/sqlite3.html)
