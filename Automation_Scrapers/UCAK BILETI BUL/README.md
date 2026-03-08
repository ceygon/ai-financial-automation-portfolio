# ✈️ Antalya-Kıbrıs Uçak Bileti Takip Sistemi

Bu sistem, Antalya'dan Kıbrıs'a giden uçak biletlerini takip eden ve ucuz fırsatları bildiren otomatik bir Python uygulamasıdır.

## 🎯 Özellikler

- **Desteklenen Rotalar:**
  - Antalya (AYT) → Lefkoşa (ECN)
  - Antalya (AYT) → Larnaka (LCA)

- **Havayolu Şirketleri:**
  - Turkish Airlines (TK)
  - Pegasus Airlines (PC)
  - AtlasGlobal (KK)
  - Corendon Airlines (XC)
  - SunExpress (XQ)

- **Bildirim Sistemleri:**
  - Telegram Bot bildirimleri
  - Konsol çıktısı
  - Detaylı loglama

## 🚀 Kurulum

1. **Python gereksinimleri:**
   ```bash
   python --version  # Python 3.8+ gerekli
   ```

2. **Bağımlılıkları yükleyin:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Telegram Bot kurulumu (isteğe bağlı):**
   - @BotFather ile bot oluşturun
   - `.env` dosyası oluşturun:
     ```
     TELEGRAM_BOT_TOKEN=your_token_here
     TELEGRAM_CHAT_ID=your_chat_id_here
     ```

## 💻 Kullanım

```bash
python antalya_kibris_bilet_takip.py
```

### Program Akışı:

1. **Hedef fiyat belirleyin** (örn: 1000 TL)
2. **Tarih aralığı seçin** (gidiş-dönüş)
3. **Havayolu şirketi tercihi yapın**
4. **Kontrol sıklığını belirleyin** (1-60 dakika)
5. **Program otomatik olarak takip eder**

### Örnek Kullanım:

```
✈️ Antalya-Kıbrıs Uçak Bileti Takip Sistemi
=============================================

💰 Hedef fiyat belirleyin:
Maksimum bilet fiyatı (TL): 1200

📅 Tarih seçimi:
Gidiş tarihi (YYYY-MM-DD formatında):
Gidiş tarihi: 2025-09-15
Dönüş tarihi (YYYY-MM-DD formatında):
Dönüş tarihi: 2025-09-22

🏢 Havayolu şirketi seçimi:
1. Turkish Airlines
2. Pegasus Airlines
3. AtlasGlobal
4. Corendon Airlines
5. SunExpress
6. Tümü

Seçiminiz (1-6): 6

⏰ Kontrol sıklığı (dakika):
Kaç dakikada bir kontrol edilsin? (1-60): 5
```

## 📱 Bildirim Örneği

```
✈️ UCUZ BİLET BULUNDU!

🏢 Havayolu: Turkish Airlines (TK)
🛫 Kalkış: Antalya (AYT)
🛬 Varış: Lefkoşa (Ercan) (ECN)
📅 Gidiş: 15 Eylül 2025
📅 Dönüş: 22 Eylül 2025
💰 Fiyat: 850.00 TL
⏰ Süre: 1s 45d
🛑 Durak: 0 durak

🔗 Satın Al: https://example.com/book/TK/ECN

📊 Fiyat Analizi:
- Hedef Fiyat: 1,200.00 TL
- Bulunan Fiyat: 850.00 TL
- Tasarruf: 350.00 TL
```

## ⚙️ Teknik Detaylar

- **Dil:** Python 3.8+
- **Asenkron programlama:** async/await
- **API desteği:** Skyscanner, Kiwi.com, Google Flights
- **Hata yönetimi:** Kapsamlı try-catch blokları
- **Loglama:** Detaylı log sistemi

## 🔧 Geliştirme

### Gerçek API Entegrasyonu

Şu anda sistem simüle edilmiş verilerle çalışıyor. Gerçek API entegrasyonu için:

1. **Skyscanner API:**
   ```python
   SKYSCANNER_API = "https://partners.api.skyscanner.net/apiservices/v3/flights/live/search/create"
   ```

2. **Kiwi.com API:**
   ```python
   KIWI_API = "https://tequila-api.kiwi.com/v2/search"
   ```

3. **Google Flights API:**
   ```python
   GOOGLE_FLIGHTS_API = "https://www.google.com/travel/flights"
   ```

### Web Scraping Alternatifi

API'ler ücretli olabilir, bu durumda web scraping kullanabilirsiniz:

```python
import requests
from bs4 import BeautifulSoup

def scrape_flight_prices():
    # Web scraping kodu buraya
    pass
```

## ⚠️ Önemli Notlar

1. **Test amaçlı:** Bu sistem test amaçlıdır
2. **API limitleri:** Gerçek API'ler ücretli olabilir
3. **Fiyat değişkenliği:** Fiyatlar anlık değişebilir
4. **Yasal uyarı:** Sadece bilgi amaçlıdır

## 🤝 Katkıda Bulunma

1. Fork yapın
2. Feature branch oluşturun
3. Değişikliklerinizi commit edin
4. Pull Request gönderin

## 📞 Destek

Herhangi bir sorun yaşarsanız:
1. README.md dosyasını kontrol edin
2. GitHub Issues kısmında arayın
3. Yeni issue oluşturun

## 📄 Lisans

MIT License - Detaylar için LICENSE dosyasına bakın.

---

**Not:** Bu yazılım eğitim amaçlıdır. Gerçek uçak bileti rezervasyonu yapmaz, sadece fiyat takibi yapar. 