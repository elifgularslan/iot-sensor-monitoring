# IoT Sensor Monitoring System – Ekip geliştirme rehberi

**Computer Networks | Project 12**  
**Repo:** [elifgularslan/iot-sensor-monitoring](https://github.com/elifgularslan/iot-sensor-monitoring)

Bu rehberi önce dört kişi de baştan **Ortak hazırlık** bölümünün sonuna kadar okusun. Ardından herkes ortak teknik sözleşmeyi (Bölüm 4) okuyup kendi öğrenci numarasına ait bölümü takip ederek kodunu geliştirsin. En sondaki entegrasyon, deney ve rapor bölümleri ortak okunacak.

Şu anda repoda çalışan bir IoT uygulaması değil, ortak bir başlangıç şablonu var. Klasörler, sensör tanımları, bağımlılıklar ve mesaj biçimi hazır; `TODO` yazan dosyaların asıl işlevlerini biz geliştireceğiz. Aşağıdaki kod parçaları örnek veya başlangıç önerileridir; dosyaların mevcut çalışan kodu değildir. Birlikte belirlediğimiz arayüzlere sadık kalırsak herkes kendi bilgisayarında, ayrı branch'inde ilerleyebilir.

## Okuma sırası

1. Projenin amacı ve ağ mantığı
2. İş bölümü ve görev bağımlılıkları
3. Ortak hazırlık ve Git akışı
4. Ortak teknik sözleşme
5. Öğrenci 1 – Publisher ve sıcaklık
6. Öğrenci 2 – Broker, ağ ve nem
7. Öğrenci 3 – Subscriber, veritabanı ve ışık
8. Öğrenci 4 – Dashboard, analiz ve basınç
9. Birleştirme sırası ve canlı sistem
10. Ortak deneyler
11. Rapor ve sunum

## 1. Ne yapıyoruz, neden bir bilgisayar ağları projesi?

### 1.1. Projenin amacı

Bir odanın veya laboratuvarın çevresel koşullarını uzaktan izleyen bir sistem hayal edin. Odanın farklı noktalarındaki cihazlar sıcaklık, nem, ışık ve hava basıncı ölçüyor. Her cihaz belirli aralıklarla ölçümünü ağ üzerinden bir merkeze gönderiyor. Merkez bu verileri topluyor, geçmiş ölçümleri saklıyor ve kullanıcıya bir ekranda gösteriyor. Bir cihaz veri göndermeyi bırakırsa kullanıcı bunu görebiliyor.

Bu projede gerçek elektronik sensör veya ESP32 satın almayacağız. Her sensörü bir Python programı temsil edecek. Örneğin sıcaklık programı her iki saniyede bir 24.5 °C gibi bir sayı oluşturacak. Bu sayı simüle edilmiş olsa da ağ üzerinden gönderilen mesaj **gerçek bir MQTT mesajı** olacak. Dört program birbirinden bağımsız bağlantı kuracak ve gerektiğinde dört ayrı bilgisayarda çalışabilecek.

Projenin sonunda ekranı açan kişi dört sensörün en son ölçümünü, ölçüm geçmişini ve veri akışının sürüp sürmediğini görecek. Bir sensör programını durdurduğumuzda diğerleri çalışmaya devam edecek. Merkezi mesaj sunucusu kapanıp açıldığında ise sistemin nasıl toparlandığını inceleyeceğiz.

| Sensör | Ne ölçüyor? | Simülasyon aralığı | Kim geliştiriyor? |
|---|---|---|---|
| `sensor_01` | Sıcaklık | 18–35 °C | Öğrenci 1 |
| `sensor_02` | Bağıl nem | %30–80 | Öğrenci 2 |
| `sensor_03` | Aydınlık düzeyi | 100–1000 lux | Öğrenci 3 |
| `sensor_04` | Hava basıncı | 980–1040 hPa | Öğrenci 4 |

Aralıklar bir gerçek sensörün teknik özellikleri değil, simülasyon için `config.py` içinde belirlenen değerlerdir.

### 1.2. Sistem hangi parçalardan oluşuyor?

```mermaid
flowchart TD
    T[Sıcaklık publisher] -->|MQTT / TCP| B[Mosquitto broker]
    H[Nem publisher] -->|MQTT / TCP| B
    L[Işık publisher] -->|MQTT / TCP| B
    P[Basınç publisher] -->|MQTT / TCP| B
    B -->|MQTT / TCP| S[Python subscriber]
    S -->|Yerel SQL yazma| D[(SQLite)]
    D -->|Yerel SQL okuma| U[Streamlit dashboard]
    U -->|HTTP / WebSocket| W[Web tarayıcısı]
```

**Publisher (yayıncı):** Sensörün ölçümünü üretip MQTT mesajı olarak gönderir. Bizde dört ayrı publisher bağlantısı olacak. Dört sensör aynı ortak publisher kodunu kullanacak, fakat farklı sensör kimliği ve farklı veri üretme fonksiyonu ile çalışacak.

**Broker (mesaj sunucusu):** Yayıncıların mesajlarını alır ve ilgili alıcılara iletir. Mosquitto hazır bir MQTT broker'dır; sıfırdan broker yazmayacağız. Broker ölçüm grafiği çizmez ve uygulamamızın SQLite veritabanını yönetmez.

**Subscriber (abone/alıcı):** Broker'a bağlanıp ilgilendiği mesajlara abone olan Python uygulamamızdır. Mesajı kontrol eder, tekrar olup olmadığını belirler ve geçerli ölçümü veritabanına kaydeder.

**SQLite:** Ölçümleri diskte tutan yerel veritabanıdır. Subscriber kapatılıp açılsa bile daha önce kaydedilen veriler korunabilir. SQLite bir ağ protokolü değildir; dashboard ile subscriber aynı yerel dosyayı kullanacak.

**Dashboard:** Kullanıcının tarayıcıda gördüğü Streamlit arayüzü. Veritabanını okuyarak güncel ölçümleri ve geçmiş grafikleri gösterir. Doğrudan MQTT broker'a bağlanması gerekmez.

### 1.3. MQTT burada ne işe yarıyor?

Normal bir istemci-sunucu uygulamasında bir istemci belirli bir sunucuya istek gönderir. MQTT'de ise publisher mesajını bir **topic** (konu/adres etiketi) altında broker'a gönderir. Subscriber broker'a hangi topic'leri dinlemek istediğini söyler. Broker eşleşen mesajları yönlendirir. Buna publish–subscribe modeli denir.

Örneğin sıcaklık sensörü `sensors/sensor_01/telemetry` konusuna yayın yapar. Subscriber `sensors/+/telemetry` konusuna abone olur. `+`, MQTT'nin tek seviyeli wildcard'ıdır; bu sayede dört sensörün de mesajını alabilir. Sensörler subscriber'ın IP adresini bilmez, yalnızca broker'ın adresini bilir. Yeni bir subscriber eklenirse publisher kodunu değiştirmek gerekmez.

MQTT uygulama katmanında, TCP taşıma katmanında, IP ağ katmanında çalışır. Ethernet veya Wi-Fi ise cihazları yerel ağda birbirine bağlar. Broker için TCP 1883 portunu kullanacağız. `127.0.0.1` aynı bilgisayarı ifade eder; farklı bilgisayarlar test edilirken broker'ın gerçek yerel IP adresini kullanmak gerekir.

### 1.4. Ağ kısmı tam olarak nerede?

Dashboard ve SQLite sistemin görünen kısmı; ders açısından asıl önemli konu verinin farklı MQTT istemcileri arasında nasıl taşındığıdır. Şu sorulara deneylerle cevap vereceğiz:

- Birden fazla cihaz aynı broker'a eş zamanlı mesaj gönderebiliyor mu? Gönderim hızı artınca gecikme veya kayıp değişiyor mu?
- TCP bağlantısı kurulurken ve MQTT aboneliği yapılırken ağda hangi paketler görülüyor?
- MQTT QoS 0 ve QoS 1 arasındaki fark nedir? Bağlantı kesilince teslim edilen mesaj sayısı ve yeniden bağlantı davranışı nasıl değişiyor?
- Bir sensör durduğunda merkezi uygulama bunu ne kadar sürede fark ediyor? Broker kapanırsa tüm sensörler neden etkileniyor?
- Aynı mesaj iki kez gelirse uygulama veriyi iki kez kaydeder mi?

**QoS 0 (at most once):** MQTT seviyesinde PUBLISH için PUBACK yoktur; mesajın yeniden iletilmesi konusunda MQTT teslim garantisi vermez. TCP'nin kendi ACK ve yeniden iletim mekanizmaları yine vardır.

**QoS 1 (at least once):** MQTT seviyesinde PUBLISH için PUBACK vardır. Belirli oturum ve bağlantı koşullarında tekrar teslim olabilir. Bu nedenle aynı ölçümün iki kez kaydedilmesini önlemeliyiz. Publisher'ın broker'dan PUBACK alması, subscriber'ın veritabanına yazdığını tek başına ispatlamaz. Publisher–broker ve broker–subscriber ayrı MQTT iletişim adımlarıdır.

Sonuçlarımızı Wireshark paket kayıtları, uygulama logları, gecikme ve teslimat ölçümleriyle göstereceğiz. Güzel bir dashboard tek başına yeterli değildir.

### 1.5. Dersin istediği minimum kapsam

Kaynak: `CN-PROJECTS (1).pdf`, genel kurallar (s. 1) ve Project 12 – IoT sensor monitoring system (s. 4–5). En az üç sensör (gerçek veya simüle), broker, topic isimlendirmesi, sensör ID/zaman/birim içeren mesajlar, güncel ve geçmiş ölçümler, veri göndermeyi kesen sensörlerin tespiti, kontrollü QoS 0/1 karşılaştırması ve duplicate yönetimi isteniyor. Normal çalışma, yük artışı, bağlantı kaybı, broker kesintisi ve yeniden bağlanma test edilecek. İlk yerel testlerden sonra farklı bilgisayarlar veya VM'ler üzerinde gösterim yapılacak.

Ders; kaynak kodu, çalıştırma talimatlarını, 6–10 sayfalık raporu (ekler hariç), ölçüm/ekran görüntüsü/log/paket kanıtlarını ve bireysel katkı beyanını istiyor. Sunum 10–15 dakika, canlı çalışma ve en az bir hata senaryosu ile bir ölçümün yorumlanmasını içerecek. Hazır broker kullanılabilir; publisher, subscriber ve veri işleme kodu öğrencilere ait olmalıdır. Kullanılan kütüphaneler, dış kaynaklar ve AI desteği raporda belirtilmeli; herkes kodunu açıklayabilmeli.

---

## 2. İş bölümü

Herkes bir sensör, bir ana yazılım veya ağ modülü, bir deney grubu ve bir rapor katkısı alıyor. Sadece sensör yazmak çok küçük bir iş olduğu için iş bölümü sensörlerle sınırlı değil.

| Öğrenci | Sensör dosyası | Ana iş | Deney liderliği | Rapor katkısı | Branch |
|---|---|---|---|---|---|
| 1 | `sensors/temperature.py` | Ortak publisher, sensör başlatıcı, gönderim logları | Normal çalışma ve yük | Amaç, publisher ve yük bulguları | `feature/publisher` |
| 2 | `sensors/humidity.py` | Broker kurulumu, LAN, paket analizi, QoS deney düzeneği | QoS 0/1 ve broker kesintisi | Ağ tasarımı, topic, QoS ve paket bulguları | `feature/network` |
| 3 | `sensors/light.py` | Subscriber, veri doğrulama, SQLite, alım logları | Duplicate ve geçersiz mesaj | Backend, veri bütünlüğü ve sınırlamalar | `feature/backend` |
| 4 | `sensors/pressure.py` | Dashboard, offline tespiti, sonuç analiz scripti | Sensör kesintisi ve reconnect | Dashboard, güncellik ve sonuç grafikleri | `feature/dashboard` |

Öğrenci numaraları isim değil, rol. Dört kişi ilk olarak kimin hangi rolü aldığını belirlesin. Repo sahibi de bu dört rolden birini üstlenecek.

Öğrenci 2'nin işi yalnızca Mosquitto kurmak değil: ağ deneyini kuracak, QoS testini yürütecek, paketleri inceleyecek ve ağ tasarımını açıklayacak. Öğrenci 4 bütün raporu tek başına yazmayacak: her deney lideri kendi yöntemi, tablosu ve yorumunu hazırlayacak; Öğrenci 4 ortak analiz scripti ile grafikleri oluşturacak. Rapor birleştirme ve kontrol işini de paylaşacağız.

### Birbirimizi ne zaman bekleyeceğiz?

Herkes kurulumu tamamlayınca kendi sensörünü ve ana modülünü yazmaya başlayabilir. Sensör fonksiyonları ortak protokole uyduğu için bağımsız geliştirilebilir. Broker hazır değilse Öğrenci 1 mesaj oluşturmayı, Öğrenci 3 veritabanı ve doğrulamayı, Öğrenci 4 örnek verilerle dashboard'u geliştirebilir.

| İlerlemek istediğin iş | Önce hazır olması gereken | Hazır değilse ne yapabilirsin? |
|---|---|---|
| Publisher ile gerçek MQTT gönderimi | Öğrenci 2'nin yerel broker'ı (veya kendi test broker'ın) | JSON üretimi, CLI, sıcaklık, loglama |
| Dört sensörü ortak publisher ile çalıştırmak | Dört `generate_value()` fonksiyonu ve ortak publisher | Sadece sıcaklıkla test et; diğer sensör modüllerini lazy import et |
| Subscriber ile gerçek MQTT alımı | Broker | Örnek JSON, doğrulama, DB testi; publisher'ı beklemek gerekmez |
| Dashboard'u gerçek veriye bağlamak | Öğrenci 3'ün `measurements` tablosu ve DB dosyası | Geçici örnek DB ile UI geliştir |
| Yük ve QoS ölçümleri | Broker, publisher, subscriber, iki tarafın CSV logları | Deney senaryosu, paket filtreleri ve analiz scriptini hazırla |
| Offline ve reconnect testi | Dört bileşenin entegrasyonu | Geçmiş/taze zaman damgalı sahte verilerle durum mantığını test et |

Kimse bir dosyayı kendi branch'inde öteki kişi için değiştirmesin. Ortak arayüz değişmesi gerekiyorsa ekipte anlaşın; ilgili dosyanın sahibi güncellesin. Biten küçük parçaları erkenden PR ile main'e birleştirirsek diğerleri kullanabilir. Özellikle broker ayarları, sensör fonksiyonları ve DB şeması için tüm modülün bitmesini beklemeyin.

---

## 3. Ortak hazırlık

Bu bölüm dört öğrencinin tamamı için. Repo sahibinin yaptığı kurulum şablonu GitHub'da duruyor, fakat Python ve kütüphaneler her bilgisayarda ayrı kurulmalıdır.

### 3.1. Gerekli programlar

- [Python 3.12](https://www.python.org/downloads/) – programlama dili. Windows kurulumunda PATH seçeneği varsa etkinleştirin.
- [Git](https://git-scm.com/downloads) – projeyi GitHub'dan çekmek ve kodu göndermek için.
- [VS Code](https://code.visualstudio.com/) – editör. İçinden Microsoft Python eklentisini yükleyin.
- [Eclipse Mosquitto](https://mosquitto.org/download/) – MQTT broker ve test için `mosquitto_pub`, `mosquitto_sub` komutları. Öğrenci 2 mutlaka kuracak; diğer öğrenciler kendi bilgisayarında bağımsız MQTT testi yapacaksa onlar da kurabilir. Python pip ile kurulmaz.
- [Wireshark](https://www.wireshark.org/download.html) – ağ trafiğini gözlemlemek için. Öğrenci 2 mutlaka kuracak; Windows'ta paket yakalama için kurulumdaki Npcap bileşeni gerekebilir. Diğerleri deneylerde kullanabilir.

Bir GitHub hesabınız olmalı ve repo sahibinin Collaborator davetini kabul etmelisiniz. Repo public olduğu için herkes okuyabilir, fakat push ve PR onayı için ekip yetkisi gerekli. Public repoda gerçek şifre, token, kişisel bilgi veya izinsiz ağ kaydı paylaşmayın.

### 3.2. Projeyi bilgisayarına al

Windows PowerShell veya VS Code terminalini aç. `python --version` ve `git --version` komutlarıyla kurulumlarını kontrol et. Aşağıdaki işlemler Windows için; Linux/macOS kullanıcıları Python ortamı ve ortam değişkeni komutlarını kendi kabuklarına uyarlamalı.

```powershell
cd $HOME
New-Item -ItemType Directory -Force Projects | Out-Null
cd Projects
git clone https://github.com/elifgularslan/iot-sensor-monitoring.git
cd iot-sensor-monitoring
code .
```

Repo sahibi zaten doğru klasörde yerel kopyaya sahipse tekrar clone etmesin; `git switch main` ve `git pull origin main` yeterli. `code .` çalışmıyorsa VS Code > File > Open Folder ile klasörü aç.

`Get-ChildItem -Force` komutunda `config.py`, `requirements.txt`, `README.md` ve `sensors`, `backend`, `broker`, `dashboard`, `tests`, `data`, `docs` klasörlerini görmelisin. Bunlar bir alt klasördeyse terminalde o klasöre geç. Komutlarımızın tamamı aksi söylenmedikçe **repo kökünden** çalıştırılacak.

### 3.3. Python ortamını hazırla

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

PowerShell'de sanal ortamı aktive etmek için `.\.venv\Scripts\Activate.ps1` komutunu çalıştırabilirsin. Aktivasyon engellenirse politika değiştirmek zorunda değilsin; doğrudan `.\.venv\Scripts\python.exe` kullanmak yeterli. Aşağıdaki örneklerde `python`, seçilmiş/aktive edilmiş sanal ortamın Python'u demek. VS Code'da `Ctrl+Shift+P` > `Python: Select Interpreter` > `.venv` seç.

Linux/macOS: `python3 -m venv .venv`, ardından `source .venv/bin/activate` ve `python -m pip install -r requirements.txt`.

`requirements.txt` zaten var: Paho MQTT (Python MQTT istemcisi), Streamlit (arayüz), Pandas (veri analizi), Matplotlib (grafik), pytest (otomatik test). SQLite, argparse, json, csv, uuid, datetime gibi modüller Python ile geliyor; ayrıca pip ile yükleme.

Kontrol:

```powershell
python -c "import sys; print(sys.executable)"
python -c "import config; print(config.SENSORS.keys())"
python -c "import paho.mqtt.client; import streamlit; import pandas; import sqlite3; print('Setup successful')"
```

Python yolu `.venv` içindeki Python olmalı; dört sensör ID'si ve `Setup successful` görünmeli. `No module named config` hatası alırsan yanlış klasörde olabilirsin; `No module named paho` alırsan aynı Python ortamına `python -m pip install -r requirements.txt` ile kur. Kurulumu yapan herkes ekipte bildirsin.

### 3.4. Git ile nasıl çalışacağız?

Herkes `main` üzerinden kendi feature branch'ini oluşturacak. Önce Git kimliğini kontrol et (`git config user.name`, `git config user.email`); eksikse kendi adın/e-postanla ayarla, istersen GitHub noreply e-postanı kullan. Örneğin Öğrenci 1 için:

```powershell
git switch main
git pull origin main
git switch -c feature/publisher
```

Diğerleri Bölüm 2'deki kendi branch ismini kullanacak. Branch daha önce açılmışsa `-c` olmadan `git switch feature/...` yeterli. Çalışırken küçük, anlamlı commit'ler yap:

```powershell
git status
git add sensors/temperature.py
git commit -m "Implement temperature sensor simulation"
git push -u origin feature/publisher
```

Sadece gerçekten değiştirdiğin dosyaları `git add` ile ekle; `.venv`, `data/` içindeki çalışma verileri ve gizli ayarlar `.gitignore` ile hariç. Windows'taki LF/CRLF uyarısı tek başına hata değildir.

İlk parça bittiğinde GitHub'da Pull Request aç: base `main`, compare kendi branch'in. Açıklamaya ne yaptığını, hangi komutla test ettiğini, varsa hangi arayüzü teslim ettiğini yaz. En az bir ekip üyesi kodu inceleyip onaylasın; repo sahibi veya yetkili kişi **Create a merge commit** ile birleştirsin. Kendi PR'ını kendin onaylayamazsın. Yeni commit eski onayı düşürebilir. Main korumalı; doğrudan push yapılmayacak. Rehber, protokol veya ortak ayar değişiklikleri de PR ile gider.

Başka öğrencinin kodu main'e merge edilince kendi branch'inde temiz çalışma diziniyle şu komutları kullan:

```powershell
git fetch origin
git merge origin/main
```

Çakışma olursa aynı dosyayı değiştiren kişiyle çöz, başkasının kodunu rastgele silme; ardından commit/push yap. Branch'i PR sonrası silmek zorunlu değil. Aynı branch'te sonraki küçük PR'ı açabilirsin. Birleştirilmemiş işe ihtiyaç varsa öğrenciden önce ilgili parçayı PR olarak göndermesini iste.

### 3.5. Başlangıç klasörleri

```text
iot-sensor-monitoring/
├── config.py                 # Ortak ayarlar: şimdilik değiştirme
├── requirements.txt          # Python bağımlılıkları
├── README.md                 # Genel kurulum / son çalıştırma talimatları
├── .gitignore
├── TEAM_GUIDE.md              # Bu rehber
├── sensors/
│   ├── __init__.py
│   ├── publisher.py          # Öğrenci 1
│   ├── run_sensors.py        # Öğrenci 1
│   ├── temperature.py        # Öğrenci 1
│   ├── humidity.py           # Öğrenci 2
│   ├── light.py              # Öğrenci 3
│   └── pressure.py           # Öğrenci 4
├── broker/
│   └── mosquitto.conf        # Öğrenci 2
├── backend/
│   ├── __init__.py
│   ├── database.py           # Öğrenci 3
│   └── subscriber.py         # Öğrenci 3
├── dashboard/
│   ├── __init__.py
│   └── app.py                # Öğrenci 4
├── tests/
│   ├── __init__.py
│   ├── test_qos.py           # Öğrenci 2
│   ├── test_connection.py    # Öğrenci 3 (otomatik kontroller), 4 (senaryo)
│   └── analyze_results.py    # Öğrenci 4
├── data/                     # Çalışma verileri, Git dışında
└── docs/
    ├── protocol.md           # Ortak mesaj ve DB sözleşmesi
    └── evidence/             # Seçilmiş deney kanıtları
```

`__init__.py` boş kalabilir. Başlangıçta bulunmayan yeni bir test veya örnek veri dosyası gerekirse oluşturabilirsin; başka kişinin sahip olduğu dosyayı değiştirme. `tests/test_connection.py` için Öğrenci 3 kod sahibi, Öğrenci 4 offline/reconnect senaryosu ve doğrulama adımlarını ona iletir; aynı anda aynı dosyada çalışmazlar.

---

## 4. Herkesin uyması gereken teknik sözleşme

Bu bölüm mevcut `config.py` ve `docs/protocol.md` dosyalarının üzerine anlaşılır uygulama ayrıntıları ekliyor. Aşağıdaki CLI ve CSV biçimleri yeni ekip önerileridir; henüz TODO dosyalarında uygulanmış değildir. Değişiklik gerekiyorsa önce ekipçe karar verin, sonra `docs/protocol.md` ile birlikte güncelleyin.

### 4.1. Ortak ayarlar ve sensör arayüzü

`config.py` içinde `BROKER_HOST` (varsayılan `127.0.0.1`, `MQTT_HOST` ortam değişkeniyle değişir), `BROKER_PORT` (1883), `SUBSCRIBE_TOPIC` (`sensors/+/telemetry`), `PUBLISH_INTERVAL` (2 saniye), `OFFLINE_TIMEOUT` (10 saniye), `DATA_DIR`, `DB_PATH` ve `SENSORS` sözlüğü zaten var. Değerleri kendi dosyanda tekrar sabit yazma; `from config import ...` kullan. `data/` dizini ve alt deney klasörlerini yazmadan önce oluştur.

Her sensör modülü yalnızca `generate_value()` adlı parametresiz fonksiyonu sunacak. Fonksiyon `int` veya `float` döndürmeli, birim veya JSON döndürmemeli. MQTT bağlantısı ve zamanlayıcı ortak publisher'a ait. Örnek sıcaklık fonksiyonu:

```python
import random
from config import SENSORS


def generate_value():
    settings = SENSORS["sensor_01"]
    return round(random.uniform(settings["min"], settings["max"]), 2)
```

Diğer öğrenciler aynı sözleşmeye uyarak kendi ID'siyle kendi fonksiyonunu geliştirecek. Daha gerçekçi değişim istenirse kendi sensör aralığından çıkmayan basit bir simülasyon yapılabilir; gerçek çevre ölçümü olduğunu iddia etmeyin. Modül import edildiğinde kendi kendine ağ bağlantısı açmasın.

### 4.2. MQTT topic ve JSON mesajı

```text
sensors/
  sensor_01/telemetry
  sensor_02/telemetry
  sensor_03/telemetry
  sensor_04/telemetry
```

Subscriber `sensors/+/telemetry` aboneliğini kullanacak. MQTT topic'leri büyük/küçük harfe duyarlı. Örnek JSON:

```json
{
  "message_id": "session-uuid-1",
  "sensor_id": "sensor_01",
  "type": "temperature",
  "timestamp": "2026-12-01T12:00:00+00:00",
  "value": 24.5,
  "unit": "°C",
  "sequence": 1
}
```

`message_id` bir ölçümün benzersiz kimliği; publisher her başlatıldığında yeni bir UUID oluşturup sıra numarasıyla birleştirecek. Aynı ölçüm yeniden iletilirse aynı kimliği taşımalı. `sequence` süreç içindeki artan numara; yeniden başlatınca sıfırlanabilir. `timestamp` ölçümün üretildiği UTC zamanı (`datetime.now(timezone.utc).isoformat()`). `value` sayıdır, string değil. `sensor_id`, `type`, `unit` değerleri `config.SENSORS` ile uyumlu. `received_at` alıcı tarafından ayrıca üretilecek. `retain=False` kullanılacak; QoS publisher'da 0/1 seçilebilir, subscriber QoS 1 isteyecek.

### 4.3. SQLite sözleşmesi

`data/sensors.db` dosyasındaki `measurements` tablosu, mevcut `docs/protocol.md` ile aynı sütunları kullanacak:

| Sütun | SQLite tipi | Anlamı |
|---|---|---|
| `message_id` | TEXT PRIMARY KEY | Benzersiz ölçüm |
| `sensor_id` | TEXT | Sensör kimliği |
| `sensor_type` | TEXT | JSON'daki `type` |
| `value` | REAL | Ölçüm |
| `unit` | TEXT | Ölçüm birimi |
| `sent_at` | TEXT | JSON'daki `timestamp`, UTC |
| `received_at` | TEXT | Subscriber alım zamanı, UTC |
| `qos` | INTEGER | Subscriber'a gelen mesajın QoS'u |
| `sequence` | INTEGER | Sıra numarası |

Backend yazacak, dashboard okuyacak. Aynı bilgisayarda çalışacaklar. Birden fazla bilgisayarda SQLite dosyasını ağ klasöründen paylaşmaya çalışmayın; dashboard'a tarayıcı üzerinden erişin.

### 4.4. Çalıştırma arayüzleri

Öğrenci 1 ve 3 kendi kodlarını geliştirirken aşağıdaki komutları destekleyecek. Bu komutlar bugün çalışmak zorunda değil; ilgili modül yazıldığında kabul testi olacak.

```powershell
python -m sensors.publisher --id sensor_01 --qos 1 --interval 2 --run-id demo
python -m sensors.run_sensors --qos 1 --interval 2 --run-id demo
python -m backend.subscriber --run-id demo
python -m streamlit run dashboard/app.py
```

`--id` tek sensör seçer; `--qos` 0/1; `--interval` pozitif saniye (varsayılan 2); `--run-id` ölçüm deneyi etiketidir, varsayılan `demo` olabilir. `run_sensors` aynı parametreleri dört alt sürece iletir. Subscriber `--run-id` ile log klasörü ve kalıcı MQTT client ID seçer. Aynı deneyde subscriber yeniden başlatılırsa aynı run ID kullanılır; yeni deneyde benzersiz ID kullanılır. Broker adresi/portu `config.py` üzerinden okunur, komutların içine gömülmez.

### 4.5. Deney logları (Öğrenci 1, 3 ve 4 için ortak)

Deney yapabilmek için yalnızca veritabanındaki kayıt sayısı yetmez; gönderilen ve alınan ölçümleri kimlik üzerinden eşleştirmeliyiz. Bu yüzden şu iki CSV biçimini kullanacağız. Her deney için yeni bir `run_id` seç (ör. `qos1_disconnect_r1`); dosya adı olarak yalnızca harf, sayı, `_` ve `-` kullan.

```text
data/experiments/<run_id>/sent_sensor_01.csv
data/experiments/<run_id>/sent_sensor_02.csv
data/experiments/<run_id>/sent_sensor_03.csv
data/experiments/<run_id>/sent_sensor_04.csv
data/experiments/<run_id>/received.csv
```

Gönderici CSV başlığı (her sensör kendi dosyasına yazar):

```csv
run_id,message_id,sensor_id,sequence,sent_at,qos,send_status
```

Her üretilen ölçüm için bir satır. `send_status`: `accepted` (Paho publish çağrısı kabul etti; uçtan uca teslim demek değil), `skipped_disconnected` (bağlantı yokken üretilen ölçüm gönderilmedi), `publish_error` (başka gönderim hatası). Bu durumları dürüstçe ayır; bağlantı yokken hiç veri üretmeme yöntemini seçme, deney paydası eksik olur. Bağlantı durumu publish sırasında değişebilir; `rc` ve gerçek sonucu dikkate al. Paho QoS 1 ACK takibi istersen ayrı bir logda tutulabilir, zorunlu değil.

Alıcı CSV başlığı:

```csv
run_id,message_id,sensor_id,sequence,sent_at,received_at,qos
```

Her geçerli gelen MQTT mesajı için, duplicate kontrolü ve DB yazma işleminden **önce** bir satır. Aynı kimlik iki kez gelirse iki satır olacak. Hatalı JSON'ları bu geçerli veri loguna ekleme; ayrı hata logu veya terminal çıktısı tut. CSV başlığı yalnızca dosya yeni/boşsa yazılmalı, aynı run ID ile yeniden bağlantı/restart olursa loglar append edilmeli. UTF-8, Python `csv` modülü, `newline=""` kullan. Göndericiler aynı dosyaya eş zamanlı yazmasın. Deney sonunda farklı PC'lerdeki CSV'leri tek run klasörüne topla; aynı sensör dosyasını kopyalarken üzerine yazma.

`run_id` mevcut MQTT JSON biçimine eklenmek zorunda değil; deneyler birbirinden izole yürütülür, analiz `message_id` eşleşmesine bakar. Başka deneyden veya manuel testten gelen kimlikler ayrı sayılır. Zamanları UTC ve aynı formata normalize et. Saatleri senkronize etmeden farklı bilgisayarların tek yönlü gecikmesini kesin ölçüm diye sunma.

### 4.6. Rapor kanıtlarını kod yazarken sakla

Her öğrenci kendi bölümüne başlarken `docs/evidence/student1` gibi kendi numarasına uygun klasör oluşturabilir. Ham deney logları `data/` altında Git dışında tutulur; seçilmiş, küçük ve anonimleştirilmiş CSV, grafik, ekran görüntüsü ve test açıklamalarını rapor için `docs/evidence/` altında saklayın. Büyük veya özel ağ trafiği içeren pcap dosyalarını public repo yerine ekibin özel paylaşım alanında saklayın. Sadece kendi test trafiğinizi yakalayın.

Her kanıtın yanında neyi gösterdiğini, çalıştırılan komutu, kullanılan commit veya sürümü, ağ koşulunu, gerçek sonucu ve yorumu yazın. Bir ekran görüntüsü tek başına rapor bulgusu değildir. Henüz yapılmamış bir deneyi başarılı yazmayın.

---

## 5. Öğrenci 1 – Publisher ve sıcaklık

**Senin işin:** Sistemin veri gönderen tarafını geliştirmek. Sıcaklık sensörün ile birlikte diğer üç sensörün de kullanacağı ortak MQTT publisher'ı yazacaksın. Normal çalışma ve yük deneyinin liderisin.

**Branch:** `feature/publisher`. **Dosyaların:** `sensors/temperature.py`, `sensors/publisher.py`, `sensors/run_sensors.py`. Gerekirse `tests/test_publisher.py` oluştur. `config.py` ve ortak protokolü tek başına değiştirme.

### 5.1. Önce sıcaklık verisini üret

`temperature.py` içindeki TODO'yu Bölüm 4.1'deki örneğe göre geliştir. Şu anda MQTT'ye ihtiyacın yok. Proje kökünden:

```powershell
python -c "from sensors.temperature import generate_value; print([generate_value() for _ in range(10)])"
```

10 sayının da sıcaklık aralığında olduğunu kontrol et. Fonksiyonun dışarıdan çağrılabildiğinden ve import edildiğinde sonsuz döngü başlamadığından emin ol. Basit bir pytest testi ile 100 değer üretip aralık kontrolü yapabilirsin. İlk commit'ini oluştur ve istersen bu küçük parçayı PR ile gönder.

**Rapor için:** Neden gerçek sensör yerine simülasyon seçildiğini, ölçümün aralığını, birimini ve rastgele sayı üretme yöntemini 1 paragrafta yaz. Bu verinin gerçek bir fiziksel ölçüm olmadığını belirt. Örnek terminal çıktısını sakla.

### 5.2. Ortak publisher'ın mesaj üretimini yaz

`sensors/publisher.py` dosyasını aç. Dört farklı sensör için dört farklı MQTT istemci kodu yazma. Sensör ID'sine göre uygun fonksiyonu seçen tek bir program geliştir. Örneğin:

```python
from importlib import import_module

MODULES = {
    "sensor_01": "sensors.temperature",
    "sensor_02": "sensors.humidity",
    "sensor_03": "sensors.light",
    "sensor_04": "sensors.pressure",
}


def load_generator(sensor_id):
    return import_module(MODULES[sensor_id]).generate_value
```

Bu yaklaşım sadece seçilen sensör modülünü yükler. Diğer öğrenciler kendi sensörlerini henüz yazmamış olsa bile sıcaklık çalışabilir. `argparse` ile Bölüm 4.4'teki `--id`, `--qos`, `--interval`, `--run-id` seçeneklerini oluştur. `--id` yalnızca `SENSORS` içindeki kimlikleri kabul etsin. Interval sıfır veya negatif olmasın. `--run-id` dosya adı için güvenli olmalı.

Bir ölçüm üretildiğinde seçilen fonksiyonu çağır, `config.SENSORS[sensor_id]` bilgisinden türü ve birimi al, UTC zaman damgası oluştur. `uuid.uuid4().hex` ile süreç başına bir session ID oluştur, her ölçümde sequence artır. JSON içindeki `message_id` örneğin `f"{session_id}-{sequence}"` olsun. `json.dumps()` ile MQTT'de gönderilecek metne dönüştür.

İlk olarak bu işlemi terminale yazdırarak test et. Birkaç ölçümün JSON çıktısını kontrol et: alan adları `docs/protocol.md` ile birebir uyumlu mu, ID her ölçümde farklı mı, birim doğru mu? Program yeniden başlayınca kimlikler tekrar etmiyor mu?

**Öğrenci 2 henüz broker'ı hazırlamamışsa burada beklemek zorunda değilsin.** Mesaj oluşturma, CLI ve CSV loglarını bitir. Öğrenci 3'e kullanabileceği bir örnek JSON ver. Bu sayede o da gerçek publisher'ı beklemeden doğrulama kodunu yazabilir.

**Rapor için:** Ürettiğin gerçek bir örnek JSON'u ve topic'i sakla. `sensor_id`, `message_id`, `sequence` ve `timestamp` neden ayrı alanlar, bunu açıkla.

### 5.3. MQTT bağlantısını ve gönderimi gerçekleştir

Öğrenci 2 yerel broker testini tamamladığında onun PR'ını kendi branch'ine merge et veya kendi bilgisayarında aynı broker ayarıyla test yap. Paho MQTT 2.x kütüphanesini kullan. MQTT 3.1.1 seç; bağlantı parametrelerini config'den al. Her sensöre benzersiz MQTT client ID ver (ör. `publisher-sensor_01`); aynı ID'li iki publisher'ı aynı broker'a bağlama. Dört ayrı bağlantı oluşturuyoruz.

Başlangıç fikri:

```python
import paho.mqtt.client as mqtt
from config import BROKER_HOST, BROKER_PORT

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2,
    client_id=f"publisher-{sensor_id}",
    protocol=mqtt.MQTTv311,
)
client.reconnect_delay_set(min_delay=1, max_delay=10)
client.connect_async(BROKER_HOST, BROKER_PORT, keepalive=10)
client.loop_start()
```

Bu yalnızca bağlantı başlangıcıdır; `sensor_id` seçimini, callback'leri, döngüyü ve kapatmayı sen tamamlayacaksın. `on_connect`, `on_disconnect` ile bağlantı durumunu logla. `loop_start()` ağ trafiğini arka planda işler. Başlangıçta CONNACK alınmasını sınırlı süre bekle; sonra ölçüm üretimini düzenli aralıklarla başlat. Bağlantı kurulamazsa program çökmesin; yeniden bağlanmayı denesin ve durumu loglasın.

Her turda mesajı oluştur, bağlantı varsa `client.publish(topic, payload, qos=qos, retain=False)` çağır. Bağlantı yoksa o ölçümü gönderme; bunu CSV'de `skipped_disconnected` olarak kaydet. Dönüş kodu başarılıysa `accepted`, aksi halde uygun hata durumunu yaz. Paho'dan kabul kodu alınması subscriber teslimat garantisi değildir. QoS 1'de gönderilmiş ancak ACK alınmamış mesajlar Paho davranışına bağlı olarak tekrar iletilebilir; uygulama kendi kendine rastgele yeni ID ile aynı mesajı göndermesin. Ctrl+C ile düzgün kapat, bağlantıyı kes ve network loop'u durdur. Sonsuza kadar bloklanan beklemeler kullanma.

Öğrenci 2 broker'ı çalıştırırken bir terminalde MQTT CLI alıcısını aç:

```powershell
mosquitto_sub -h 127.0.0.1 -t "sensors/+/telemetry" -q 1 -v
```

Başka bir terminalde:

```powershell
python -m sensors.publisher --id sensor_01 --qos 0 --interval 2 --run-id local_pub0
```

Mesajlar CLI alıcıda görünüyorsa kendi publisher modülün broker ile konuşuyor demektir. Öğrenci 3'ün subscriber'ını beklemeden bunu test edebilirsin. QoS 1 ile farklı run ID kullanarak tekrar et. Broker'ı geçici kapatıp açınca publisher yeniden bağlanıyor mu gözlemle; kapatma zamanlarında loglarda hangi durum yazıyor?

**Rapor için:** Paho/MQTT 3.1.1 seçimini, client ID, topic, gönderim aralığı ve reconnect yöntemini yaz. `QoS 0/1` parametresiyle nasıl farklı yayın yapılabildiğini ve kabul ile teslim farkını açıklayacak bir terminal/log örneği sakla. İstersen Öğrenci 2 ile birlikte PUBLISH/PUBACK ekran görüntüsü al; asıl QoS yorumunu o yapacak.

### 5.4. Deney gönderim loglarını tamamla

Bölüm 4.5'teki kesin CSV alanlarını uygula. Her ölçüm için tek satır yaz; bir bağlantı kesintisinde oluşan fakat hiç gönderilmeyen ölçümler de loglanmalı. Her sensörün ayrı CSV dosyası olsun. Dosya ilk kez oluşturulurken başlık yaz, sonra append et, satırları düzenli flush et. Run ID'yi ve timestamp'i terminalde de gösterirsen deney takibi kolaylaşır.

Öğrenci 4'e örnek bir sent CSV dosyası gönder. Öğrenci 3 ile alıcı CSV'deki `message_id` ve `sent_at` alanlarının aynı olduğunu karşılaştır. Böylece analiz scripti daha sistem tamamlanmadan geliştirilebilir.

### 5.5. Dört sensörü tek komutla çalıştır

`sensors/run_sensors.py` dört ayrı Python süreci başlatacak. `sys.executable` ve `subprocess.Popen` kullanabilirsin. Komut şuna benzeyecek:

```python
cmd = [
    sys.executable, "-m", "sensors.publisher",
    "--id", sensor_id, "--qos", str(qos),
    "--interval", str(interval), "--run-id", run_id,
]
```

`config.SENSORS` içindeki her sensöre aynı deney parametrelerini geçir. Ctrl+C ile tüm alt süreçleri durdur. Bir alt süreç hata verirse diğerlerinin durumunu anlaşılır şekilde göster ve başlatıcı kapanırken arkada sahipsiz süreç bırakma.

**Burada diğer öğrencileri beklemen gerekebilir:** Öğrenci 2, 3 ve 4 kendi `generate_value()` fonksiyonlarını main'e merge ettikten sonra branch'ini güncelle. Ardından `python -m sensors.run_sensors --qos 1 --interval 2 --run-id local_four` komutunu test et. Eksik sensör dosyasını onların yerine yazma; bu kendi bireysel katkılarıdır.

### 5.6. Kendi modülünü bitirme ve deney sorumluluğu

Öğrenci 1'in işi şu koşullarda tamamlanmış sayılır: sıcaklık fonksiyonu doğru aralıkta sayı üretiyor; seçilen sensör bağımsız çalışabiliyor; ortak publisher iki QoS seviyesini destekliyor; dört sensör birlikte başlatılabiliyor; gönderim CSV'si doğru; broker geri geldiğinde yeniden bağlantı sağlanabiliyor. PR açıklamasında bunların test komutlarını yaz. Öğrenci 2 veya 3'ten kod incelemesi iste.

Tam sistem birleştikten sonra Bölüm 10'daki **T1 normal çalışma** ve **T2 yük** deneylerini yönet. Dört sensör, varsayılan 2 saniye aralıkla çalıştırılacak; sonra aynı dört sensörle aralığı 1 ve 0.25 saniyeye indirerek mesaj hızını artıracağız. 10 veya 30 yeni sensör tanımlamak şart değil; dört sabit sensörle ölçüm sıklığını artırmak yük değişimini gösterir. Testlerde aynı QoS'u, süreyi ve diğer koşulları koru.

**Rapora teslim edeceğin içerik:** Objective and scope taslağı, publisher/simülasyon uygulama açıklaması, gerçek JSON örneği, T1/T2 başlangıç koşulları ve adımları, teslimat/gecikme tablosu ve artan yükün etkisine dair yorum. Ham sent CSV'leri Öğrenci 4'e ver; grafiklerin ne anlama geldiğini kendin yorumla.

### 5.7. AI ile kendi görevini geliştirirken

AI aracına bu dosyanın 1, 4 ve 5. bölümlerini, `config.py`, `docs/protocol.md`, mevcut üç sensör/publisher dosyanı ve varsa hata çıktını ver. Şöyle isteyebilirsin:

> Python orta seviyedeyim. Bu repoda Öğrenci 1'im. Mevcut sözleşmeye göre yalnızca sıcaklık modülü, ortak publisher ve run_sensors dosyalarını adım adım geliştirelim. Her kod parçasının ne yaptığını ve test komutunu açıkla. Paho 2.x, MQTT 3.1.1, mevcut config ve kesin CSV biçimlerini koru. Diğer öğrencilerin dosyalarını değiştirme. Henüz mevcut olmayan işlevleri varmış gibi varsayma. Önce tek sensörü test edelim.

---

## 6. Öğrenci 2 – Broker, ağ ve nem

**Senin işin:** Uygulamanın haberleşme ortamını hazırlamak ve MQTT'nin ağ davranışını deneyle göstermek. Nem sensörünü de sen yazacaksın. Bu rol, diğerlerinin ağ testine başlayabilmesi için kritik; broker ayarını önce tamamla, sonra QoS test düzeneğine geç.

**Branch:** `feature/network`. **Dosyaların:** `broker/mosquitto.conf`, `sensors/humidity.py`, `tests/test_qos.py`. Ağ ve broker talimatlarını `docs/network.md` gibi ayrı bir dosyada yazabilirsin; bu yeni dosyanın sahibi sensin.

### 6.1. Mosquitto ve Wireshark kurulumu

Bölüm 3'teki Python kurulumuna ek olarak Mosquitto ve Wireshark kur. Mosquitto kurulumunda CLI araçları da bulunmalı. Yeni terminal aç, `mosquitto -h`, `mosquitto_pub --help`, `mosquitto_sub --help` ile kontrol et. Komut bulunmazsa kurulu dizini PATH'e ekle veya tam yolunu kullan. Windows'ta aynı anda otomatik çalışan Mosquitto servisi varsa ikinci broker 1883 portunu açamayabilir. Yalnızca kendi test servisinin durumunu kontrol et ve gerekirse yetkinle durdur; mevcut başka bir hizmeti rastgele kapatma.

`broker/mosquitto.conf` şu anda TODO. Yerel test için şu öneriyle başla:

```conf
listener 1883 127.0.0.1
allow_anonymous true
persistence false
queue_qos0_messages false
connection_messages true
log_type all
```

`allow_anonymous true` şifresiz bağlantıya izin verir, sadece kontrollü test içindir. `persistence false` broker kapanınca diskten oturum geri yüklenmeyeceğini ifade eder; broker çalışırken RAM'deki kalıcı MQTT oturumları kullanılabilir. `queue_qos0_messages false` offline subscriber deneyinde QoS 0 mesajlarının kuyruklanmamasını açıkça belirler. Son LAN testinde listener'ı güvenilir yerel ağ arayüzüne bağlayacağız.

Proje kökünde:

```powershell
mosquitto -c broker/mosquitto.conf -v
```

Terminali açık bırak. İkinci terminalde:

```powershell
mosquitto_sub -h 127.0.0.1 -p 1883 -t "sensors/#" -v
```

Üçüncü terminalde:

```powershell
mosquitto_pub -h 127.0.0.1 -p 1883 -t "sensors/test" -m "Hello MQTT"
```

İkinci terminalde `sensors/test Hello MQTT` görünmeli. Bu ilk test sadece broker ve MQTT iletişimini doğruluyor; Python uygulamasını değil. Başarılı olunca ayarı PR ile main'e gönder, Öğrenci 1 ve 3'e haber ver. Onlar aynı ayarla kendi bilgisayarında broker çalıştırabilir; aynı ağdaysanız seninkine de bağlanabilirler.

**Rapor için:** Mosquitto sürümü, işletim sistemi, listener/port ayarı, ilk test çıktısı, broker seçme gerekçesi. Bu ayarların üretim ortamı için güvenli olmadığını sınırlamalar bölümüne not et.

### 6.2. Kendi nem sensörünü yaz

`sensors/humidity.py` içinde `generate_value()` fonksiyonunu geliştir. Bölüm 4.1'deki arayüzü ve `config.SENSORS["sensor_02"]` ayarını kullan. Fonksiyon %30–80 aralığında bir sayı döndürmeli. Birim `%` ortak publisher tarafından mesaja eklenecek. Bu dosyada ikinci bir MQTT bağlantısı yazma.

```powershell
python -c "from sensors.humidity import generate_value; print([generate_value() for _ in range(10)])"
```

Nem fonksiyonunu ayrı commit ve PR ile erken gönder, Öğrenci 1 ortak başlatıcısını test edebilsin. Öğrenci 1'in publisher'ı main'e geldikten sonra branch'ini güncelleyip nem verisinin gerçekten broker'a yayınlandığını test et:

```powershell
python -m sensors.publisher --id sensor_02 --qos 1 --run-id humidity_test
```

**Rapor için:** Nem simülasyonunun aralığı ve örnek değer. Dört sensörün aynı MQTT publisher'ı neden paylaştığını ağ tasarımında belirt.

### 6.3. Ağın gerçek bilgisayarlar arasında çalışmasını hazırla

İlk yerel testten sonra kendi broker'ını ekipteki başka bir bilgisayardan erişilebilir yap. Tüm bilgisayarlar aynı güvenilir LAN'a bağlanmalı. `ipconfig` ile broker bilgisayarının aktif Wi-Fi/Ethernet IPv4 adresini bul. Örneğin `192.168.1.102` (bu sadece örnektir). LAN deneyinde `listener 1883 127.0.0.1` satırını broker'ın gerçek LAN IP'sine veya kontrollü ağda `listener 1883 0.0.0.0` olarak değiştir. Yerel loopback erişimi de isteniyorsa `0.0.0.0` kullanılabilir. Bilgisayarına özel IP'yi genel config'e commit etme; README'de nasıl ayarlanacağını yaz. Değişiklikten sonra broker'ı yeniden başlat.

Windows güvenlik duvarında TCP 1883'e yalnızca güvenilir özel ağ ve mümkünse ekip cihazlarının IP adresleri için izin ver; güvenlik duvarının tamamını kapatma. Portu internete yönlendirme. Deney bitince şifresiz LAN listener'ını kapat veya tekrar loopback'e al. Üniversite ağı cihazlar arası erişimi engelliyorsa izinli bir özel hotspot/router veya VM ağı kullanın.

Diğer bilgisayardan, gerçek IP'yi yazarak:

```powershell
Test-NetConnection 192.168.1.102 -Port 1883
mosquitto_sub -h 192.168.1.102 -t "sensors/#" -v
```

`TcpTestSucceeded : True` olmalı. Ping çalışmasa bile TCP testi çalışabilir. Publisher ve subscriber bilgisayarlarında her yeni terminalde broker adresini şu şekilde ayarlayın:

```powershell
$env:MQTT_HOST = "192.168.1.102"
```

Bu değer yalnızca o PowerShell oturumuna ve onun başlattığı süreçlere aktarılır. Kendi gerçek IP'nizi kullanın. Linux/macOS için `export MQTT_HOST=192.168.1.102`.

**Rapor için:** Cihaz rolleri, kullanılan IP/portlar, fiziksel veya sanal bağlantı türü ve topoloji çizimi. Ağ kartı, IPv4 adresi, TCP 1883 ve MQTT topic kavramlarının farkını açıklayın. Public repoda kişisel makine adı, MAC adresi veya izinsiz trafik paylaşma.

### 6.4. Wireshark ile protokolü öğren

Wireshark'ta kendi test trafiğinin aktığı ağ arayüzünü seç. Aynı bilgisayarda loopback testi için Windows'ta Npcap loopback adaptörü gerekebilir; LAN testi daha anlaşılır olabilir. Broker bilgisayarında yakalarsan her iki MQTT ayağını görebilirsin; farklı bir bilgisayarda Wireshark açmak tek başına diğer cihazların unicast trafiğini göstermez.

Yakalamayı publisher/subscriber başlamadan önce başlat, bağlantı kurulmasını ve birkaç mesajı gör, sonra durdur. Display filter alanında:

| Filtre | İncelenecek |
|---|---|
| `tcp.port == 1883` | MQTT'nin kullandığı TCP trafiği |
| `mqtt` | MQTT olarak çözümlenen paketler |
| `mqtt.msgtype == 1` | CONNECT |
| `mqtt.msgtype == 2` | CONNACK |
| `mqtt.msgtype == 8` | SUBSCRIBE |
| `mqtt.msgtype == 9` | SUBACK |
| `mqtt.msgtype == 3` | PUBLISH |
| `mqtt.msgtype == 4` | PUBACK |
| `tcp.analysis.retransmission` | Wireshark'ın tespit ettiği TCP yeniden iletimleri |

MQTT çözümleme görünmezse doğru arayüz/port seçimini ve gerekirse Decode As ayarını kontrol et. TCP üçlü el sıkışmasını, MQTT CONNECT/CONNACK, SUBSCRIBE/SUBACK ve PUBLISH paketlerini bul. Kaynak/hedef IP ve portların ne olduğunu not et. QoS 0 ve QoS 1 için ayrı kayıt al, PUBACK farkını göster. MQTT paket sayısı ile TCP segment sayısını aynı şey sanma; paketler bir TCP segmentinde birleşebilir veya bölünebilir.

**Rapor için:** En az bir açıklamalı MQTT bağlantı/abonelik örneği ve QoS 0/1 PUBLISH karşılaştırması; QoS 1 PUBACK görüntüsü. Yakalama arayüzü, kullanılan filtre ve bunun gerekçesi. Ağda TCP'nin de güvenilir aktarım mekanizması olduğunu açıkla.

### 6.5. QoS test düzeneğini hazırla

`tests/test_qos.py` içinde deney hazırlama ve kontrol etme işini geliştir. Tam otomasyon şart değil; yarı otomatik bir CLI script ve tekrarlanabilir deney talimatı yeterli. Script örneğin `--qos`, `--run-id`, `--scenario` parametreleri alıp deney koşullarını yazabilir; log dosyalarının oluştuğunu ve karşılaştırılabilir CSV alanlarını kontrol edebilir. Testi gerçekten otomatik başlatıyorsa hangi süreçleri başlatıp kapattığını açıkça belirt. Broker arızasını manuel olarak yönetebilirsin; scriptin başka kişilerin süreçlerini otomatik kapatmasına gerek yok.

**Beklemen gereken işler:** Öğrenci 1'in publisher'ı ve sent logları, Öğrenci 3'ün subscriber'ı ve received logları main'e gelmeden nihai QoS ölçümü yapma. O zamana kadar CLI istemcileriyle temel PUBLISH/PUBACK farkını inceleyebilir ve deney senaryosunu hazırlayabilirsin. Öğrenci 4 ile CSV analiz sözleşmesini teyit et.

Nihai deneyde Bölüm 10'daki **T3 QoS normal/offline subscriber karşılaştırması** ve **T4 broker kesintisi** adımlarını uygula. Özellikle T3'te publisher'lar ve broker açık kalacak, yalnızca subscriber duracak; aynı client ID ile yeniden başlatılacak. Böylece QoS farkı daha anlamlı gözlemlenebilir. Broker restart senaryosunu bu deneyle karıştırma. Aynı testte farklı QoS'lar dışında kontrol koşullarını değiştirme.

**Rapora teslim edeceğin içerik:** Design bölümünün ağ topolojisi, topic ağacı, port ve protokol açıklaması; T3/T4 test yöntemleri, gerçek sonuç tabloları, QoS karşılaştırması, Wireshark görselleri ve yorumları. Kayıp varsa nedenini araştır; yoksa kayıp uydurma. Broker kapalıyken ölçümün neden gönderilemediğini, broker çalışırken offline subscriber oturumunun neden farklı olduğunu açıklayabil.

### 6.6. AI ile kendi görevini geliştirirken

AI aracına 1, 4, 6. bölümlerini, `config.py`, `docs/protocol.md`, `broker/mosquitto.conf`, `sensors/humidity.py` ve `tests/test_qos.py` dosyalarını ver. Örnek istek:

> Bu repoda Öğrenci 2'yim. Windows ve Mosquitto ile MQTT broker kurup önce localhost, sonra güvenilir LAN bağlantısını test etmek istiyorum. Nem sensörümü mevcut generate_value sözleşmesiyle geliştir. MQTT 3.1.1, QoS 0/1, persistent subscriber session, broker persistence false ayrımını koru. Wireshark'ta hangi paketleri inceleyeceğimi göster ve tests/test_qos.py için tekrarlanabilir deney düzeni geliştir. Başkalarının publisher/subscriber dosyalarını yeniden yazma; gerekli bir arayüz eksikse bana bildir.

---

## 7. Öğrenci 3 – Subscriber, veritabanı ve ışık

**Senin işin:** MQTT'den gelen mesajları alan ve uygulamaya anlamlı veri olarak kaydeden tarafı geliştirmek. Bu sistemde güvenli ve tutarlı veri işleme senin sorumluluğunda. Işık sensörünü de sen yazacaksın.

**Branch:** `feature/backend`. **Dosyaların:** `sensors/light.py`, `backend/database.py`, `backend/subscriber.py`, `tests/test_connection.py`. Gerekirse `tests/test_backend.py` ekle.

### 7.1. Işık sensörünü ve veritabanı şemasını önce hazırla

`sensors/light.py` içinde `config.SENSORS["sensor_03"]` ile 100–1000 aralığında sayısal değer döndüren `generate_value()` fonksiyonunu yaz. Terminalde test et ve erken PR ile gönder. Öğrenci 1 bu fonksiyona ihtiyaç duyacak.

Ardından `backend/database.py` dosyasında `init_database()` fonksiyonunu geliştir. Şu SQL, Bölüm 4.3'teki sözleşmenin başlangıç uygulamasıdır:

```sql
CREATE TABLE IF NOT EXISTS measurements (
    message_id TEXT PRIMARY KEY NOT NULL,
    sensor_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    qos INTEGER NOT NULL,
    sequence INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sensor_received
ON measurements(sensor_id, received_at);
```

Python'un `sqlite3` kütüphanesini kullan. `config.DB_PATH` yolunu al, üst klasörü oluştur. Dashboard aynı anda okuma yapacağı için SQLite WAL modunu kullanmayı değerlendir (`PRAGMA journal_mode=WAL`), bağlantıları kısa tut, işlemleri commit et ve kapat. Başlangıçta tekrar çağrıldığında eski tabloyu veya verileri silme. Testler için fonksiyonlara isteğe bağlı DB yolu vermek iyi olur; gerçek `data/sensors.db` yerine geçici test DB'si kullanabilirsin.

`insert_measurement(data, qos, received_at)` fonksiyonu geçerli mesajı kaydetsin ve yeni kayıt oluştuysa `True`, aynı `message_id` önceden varsa `False` döndürsün. SQL string'ine veri birleştirme, `?` parametreleri kullan. Yalnızca `message_id` çakışmasını yok sayan `ON CONFLICT(message_id) DO NOTHING` yaklaşımı kullanabilirsin. Başka bir DB hatasını sessizce duplicate diye geçme.

**Öğrenci 1 ve 2'yi beklemeden bu kısmı yapabilirsin.** Python içinde örnek JSON sözlüğüyle DB fonksiyonlarını çağır. Aynı ID'li mesajı iki kez ver ve tek kayıt kaldığını kontrol et. `python -c "from backend.database import init_database; init_database()"` komutunu çalıştır. DB şeması hazır olduğunda hemen Öğrenci 4'e haber ver, PR ile paylaş. O dashboard'u DB'ye bağlayabilecek.

**Rapor için:** Tablo şeması, Primary Key seçimi, duplicate önleme neden gerekli ve örnek tek-kayıt testi. SQLite'ın yerel depolama olduğunu, ağ iletişiminin MQTT ile yapıldığını belirt.

### 7.2. Mesaj doğrulamasını yaz

`backend/subscriber.py` içinde `validate_message(data, topic)` veya benzer bir fonksiyon geliştir. Henüz MQTT bağlantısı olmadan çağrılabilir olsun. Kontrol edilecekler:

- Payload geçerli UTF-8 JSON mu, bir nesne/dictionary mi?
- Bölüm 4.2'deki zorunlu alanların hepsi mevcut mu? ID string ve boş değil mi?
- `sensor_id` config'de kayıtlı mı? Topic içindeki sensör ID'si ile JSON aynı mı?
- `type` ve `unit` config ile eşleşiyor mu? Value sonlu bir sayı mı (NaN, sonsuz ve boolean değil)? Önerilen simülasyon sınırı dışında veriyi reddediyorsan bunu açıkça belgeleyin.
- Sequence pozitif tam sayı mı? Timestamp parse edilebilen ve saat dilimi belirtilmiş ISO 8601 mi? Kaydederken UTC'ye normalize et.

Geçersiz mesaj uygulamanı çökertmemeli ve geçerli ölçüm tablosuna yazılmamalı. Her ret için kısa neden logla. Hata ayrıntılarını ve test sonuçlarını gerçek gözlemlerle sakla. Geçerli duplicate ise geçersiz mesaj değildir; alım loguna yazılacak ama DB'de tek kalacak.

### 7.3. Broker'dan mesaj al

Öğrenci 2 broker testini tamamladığında Paho MQTT 2.x ve MQTT 3.1.1 ile subscriber oluştur. CLI `--run-id` seçeneğini destekle. Client ID'yi örneğin `central-subscriber-{run_id}` olarak belirle; aynı run yeniden başlatılırsa ID değişmesin. MQTT 3.1.1'de `clean_session=False` kullan. Bu, broker açık kaldığı sürece oturum/aboneliğin korunmasını sağlar; broker persistence kapalıyken restart sonrası eski oturum garantisi vermez.

`on_connect` callback'inde bağlantı başarılıysa `client.subscribe(SUBSCRIBE_TOPIC, qos=1)` çağır. Her başarılı reconnect'te tekrar abone ol; `on_subscribe` ile SUBACK alındığını logla. `on_disconnect` bağlantı kaybını yazsın. Paho network loop'u sürekli çalışmalı; `connect_async` ve `loop_forever(retry_first_connection=True)` ile başlangıçta broker yoksa da yeniden deneme sağlanabilir. Ctrl+C ile düzgün disconnect yap. `reconnect_delay_set(1, 10)` gibi sınırlı backoff kullan. Paho 2.x `CallbackAPIVersion.VERSION2` callback imzalarını resmi dokümandan kontrol et.

`on_message` akışı şu olacak:

```text
Mesaj geldi
  -> received_at zamanını kaydet
  -> UTF-8 / JSON çöz
  -> alanları ve topic'i doğrula
  -> geçerliyse received.csv'ye ham alım kaydı yaz
  -> DB'ye eklemeyi dene
  -> yeni kayıt ise Saved, aynı ID ise Duplicate
  -> hata varsa nedeni logla; sonraki mesajları almaya devam et
```

Ağdan gelen mesajın QoS değerini `msg.qos` ile al. Subscriber QoS 1 istese de publisher QoS 0 gönderirse bu mesaj normalde QoS 0 olarak gelir. Broker'ın PUBACK'i ile DB commit aynı olay değildir; uygulama düzeyinde exactly-once garantisi iddia etme. Varsayılan Paho ACK davranışı, DB yazım hatasının otomatik telafi edileceğini garanti etmez; bu bir sınırlamadır.

### 7.4. Publisher gelmeden MQTT testini yap

Öğrenci 1'in gerçek publisher'ını beklemek zorunda değilsin. Broker açıkken subscriber'ı başlat:

```powershell
python -m backend.subscriber --run-id manual_backend
```

Başka terminalde örnek JSON dosyası oluştur (UTF-8):

```powershell
@'
{"message_id":"manual-test-1","sensor_id":"sensor_01","type":"temperature","timestamp":"2026-12-01T12:00:00+00:00","value":24.5,"unit":"°C","sequence":1}
'@ | Set-Content -Encoding utf8 data/manual_message.json
```

Windows PowerShell 5.1 `-Encoding utf8` BOM ekleyebileceğinden örnek dosyayı VS Code ile UTF-8 (BOM'suz) kaydet veya Python ile `utf-8-sig` okuyup `utf-8` olarak yeniden yaz. Örneğin:

```powershell
python -c "from pathlib import Path; p=Path('data/manual_message.json'); p.write_text(p.read_text(encoding='utf-8-sig'), encoding='utf-8')"
mosquitto_pub -h 127.0.0.1 -t "sensors/sensor_01/telemetry" -q 1 -f data/manual_message.json
mosquitto_pub -h 127.0.0.1 -t "sensors/sensor_01/telemetry" -q 1 -f data/manual_message.json
```

İki kez aynı dosyayı gönderince received CSV'de aynı ID'ye ait iki satır, DB'de yalnızca bir satır bekliyoruz. Eski test DB'sinde bu ID varsa yeni bir ID seç. Manuel örneğin timestamp'i sabittir; bu örnekten gerçek gecikme sonucu hesaplama. Ardından şu hatalı mesajı gönder:

```powershell
mosquitto_pub -h 127.0.0.1 -t "sensors/sensor_01/telemetry" -m "not-json"
```

Subscriber hata loglamalı, çalışmaya devam etmeli. Sonra yeni geçerli ID ile bir mesaj daha gönder. `tests/test_connection.py` veya `tests/test_backend.py` içinde DB ve doğrulama için pytest testleri geliştir. MQTT broker gerektiren entegrasyon testlerini birim testlerinden ayır; broker kapalıysa testin neden çalışmadığı anlaşılır olsun.

**Rapor için:** Geçerli/duplicate/hatalı mesaj için örnek çıktılar, DB'deki satır sayısı ve sistemin sonraki geçerli mesajı almaya devam ettiğinin kanıtı. Duplicate testi için bilerek iki aynı uygulama mesajı gönderdik; bunu gerçek MQTT retransmission oluştu diye yazma.

### 7.5. Alım loglarını ve entegrasyonu bitir

Bölüm 4.5'teki `received.csv` alanlarını birebir kullan. Aynı run ID ile subscriber restart olursa append et. Her geçerli MQTT alımını duplicate elemeden önce kaydet. DB yazma hatalarını ayrı logla; alınmış mesaj ve DB'de saklanmış mesaj ayrımını raporda koruyalım. Öğrenci 4'e örnek received CSV ile DB şeması ver; testlerde kullanılacak UTC zaman formatını teyit et.

Öğrenci 1'in publisher'ı main'e geldiğinde kendi branch'ine merge et. Artık dört gerçek simülasyon mesajının geldiğini, DB'de sensör kimliği ve birimlerin doğru olduğunu, broker restart sonrası subscriber'ın yeniden bağlandığını kontrol et. Öğrenci 4'ün offline senaryosu için DB'de `received_at` ve `sent_at` alanları doğru olmalı. Sonradan gelen eski ölçüm en güncel fiziksel ölçüm olarak yanlış yorumlanmamalı.

**Tamamlanma koşulu:** Geçerli mesaj DB'ye kaydoluyor, tekrar aynı ID DB'de ikinci kayıt yaratmıyor, hatalı mesaj sistemi durdurmuyor, alım CSV'si tekrarları koruyor, yeniden bağlantı sonrası abonelik çalışıyor, testler geçiyor. PR açıklamasında kullanılan komutları yaz; Öğrenci 1 veya 4 inceleyebilir.

**Rapora teslim edeceğin içerik:** Implementation bölümünün subscriber ve SQLite kısmı, DB şeması ve doğrulama akışı, T5 duplicate/invalid test yöntemi ve sonuçları, veritabanı hataları/ACK sınırlamaları. Ayrıca Öğrenci 4'ün dashboard'unda kullanılan veri kaynağını açıkla.

### 7.6. AI ile kendi görevini geliştirirken

AI aracına 1, 4, 7. bölümlerini, `config.py`, `docs/protocol.md`, `backend/database.py`, `backend/subscriber.py`, `sensors/light.py`, test dosyalarını ver. Örnek istek:

> Bu repoda Öğrenci 3'üm. Önce ışık sensörünü, sonra mevcut measurements şemasına uygun SQLite modülünü, sonra doğrulama ve MQTT subscriber'ı adım adım geliştirelim. Paho 2.x MQTT 3.1.1, clean_session=False, run-id ile sabit client ID, on_connect subscribe, ham received CSV ve message_id deduplication gereksinimlerini koru. Publisher henüz hazır değilse örnek JSON ile test et. Dashboard'un okuyacağı şemayı değiştirme. Her testte komutu, beklenen sonucu ve rapor kanıtını açıkla.

---

## 8. Öğrenci 4 – Dashboard, analiz ve basınç

**Senin işin:** Toplanan ölçümleri kullanıcıya anlaşılır bir şekilde göstermek, veri akışının kesildiğini belirlemek ve deney sonuçlarını hesaplayıp görselleştirmek. Basınç sensörü de sana ait. Öğrenci 1 ve 3'ün kodları henüz bitmediyse örnek DB ve CSV'lerle başlayabilirsin.

**Branch:** `feature/dashboard`. **Dosyaların:** `sensors/pressure.py`, `dashboard/app.py`, `tests/analyze_results.py`. Gerekirse `tests/test_dashboard.py` ve geçici veri üreten bir yardımcı script ekle. Backend'in gerçek tablosunu kendi başına değiştirme.

### 8.1. Basınç sensörünü geliştir

`sensors/pressure.py` dosyasında `config.SENSORS["sensor_04"]` ayarını kullanarak 980–1040 hPa arasında sayı üreten parametresiz `generate_value()` fonksiyonunu yaz. Birim, timestamp ve mesaj ID ortak publisher tarafından eklenecek.

```powershell
python -c "from sensors.pressure import generate_value; print([generate_value() for _ in range(10)])"
```

Değerler doğruysa küçük bir commit ve PR aç. Öğrenci 1'e fonksiyonun hazır olduğunu bildir. Publisher merge edildikten sonra gerçek MQTT testi yapabilirsin:

```powershell
python -m sensors.publisher --id sensor_04 --qos 1 --run-id pressure_test
```

**Rapor için:** Basınç sensörünün ölçüm aralığı, birimi ve örnek simülasyon değeri.

### 8.2. Backend'i beklemeden arayüzü hazırla

`dashboard/app.py` dosyasını aç. Streamlit ile başla; HTML/CSS veya React öğrenmene gerek yok. İlk sayfada proje adı, dört sensörün adı ve örnek değerleri olsun. VS Code terminalinde:

```powershell
python -m streamlit run dashboard/app.py
```

Tarayıcıda `http://localhost:8501` açılır. Gerçek uygulamada dört kartın her birinde sensör ID, ölçüm türü, son ölçüm ve birim, son veri alınma zamanı ve durum olacak. Sıcaklık, nem, ışık ve basınç farklı birimlerde olduğu için geçmiş grafiklerini ayrı çiz. Grafiklerin yatay ekseni ölçüm zamanı, dikey ekseni ilgili birim olsun. Arayüzü sade tut; önemli olan ağ verisini doğru yansıtması.

Öğrenci 3 henüz DB modülünü yazmadıysa geçici bir örnek DB oluştur (ör. `data/dashboard_demo.db`), Bölüm 4.3'teki aynı şemayla dört sensör için birkaç taze ve birkaç eski kayıt ekle. Bu örnek verileri gerçek ölçüm DB'sine karıştırma. İstersen okuma fonksiyonuna DB yolu parametresi ver; normal çalışma `config.DB_PATH` olsun. Arayüz örnek veri modundaysa ekranda açıkça `Demo data` yaz. Gerçek DB hazır olunca örnek modu kapat.

### 8.3. Gerçek veritabanından oku

**Öğrenci 3'ün beklenen teslimi:** `measurements` tablosu, `sent_at` ve `received_at` UTC değerleriyle gerçek DB dosyası. Bu hazır olunca branch'ini güncelle. Dashboard aynı makinedeki `config.DB_PATH` dosyasını okuyacak. SQLite'a yalnızca okuma sorguları yap; subscriber veri yazarken tabloyu değiştirme veya temizleme.

Her sensör için son **ölçüm** ile son **alım** farklı olabilir. Son ölçümü `sent_at` azalan sıraya göre seç; son alım zamanını `MAX(received_at)` veya ayrı sorguyla belirle. Eski bir kuyruk mesajı yeni geldiğinde en yeni ölçüm kartını geriye götürme. Dört sensörü config'den gez, yalnızca tabloda bulunanları gösterme. Hiç verisi olmayan sensör de görünmeli. Son değer sorgusunda tüm tablonun son 100 satırı gibi global limit kullanma; çok aktif bir sensör diğerini listeden düşürebilir. Geçmiş grafikleri için sensör başına zaman aralığı veya makul satır limiti kullan.

Pandas ile `pd.read_sql_query()` kullanabilirsin. Zaman sütunlarını `pd.to_datetime(..., utc=True, format="ISO8601")` ile dönüştür. DB yoksa veya tablo henüz oluşturulmadıysa anlaşılır bir uyarı ver, uygulama çökmesin. Veritabanı kilitliyse geçici hata mesajı gösterip sonraki yenilemede tekrar dene. SQLite okuma bağlantılarını kapat.

Streamlit 1.37 ve üzerindeki `st.fragment` ile sayfanın veri gösteren kısmını düzenli yenilemek mümkün:

```python
import streamlit as st


@st.fragment(run_every="2s")
def render_dashboard():
    # DB'yi yeniden oku, kartları ve grafikleri güncelle.
    pass


render_dashboard()
```

Buradaki `pass` yerine kendi işlevlerini yaz. Sonsuz `while True` içinde dashboard çizme; Streamlit'in yenileme mekanizmasını kullan. Veriyi uzun süre cache'lersen offline bilgisi güncellenmeyebilir.

### 8.4. Online/offline mantığını geliştir

`config.OFFLINE_TIMEOUT = 10` ve `PUBLISH_INTERVAL = 2`. Son benzersiz geçerli ölçümün alındığı `received_at` ile şimdiki UTC zamanı karşılaştır:

| Koşul | Ekranda ne gösterilecek? |
|---|---|
| Sensöre ait hiç kayıt yok | `NO DATA` / henüz veri alınmadı |
| Son benzersiz alımdan bu yana en fazla 10 sn | `ONLINE` / yakın zamanda veri alındı |
| Son benzersiz alımdan bu yana 10 sn'den fazla | `OFFLINE` / veri akışı kesilmiş olabilir |

Örnek hesap: `(datetime.now(timezone.utc) - last_received_at).total_seconds()`. DB'deki zamanları önce UTC olarak parse et. Duplicate mesaj DB'ye tekrar yazılmadığı için tek başına son alım zamanını yenilemez. Ayrıca son ölçümün `sent_at` yaşını göster; broker kuyruktan eski ölçümleri gönderirse yeni alım var ama veri güncel olmayabilir. Eski ölçümlere ayrı `STALE DATA` uyarısı eklemek iyi olur. Saatler senkron değilse sent_at yaşını güvenilir diye yorumlama. OFFLINE bir gözlem sonucudur, sensörün fiziksel olarak kapalı olduğunu kanıtlamaz. Broker veya subscriber sorunu da bütün kartların offline olmasına yol açabilir.

**Öğrenci 1 ve 3'ü beklerken:** Taze ve 15 saniyeden eski alım zamanları içeren geçici DB ile iki durumu test et. NO DATA durumunu da test et. Gerçek zamanlı test için bütün modüller hazır olmalı. Offline eşiğinin 10 saniye olmasına rağmen dashboard 2 saniyede bir yenilendiğinden gözlenen tespit gecikmesi yaklaşık 10–12 saniye artı işlem/ağ gecikmesi olabilir; bunu ölç, kesin sonuç olarak önceden yazma.

**Rapor için:** Dört sensör kartı ve geçmiş grafiklerin ekran görüntüsü, offline ve yeniden online ekran görüntüleri, seçilen 10 saniye eşiğinin gerekçesi, alım zamanı ve ölçüm zamanı ayrımı. UI ekranının çalışması tek başına deney sonucunu kanıtlamaz; gerçek ölçüm loglarıyla destekle.

### 8.5. Deney sonuçlarını hesaplayan scripti yaz

`tests/analyze_results.py` dosyası, Öğrenci 1'in gönderici CSV'lerini ve Öğrenci 3'ün alıcı CSV'sini okuyup aynı run ID'nin sonuçlarını hesaplayacak. `--run-id` parametresi alsın; çıktı olarak terminal özeti ve `data/experiments/<run_id>/summary.csv` oluşturabilir. Pandas ve Matplotlib kullanabilirsin. Grafikleri otomatik üretmek de faydalı. İlk olarak örnek CSV'lerle hesapları test et; gerçek loglar için Öğrenci 1 ve 3'ün teslimini bekle.

```powershell
python -m tests.analyze_results --run-id qos1_disconnect_r1
```

Bu komut sen scripti yazınca çalışacak. Gönderici dosyalarını birleştirirken sensör başına tek dosya kullan ve `message_id` benzersizliğini kontrol et. Alıcı tarafında yalnızca bu deneyin gönderici kimlikleriyle eşleşen satırları teslimat hesabına kat. Başka deneyden kalan veya manuel gönderilen ID'leri ayrı say. Alıcıda aynı ID tekrar edebilir. Aşağıdaki sayıları hesapla:

- `generated`: benzersiz üretilen ölçüm sayısı.
- `accepted`: gönderici uygulamasının Paho tarafından kabul edilen yayın çağrıları.
- `skipped_disconnected`, `publish_error`: gönderilmeyen veya hata alan çağrılar.
- `received_total`: üretilen ID'lerle eşleşen geçerli alım satırı sayısı.
- `received_unique`: bu alımların benzersiz ID sayısı.
- `duplicates = received_total - received_unique`.
- Üretilen bazında teslimat oranı: `100 * received_unique / generated`.
- Üretilen bazında eksik oranı: `100 * (generated - received_unique) / generated`. Bu, hiç gönderilemeyen ölçümleri de içerir; doğrudan IP paket kaybı olarak adlandırma.
- Paho tarafından kabul edilen ID'ler için ayrıca teslimat oranı: `100 * len(received_ids & accepted_ids) / len(accepted_ids)`. Kabul edilmeyen ama gelen ID varsa ayrıca incele.
- Uçtan uca ilk alım gecikmesi: her benzersiz ID'nin ilk `received_at` değeri eksi orijinal `sent_at`. Milisaniye cinsinden ortalama, medyan, p95 gibi ölçüler üret. Negatif veya şüpheli zaman farklarını gizleme, saat senkronizasyonu/ölçüm hatası olarak bildir.

Payda sıfırsa oranı `N/A` göster. Alım oranı, uygulamanın veriyi DB'ye yazma başarısıyla aynı şey değildir; DB hataları varsa Öğrenci 3'ün logundan ayrıca kontrol edin. Teslimat hesabı için tüm deneyler aynı bitiş sonrası bekleme süresini kullanmalı. Yarım veya eksik CSV varsa script sessizce yanlış sonuç üretmesin, uyarı versin.

Hesapları kendin doğrulayabileceğin küçük örnek: 5 benzersiz ölçüm, 4 kabul, 1 skipped; kabul edilen 4 kimliğin 3'ü alındı ve bunlardan biri iki kez geldi. Toplam alım 4, benzersiz alım 3, duplicate 1, üretilen bazında teslimat %60, kabul bazında %75. Bu sayıların örnek olduğunu, gerçek deney sonucu olmadığını unutma.

### 8.6. Entegrasyon ve deney sorumluluğu

Öğrenci 1, 2 ve 3'ün modülleri main'e geldiğinde branch'ini güncelle. Dashboard gerçek DB'den dört sensörü gösterebilmeli. Bir sensör durunca diğerleri etkilenmemeli; broker restart sonrası yeni veri gelince kartlar normale dönebilmeli. Veritabanı geçmişi sayfa yenilenince silinmemeli. Öğrenci 3 ile `tests/test_connection.py` için test beklentilerini paylaş; dosyayı aynı anda değiştirme.

Bölüm 10'daki **T6 sensör kesintisi/reconnect** deneyini yönet. Öğrenci 2 broker kesintisi deneyinde çalışırken sen dashboard'un durum değişimini gözlemle, zamanını kaydet. Sonrasında herkesin gerçek loglarını kullanarak ortak grafiklerin üretilmesini sağla; deney yorumu o deneyin liderine ait. Öğrenci 3 dashboard'un DB sözleşmesine uyduğunu inceleyebilir.

**Rapora teslim edeceğin içerik:** Dashboard Implementation, offline/güncellik tasarımı, T6 test yöntemi ve sonuçları, analiz scriptinin hesap yöntemi, ilgili grafikler. Öğrenci 1, 2 ve 3'ün kendi deney yorumlarını yeniden yazmak yerine onlarla birlikte grafiklerin doğruluğunu kontrol et.

### 8.7. AI ile kendi görevini geliştirirken

AI aracına 1, 4, 8. bölümlerini, `config.py`, `docs/protocol.md`, `dashboard/app.py`, `sensors/pressure.py`, `tests/analyze_results.py` ve hazırsa örnek DB/CSV şemasını ver. Örnek istek:

> Bu repoda Öğrenci 4'üm. Basınç sensörü, Streamlit dashboard ve deney analiz scripti benim işim. Backend'i henüz bekliyorsam geçici DB ile geliştir; normal kullanımda config.DB_PATH üzerinden mevcut measurements tablosunu sadece oku. Dört sensör, ayrı ölçüm grafikleri, NO DATA/ONLINE/OFFLINE, sent_at ve received_at farkı, 10 saniye eşik ve 2 saniye yenilemeyi koru. Analizde ortak CSV biçimini kullan, kimlik bazlı teslimat/duplicate/gecikme hesaplarını açıkla ve örnek veriyle doğrula. Diğer modülleri değiştirme.

---

## 9. Birleştirme sırası ve canlı sistem

Herkes kendi branch'inde tamamladığı küçük parçaları PR ile gönderebilir. Bir sonraki adımın başlaması için gereken gerçek işlev hazır olduğunda diğer öğrencilere açıkça haber verin. Sadece "kodumu yazdım" demek yerine çalıştırma komutu ve test sonucu paylaşın.

### 9.1. Önce bağımsız modüller, sonra entegrasyon

1. Dört öğrenci kurulumu tamamlar, sensör fonksiyonunu yazar ve küçük PR'lar açar. Öğrenci 2 aynı zamanda broker konfigürasyonunu test edip merge ettirir. Öğrenci 1 ve 3 gerçek MQTT testlerine başlayabilir.
2. Öğrenci 1 tek sensör publisher'ını, Öğrenci 3 DB şemasını ve mesaj doğrulamasını geliştirir. Öğrenci 4 DB şemasına uyumlu arayüzünü hazırlar. Bu aşamada bağımsız testler için gerçek sistemin tamamını beklemek gerekmez.
3. Öğrenci 1 ve 3 broker üzerinden ilk gerçek mesajı birlikte test eder. Önce subscriber'ın SUBACK aldığını doğrulayın, sonra tek sensörü başlatın. DB'ye kayıt gelirse temel ağ hattı çalışıyordur.
4. Dört sensör fonksiyonu merge edildikten sonra Öğrenci 1 `run_sensors` komutunu test eder. Öğrenci 4 gerçek DB'ye geçer. Dört modül PR'ları incelenip main'e merge edilir.
5. Gönderim ve alım loglarını Öğrenci 1, 3, 4 birlikte örnek bir run üzerinde kontrol eder. Öğrenci 2 bu aşamadan sonra nihai QoS deneylerini başlatır. Ölçüm kodu eksikken alınan terminal çıktıları nihai performans sonucu sayılmaz.
6. Herkes main'i günceller. Aynı bilgisayarda normal çalışma, sonra farklı fiziksel bilgisayarlarda gerçek LAN testi yapılır. Hata düzeltmesi gerekirse ilgili dosyanın sahibi kendi branch'inde yapar, yeni PR açar. Entegrasyon başarıyla tamamlanınca kontrollü deneylere geçilir.

### 9.2. Tek bilgisayarda bütün uygulamayı aç

Aşağıdaki komutlar gerekli modüller geliştirildikten sonra çalışacak. VS Code'da dört terminal aç; her birinde proje kökünde olduğundan ve `.venv` Python'unu kullandığından emin ol.

**Terminal 1 (broker):**

```powershell
mosquitto -c broker/mosquitto.conf -v
```

**Terminal 2 (subscriber ve DB):**

```powershell
python -m backend.subscriber --run-id local_demo
```

SUBACK/abonelik başarısını bekle. **Terminal 3 (publisher'lar):**

```powershell
python -m sensors.run_sensors --qos 1 --interval 2 --run-id local_demo
```

**Terminal 4 (dashboard):**

```powershell
python -m streamlit run dashboard/app.py
```

Tarayıcıda `http://localhost:8501` aç. Dört sensörün değerleri geliyor mu, DB'de kayıtlar var mı, geçmiş grafikler güncelleniyor mu? Durdururken önce publisher'ları kapat, kalan mesajlara kontrollü süre tanı, sonra subscriber, dashboard ve broker'ı kapat. Normal kullanımda DB'nin korunması beklenir. Deneylerde izole run ID kullan; eski verilerle test ölçümlerini karıştırma.

### 9.3. Dört bilgisayarla gerçek ağ demosu

Aynı güvenilir ağda şu yerleşimi kullanabilirsiniz (farklı düzen de mümkün):

| Bilgisayar | Çalışan işler |
|---|---|
| Öğrenci 1'in PC'si | Sıcaklık publisher |
| Öğrenci 2'nin PC'si | Mosquitto broker, Wireshark, nem publisher |
| Öğrenci 3'ün PC'si | Subscriber, SQLite, Streamlit sunucusu, ışık publisher |
| Öğrenci 4'ün PC'si | Basınç publisher, tarayıcıdan dashboard |

Her öğrenci kendi publisher'ını başlatacak, Öğrenci 2 gerçek broker IP'sini paylaşacak, Öğrenci 3 subscriber'ı başlatacak. Subscriber ve Streamlit'in aynı PC'de olması gerekiyor. Öğrenci 3 dashboard'u güvenilir LAN'a açmak için:

```powershell
python -m streamlit run dashboard/app.py --server.address 0.0.0.0
```

Güvenlik duvarında yalnızca güvenilir LAN için TCP 8501'e izin ver. Öğrenci 4 tarayıcıda `http://SUBSCRIBER_PC_IP:8501` adresini açsın (yer tutucuyu gerçek adresle değiştir). Broker bağlantısı için tüm istemci terminallerinde `$env:MQTT_HOST="GERCEK_BROKER_IP"` ayarla. Broker aynı PC'deyse listener ayarına uygun loopback veya LAN adresini kullan. Öğrenci 3 subscriber'ı önce başlatıp aboneliğin hazır olduğunu bildirsin. Herkes aynı run ID ile kendi sensörünü başlatsın; örneğin Öğrenci 2:

```powershell
python -m sensors.publisher --id sensor_02 --qos 1 --interval 2 --run-id lan_demo
```

Öğrenci 2 Wireshark'ı broker PC'sindeki ilgili ağ arayüzünde çalıştırsın. Aynı PC'deki nem trafiği loopback'ten gidiyorsa diğer LAN kayıtlarında görünmeyebilir. Dört kaynak CSV'sini Öğrenci 4'e iletin; subscriber PC'sinin received.csv dosyasını da ekleyin. Farklı cihazların saatlerini deney öncesi otomatik saat eşitlemesi ile kontrol edin. LAN tek yönlü gecikmelerinde kalan saat farkı ölçüm belirsizliği olarak açıklanmalı. Güvenilir gecikme ölçümü için ilk karşılaştırmaları tek makinede yapmak daha kolaydır; çoklu PC gösterimi ayrıca yapılmalıdır.

**Rapor kanıtı:** Topoloji çizimi, farklı bilgisayarlardaki terminal çıktıları, broker bağlantı logları, gerçek dashboard ve açıklamalı paket yakalama. Dört sensörün dört farklı süreç/istemci olarak çalıştığını gösterin.

---

## 10. Deneyleri birlikte yapma

Bu bölüm kodların birleşmesinden sonraki aşamadır. Deneyleri bir kere ekran görüntüsü alıp geçmeyin; aynı koşullarda tekrarlanabilir ölçümler elde edin. Proje rehberindeki minimum üç senaryoyu (normal, yük, hata) ve Project 12'nin özel gereksinimlerini karşılamak için aşağıdaki altı test grubunu kullanacağız.

### 10.1. Her deney için aynı çalışma düzeni

Deneyi yöneten öğrenci başlangıçta herkesin ne yapacağını söylesin. Deney koşullarını bir Markdown dosyasına yazsın. Yeni `run_id` kullanın, eski CSV'yi sıfırlamayın. Aynı testte sadece araştırdığınız değişkeni değiştirmeye çalışın.

- Ortam: işletim sistemi, Python ve Mosquitto sürümü, commit hash (`git rev-parse --short HEAD`), tek PC veya LAN, broker ayarları, sensör sayısı, interval ve QoS.
- Başlangıç: broker açık, subscriber ilgili run ID ile bağlı ve abonelik hazır; publisher'lar henüz başlamamış. Test senaryosuna göre değişen başlangıç koşulunu açıkça kaydet.
- Süre: örneğin 120 saniye yayın, sonra 15 saniye alım/kuyruk boşalması için bekleme. Publisher'ı durdurmadan önce kısa süre bekleyen gönderilerin tamamlanması için kodda kontrollü kapanış uygulanabilir. Bu süreler öneridir; aynı karşılaştırmanın bütün tekrarlarında aynı olsun. Kuyruk hâlâ boşalmadıysa not et; ölçüm penceresini sonradan keyfi değiştirme.
- Her koşulu tercihen üç kez tekrarlayın; Project 12 bunu kesin sayı olarak zorunlu tutmuyor, karşılaştırmayı daha güvenilir kılmak için öneriyoruz. Gerçek üretilen ölçümleri CSV'den sayın, teorik sayı ile değiştirmeyin.
- Test öncesinde ve sonrasında bileşenlerin durumunu, bağlantı kesintisinin başlangıç/bitiş zamanını, gözlenen sonuçları kaydedin. Her deney farklı run ID, aynı run içinde reconnect olursa aynı ID kullanılır. Eski persistent session kuyruğunun sonraki deneyi etkilememesi için her yeni run benzersiz subscriber ID kullanın; deney aralarında gerekirse broker'ı kontrollü sıfırlayın. QoS offline deneyinin ortasında broker restart yapılmaz.

Her deney lideri bu şablonla kendi test notunu hazırlasın:

```markdown
## T? — Deney adı
- Amaç:
- Run ID / tekrar no:
- Ortam ve başlangıç koşulları:
- Değiştirilen tek değişken:
- Uygulanan adımlar ve zamanlar:
- Beklenen sonuç:
- Gözlenen sonuç (gerçek değerler):
- Ölçüm tablosu ve ilgili grafik/kanıt dosyaları:
- Ağ kavramlarıyla yorum:
- Sınırlama / olası hata kaynağı:
```

### T1 – Normal çalışma (Öğrenci 1 lider)

Dört sensörü QoS 1 ve 2 saniye aralıkla 120 saniye çalıştır. Subscriber hazır, broker açık, ağda bilinçli kesinti yok. Her sensörün ölçümünün DB'ye yazıldığını ve dashboard'da güncellendiğini kontrol et. Beklenen: düzenli veri akışı. Gerçek üretilen, benzersiz alınan, tekrar ve gecikme sayılarını analiz scriptiyle ölç. Öğrenci 3 DB kayıtlarını kontrol eder; Öğrenci 4 grafiği üretir; Öğrenci 2 temel ağ paketlerini yakalar. Bu temel sonuç T2 ve T3 için referans olur.

### T2 – Yük değişimi (Öğrenci 1 lider)

Dört sensörü sabit tut. QoS 1, 120 saniye ve aynı ortam ile interval'i sırasıyla 2, 1 ve 0.25 saniye yap. Teorik üretim hızı sırasıyla 2, 4 ve 16 mesaj/saniye; gerçek hız CSV'den ölçülecek. Her deneyde yeni run ID kullan. Ortalama/p95 gecikme, teslimat oranı ve alınan mesaj hızı değişiyor mu? Eğer fark azsa bunu olduğu gibi raporla; bu yük seviyelerinin sistem kapasitesini aşmadığını düşündürebilir, kesin kapasite sınırı anlamına gelmez. 4 sensörün gönderim sıklığını artırmak da dersin yük/ölçek değişimi şartını karşılamak için uygun bir yöntemdir.

### T3 – QoS 0 ve QoS 1 (Öğrenci 2 lider)

En önemli ağ deneyi. İki ayrı senaryo, her biri QoS 0 ve QoS 1 ile karşılaştırılacak. Subscriber her ikisinde de QoS 1 aboneliği ister, broker ayarları aynı kalır.

**Senaryo A – Normal bağlantı:** 4 sensör, interval 2 sn, 120 sn. İlk deney QoS 0, ikinci QoS 1. Wireshark'ı başlamadan aç. Teslim oranı, gecikme ve PUBLISH/PUBACK mesajlarını karşılaştır. Sağlıklı TCP ağında iki QoS seviyesinde de kayıp olmayabilir; bu normaldir.

**Senaryo B – Subscriber bağlantısı kesik, broker açık:**

1. Yeni run ID ile subscriber'ı başlat; `clean_session=False` ve SUBACK alındığını doğrula.
2. Aynı run ID ile 4 publisher'ı başlat, interval 2 sn. Broker deney boyunca açık kalsın.
3. Yayın başlangıcından örneğin 30 saniye sonra yalnızca subscriber'ı durdur (Ctrl+C ile temiz disconnect yeterli). Aboneliği silme. Publisher'lara ve broker'a dokunma.
4. Subscriber 20 saniye kapalı kalsın, sonra **aynı run ID / client ID** ile yeniden başlat. Toplam 120 saniye yayına devam et.
5. Publisher'ları durdur, belirlenen 15 saniyelik alım penceresini bekle, sonra logları topla.
6. Aynı zamanlama ve koşullarla yeni run ID kullanıp diğer QoS seviyesini dene.

Broker çalışırken kalıcı subscriber oturumunda QoS 1 mesajlarının kuyrukta tutulup yeniden bağlantıda teslim edilmesi beklenir (kuyruk sınırları ve ayarlar dahilinde). `queue_qos0_messages false` ile QoS 0 için kapalıyken aynı davranış beklenmez. Bu, QoS farkını göstermek için yalnızca rastgele IP paketi düşürmekten daha açık bir senaryodur; TCP zaten kayıp paketleri yeniden iletebilir. QoS 1'de duplicate oluşması mümkündür fakat her deneyde duplicate çıkması zorunlu değildir. Sonuçları gözlemleyin. Subscriber yeniden bağlandığında session_present ve SUBACK loglarını inceleyin.

Öğrenci 2 paketleri kaydeder, Öğrenci 3 subscriber'ı durdurup başlatır, Öğrenci 1 publisher'ları açık tutar, Öğrenci 4 sonuçları analiz eder. Öğrenci 2 QoS ve kalıcı oturumun etkisini yorumlar. Broker restart deneyini T3 sonuçlarına karıştırma.

### T4 – Broker kesintisi ve yeniden bağlanma (Öğrenci 2 lider)

Dört sensör ve subscriber açıkken broker'ı kapat. Örneğin 30. saniyede kapatıp 20 saniye sonra tekrar aç, toplam 120 saniyelik yayın penceresini koru. İstersen QoS 0 ve QoS 1 için ayrı run'lar yap. Öğrenci 1 ve 3 kendi programlarını elle restart etmesin; otomatik reconnect davranışını gözlemlemek istiyoruz. Broker kapanınca veri akışının durmasını, tekrar açıldığında bağlantı ve aboneliğin kurulmasını incele. Öğrenci 4 offline/online durumlarını ve veri yaşını gözlemler. Ölçüm üretimi sürüyor fakat bağlantı yoksa publisher `skipped_disconnected` loglayacak. `persistence false` olduğundan broker restart eski kuyrukları korumaz; ayrıca hiç publish edilmeyen ölçümlerin QoS 1 ile kurtarılması beklenmez. Broker tekrar açıldığında ilk yeni mesajın geliş süresini ölç ve reconnect backoff etkisini açıkla.

### T5 – Duplicate ve bozuk mesaj (Öğrenci 3 lider)

Bölüm 7.4'teki manuel mesaj yöntemini kullan. Normal publisher'ları bu testte durdurabilir, ayrı run ID seçebilirsin. Aynı benzersiz ID'li geçerli JSON'u iki kez gönder; DB'de ilgili ID'yi sorgula, tam bir kayıt bekle. received.csv'de iki geçerli alım bekle. Sonra geçersiz JSON, eksik alan veya yanlış topic gibi ayrı örnekler gönder; DB'ye geçersiz kayıt girmemeli. Son olarak farklı ID'li geçerli mesaj gönder; subscriber'ın çalışmaya devam ettiğini göster. Bu deneyde sent CSV gerçek publisher'dan üretilmediği için genel teslimat analizine dahil etmek zorunda değilsin; manuel mesaj listesi, SQL sorgu sonucu ve loglar kanıttır. Bilerek yinelenen mesaj, gerçek QoS retransmission kanıtı değildir; yalnızca uygulamanın deduplication yöntemini test eder.

### T6 – Tek sensörün durması ve geri dönmesi (Öğrenci 4 lider)

Dört sensörü ayrı terminallerde çalıştır; birini durdurabilmek için `run_sensors` yerine tekil publisher komutlarını kullan. Örneğin sadece basınç sensörünü Ctrl+C ile durdur, diğer üç sensör, broker ve subscriber çalışmaya devam etsin. Son benzersiz alım zamanını ve dashboard'un OFFLINE gösterdiği zamanı kaydet. Yaklaşık 10–12 saniyelik eşik/yeni ekran aralığı beklenebilir, gerçek zamanı ölç. Sonra aynı run ID ile basınç publisher'ını yeniden başlat. Yeni process UUID sayesinde message_id'ler tekrar etmemeli. İlk yeni alım zamanı ve dashboard'un ONLINE gösterdiği zamanı kaydet. Diğer üç sensör kesintisiz güncelleniyor mu? Ölçüm geçmişinde veri boşluğu oluşuyor mu? Broker arızasından farklı olarak yalnız bir sensörün etkilendiğini açıklayın.

### 10.2. Rapor için sonuç tabloları

Öğrenci 4 analiz scriptiyle gerçek loglardan tabloları çıkaracak. Deney liderleri kendi satırlarını kontrol edip yorumlayacak. Örnek tablo başlıkları (boşları gerçek ölçümle doldurun):

| Run ID | Senaryo | QoS | Interval | Üretilen | Kabul | Skipped/hata | Benzersiz alım | Duplicate | Teslim % | Medyan gecikme (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |

| Sensör / arıza | Son alım zamanı | Offline görüldü | Tespit süresi | Bağlantı geri geldi | İlk yeni alım | Online görüldü |
|---|---|---|---|---|---|---|
| ... | ... | ... | ... | ... | ... | ... |

Grafik önerisi: interval'e göre p95 gecikme ve teslim oranı (T2), QoS 0/1 ve senaryoya göre teslim oranı (T3), tek sensör offline zaman çizelgesi (T6). Grafiklerde birim ve koşullar belli olsun. Ölçülmeyen değerleri sıfır yazma; N/A de. Normal, yük ve hata senaryolarının her birinde başlangıç koşulu, uygulanan adım, beklenen ve gözlenen sonuç mutlaka bulunmalı.

---

## 11. Rapor ve sunum

### 11.1. Raporu kodlamayla birlikte üretin

Herkes kendi geliştirme bölümünde belirtilen rapor notlarını ve kanıtlarını toplasın. En son gün bütün teknik açıklamaları yeniden hatırlamaya çalışmayın. Her öğrenci kendi taslağını `docs/report-parts/student1.md` gibi ayrı bir dosyaya yazabilir (klasörü gerektiğinde oluşturun). Böylece tek dosyada eş zamanlı Git çakışması yaşamazsınız. Başka öğrencinin bölümünü onun adına yazmayın.

Her teknik açıklama şu soruları yanıtlasın: Ne yaptım? Neden böyle tasarladım? Nasıl test ettim? Gerçekte ne gözledim? Bunun ağ kavramlarıyla ilişkisi ne? Hangi sınırlama var? Kodun tamamını rapora kopyalamak yerine önemli fonksiyonları ve mesaj akışını açıklayın.

### 11.2. Raporun kesin bölüm sırası ve paylaşımı

Ders PDF'indeki rapor sırası korunacak. Aşağıdaki dağılım yaklaşık 8–9 sayfalık bir ana rapora yönelik öneridir; ekler hariç toplam 6–10 sayfa aralığında kalın.

| Rapor başlığı | Kim hazırlıyor? | İçerik |
|---|---|---|
| 1. Objective and scope | Öğrenci 1 | Sorun, hedef, dört simüle sensör, kapsam ve gerçek donanım kullanılmaması |
| 2. Design | Öğrenci 2 ana yazar; 1, 3, 4 kendi arayüz bilgilerini verir | Ağ topolojisi, publisher/broker/subscriber, IP/port, topic ağacı, JSON mesajı, DB ve dashboard ilişkisi |
| 3. Implementation | Dört kişi kendi modül paragrafını yazar; Öğrenci 3 bölümün birleştirilmesini koordine eder | Sensör/publisher, broker seçimi/ayarları, subscriber/SQLite/duplicate, dashboard/timeout, temel tasarım kararları |
| 4. Test methodology | Her deney lideri kendi testini yazar; Öğrenci 2 ortak deney ortamını birleştirir | T1–T6, başlangıç koşulları, değişkenler, adımlar, süre, ölçüm araçları, log biçimleri, Wireshark filtreleri |
| 5. Findings | Her deney lideri kendi tablosunu ve yorumunu verir; Öğrenci 4 grafik ve tabloları birleştirir | Gerçek ölçümler, QoS karşılaştırması, yük, hata ve reconnect kanıtları |
| 6. Evaluation | Herkes kendi sınırlama/yorum paragrafını yazar; Öğrenci 1 son ortak metni düzenler | Ağ kavramlarına dayalı yorum, zaman senkronizasyonu, teslimat ile DB kayıt farkı, güvenlik, gelecekteki geliştirmeler |
| 7. Contributions and resources | Herkes kendi katkısını yazar; Öğrenci 4 listeyi toplar | Bireysel kod/test/rapor katkıları, commit/PR bağlantıları, kullanılan kütüphaneler, dokümanlar ve AI desteği |

Böylece raporun yazımı da dört kişiye dağılmış olur. Öğrenci 1 amaç/değerlendirme metnini, Öğrenci 2 tasarım/yöntemi, Öğrenci 3 uygulama bütünlüğünü, Öğrenci 4 bulgular/grafikleri düzenler. Herkes kendi deneyini yazmakla yükümlü.

### 11.3. Her öğrencinin teslim edeceği rapor malzemesi

**Öğrenci 1:** Sıcaklık simülasyonu, ortak publisher ve mesaj ID tasarımı, örnek JSON, T1/T2 normal ve yük ölçümleri, gönderim logları, artan mesaj hızının etkisi.

**Öğrenci 2:** Nem simülasyonu, Mosquitto ayarı ve gerekçeleri, topic ağacı, LAN topolojisi, MQTT/TCP paket açıklamaları, T3/T4 QoS ve broker kesintisi ölçümleri, Wireshark filtreleri ve ekran görüntüleri.

**Öğrenci 3:** Işık simülasyonu, SQLite şeması, doğrulama ve duplicate işleme, T5 test sonuçları, DB sorguları, received logları ve hata yönetimi sınırlamaları.

**Öğrenci 4:** Basınç simülasyonu, dashboard ve offline/güncellik mantığı, T6 tespit/toparlanma süreleri, örnek UI kanıtları, analiz scripti ve ortak sonuç grafikleri.

Herkes kaynaklarını kaydetsin. AI ile üretilen kod veya açıklama kullandıysan bunu da kaynak/yardım beyanında dürüstçe belirt ve teslim ettiğin kodu gerçekten anladığından emin ol. Kullanılabilecek resmî kaynaklar:

- [Eclipse Paho MQTT Python client dokümantasyonu](https://eclipse.dev/paho/files/paho.mqtt.python/html/)
- [Mosquitto konfigürasyon dokümantasyonu](https://mosquitto.org/man/mosquitto-conf-5.html)
- [MQTT 3.1.1 standardı (OASIS)](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)
- [Streamlit fragment dokümantasyonu](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment)
- [Python sqlite3 dokümantasyonu](https://docs.python.org/3/library/sqlite3.html)
- [Wireshark kullanıcı kılavuzu](https://www.wireshark.org/docs/wsug_html_chunked/)

### 11.4. Son teslimden önce ne kontrol edilecek?

Öğrenci 1 son README'ye gerçek çalıştırma komutlarını, Öğrenci 2 broker ve LAN kurulumunu ekler (aynı dosya üzerinde sırayla veya tek PR ile). Öğrenci 3 kaynak kod ve bağımlılıkların yeni bir clone'da çalıştığını kontrol eder. Öğrenci 4 deney kanıtları ve rapor tablosu eşleşmesini kontrol eder. Sonra herkes birlikte main'in son sürümünü test eder.

- Kaynak kodlar ve gerekli konfigürasyonlar main'de mi? TODO olarak unutulmuş zorunlu işlev var mı?
- README gerçek kurulum ve komutları içeriyor mu? Yeni bir clone'da sanal ortam kurularak çalıştırılabiliyor mu?
- En az dört simüle sensörün verisi, güncel/geçmiş değerleri ve offline durumları görülüyor mu?
- T1–T6 ölçümleri, QoS karşılaştırması, farklı bilgisayarlarda çalışma ve duplicate yönetimi kanıtları hazır mı?
- Rapor dersin istediği 7 başlık sırasına ve uzunluğa uyuyor mu? Test adımları, beklenen ve gözlenen sonuçlar yazılmış mı?
- Her öğrencinin gerçek katkısı ve kaynak/AI beyanı var mı? Gizli bilgi veya izinsiz trafik public repoya girmiş mi?

### 11.5. Sunum akışı

Dersin bildirdiği sunum dönemi 16–23 Aralık 2026; sunum 10–15 dakika. Bu rehber bir günlük takvim dayatmıyor, fakat bütün ekip kod ve deneyleri kendi sunumundan önce tamamlayıp canlı prova yapmalı.

Önerilen akış: Öğrenci 1 yaklaşık 3 dakikada problemi, dört sensörü ve publisher'ı anlatır. Öğrenci 2 yaklaşık 3 dakikada MQTT topolojisini, topic yapısını ve gerçek QoS ölçümünü açıklar. Öğrenci 3 yaklaşık 3 dakikada subscriber, DB ve duplicate yönetimini anlatır. Öğrenci 4 yaklaşık 4 dakikada çalışan dashboard'u gösterir, bir sensörü kapatıp offline durumuna geçmesini ve yeniden başlatılınca toparlanmasını gösterir. Son 1 dakika ortak sonuç ve sınırlamalara ayrılabilir.

Demo için sadece ekran görüntüsü yeterli değildir; uygulamayı gerçekten çalıştırın. Hocanın bireysel sorularına hazırlıklı olmak için herkes yalnızca kendi kodunu değil, verinin sensörden dashboard'a nasıl ulaştığını da açıklayabilmeli. Örneğin şu soruları herkes cevaplayabilsin: Broker neden var? Topic nedir? MQTT ile TCP farkı nedir? QoS 1 neden duplicate üretebilir? PUBACK veritabanı kaydını garanti eder mi? Offline durumunu neye göre belirledik? Farklı bilgisayarlar nasıl bağlanıyor? Ölçtüğümüz gecikmenin hata kaynakları neler?

---

**Şimdi ilk yapılacak iş:** Dört rolü kesinleştirin, herkes Bölüm 3 ile kendi bilgisayarında projeyi kursun, kendi branch'ini açsın ve kendi sensör fonksiyonundan başlasın. Öğrenci 2 broker testini önceliklendirsin; diğerleri broker'ı beklerken bağımsız kodlarını yazsın. Arayüzleri değiştirmeden küçük PR'larla ilerleyin. Gerçek deney sonuçlarını kod tamamlandıktan sonra ölçün, baştan varsaymayın.

**Rehberin dayanağı:** Daha önce hazırlanan `iot-sensor-monitoring.zip` içindeki gerçek başlangıç dosyaları, özellikle `config.py`, `README.md`, `docs/protocol.md` ve dersin `CN-PROJECTS (1).pdf` dosyasındaki genel kurallar ile Project 12 açıklaması. Canlı GitHub repo içeriği rehber hazırlanırken erişim hatası nedeniyle doğrulanamadı. Repo sonradan değiştirildiyse dosyaları karşılaştırın. CLI seçenekleri, log sütunları, test süreleri ve örnek kodlar ekip için önerilen uygulama sözleşmeleridir; çalışan kod olarak denenmiş değildir.
