# Öğrenci 1 – Rapor Taslağı ve Bireysel Bölümler

> T1 ve T2’nin canlı MQTT ölçümleri 11 Aralık 2026’da Windows üzerinde, aynı bilgisayarda (`127.0.0.1:1883`, Mosquitto 2.0.22, MQTT 3.1.1) `b21f74f` sürümüyle yapıldı.

---

## 1. Objective and Scope

Bu projenin amacı, dağıtık çevresel sensör düğümlerinden üretilen telemetri verilerinin yayınla–abone ol (publish–subscribe) mimarisi üzerinden merkezi bir alıcıya iletilmesini, kalıcı olarak depolanmasını ve gerçek zamanlı izlenmesini sağlayan uçtan uca bir IoT izleme sistemi geliştirmek ve ağ katmanı/uygulama katmanı davranışlarını deneysel olarak incelemektir. Sistem kapsamında sıcaklık (`sensor_01`, `18–35 °C`), bağıl nem (`sensor_02`, `%30–80`), aydınlık düzeyi (`sensor_03`, `100–1000 lux`) ve atmosferik basınç (`sensor_04`, `980–1040 hPa`) olmak üzere dört ayrı sensör akışı modellenmiştir.

Fiziksel mikrodenetleyici (ör. ESP32) ve donanımsal sensör kurulum maliyetinden bağımsız olarak ağ protokolü davranışlarına odaklanabilmek amacıyla sensör okumaları Python süreçleri tarafından yazılımsal olarak simüle edilmiştir. Üretilen sayısal değerler fiziksel ortam ölçümleri olmasa da ağ üzerinde taşınan paketler TCP/IP (port `1883`) üzerinde çalışan gerçek **MQTT 3.1.1** mesajlarıdır. Proje kapsamı; ortak MQTT yayıncısı (publisher), Mosquitto mesaj aracısı (broker), doğrulama ve tekilleştirme (deduplication) yapan merkezi abone (subscriber), yerel SQLite veritabanı, çevrimdışı/bayat veri tespiti yapan Streamlit arayüzü ile normal çalışma (T1), yük artışı (T2), QoS 0/1 karşılaştırması (T3), broker kesintisi (T4), mükerrer/bozuk mesaj yönetimi (T5) ve tekil sensör kesintisi (T6) deneylerini kapsamaktadır.

---

## 2. Design (Öğrenci 1 Arayüz Katkısı – Publisher ve Mesaj Yapısı)

Dört sensör için dört ayrı istemci kodu yazmak yerine, tüm sensörlerin paylaştığı tek bir modüler yayıncı (`sensors/publisher.py`) ve çoklu süreç başlatıcısı (`sensors/run_sensors.py`) tasarlanmıştır. Her sensör bağımsız bir işletim sistemi süreci ve benzersiz bir MQTT istemci kimliği (`publisher-sensor_01` .. `publisher-sensor_04`) ile broker'a ayrı TCP bağlantısı kurar ve yalnızca `sensors/<sensor_id>/telemetry` konusuna (`retain=False`) yayın yapar.

Her telemetri mesajı UTF-8 kodlamalı JSON biçimindedir ve şu yedi alanı içerir:
- `sensor_id`: Mesajın hangi mantıksal sensör kaynağından geldiğini belirtir ve topic tutarlılığı doğrulamasında kullanılır.
- `sequence`: Tek bir yayıncı oturumu içindeki ardışık üretim sırasını (`1, 2, ...`) gösterir; süreç yeniden başlatıldığında sıfırlanır.
- `message_id` (`<session_uuid>-<sequence>`): Süreç başlangıcında `uuid.uuid4().hex` ile üretilen oturum kimliği ve sıra numarasının birleşimidir. Yayıncı yeniden başlatılsa bile kimliklerin çakışmamasını, QoS 1 tekrar iletimlerinde alıcının mükerrer kayıtları elemesini ve deney analizinde gönderilen–alınan mesajların birebir eşleştirilmesini sağlar.
- `timestamp`: Ölçümün ağa verildiği veya alındığı anı değil, sensörde üretildiği UTC zamanını (`ISO 8601`) taşır; alıcının `received_at` zaman damgasıyla karşılaştırılarak uçtan uca ilk varış gecikmesi hesaplanır.
- `type`, `value`, `unit`: `config.SENSORS` sözleşmesiyle uyumlu ölçüm türü, sayısal değer ve birim bilgisini taşır.

Üretilen gerçek örnek mesaj (`sensors/sensor_01/telemetry`, commit `e539097`):
```json
{"message_id": "6d2099d643954ffc95fea3bb3a211ba3-1", "sensor_id": "sensor_01", "type": "temperature", "timestamp": "2026-12-06T12:43:18.794643+00:00", "value": 20.67, "unit": "°C", "sequence": 1}
```

---

## 3. Implementation (Sıcaklık Modülü, Ortak Publisher ve Başlatıcı)

### 3.1. Sıcaklık Simülasyonu (`sensors/temperature.py`)
`sensor_01` modülü ortak sensör sözleşmesine uygun olarak parametresiz `generate_value()` fonksiyonunu sunar. `config.SENSORS["sensor_01"]` altındaki `18–35 °C` sınırlarını okuyarak `random.uniform(low, high)` ile sözde rastgele tekdüze dağılımlı bir `float` üretir ve `round(..., 2)` ile iki ondalık basamağa yuvarlar. Modül `import` edildiğinde ağ bağlantısı veya döngü başlatmaz.

### 3.2. Ortak MQTT Publisher ve Gönderim Logları (`sensors/publisher.py`)
Yayıncı modülü `importlib.import_module` kullanarak yalnızca `--id` parametresiyle seçilen sensör modülünü dinamik (lazy) olarak yükler; böylece sensörler birbirinden bağımsız çalıştırılabilir ve test edilebilir. Komut satırı arayüzü (`argparse`) `--id`, `--qos` (`0` veya `1`), pozitif `--interval` ve dosya sistemi için güvenli `--run-id` (`^[A-Za-z0-9_-]+$`) doğrulamalarını zorunlu kılar.

Ağ katmanında **Paho MQTT 2.x** (`CallbackAPIVersion.VERSION2`) ve **MQTT 3.1.1** (`mqtt.MQTTv311`) kullanılmıştır. `reconnect_delay_set(min_delay=1, max_delay=10)`, `connect_async` ve `loop_start()` ile arka plan ağ döngüsü kurularak broker başlangıçta kapalı olsa veya çalışma sırasında kopsa bile uygulamanın çökmemesi ve üstel geri çekilmeyle otomatik yeniden bağlanması sağlanmıştır. Zamanlayıcı kaymasını (drift) önlemek için `time.monotonic()` tabanlı periyodik döngü kullanılmıştır.

Her üretilen ölçüm için `data/experiments/<run_id>/sent_<sensor_id>.csv` dosyasına tek satır yazılır ve anında `flush()` edilir:
- Bağlantı aktifken `client.publish(..., retain=False)` çağrısı `MQTT_ERR_SUCCESS` döndürürse `send_status=accepted` yazılır. Bu durum mesajın yerel Paho tamponuna kabul edildiğini gösterir; uçtan uca subscriber teslimatı anlamına gelmez.
- Broker bağlantısı yokken üretilen ölçümler ağa gönderilmez ancak deney paydasının (toplam üretilen mesaj sayısı) eksilmemesi için `skipped_disconnected` olarak kaydedilir. Uygulama kendi başına yeni bir `message_id` üretip eski ölçümü tekrar göndermez; QoS 1 tekrar iletimi Paho protokol yığınına bırakılmıştır.

### 3.3. Çoklu Sensör Başlatıcı (`sensors/run_sensors.py`)
Dört sensörü tek komutla aynı deney parametreleriyle (`--qos`, `--interval`, `--run-id`) başlatmak için `subprocess.Popen` tabanlı bir üst süreç yöneticisi yazılmıştır. Alt süreçlerden biri hata koduyla sonlanırsa diğer sensörlerin çalışması bozulmaz ve durum terminale raporlanır; `Ctrl+C` (`KeyboardInterrupt`) alındığında tüm alt süreçler önce `terminate()`, zaman aşımı halinde `kill()` ile temizlenerek sahipsiz süreç (orphan process) kalması engellenir.

---

## 4. Test Methodology (T1 Normal Çalışma ve T2 Yük Değişimi)

### 4.1. T1 – Normal Çalışma Deneyi (Lider: Öğrenci 1)
- **Amaç:** Kesintisiz ağ koşullarında dört eş zamanlı sensör yayınının uçtan uca teslimat oranını, mükerrer mesaj sayısını ve temel gecikme (referans) değerlerini ölçmek.
- **Başlangıç Koşulları:** Mosquitto broker aktif (`1883`), merkezi subscriber yeni `run_id` ile bağlı ve `SUBACK` almış durumda, dört sensör henüz başlatılmamış.
- **Sabit Tutulan Parametreler:** 4 sensör (`sensor_01..04`), `QoS = 1`, `interval = 2.0 s` (toplam teorik hız `2 mesaj/s`), yayın süresi `120 s`, bitiş sonrası kuyruk boşalma beklemesi `15 s`.
- **Adımlar** Subscriber’ın `SUBACK` kaydı doğrulandıktan sonra dört bağımsız `python -m sensors.publisher` süreci başlatıldı. Her süreçte `--id`, `--qos 1`, `--interval`, `--run-id` ve `--count` kullanıldı. 120 sn yayın penceresi için sensör başına `120 / interval` ölçüm üretildi. Yayıncılar kendiliğinden kapandı. Subscriber 15 sn daha açık tutuldu. Metrikler `python -m tests.analyze_results --run-id <run_id>` ile çıkarıldı.
- **Beklenen Sonuç:** Bağlantı kesintisi olmayan yerel ortamda üretilen tüm mesajların kayıpsız (%100'e yakın teslimat oranıyla) alınması, mükerrer (duplicate) mesaj oluşmaması veya oluşursa veritabanında tekilleştirilmesi ve düşük/kararlı gecikme görülmesi.

### 4.2. T2 – Yük Değişimi Deneyi (Lider: Öğrenci 1)
- **Amaç:** Sensör sayısı (`4`), `QoS = 1`, yayın süresi (`120 s`) ve ağ ortamı sabit tutulurken gönderim aralığının küçültülmesiyle artan mesaj hızının teslimat oranı ile medyan/p95 uçtan uca gecikmeye etkisini ölçmek.
- **Başlangıç Koşulları:** Mosquitto broker aktif (`1883`), merkezi subscriber ilgili izole `run_id` ile bağlı ve `SUBACK` almış durumda, önceki koşumdan kalan aktif yayıncı yok.
- **Değiştirilen Tek Değişken (`--interval`):**
  1. `interval = 2.0 s` (~2 mesaj/sn toplam)
  2. `interval = 1.0 s` (~4 mesaj/sn toplam)
  3. `interval = 0.25 s` (~16 mesaj/sn toplam)
- **Adımlar** T1 ile aynı koşullarda, farklı `run_id` değerleriyle sensör başına sırasıyla 60, 120 ve 480 ölçüm üretildi. `python -m tests.analyze_results --compare <run_2s> <run_1s> <run_025s>` ile üç kademe karşılaştırıldı.
- **Beklenen Sonuç:** Gönderim aralığı 2 sn'den 1 sn ve 0.25 sn'ye düşürüldüğünde saniyedeki mesaj hızının yaklaşık 2, 4 ve 16 mesaj/sn seviyelerine çıkması; sistem kapasitesi aşılmadığı sürece teslimat oranının korunması ancak artan trafik yoğunluğuyla birlikte uçtan uca p95 gecikmede artış gözlenebilmesi.

---

## 5. Findings (T1 ve T2 Sonuçları)

| Deney | Run ID | QoS | Aralık (sn) | Üretilen | Paho kabul | Atlanan/hata | Benzersiz alım | Tekrar | Teslim (%) | Medyan (ms) | p95 (ms) | Benzersiz alım/sn |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T1 (Normal) | `t1-normal-2s` | 1 | 2,0 | 240 | 240 | 0 | 240 | 0 | 100,00 | 3,918 | 14,811 | 2,00 |
| T2-A (Yük) | `t2-load-2s` | 1 | 2,0 | 240 | 240 | 0 | 240 | 0 | 100,00 | 1,119 | 6,575 | 2,00 |
| T2-B (Yük) | `t2-load-1s` | 1 | 1,0 | 480 | 480 | 0 | 480 | 0 | 100,00 | 1,517 | 15,052 | 4,00 |
| T2-C (Yük) | `t2-load-025s` | 1 | 0,25 | 1920 | 1920 | 0 | 1920 | 0 | 100,00 | 8,579 | 26,073 | 16,00 |

T1’de SQLite’a her sensörden 60 ölçüm yazıldı. Yayın sırasında dashboard’un kullandığı canlı veri okuma işlevi iki kez çağrıldı. `sensor_01` 10 kayda çıktı (7 → 10), `sensor_02` 10 kayda çıktı (7 → 10), `sensor_03` 10 kayda çıktı (7 → 10), `sensor_04` 10 kayda çıktı (7 → 10). İkinci okumada dört sensör de `ONLINE` durumundaydı.

T2’de benzersiz alım hızı sırasıyla 2, 4, 16 mesaj/sn oldu. Medyan gecikmeler 1,119 / 1,517 / 8,579 ms, p95 gecikmeler 6,575 / 15,052 / 26,073 ms olarak ölçüldü. Yük arttıkça p95 gecikme her kademede yükseldi. Dört koşumda da üretilen tüm mesajlar alındı ve tekrar görülmedi. Her ayar bir kez, aynı bilgisayarda ölçüldü. Bu sonuçlar kullanılan yük düzeyleriyle sınırlıdır.

Teslim oranı `benzersiz alım / üretilen`, alım hızı `benzersiz alım / 120 sn` olarak hesaplandı. Gecikme, üretim ile subscriber’ın ilk alımı arasındaki süredir. Her koşumun SQLite kayıtları alım CSV’sindeki mesaj kimlikleriyle doğrulandı. Ham CSV’ler, süreç logları, `summary.csv`, T2 karşılaştırma grafikleri ve SQLite/dashboard doğrulama çıktıları `docs/evidence/student1/live-t1-t2/` altındadır.

---

## 6. Evaluation, Sınırlamalar ve Gelecekteki Geliştirmeler (Öğrenci 1 Taslağı)

1. **Simülasyon ve Fiziksel Ortam Farkı:** Sensör verileri yazılımsal rastgele sayı üreteçleriyle oluşturulduğundan donanımsal ADC gürültüsü, sensör ısınma süresi veya mikrodenetleyici bellek kısıtları modellenmemiştir; deneyler doğrudan TCP/MQTT mesajlaşma davranışını ölçmektedir.
2. **Yerel Kabul (`accepted`) ile Uçtan Uca Teslimat Ayrımı:** Yayıncı tarafında Paho `publish()` çağrısının başarılı dönmesi mesajın yalnızca istemci ağ tamponuna alındığını gösterir; broker kesintisi, abone çevrimdışı durumu veya SQLite yazma hatası nedeniyle uçtan uca teslimat garantisi vermez.
3. **Saat Senkronizasyonu Hassasiyeti:** Tek yönlü uçtan uca gecikme (`received_at - sent_at`) hesabında farklı fiziksel bilgisayarlar kullanıldığında işletim sistemi saatleri arasındaki milisaniye düzeyindeki kaymalar (clock skew) ölçüm belirsizliği (hatta negatif gecikme örnekleri) oluşturabilir; bu nedenle temel gecikme karşılaştırmaları aynı makine üzerinde doğrulanmalı, çoklu bilgisayar testlerinde saat farkı sınırlama olarak belirtilmelidir.
4. **Güvenlik Kapsamı:** Kontrollü laboratuvar/LAN testleri için şifresiz TCP (`1883`) ve anonim broker erişimi kullanılmıştır; gerçek bir üretim ortamında bu yapı izinsiz dinleme ve sahte veri enjeksiyonuna açıktır.
5. **Gelecekteki Geliştirmeler (Remaining Work):** İlerleyen aşamalarda sistemin TLS şifrelemesi (port `8883`) ve istemci kimlik doğrulamasıyla güvenli hale getirilmesi, simüle sensörlerin gerçek ESP32/DHT22 donanım düğümleriyle değiştirilmesi ve çoklu bilgisayar ölçümleri için NTP tabanlı saat senkronizasyonu doğrulaması eklenmesi planlanabilir.

---

## 7. Contributions and Resources (Öğrenci 1)

### Bireysel Katkılar (Öğrenci 1)
- `sensors/temperature.py`: Sıcaklık sensörü (`sensor_01`) simülasyon modülünün geliştirilmesi.
- `sensors/publisher.py`: Dinamik modül yüklemeli ortak MQTT 3.1.1 yayıncısı, oturum tabanlı benzersiz `message_id` üretimi, otomatik yeniden bağlanma ve `sent_<sensor_id>.csv` deney loglayıcısının geliştirilmesi.
- `sensors/run_sensors.py`: Dört sensörü ayrı süreçler olarak başlatan ve kontrollü sonlandıran çoklu süreç yöneticisinin yazılması.
- `tests/test_publisher.py`: Sıcaklık aralığı, CLI doğrulaması, protokol şeması ve CSV loglama birim testlerinin yazılması.
- Rapor Bölüm 1, 3 (publisher) ve 6 metinlerinin hazırlanması. T1 ve T2’nin canlı ölçümü ekip adına ayrı olarak yürütüldü.

### Kullanılan Kaynaklar ve Araçlar
- Eclipse Paho MQTT Python Client v2.x Dokümantasyonu: https://eclipse.dev/paho/files/paho.mqtt.python/html/
- OASIS MQTT Version 3.1.1 Standardı: https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html
- Python 3 Standart Kütüphane Dokümantasyonu (`argparse`, `subprocess`, `csv`, `uuid`, `datetime`).

- Canlı broker için MSYS2’nin Windows Mosquitto paketi kullanıldı. [MSYS2 paket dizini](https://repo.msys2.org/mingw/mingw64/)
- Canlı T1/T2 koşumlarının otomasyonu ve sonuçların rapora işlenmesi için Codex desteği kullanıldı.
