# Sunum Planı ve Sözlü Savunma Rehberi (10–15 Dakika)

**Sunum Dönemi:** 16–23 Aralık 2026  
**Kural (`CN-PROJECTS (1).pdf`):** Önceden alınmış ekran görüntüleri tek başına yeterli değildir; uygulama canlı çalıştırılacak, normal çalışma + en az bir hata senaryosu + bir ölçüm sonucunun yorumu gösterilecek ve her üyeye bireysel soru sorulacaktır.

---

## 1. Dakika Dakika Sunum Akışı (Toplam ~13 Dakika)

| Süre | Konuşmacı | Anlatılacaklar & Gösterilecekler |
|---|---|---|
| **0:00 – 2:30** *(2,5 dk)* | **Elif Gül Arslan** (`B231202061`) *(Publisher & T1/T2)* | Problem tanımı, 4 simüle sensör (`°C`, `%`, `lux`, `hPa`), ortak `publisher.py` + `message_id` (`<uuid>-<seq>`) tasarımı, T2 yük deneyinde p95 gecikme artışı (`6.58 → 15.05 → 26.07 ms`) |
| **2:30 – 5:30** *(3 dk)* | **Rana İrem Özen** (`B241202002`) *(Broker, Ağ & T3/T4)* | MQTT/TCP 1883 mimarisi, topic ağacı (`sensors/+/telemetry`), Wireshark `CONNECT/SUBSCRIBE` + `QoS 0` vs `QoS 1 (PUBACK)` farkı, T3-B sonucu (`%83.61` vs `%100.00`, `14.5 s` kuyruk p95) ve T4 broker kesintisi |
| **5:30 – 8:00** *(2,5 dk)* | **Vildan Karaca** (`B231202027`) *(Subscriber, SQLite & T5)* | `clean_session=False`, 7 alanlı + topic doğrulama akışı, `received.csv` ham alım logu, SQLite WAL + `PRIMARY KEY (message_id)` tekilleştirme ve T5 (duplicate + 3 bozuk mesaj) canlı kanıtı |
| **8:00 – 12:00** *(4 dk)* | **Ayşenur Yılmaz** (`B231202019`) *(Dashboard, Analiz & Canlı Demo — T6)* | **CANLI DEMO:** 4 sensörün `ONLINE` çalıştığını ve canlı grafikleri göster → yalnızca `sensor_04` terminalini `Ctrl+C` ile durdur → ~10–12 sn içinde `OFFLINE` geçişini (diğer 3 sensör `ONLINE` iken) izlet → `sensor_04`'ü aynı `--run-id` ile tekrar başlatıp `ONLINE` dönüşünü göster + `analyze_results.py` özetini açıkla |
| **12:00 – 13:00** *(1 dk)* | **Ortak kapanış** | Çoklu bilgisayar (LAN) sonucu, temel sınırlamalar (güvenlik/TLS, saat senkronizasyonu, LWT vs timeout) ve sorulara geçiş |

---

## 2. Canlı Demo Komutları (Sunum Öncesi 4 Terminal + 1 Tekil Sensör)

Sunumdan 5 dakika önce proje kökünde tüm terminallerde `.venv` Python'unu hazır tutun:

```powershell
# Terminal 1 — Broker
mosquitto -c broker/mosquitto.conf -v

# Terminal 2 — Subscriber (SUBACK görünene kadar bekle)
.\.venv\Scripts\python.exe -m backend.subscriber --run-id live_demo

# Terminal 3 — İlk 3 sensör (kesintisiz devam edecek)
.\.venv\Scripts\python.exe -m sensors.publisher --id sensor_01 --qos 1 --interval 2 --run-id live_demo
# (ayrı terminallerde sensor_02 ve sensor_03)

# Terminal 4 — Hata senaryosu için tekil basınç sensörü (Ctrl+C ile durdurup tekrar başlatılacak)
.\.venv\Scripts\python.exe -m sensors.publisher --id sensor_04 --qos 1 --interval 2 --run-id live_demo

# Terminal 5 — Dashboard (http://localhost:8501)
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

---

## 3. Hocanın Sorabileceği 10 Kritik Bireysel Soru ve Net Cevapları

1. **Broker neden var; sensörler doğrudan subscriber'a neden göndermiyor?**  
   *Cevap:* Publish–subscribe modelinde yayıncı ile abone birbirinden ayrılır (decoupling). Sensörler alıcının IP'sini bilmez, yalnızca broker'ı bilir; yeni bir abone eklendiğinde sensör kodu değişmez ve broker kalıcı oturumda QoS 1 mesajlarını tamponlayabilir.
2. **MQTT ile TCP farkı nedir? TCP güvenilirse QoS 1'e neden ihtiyaç var?**  
   *Cevap:* TCP yalnızca iki uç arasındaki aktif bağlantı boyunca taşıma katmanı güvenilirliği sağlar (publisher–broker ayrı TCP, broker–subscriber ayrı TCP). T3-B'de gördüğümüz gibi abone kapandığında TCP oturumu biter; MQTT QoS 1 + `clean_session=False` ise uygulama katmanında mesajları broker'da kuyruklayıp abone geri gelince teslim eder (`%83.61` vs `%100.00`).
3. **QoS 1 neden duplicate (mükerrer) mesaj üretebilir?**  
   *Cevap:* QoS 1 *at-least-once* garantisi verir. Alıcı `PUBLISH`'i işleyip `PUBACK` gönderirken bağlantı koparsa veya `PUBACK` kaybolursa gönderici aynı mesajı tekrar iletir. Bu yüzden benzersiz `message_id` + SQLite `PRIMARY KEY` (`ON CONFLICT DO NOTHING`) ile uygulama katmanında tekilleştirme yapıyoruz.
4. **Publisher'ın `PUBACK` (veya Paho `accepted`) alması verinin veritabanına yazıldığını garanti eder mi?**  
   *Cevap:* Hayır. `PUBACK` yalnızca publisher→broker adımının tamamlandığını gösterir; broker→subscriber teslimatı, doğrulama ve SQLite `commit` ayrı aşamalardır.
5. **Offline durumunu neye göre belirlediniz? `OFFLINE` sensörün kesin kapandığını kanıtlar mı?**  
   *Cevap:* Son benzersiz alım zamanı (`MAX(received_at)`) ile şimdiki UTC saat farkı `10 sn`'yi (`5 × 2 sn` yayın aralığı) geçince `OFFLINE` gösteriyoruz. Bu fiziksel kapanmayı tek başına kanıtlamaz; ağ kopması, broker arızası (T4'te 4 kart birden) veya subscriber durması da aynı etkiyi yaratır.
6. **MQTT'nin yerleşik LWT (Last Will and Testament) özelliği yerine neden timeout kullandınız?**  
   *Cevap:* LWT yalnızca beklenmedik TCP kopmalarında broker tarafından tetiklenir; ancak sensör süreci donar veya ölçüm üretmeyi bırakırken TCP keepalive sürerse LWT çalışmaz. Timeout ise doğrudan uçtan uca veri akışını izler (ikisi birlikte tamamlayıcı olarak kullanılabilir).
7. **`sent_at` ile `received_at` neden ayrı tutuluyor?**  
   *Cevap:* Canlılık (`ONLINE/OFFLINE`) son alım zamanına (`received_at`) bakar; en güncel ölçüm ise `sent_at DESC` ile seçilir. Böylece QoS 1 kuyruğundan geç gelen eski bir mesaj ekrandaki daha yeni ölçümü geriye çekmez ve eski verilere `STALE DATA` uyarısı verilebilir.
8. **Dashboard neden `OFFLINE`'ı tam 10.0 saniyede değil de ~11.89 saniyede gösterdi?**  
   *Cevap:* `OFFLINE_TIMEOUT = 10 s` eşiğine ek olarak Streamlit arayüzü `@st.fragment(run_every="2s")` ile 2 saniyede bir yoklama yapar; bu yüzden gözlenen tespit süresi teorik olarak `10–12 s` aralığındadır (`11.891 s` bu modelle tam uyumludur).
9. **Farklı bilgisayarlarda tek yönlü gecikme ölçümünün en büyük hata kaynağı nedir?**  
   *Cevap:* Cihazların işletim sistemi saatleri arasındaki kayma (`clock skew`). Saatler tam eşzamanlı değilse `received_at - sent_at` sapabilir veya negatif çıkabilir; kodumuz bunu gizlemek yerine uyarı olarak raporlar.
10. **Bu sistem gerçek üretim ortamında neden doğrudan kullanılamaz?**  
    *Cevap:* Kontrollü laboratuvar testi için şifresiz TCP `1883` ve `allow_anonymous true` kullanıldı; gerçek ortamda TLS (`8883`), kullanıcı/sertifika doğrulaması, ACL yetkilendirmesi ve gerçek donanım sensörleri gerekir.
