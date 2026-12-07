# Ayşenur Yılmaz – Rapor Taslağı ve Bireysel Bölümler

> **Not:** Canlı broker ve tam sistem entegrasyonu gerektiren T6 (tek sensör kesintisi/reconnect) ve ortak T1–T5 deney tabloları/grafikleri henüz çalıştırılmadığı için `[DENEY SONRASI DOLDURULACAK]` olarak işaretlenmiştir; gerçek deney CSV'leri ve dashboard gözlemleri alındıktan sonra güncellenecektir.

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
- **Başlangıç Koşulları:** Mosquitto broker aktif (`1883`), merkezi subscriber yeni `run_id` ile bağlı ve `SUBACK` almış, dört sensör birbirinden bağımsız dört ayrı terminalde (`python -m sensors.publisher --id sensor_0X --qos 1 --interval 2 --run-id <run_id>`) çalışır durumda ve dashboard (`http://localhost:8501`) tüm kartları `ONLINE` gösteriyor.
- **Değiştirilen Tek Değişken:** Yalnızca `sensor_04` (basınç) yayıncı sürecinin kontrollü durdurulması ve yeniden başlatılması.
- **Adımlar:**
  1. Dört sensör en az 30 sn normal yayın yapar; tüm kartların `ONLINE` olduğu doğrulanır.
  2. Yalnızca `sensor_04` terminali `Ctrl+C` ile durdurulur; son benzersiz `received_at` zamanı kaydedilir.
  3. Dashboard izlenir; `sensor_04` kartının `OFFLINE` durumuna geçtiği gerçek saat kaydedilir. Diğer üç sensörün güncellenmeye devam ettiği kontrol edilir.
  4. `sensor_04` aynı `--run-id` ile yeniden başlatılır (`python -m sensors.publisher --id sensor_04 --qos 1 --interval 2 --run-id <run_id>`). İlk yeni alım zamanı ve dashboard'un `ONLINE` gösterdiği zaman kaydedilir.
  5. Deney sonunda tüm sensörler durdurulur, 15 sn bekleme penceresi sonrası `python -m tests.analyze_results --run-id <run_id>` ile loglar doğrulanır.
- **Beklenen Sonuç:** `OFFLINE_TIMEOUT = 10 s` eşiği ve `2 s` dashboard yenileme periyodu nedeniyle `sensor_04` kartının son alımdan yaklaşık `10–12 s` (artı işlem/ağ gecikmesi) sonra `OFFLINE` olması; diğer üç sensörün hiç etkilenmemesi; yeniden başlatma sonrası yeni süreç UUID'si sayesinde `message_id` çakışması yaşanmadan veri akışının ve `ONLINE` durumunun geri dönmesi ve geçmiş grafiğinde kesinti süresince veri boşluğu görünmesi.

---

## 5. Findings (T6 ve Birleştirilmiş Deney Tabloları / Grafikler)

> **[DENEY SONRASI DOLDURULACAK]:** Tüm ekip modülleri (broker kurulumu dahil) birleştirilip T1–T6 deneyleri çalıştırıldıktan sonra `tests/analyze_results.py` çıktıları ve dashboard gözlemleri aşağıdaki tablolara ve grafiklere işlenecektir.

### 5.1. T6 Tek Sensör Kesintisi ve Toparlanma Zaman Çizelgesi
| Sensör / Arıza | Son Alım Zamanı (UTC) | `OFFLINE` Görüldü (UTC) | Tespit Süresi (s) | Yeniden Başlatma (UTC) | İlk Yeni Alım (UTC) | `ONLINE` Görüldü (UTC) |
|---|---|---|---|---|---|---|
| `sensor_04` durdurma (T6) | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| Broker kesintisi (T4 gözlemi) | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

### 5.2. Ortak Deney Özet Tablosu (T1–T4, `analyze_results.py` Çıktısı)
| Run ID | Senaryo | QoS | Interval (s) | Üretilen | Paho Kabul | Skipped/Hata | Benzersiz Alım | Duplicate | Teslim % (Üretilen) | Teslim % (Kabul) | Medyan (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `[TBD]` | T1 Normal | 1 | 2.0 | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `[TBD]` | T2 Yük (1s / 0.25s) | 1 | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `[TBD]` | T3 QoS 0 / QoS 1 | 0 / 1 | 2.0 | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |
| `[TBD]` | T4 Broker Kesintisi | 1 | 2.0 | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

- **Planlanan Ortak Grafikler:** T2 aralığa göre p95 gecikme ve teslimat oranı, T3 QoS 0/1 senaryo karşılaştırması, T6 tek sensör kesinti ve geri dönüş grafiği / ekran görüntüleri (`docs/evidence/student4/`).

---

## 6. Evaluation ve Sınırlamalar (Dashboard, Güncellik ve Analiz Katkısı)

1. **Gözlenen `OFFLINE` Tespiti ≠ Fiziksel Kapanma Kanıtı:** Zaman aşımı (`received_at` > 10 s) yalnızca merkezi veritabanına yeni benzersiz ölçüm ulaşmadığını gösterir. Bu durum tek bir sensörün durmasından kaynaklanabileceği gibi, ağ kopması, Mosquitto broker kesintisi (T4'te dört kartın aynı anda `OFFLINE` olması) veya subscriber arızasından da kaynaklanabilir. MQTT'nin yerleşik **Last Will and Testament (LWT)** mekanizması beklenmedik TCP kopmalarını broker tarafında hızlıca duyurabilir; ancak süreç donup TCP bağlantısı açık kaldığında veri üretimi dursa bile LWT tetiklenmeyeceği için bu projede uçtan uca veri akışını doğrudan ölçen timeout yaklaşımı tercih edilmiştir.
2. **Tespit Gecikmesinin Alt Sınırı:** `OFFLINE_TIMEOUT = 10 s` eşiği ile dashboard'un `2 s` yenileme aralığı birleştiğinde, gerçek kesinti anı ile ekranda `OFFLINE` görünmesi arasında teorik olarak en az `10–12 s` (artı ağ/işlem süresi) gözlem gecikmesi oluşur.
3. **Saat Senkronizasyonu ve `STALE DATA` / Gecikme Hassasiyeti:** Farklı fiziksel bilgisayarlarda yapılan LAN testlerinde işletim sistemi saatleri tam eşzamanlı değilse `sent_at` yaşı ve tek yönlü uçtan uca gecikme (`received_at - sent_at`) birkaç milisaniye ila saniye düzeyinde sapabilir (hatta negatif değer üretebilir). `dashboard/app.py` ve `tests/analyze_results.py` bu tür saat kaymalarını gizlemek yerine uyarı olarak gösterir.
4. **Alım Logu ile Veritabanı Kalıcılığı Ayrımı:** `tests/analyze_results.py` teslimat oranını `received.csv` ham alım kayıtlarından hesaplar; SQLite yazma hatası oluşması durumunda `received.csv` satırı veritabanına kalıcı yazım garantisi anlamına gelmez (ayrıca `subscriber_errors.log` kontrol edilmelidir).

---

## 7. Contributions and Resources (Ayşenur Yılmaz)

### Bireysel Katkılar
- `sensors/pressure.py`: `config.SENSORS["sensor_04"]` sınırlarını (`980–1040 hPa`) kullanan sınırlı rastgele yürüyüş tabanlı basınç sensörü simülasyonunun geliştirilmesi.
- `dashboard/app.py` ve `dashboard/demo_data.py`: Salt-okunur SQLite erişimli, 4 sensör kartlı, ayrı geçmiş grafikli, `NO DATA / ONLINE / OFFLINE / STALE DATA` ve saat kayması tespitli, 2 saniye otomatik yenilemeli Streamlit dashboard'unun ve izole demo veritabanı üreticisinin geliştirilmesi.
- `tests/analyze_results.py`: Ortak CSV deney loglarından `message_id` bazlı teslimat, duplicate, ilk varış gecikmesi (`mean / median / p95`), `summary.csv`, Markdown tablo ve Matplotlib karşılaştırma grafikleri üreten analiz aracının geliştirilmesi.
- `tests/test_dashboard.py`: Sensör, dashboard durum/sıralama mantığı ve analiz scripti için 11 birim testinin yazılması ve çapraz modül entegrasyonunun doğrulanması.
- PR incelemeleri (`feature/backend` onay/merge ve `feature/publisher` uyumluluk kontrolü), T6 deney liderliği ve ortak sonuç grafik/rapor katkıları.

### Kullanılan Kaynaklar, Kütüphaneler ve Araçlar
- Streamlit `st.fragment` Dokümantasyonu: https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment
- Python `sqlite3` Standart Kütüphane Dokümantasyonu: https://docs.python.org/3/library/sqlite3.html
- Pandas Dokümantasyonu: https://pandas.pydata.org/docs/
- Matplotlib Dokümantasyonu: https://matplotlib.org/stable/
- pytest Dokümantasyonu: https://docs.pytest.org/
- **Yapay Zeka Destek Beyanı:** Kodlama, birim test tasarımı, çapraz modül uyumluluk doğrulaması ve rapor taslağı düzenlemesinde yapay zeka asistanından faydalanılmıştır; üretilen tüm kodlar, testler ve çıktılar tarafımdan incelenip çalıştırılarak doğrulanmıştır.
