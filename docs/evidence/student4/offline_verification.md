# Ayşenur Yılmaz – Çevrimdışı Modül ve Entegrasyon Doğrulama Kanıtları

- **Tarih (UTC+3):** 2026-12-07
- **Branch / Commit:** `feature/dashboard` (baz: `main` `a899292`)
- **Ağ Koşulu:** Çevrimdışı modül ve yerel çapraz-modül entegrasyon doğrulaması (Mosquitto broker ve `sensors/humidity.py` henüz `main` dalında birleştirilmediği için canlı MQTT broker ve T6 deneyi henüz çalıştırılmamıştır).

---

## 1. Basınç Simülasyonu (`sensors/pressure.py`)

- **Amaç:** `generate_value()` fonksiyonunun `config.SENSORS["sensor_04"]` sınırları (`980–1040 hPa`) içinde sürekli ve sonlu `float` ürettiğini, import edildiğinde ağ bağlantısı veya döngü başlatmadığını doğrulamak.
- **Komut:**
  ```powershell
  .\.venv\Scripts\python.exe -c "from sensors.pressure import generate_value; print([generate_value() for _ in range(10)])"
  ```
- **Gözlenen Gerçek Çıktı:**
  ```text
  [1010.63, 1011.79, 1010.98, 1010.14, 1011.06, 1011.9, 1012.12, 1010.93, 1009.53, 1009.67]
  ```
- **Yorum:** Değerler standart deniz seviyesi basıncı (`1013.25 hPa`) civarında sınırlı rastgele yürüyüş (`±1.5 hPa` adım, `[980, 1040]` clamping) ile üretilmektedir. Bu değerler fiziksel bir barometre ölçümü değil, ağ ve arayüz testleri için yazılımsal simülasyondur.

---

## 2. Dashboard Okuma, Durum Mantığı ve Canlı Arayüz Doğrulaması (`dashboard/app.py`)

- **Amaç:** Salt-okunur (`mode=ro`) SQLite erişimini, `NO DATA / ONLINE / OFFLINE / STALE DATA` durum geçişlerini, `sent_at` (en son ölçüm) ile `received_at` (son alım zamanı) ayrımını ve `@st.fragment(run_every="2s")` otomatik yenilemesini doğrulamak.
- **Komut:**
  ```powershell
  .\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
  ```
- **Gözlenen Davranış:**
  1. **Gerçek DB modu (`data/sensors.db` yokken):** Uygulama çökmeden *"Database file not found yet"* uyarısı gösterdi ve boş bir `sensors.db` dosyası oluşturmadı.
  2. **Demo DB modu (`dashboard/demo_data.py` → `data/dashboard_demo.db`):** Üstte açık `DEMO DATA MODE` uyarısıyla dört sensör kartı (`sensor_01: ONLINE`, `sensor_02: ONLINE · STALE DATA`, `sensor_03: NO DATA`, `sensor_04: OFFLINE`) ve dört ayrı birim-izole Matplotlib grafiği görüntülendi.
  3. **Otomatik `OFFLINE` geçişi:** Demo verisi yenilendikten sonra 10 saniyelik `OFFLINE_TIMEOUT` eşiği aşıldığında 2 saniyelik fragment yenilemesiyle taze sensörlerin kendi kendine `OFFLINE` durumuna geçtiği doğrulandı.

---

## 3. Analiz Scripti Doğrulaması (`tests/analyze_results.py` ve `sample_verification_summary.csv`)

- **Amaç:** `TEAM_GUIDE.md` Bölüm 8.5'teki elle doğrulanabilir 5 ölçümlük sentetik örnek üzerinde `message_id` eşleştirmesi, duplicate sayımı, `unmatched_received` izolasyonu, ilk alım gecikmesi ve `summary.csv` üretimini kontrol etmek.
- **Not:** Aşağıdaki sayılar canlı bir ağ deney sonucu değil, analiz formüllerinin doğruluğunu kanıtlayan sentetik birim doğrulama örneğidir.
- **Gözlenen Gerçek Çıktı (`sample_verification_summary.csv` kaydedildi):**
  ```text
  Generated (unique IDs)    : 5
    Accepted (Paho)         : 4
    Skipped (disconnected)  : 1
    Publish errors          : 0
  Received total (matched)  : 4
  Received unique (matched) : 3
  Duplicates                : 1
  Unmatched received (other): 1
  Delivery % (generated)    : 60.00%
  Missing %  (generated)*   : 40.00%
  Delivery % (accepted)     : 75.00%
  Latency mean / med / p95  : 40.00 / 40.00 / 58.00 ms (n=3)
  Latency min / max         : 20.00 / 60.00 ms
  ```
- **Yorum:** Tüm oranlar ve sayımlar rehberdeki referans hesapla (`%60` üretilen bazında, `%75` kabul bazında, `1` duplicate) birebir örtüşmüştür. İkinci kez `+500 ms` sonra gelen `m1` duplicate mesajı gecikme hesabını bozmamış, ilk varış (`+20 ms`) kullanılmıştır.

---

## 4. Çapraz Modül Uyumluluk ve Birim Testleri (Publisher + Backend + Dashboard)

- **Bireysel test komutu:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/test_dashboard.py -v
  ```
  - **Sonuç:** `11 passed in 2.28s` (sensör aralıkları, durum geçişleri, eksik DB/tablo, demo DB, kuyruktan geç gelen eski ölçüm sıralaması, hızlı/yavaş sensör izolasyonu, Bölüm 8.5 doğrulama örneği, negatif gecikme uyarısı, sıfır payda `N/A`, eksik sütun hatası, `--compare` CLI).
- **Tüm depo test komutu (`main` `a899292`):**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```
  - **Sonuç:** `35 passed, 1 skipped` (`test_publisher.py` + `test_connection.py` + `test_dashboard.py`; atlanan tek test yerel Mosquitto broker çalışmadığı için atlanan canlı MQTT testi).
- **Çapraz entegrasyon kontrolleri:**
  1. Publisher tarafının `docs/evidence/student1/sample_sent_sensor_01.csv` dosyası `tests/analyze_results.py` ile doğrudan okundu (`generated=5`, `skipped_disconnected=5`, `accepted_delivery=N/A`).
  2. `sensors/publisher.py` (`build_measurement`) + `sensors/pressure.py` → `backend/subscriber.py` (`process_message`) + `backend/database.py` (WAL SQLite) → `dashboard/app.py` (`load_dashboard_data`) zinciri test edildi ve `sensor_04` ölçümü (`1010.64 hPa`) `ONLINE` olarak hatasız okundu.

> Canlı dashboard ekran görüntüleri (normal çalışma, T6 `OFFLINE` ve yeniden `ONLINE` geçişi) ile gerçek T1–T6 ölçüm tabloları ve grafikleri, broker kurulumu birleştirilip deneyler tamamlandıktan sonra bu klasöre eklenecektir.
