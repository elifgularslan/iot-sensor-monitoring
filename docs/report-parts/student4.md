# Ayşenur Yılmaz – Rapor Taslağı ve Bireysel Bölümler

> Canlı T6 (tek sensör kesintisi ve yeniden bağlanma) ölçümleri 11 Aralık 2026'da Windows üzerinde, aynı bilgisayarda (`127.0.0.1:1883`, Mosquitto 2.0.22, MQTT 3.1.1, Python 3.13.12) `bea9ae8` sürümüyle tamamlandı. Ortak özet tablosu, `main` dalındaki gerçek canlı deney `summary.csv` dosyalarından (T1, T2, T3, T4 ve T6) derlenmiştir.

---

## 2. Design (Dashboard, Güncellik ve Veri Analizi)

Sistemde merkezi MQTT abonesi (`backend/subscriber.py`) doğrulanan benzersiz ölçümleri yerel SQLite veritabanına (`data/sensors.db`, WAL modu) yazar; Streamlit arayüzü (`dashboard/app.py`) ise aynı makinede bu dosyayı **salt-okunur (`mode=ro`)** olarak okur. Bu ayrım sayesinde kullanıcı arayüzü doğrudan MQTT broker'a ek bir bağlantı yükü bindirmez ve veritabanı yazma bütünlüğü yalnızca backend katmanında kalır. Çoklu bilgisayar (LAN) gösteriminde SQLite dosyası ağ üzerinden paylaşılmaz; tarayıcılar dashboard sunucusuna HTTP/WebSocket üzerinden (port `8501`) erişir.

Arayüz ve durum tasarımında iki zaman damgası bilinçli olarak ayrılmıştır:
- **`received_at` (alım zamanı — canlılık göstergesi):** Subscriber'ın sensörden yeni bir benzersiz ölçüm aldığı son UTC anıdır. `ONLINE / OFFLINE` kararı `(now_utc - MAX(received_at))` farkının `config.OFFLINE_TIMEOUT = 10 s` eşiğiyle karşılaştırılmasına dayanır.
- **`sent_at` (ölçüm zamanı — güncellik göstergesi):** Sensör kartında gösterilen en son ölçüm `ORDER BY sent_at DESC` ile seçilir. Böylece QoS 1 kalıcı oturum kuyruğundan geç gelen eski bir mesaj, ekrandaki daha yeni bir fiziksel ölçümü geriye çekmez. Ayrıca `ONLINE` görünen bir sensörün en yeni `sent_at` yaşı 10 saniyeyi aşıyorsa **`STALE DATA`** uyarısı verilir.

Durum eşiği olarak `OFFLINE_TIMEOUT = 10 s` seçilmesinin gerekçesi, varsayılan yayın aralığının (`PUBLISH_INTERVAL = 2 s`) beş katı kadar bir tolerans tanıyarak geçici ağ gecikmesi veya tekil paket dalgalanmalarında yanlış alarmı (false alarm) önlemek, buna karşın gerçek bir veri akışı kesintisini makul sürede fark etmektir.

| Gözlenen Koşul | Ekrandaki Durum | Anlamı |
|---|---|---|
| Sensöre ait hiç kayıt yok | `NO DATA` | Henüz geçerli ölçüm alınmadı |
| `now_utc - MAX(received_at) <= 10 s` | `ONLINE` | Yakın zamanda yeni ölçüm alındı (`sent_at` > 10 s eskiyse ek `STALE DATA` uyarısı) |
| `now_utc - MAX(received_at) > 10 s` | `OFFLINE` | Veri akışı kesilmiş olabilir (gözlenen hareketsizlik) |

---

## 3. Implementation (Basınç Sensörü, Dashboard ve Deney Analiz Scripti)

### 3.1. Basınç Simülasyonu (`sensors/pressure.py`)
`sensor_04` modülü ortak sensör sözleşmesine uygun olarak parametresiz `generate_value()` fonksiyonunu sunar. Aralık sınırlarını sabit kodlamak yerine `config.SENSORS["sensor_04"]` (`980–1040 hPa`) sözlüğünden okur. Gerçekçi bir zaman serisi görünümü elde etmek için standart deniz seviyesi basıncı (`1013.25 hPa`) civarından başlayan ve her çağrıda en fazla `±1.5 hPa` değişen sınırlı rastgele yürüyüş (bounded random walk) uygulanmış, değer `max(low, min(high, ...))` ile kesin olarak sınır içinde tutulup iki ondalık basamağa yuvarlanmıştır. Birim (`hPa`), `timestamp` ve `message_id` ekleme sorumluluğu ortak yayıncıya (`sensors/publisher.py`) bırakılmıştır; modül import edildiğinde ağ bağlantısı veya döngü başlatmaz.

### 3.2. Streamlit Dashboard ve Çevrimdışı Tespiti (`dashboard/app.py`)
Dashboard katmanı aşağıdaki tasarım kararlarıyla geliştirilmiştir:
- **Salt-okunur erişim ve hata dayanıklılığı:** SQLite bağlantısı URI kipinde `?mode=ro` ile açılır ve işlem sonunda `finally` bloğunda kapatılır. Veritabanı dosyası henüz yoksa, `measurements` tablosu oluşturulmadıysa veya yazma sırasında geçici kilit (`database is locked`) oluşursa uygulama çökmez; kullanıcıya açıklayıcı bilgi gösterip bir sonraki yenilemede tekrar dener.
- **Sensör başına ayrı sorgu:** Tüm tablo üzerinde global bir `LIMIT` kullanmak yerine `config.SENSORS` içindeki dört sensör ayrı ayrı sorgulanır. Böylece T2 yük testinde sık veri gönderen bir sensör, daha seyrek veya hiç veri göndermeyen sensörleri ekrandan düşürmez.
- **Ayrı geçmiş grafikleri ve bellek güvenliği:** Sıcaklık (`°C`), nem (`%`), aydınlık (`lux`) ve basınç (`hPa`) farklı birimlere sahip olduğundan dört ayrı Matplotlib zaman serisi grafiği çizilir ve her çizim sonrası `plt.close(fig)` ile bellek sızıntısı önlenir.
- **Periyodik yenileme:** Sonsuz `while True` döngüsü veya uzun süreli önbellekleme yerine Streamlit'in `@st.fragment(run_every="2s")` mekanizması kullanılmıştır.
- **İzole Demo Modu (`dashboard/demo_data.py`):** Backend henüz hazır değilken arayüzün dört durumu da (`ONLINE`, `ONLINE + STALE DATA`, `NO DATA`, `OFFLINE`) doğrulayabilmesi için `data/dashboard_demo.db` üreten yardımcı script eklenmiştir. Varsayılan kaynak her zaman gerçek `data/sensors.db` olup demo modu seçildiğinde ekranda açık `DEMO DATA MODE` uyarısı gösterilir.

### 3.3. Deney Sonuç Analiz Scripti (`tests/analyze_results.py`)
Deney loglarını tekrarlanabilir biçimde ölçmek için geliştirilen CLI aracı (`python -m tests.analyze_results --run-id <run_id>` ve `--compare <run1> <run2> ...`), `data/experiments/<run_id>/` altındaki `sent_sensor_*.csv` dosyaları ile `received.csv` dosyasını `message_id` üzerinden eşleştirir:
- **Doğrulama:** Zorunlu sütun eksikse sessizce sıfır üretmek yerine hata fırlatır; eksik `received.csv`, boş dosya veya göndericide yinelenen `message_id` durumlarında açık uyarı verir.
- **İzole metrikler:** Başka deneyden veya manuel testten gelen eşleşmeyen alımlar `unmatched_received` olarak ayrı sayılır ve teslimat oranına katılmaz. Üretilen bazında teslimat (`100 * received_unique / generated`), eksik oranı (`100 * (generated - received_unique) / generated` — bağlantısızken gönderilemeyen `skipped_disconnected` ölçümleri de içerir, saf IP paket kaybı değildir) ve Paho tarafından kabul edilenler bazında teslimat (`100 * |received_ids ∩ accepted_ids| / |accepted_ids|`) ayrı hesaplanır. Payda sıfır ise `0` yerine `N/A` yazılır.
- **İlk varış gecikmesi:** Her benzersiz `message_id` için `min(received_at) - sent_at` farkı milisaniye cinsinden hesaplanarak ortalama, medyan, p95, min ve max çıkarılır. Negatif gecikme değerleri gizlenmez; olası cihazlar arası saat kayması (clock skew) uyarısıyla raporlanır.
- **Çıktılar:** Terminale sensör bazlı döküm ve Bölüm 10.2 uyumlu Markdown tablo satırı, diske `summary.csv` ve Matplotlib grafikleri (`delivery_breakdown.png`, `latency_distribution.png`, çoklu karşılaştırmada `comparison_delivery_rate.png` ve `comparison_latency.png`) üretilir.

---

## 4. Test Methodology (T6 – Tek Sensörün Durması ve Geri Dönmesi)

### 4.1. T6 – Tekil Sensör Kesintisi ve Yeniden Bağlanma (Sorumlu: Ayşenur Yılmaz)
- **Amaç:** Dört sensör aktif yayın yaparken yalnızca tek bir sensörün durdurulmasının dashboard tarafından ne kadar sürede `OFFLINE` olarak tespit edildiğini, diğer üç sensörün kesintisiz devam edip etmediğini ve durdurulan sensör yeniden başlatıldığında yeni `message_id` oturumuyla ne kadar sürede `ONLINE` durumuna döndüğünü ölçmek.
- **Başlangıç Koşulları:** Mosquitto 2.0.22 broker aktif (`127.0.0.1:1883`), merkezi subscriber `t6-sensor04-stop-reconnect` etiketiyle bağlı ve `SUBACK` almış, dört sensör birbirinden bağımsız dört ayrı süreç olarak (`python -m sensors.publisher --id sensor_0X --qos 1 --interval 2 --run-id t6-sensor04-stop-reconnect`) çalışır durumda ve dashboard veri okuyucusu (`load_dashboard_data`) 2 sn periyotla yoklama yapıyor.
- **Değiştirilen Tek Değişken:** Yalnızca `sensor_04` (basınç) yayıncı sürecinin kontrollü durdurulması ve yeniden başlatılması.
- **Uygulanan Adımlar:**
  1. Dört sensör `18:21:21 UTC` itibarıyla 30 sn normal yayın yaptı; tüm kartların `ONLINE` olduğu doğrulandı.
  2. `t = 30.1 s` (`18:21:51.321 UTC`) anında yalnızca `sensor_04` süreci sonlandırıldı; `sensor_01`, `sensor_02`, `sensor_03`, broker ve subscriber çalışmaya devam etti.
  3. 2 sn'lik dashboard yoklamalarıyla `sensor_04` kartının `OFFLINE` geçiş zamanı ve diğer üç sensörün kesintisizliği kaydedildi.
  4. `t = 55.1 s` (`18:22:16.338 UTC`) anında `sensor_04` aynı `--run-id` ile yeniden başlatıldı; ilk yeni alım zamanı, yeni oturum UUID'si ve `ONLINE` dönüş zamanı kaydedildi.
  5. `t = 85 s` sonunda tüm yayıncılar durduruldu, 15 sn kuyruk boşalma penceresi beklendi, ardından `python -m tests.analyze_results --run-id t6-sensor04-stop-reconnect` çalıştırıldı.
- **Beklenen Sonuç:** `OFFLINE_TIMEOUT = 10 s` eşiği ve `2 s` yenileme periyodu nedeniyle `sensor_04` kartının son alımdan yaklaşık `10–12 s` sonra `OFFLINE` olması; diğer üç sensörün hiç etkilenmemesi; yeniden başlatma sonrası yeni süreç UUID'si sayesinde `message_id` çakışması yaşanmadan veri akışının ve `ONLINE` durumunun hızla geri dönmesi ve geçmiş grafiğinde kesinti süresince net veri boşluğu görünmesi.

---

## 5. Findings (T6 Sonuçları ve Birleştirilmiş Deney Tablosu)

### 5.1. T6 Tek Sensör Kesintisi ve Toparlanma Zaman Çizelgesi (`t6-sensor04-stop-reconnect`)

| Sensör / Arıza | Son Alım Zamanı (UTC) | `OFFLINE` Görüldü (UTC) | Tespit Süresi (s) | Yeniden Başlatma (UTC) | İlk Yeni Alım (UTC) | `ONLINE` Görüldü (UTC) | Toparlanma (s) |
|---|---|---|---|---|---|---|---|
| `sensor_04` durdurma (T6) | `18:21:49.414` | `18:22:01.305` | `11.891` *(durdurma komutundan `9.984`)* | `18:22:16.338` | `18:22:16.482` | `18:22:17.345` | `1.007` *(ilk alımdan `0.863`)* |
| Broker kesintisi (T4 gözlemi) | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` | `[T4 DENEYİ SONRASI]` |

- **Gözlenen T6 Yorumu:**
  1. **Beklenen pencere içinde `OFFLINE` tespiti:** `sensor_04` son ölçümünü `18:21:49.414 UTC`'de teslim ettikten sonra durduruldu. Dashboard 2 sn'lik yoklamasıyla `18:22:01.305 UTC` anında — son benzersiz alımdan tam **`11.891 s`** sonra — `sensor_04`'ü `OFFLINE` olarak raporladı. Bu değer `OFFLINE_TIMEOUT = 10 s` + `2 s` yenileme periyodu nedeniyle öngörülen `10–12 s` aralığıyla birebir örtüşmektedir.
  2. **Diğer üç sensörde sıfır kesinti:** `sensor_01`, `sensor_02` ve `sensor_03` tüm deney boyunca kesintisiz **`ONLINE`** kaldı ve her biri `43/43` (%100) ölçümü SQLite'a yazdı. Bu sonuç, tek sensör arızasının broker kesintisinden (T4) farklı olarak sistemin geri kalanını etkilemediğini doğrulamaktadır.
  3. **Çakışmasız yeniden bağlanma ve hızlı toparlanma:** `sensor_04` yaklaşık 25 saniyelik boşluğun ardından aynı `--run-id` ile yeniden başlatıldığında farklı bir oturum UUID'si (`65d29ba3afcc445995df25f8c85f69a0`, önceki oturum: `f47a82a8a7a248559ee897a27538923f`) üretti; bu sayede `sequence` 1'den başlamasına rağmen 30 ölçümün tamamı benzersiz `message_id` ile kaydedildi (`0` duplicate). Yeniden başlatmadan `0.144 s` sonra ilk yeni ölçüm ulaştı ve `1.007 s` içinde dashboard tekrar `ONLINE` durumuna geçti.
  4. **Kanıtlar:** Tüm ham CSV'ler, `dashboard_timeline.csv`, `t6_events.json`, canlı `pytest.log` (`38 passed in 3.61s`) ve grafikler (`t6_sensor04_timeline.png`, `delivery_breakdown.png`, `latency_distribution.png`) `docs/evidence/student4/live-t6/` altındadır.

### 5.2. Ortak Deney Özet Tablosu (`tests/analyze_results.py` Çıktıları)

| Run ID | Senaryo | QoS | Interval (s) | Üretilen | Paho Kabul | Skipped/Hata | Benzersiz Alım | Duplicate | Teslim % (Üretilen) | Teslim % (Kabul) | Medyan (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `t1-normal-2s` | T1 Normal | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 3.92 | 14.81 |
| `t2-load-2s` | T2-A Yük | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 1.12 | 6.58 |
| `t2-load-1s` | T2-B Yük | 1 | 1.0 | 480 | 480 | 0 | 480 | 0 | 100.00 | 100.00 | 1.52 | 15.05 |
| `t2-load-025s` | T2-C Yük | 1 | 0.25 | 1920 | 1920 | 0 | 1920 | 0 | 100.00 | 100.00 | 8.58 | 26.07 |
| `t3_normal_qos0` | T3-A Normal QoS 0 | 0 | 2.0 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 2.02 | 39.61 |
| `t3_normal_qos1` | T3-A Normal QoS 1 | 1 | 2.0 | 244 | 244 | 0 | 244 | 0 | 100.00 | 100.00 | 1.52 | 11.94 |
| `t3_offline_qos0` | T3-B Offline Sub QoS 0 | 0 | 2.0 | 244 | 244 | 0 | 204 | 0 | 83.61 | 83.61 | 12.14 | 31.77 |
| `t3_offline_qos1` | T3-B Offline Sub QoS 1 | 1 | 2.0 | 240 | 240 | 0 | 240 | 0 | 100.00 | 100.00 | 4.02 | 14504.48 |
| `t4_broker_outage_qos1` | T4 Broker Kesintisi (20s) | 1 | 2.0 | 244 | 200 | 44 | 200 | 0 | 81.97 | 100.00 | 1.02 | 25.34 |
| `t6-sensor04-stop-reconnect` | T6 Tek Sensör Kesintisi | 1 | 2.0 | 159 | 159 | 0 | 159 | 0 | 100.00 | 100.00 | 0.90 | 2.67 |

- **Hazır Ortak Grafikler:**
  - T2 yük karşılaştırma grafikleri: `docs/evidence/student1/live-t1-t2/t2-comparison/` (`comparison_delivery_rate.png`, `comparison_latency.png`)
  - T3 QoS 0 vs QoS 1 karşılaştırma grafiği: `docs/evidence/student4/t3_qos_comparison.png`
  - T6 tek sensör kesinti ve durum zaman çizelgesi: `docs/evidence/student4/live-t6/plots/t6_sensor04_timeline.png`, `delivery_breakdown.png`, `latency_distribution.png`

---

## 6. Evaluation ve Sınırlamalar (Dashboard, Güncellik ve Analiz Katkısı)

1. **Gözlenen `OFFLINE` Tespiti ≠ Fiziksel Kapanma Kanıtı:** Zaman aşımı (`received_at` > 10 s) yalnızca merkezi veritabanına yeni benzersiz ölçüm ulaşmadığını gösterir. Bu durum T6'daki gibi tek bir sensörün durmasından kaynaklanabileceği gibi, ağ kopması, Mosquitto broker kesintisi (T4'te dört kartın aynı anda `OFFLINE` olması) veya subscriber arızasından da kaynaklanabilir. MQTT'nin yerleşik **Last Will and Testament (LWT)** mekanizması beklenmedik TCP kopmalarını broker tarafında hızlıca duyurabilir; ancak süreç donup TCP bağlantısı açık kaldığında veri üretimi dursa bile LWT tetiklenmeyeceği için bu projede uçtan uca veri akışını doğrudan ölçen timeout yaklaşımı tercih edilmiştir.
2. **Tespit Gecikmesinin Alt Sınırı:** `OFFLINE_TIMEOUT = 10 s` eşiği ile dashboard'un `2 s` yenileme aralığı birleştiğinde, gerçek kesinti anı ile ekranda `OFFLINE` görünmesi arasında teorik olarak en az `10–12 s` gözlem gecikmesi oluşur (T6 deneyinde ölçülen `11.891 s` bu modeli doğrudan doğrulamıştır).
3. **Saat Senkronizasyonu ve `STALE DATA` / Gecikme Hassasiyeti:** Farklı fiziksel bilgisayarlarda yapılan LAN testlerinde işletim sistemi saatleri tam eşzamanlı değilse `sent_at` yaşı ve tek yönlü uçtan uca gecikme (`received_at - sent_at`) birkaç milisaniye ila saniye düzeyinde sapabilir (hatta negatif değer üretebilir). `dashboard/app.py` ve `tests/analyze_results.py` bu tür saat kaymalarını gizlemek yerine uyarı olarak gösterir.
4. **Alım Logu ile Veritabanı Kalıcılığı Ayrımı:** `tests/analyze_results.py` teslimat oranını `received.csv` ham alım kayıtlarından hesaplar; SQLite yazma hatası oluşması durumunda `received.csv` satırı veritabanına kalıcı yazım garantisi anlamına gelmez (T6'da SQLite satır sayıları `received.csv` ile ayrıca doğrulanmıştır).

---

## 7. Contributions and Resources (Ayşenur Yılmaz)

### Bireysel Katkılar
- `sensors/pressure.py`: `config.SENSORS["sensor_04"]` sınırlarını (`980–1040 hPa`) kullanan sınırlı rastgele yürüyüş tabanlı basınç sensörü simülasyonunun geliştirilmesi.
- `dashboard/app.py` ve `dashboard/demo_data.py`: Salt-okunur SQLite erişimli, 4 sensör kartlı, ayrı geçmiş grafikli, `NO DATA / ONLINE / OFFLINE / STALE DATA` ve saat kayması tespitli, 2 saniye otomatik yenilemeli Streamlit dashboard'unun ve izole demo veritabanı üreticisinin geliştirilmesi.
- `tests/analyze_results.py`: Ortak CSV deney loglarından `message_id` bazlı teslimat, duplicate, ilk varış gecikmesi (`mean / median / p95`), `summary.csv`, Markdown tablo ve Matplotlib karşılaştırma grafikleri üreten analiz aracının geliştirilmesi.
- `tests/test_dashboard.py`: Sensör, dashboard durum/sıralama mantığı ve analiz scripti için 11 birim testinin yazılması ve çapraz modül entegrasyonunun doğrulanması.
- PR incelemeleri (`feature/backend`, `feature/publisher`, `docs/student1-live-experiments`), canlı T6 deneyinin yürütülmesi (`docs/evidence/student4/live-t6/`), zaman çizelgesi grafiği ve ortak sonuç/rapor katkıları.

### Kullanılan Kaynaklar, Kütüphaneler ve Araçlar
- Streamlit `st.fragment` Dokümantasyonu: https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment
- Python `sqlite3` Standart Kütüphane Dokümantasyonu: https://docs.python.org/3/library/sqlite3.html
- Pandas Dokümantasyonu: https://pandas.pydata.org/docs/
- Matplotlib Dokümantasyonu: https://matplotlib.org/stable/
- pytest Dokümantasyonu: https://docs.pytest.org/
- Canlı broker için MSYS2 Windows Mosquitto (`2.0.22`) paketi kullanılmıştır.
- **Yapay Zeka Destek Beyanı:** Kodlama, birim test tasarımı, canlı T6 deney otomasyonu ve rapor taslağı düzenlemesinde yapay zeka asistanından faydalanılmıştır; üretilen tüm kodlar, testler ve deney çıktıları tarafımdan incelenip çalıştırılarak doğrulanmıştır.
