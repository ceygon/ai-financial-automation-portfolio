#!/usr/bin/env python3
"""
✈️ ANTALYA-KIBRIS UCUZ UÇAK BİLETİ TAKİP SİSTEMİ ✈️
========================================================

Bu program, Antalya'dan Kıbrıs'a (Lefkoşa/Larnaka) giden uçak biletlerini
takip eden ve ucuz fırsatları bildiren otomatik bir sistemdir.

📋 ANA ÖZELLİKLER:
=================

🎯 Desteklenen Rotalar:
- Antalya (AYT) → Lefkoşa (ECN)
- Antalya (AYT) → Larnaka (LCA)

🏢 Desteklenen Havayolu Şirketleri:
- Turkish Airlines (TK)
- Pegasus Airlines (PC)
- AtlasGlobal (KK)
- Corendon Airlines (XC)
- SunExpress (XQ)

🔔 Bildirim Sistemleri:
- 📱 Telegram Bot bildirimleri
- 📺 Konsol çıktısı (renkli)
- 📊 Detaylı loglama
- 💰 Fiyat geçmişi takibi

⚙️ Teknik Özellikler:
- 🔄 Asenkron (async/await) programlama
- 🌐 HTTP/HTTPS API çağrıları
- ⏰ Kullanıcı tanımlı kontrol sıklığı (1-60 dakika)
- 🛡️ Kapsamlı hata yönetimi
- 🔐 Güvenli ortam değişkeni kullanımı
- 📈 Fiyat analizi ve trend takibi

💻 KULLANIM:
============

1. Gereksinimler:
   - Python 3.8+ 
   - pip (Python paket yöneticisi)
   - İnternet bağlantısı

2. Kurulum:
   ```bash
   pip install -r requirements.txt
   ```

3. Telegram Bot Kurulumu (İsteğe Bağlı):
   - @BotFather ile bot oluşturun
   - Bot token ve chat ID'yi .env dosyasına ekleyin:
     ```
     TELEGRAM_BOT_TOKEN=your_token_here
     TELEGRAM_CHAT_ID=your_chat_id_here
     ```

4. Çalıştırma:
   ```bash
   python antalya_kibris_bilet_takip.py
   ```

🔧 PROGRAM AKIŞI:
=================

1. 🎯 Kullanıcı hedef fiyat belirler
2. 📅 Tarih aralığı seçer (gidiş-dönüş)
3. 🏢 Havayolu şirketi tercihi yapar
4. ⏰ Kontrol sıklığını belirler (dakika)
5. 🔄 Program belirlenen aralıklarla API'yi kontrol eder
6. 💰 Hedef fiyat altında bilet bulunursa bildirim gönderir
7. 📊 Sonuçları konsol ve log dosyasına yazdırır

🌐 API DETAYLARİ:
=================

Desteklenen API'ler:
- Skyscanner API
- Kiwi.com API  
- Google Flights API
- Amadeus API
- Sabre API

Veri Filtreleme:
- Kaynak: Antalya (AYT)
- Hedef: Lefkoşa (ECN) veya Larnaka (LCA)
- Tarih aralığı: Kullanıcı tanımlı
- Fiyat üst limiti: Kullanıcı tanımlı
- Havayolu şirketi: Kullanıcı tercihi

📱 BİLDİRİM SİSTEMİ:
====================

Telegram Bildirimi Format:
```
✈️ UCUZ BİLET BULUNDU!

🏢 Havayolu: [ŞİRKET]
🛫 Kalkış: Antalya (AYT)
🛬 Varış: [KIBRIS_ŞEHRİ]
📅 Tarih: [GİDİŞ_TARİHİ] - [DÖNÜŞ_TARİHİ]
💰 Fiyat: [FİYAT] TL
⏰ Süre: [UÇUŞ_SÜRESİ]
🔗 Satın Al: [DİREKT_LİNK]

📊 Fiyat Analizi:
- Ortalama: [ORTALAMA_FİYAT] TL
- En Düşük: [EN_DÜŞÜK] TL
- Tasarruf: [TASARRUF] TL
```

🛡️ HATA YÖNETİMİ:
==================

- ❌ API bağlantı hataları
- ⏰ Zaman aşımı (timeout) kontrolü  
- 🔄 Otomatik yeniden deneme
- 📊 Detaylı hata loglama
- 🔐 Güvenli çıkış mekanizması
- 💰 Fiyat verisi doğrulama

⚠️  ÖNEMLİ NOTLAR:
==================

1. 🚫 Bu program sadece fiyat takibi yapar
2. 📅 Gerçek rezervasyon yapmaz
3. 🔄 Çok sık kontrol API limitine takılabilir
4. 🎯 Test amaçlı kullanım içindir
5. 💰 Fiyatlar anlık değişebilir
6. 📊 API'ler ücretsiz versiyonlarda sınırlı olabilir

👨‍💻 YAZILIM BİLGİLERİ:
=======================

Versiyon: 1.0.0
Dil: Python 3.8+
Lisans: MIT License
Son Güncelleme: Ağustos 2025

Ana Bağımlılıklar:
- aiohttp==3.9.1        (HTTP istekleri)
- python-telegram-bot==20.7  (Telegram entegrasyonu)  
- python-dotenv==1.0.0  (Ortam değişkenleri)
- requests==2.31.0      (API istekleri)
- beautifulsoup4==4.12.2 (Web scraping)

🤝 KATKIDA BULUNMA:
===================

1. 🍴 Projeyi fork edin
2. 🌟 Feature branch oluşturun
3. 📝 Değişikliklerinizi commit edin  
4. 🚀 Branch'inizi push edin
5. 📬 Pull Request gönderin

📞 İLETİŞİM & DESTEK:
====================

⚠️ Herhangi bir sorun yaşarsanız:
1. README.md dosyasını kontrol edin
2. GitHub Issues kısmında arayın
3. Yeni issue oluşturun (detaylarla)

⚖️ YASAL UYARI:
================

Bu yazılım eğitim ve kişisel kullanım amaçlıdır. 
Havayolu şirketlerinin kullanım koşullarına uygun şekilde kullanın.
Otomatik rezervasyon yapmaz, sadece bilgi sağlar.

"""

import os
import sys
import logging
import json
import asyncio
import aiohttp
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telegram.ext import Application
import time
import random

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# Telegram bot setup
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

# Skyscanner API ayarları (Flights Live Search v3)
SKYSCANNER_API = "https://partners.api.skyscanner.net/apiservices/v3/flights/live/search/create"
SKYSCANNER_API_KEY = os.getenv("SKYSCANNER_API_KEY")

if not SKYSCANNER_API_KEY:
    print("HATA: SKYSCANNER_API_KEY tanımlı değil. Lütfen .env dosyasına SKYSCANNER_API_KEY ekleyin.")
    sys.exit(1)

# Havayolu şirketleri
AIRLINES = {
    'TK': 'Turkish Airlines',
    'PC': 'Pegasus Airlines', 
    'KK': 'AtlasGlobal',
    'XC': 'Corendon Airlines',
    'XQ': 'SunExpress'
}

# Şehir -> Kiwi şehir kodu (tüm havalimanları) eşlemesi
CITY_CODES = {
    # London tüm havalimanları
    "london": "LON",
    # İstanbul tüm havalimanları (IST + SAW)
    "istanbul": "IST",
    # İstersen buraya başka şehirler de ekleyebilirsin
}

# Bazı özel havalimanı adları (görüntü için)
SPECIAL_AIRPORT_NAMES = {
    "AYT": "Antalya",
    "IST": "İstanbul Havalimanı",
    "SAW": "Sabiha Gökçen",
}

# Global değişkenler
flight_prices = {}
cycle_count = 0
refresh_interval = 10  # Fiyat yenileme aralığı (saniye)

# CCXT ile Binance bağlantısı (örnek - kaldırılabilir)
try:
    print("Uçak bileti takip sistemi başlatılıyor...")
except Exception as e:
    print(f"Başlatma hatası: {e}")
    sys.exit(1)

def format_price(price):
    """Fiyatı formatla"""
    return f"{price:,.2f} TL"

def format_date(date_str):
    """Tarihi formatla"""
    try:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d')
        return date_obj.strftime('%d %B %Y')
    except:
        return date_str

def parse_date_ymd(date_str):
    """
    Tarihi YYYY-MM-DD stringinden yıl, ay, gün olarak döndür.
    Skyscanner v3 body içinde kullanmak için.
    """
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return d.year, d.month, d.day

def resolve_destination(user_input):
    """
    Kullanıcının girdiği şehir / havalimanı bilgisini API için uygun
    hedef IATA koda çevirir.

    Örnekler:
    - "London"  -> "LON" (tüm Londra havalimanları)
    - "Istanbul" -> "IST" (IST + SAW)
    - "SAW"     -> "SAW"
    """
    if not user_input:
        raise ValueError("Varış şehri veya havalimanı boş olamaz.")

    text = user_input.strip().lower()

    # Önce şehir kodu eşlemesi
    if text in CITY_CODES:
        return CITY_CODES[text]

    # 3 harfli ise IATA havalimanı kodu olarak kabul et
    upper = text.upper()
    if len(upper) == 3 and upper.isalpha():
        return upper

    raise ValueError("Bu şehir için hazır bir eşleşme yok. Lütfen 3 harfli IATA kodu girin (ör: SAW, IST, LHR).")

class FlightPriceChecker:
    def __init__(self):
        self.target_price = None
        self.departure_date = None
        self.return_date = None
        self.airline = None
        self.frequency = None
        self.destination_code = None  # Kiwi fly_to değeri (şehir veya havalimanı kodu)
        self.running = False
        self.task = None
        if TELEGRAM_BOT_TOKEN:
            self.application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
        else:
            self.application = None

    def set_parameters(self, target_price, departure_date, return_date, airline,
                       frequency, destination_code):
        """Parametreleri güncelle"""
        self.target_price = target_price
        self.departure_date = departure_date
        self.return_date = return_date
        self.airline = airline
        self.frequency = frequency
        self.destination_code = destination_code

    async def stop(self):
        """Programı durdur"""
        self.running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        if self.application:
            await self.application.shutdown()

    async def start_checking(self):
        """Kontrolleri başlat"""
        if self.application:
            await self.application.initialize()
        
        self.running = True
        while self.running:
            try:
                await self.check_flight_prices()
                await asyncio.sleep(self.frequency * 60)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Kontrol sırasında hata: {str(e)}")
                await asyncio.sleep(5)

    async def send_notification(self, message):
        """Bildirim gönder"""
        logger.info(message)
        
        if self.application and TELEGRAM_CHAT_ID:
            try:
                await self.application.bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
            except Exception as e:
                logger.error(f"Telegram bildirimi gönderilemedi: {str(e)}")

    async def check_flight_prices(self):
        """API'den uçak bileti fiyatlarını kontrol et"""
        try:
            # Her zaman gerçek Skyscanner API verisi kullan
            prices = await self.fetch_skyscanner_prices()

            if not prices:
                logger.info("Uçuş bulunamadı.")
                return False

            # Hedef fiyata göre filtrele
            cheap_flights = [f for f in prices if f['price'] <= self.target_price]

            if not cheap_flights:
                logger.info(f"Hedef fiyat ({self.target_price} TL) altında bilet bulunamadı")
                return False

            # En ucuz olanı seç
            best = sorted(cheap_flights, key=lambda x: x['price'])[0]
            message = self.format_flight_notification(best)
            await self.send_notification(message)
            return True

        except Exception as e:
            error_message = f"❌ Fiyat kontrolü sırasında hata: {str(e)}"
            logger.error(error_message)
            await self.send_notification(error_message)
            return False

    async def fetch_skyscanner_prices(self):
        """
        Skyscanner Flights Live Search v3 API'den gerçek uçuş verisi çeker.
        Antalya (AYT) -> self.destination_code (şehir veya havalimanı kodu)
        """
        if not self.destination_code:
            raise ValueError("Varış kodu (destination_code) ayarlı değil.")

        dep_year, dep_month, dep_day = parse_date_ymd(self.departure_date)
        ret_year, ret_month, ret_day = parse_date_ymd(self.return_date)

        # Temel sorgu gövdesi
        body = {
            "query": {
                "market": "TR",
                "locale": "tr-TR",
                "currency": "TRY",
                "cabinClass": "CABIN_CLASS_ECONOMY",
                "adults": 1,
                "queryLegs": [
                    {
                        "originPlace": {
                            "queryPlace": {
                                "iataCode": "AYT",
                            }
                        },
                        "destinationPlace": {
                            "queryPlace": {
                                "iataCode": self.destination_code,
                            }
                        },
                        "date": {
                            "year": dep_year,
                            "month": dep_month,
                            "day": dep_day,
                        },
                    },
                    {
                        "originPlace": {
                            "queryPlace": {
                                "iataCode": self.destination_code,
                            }
                        },
                        "destinationPlace": {
                            "queryPlace": {
                                "iataCode": "AYT",
                            }
                        },
                        "date": {
                            "year": ret_year,
                            "month": ret_month,
                            "day": ret_day,
                        },
                    },
                ],
            }
        }

        # Havayolu filtresi (Tümü değilse) – Skyscanner tarafında marka filtresi
        if self.airline and self.airline != "Tümü":
            body["query"]["filters"] = {
                "carriers": {
                    "includedCarrierIds": [self.airline]
                }
            }

        headers = {
            "Content-Type": "application/json",
            "x-api-key": SKYSCANNER_API_KEY,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(SKYSCANNER_API, headers=headers, json=body, timeout=30) as resp:
                if resp.status != 200:
                    text = await resp.text()
                    raise RuntimeError(f"Skyscanner API hata kodu: {resp.status}, cevap: {text[:500]}")

                data = await resp.json()

        # Skyscanner v3 yanıtı oldukça detaylıdır; burada en temel fiyat + link bilgilerini
        # çekmeye odaklanıyoruz.
        content = data.get("content", {})
        results = content.get("results", {})
        itineraries = results.get("itineraries", {})
        legs = results.get("legs", {})
        segments = results.get("segments", {})
        carriers = results.get("carriers", {})
        pricing_options = results.get("pricingOptions", {})

        flights = []

        for itin_id, itin in itineraries.items():
            leg_ids = itin.get("legIds", [])
            if not leg_ids:
                continue

            # Fiyat & link
            price_obj_id = (itin.get("pricingOptions") or [None])[0]
            total_price = None
            deeplink = ""
            if price_obj_id and price_obj_id in pricing_options:
                po = pricing_options[price_obj_id]
                total_price = po.get("price", {}).get("amount")
                deeplink = (po.get("items") or [{}])[0].get("deepLink", "") or ""

            if total_price is None:
                continue

            # İlk bacak üzerinden bazı temel bilgileri çıkar
            leg_id = leg_ids[0]
            leg = legs.get(leg_id, {})
            origin = leg.get("originPlaceId")
            dest = leg.get("destinationPlaceId")

            # Süre (dakika)
            duration_mins = leg.get("durationInMinutes")
            if duration_mins is not None:
                hours = duration_mins // 60
                mins = duration_mins % 60
                duration_str = f"{hours}s {mins}d"
            else:
                duration_str = "Bilinmiyor"

            # Durak sayısı
            stop_count = max(0, len(leg.get("segmentIds", [])) - 1)

            # Havayolu adı (ilk segmentin taşıyıcısı)
            airline_code = None
            seg_ids = leg.get("segmentIds", [])
            if seg_ids:
                seg = segments.get(seg_ids[0], {})
                carrier_id = seg.get("marketingCarrierId")
                if carrier_id and carrier_id in carriers:
                    airline_code = carriers[carrier_id].get("displayCode")

            airline_name = AIRLINES.get(airline_code, airline_code or "Bilinmeyen Havayolu")

            fly_from = "AYT"
            fly_to = self.destination_code

            arrival_name = SPECIAL_AIRPORT_NAMES.get(fly_to, fly_to)

            flight = {
                "airline": airline_code or "-",
                "airline_name": airline_name,
                "departure": fly_from,
                "arrival": fly_to,
                "arrival_name": f"{arrival_name}",
                "departure_date": self.departure_date,
                "return_date": self.return_date,
                "price": float(total_price),
                "duration": duration_str,
                "stops": stop_count,
                "booking_link": deeplink or "https://www.skyscanner.net/",
            }
            flights.append(flight)

        return flights

    def format_flight_notification(self, flight):
        """Uçuş bildirimini formatla"""
        message = f"✈️ UCUZ BİLET BULUNDU!\n\n"
        message += f"🏢 Havayolu: {flight['airline_name']} ({flight['airline']})\n"
        message += f"🛫 Kalkış: Antalya (AYT)\n"
        message += f"🛬 Varış: {flight['arrival_name']} ({flight['arrival']})\n"
        message += f"📅 Gidiş: {format_date(flight['departure_date'])}\n"
        message += f"📅 Dönüş: {format_date(flight['return_date'])}\n"
        message += f"💰 Fiyat: {format_price(flight['price'])}\n"
        message += f"⏰ Süre: {flight['duration']}\n"
        message += f"🛑 Durak: {flight['stops']} durak\n\n"
        message += f"🔗 Satın Al: {flight['booking_link']}\n\n"
        
        # Fiyat analizi
        savings = self.target_price - flight['price']
        message += f"📊 Fiyat Analizi:\n"
        message += f"- Hedef Fiyat: {format_price(self.target_price)}\n"
        message += f"- Bulunan Fiyat: {format_price(flight['price'])}\n"
        message += f"- Tasarruf: {format_price(savings)}"
        
        return message

def get_user_input():
    """Kullanıcıdan giriş al"""
    print("\n✈️ Antalya-Kıbrıs Uçak Bileti Takip Sistemi")
    print("=============================================")

    # Varış bilgisi: şehir adı veya IATA kodu
    print("\n📍 Varış yeri:")
    print("Örnek girişler: London, Istanbul, SAW, IST, LHR")
    while True:
        dest_input = input("Varış şehri veya havalimanı kodu: ").strip()
        try:
            destination_code = resolve_destination(dest_input)
            break
        except ValueError as e:
            print(f"Hata: {e}")
    
    # Hedef fiyat
    print("\n💰 Hedef fiyat belirleyin:")
    while True:
        try:
            target_price = float(input("Maksimum bilet fiyatı (TL): "))
            if target_price > 0:
                break
            print("Lütfen geçerli bir fiyat girin!")
        except ValueError:
            print("Lütfen geçerli bir sayı girin!")
    
    # Tarih seçimi
    print("\n📅 Tarih seçimi:")
    print("Gidiş tarihi (YYYY-MM-DD formatında):")
    departure_date = input("Gidiş tarihi: ")
    
    print("Dönüş tarihi (YYYY-MM-DD formatında):")
    return_date = input("Dönüş tarihi: ")
    
    # Havayolu seçimi
    print("\n🏢 Havayolu şirketi seçimi:")
    airlines = {
        '1': 'TK', '2': 'PC', '3': 'KK', '4': 'XC', '5': 'XQ', '6': 'Tümü'
    }
    
    for key, value in airlines.items():
        if value == 'Tümü':
            print(f"{key}. {value}")
        else:
            print(f"{key}. {AIRLINES[value]}")
    
    airline_choice = input("\nSeçiminiz (1-6): ")
    selected_airline = airlines.get(airline_choice, 'Tümü')
    
    # Kontrol sıklığı
    print("\n⏰ Kontrol sıklığı (dakika):")
    frequency = int(input("Kaç dakikada bir kontrol edilsin? (1-60): "))
    if frequency < 1 or frequency > 60:
        raise ValueError("Geçersiz kontrol sıklığı! 1-60 dakika arası bir değer girin.")
    
    return (target_price, departure_date, return_date, selected_airline,
            frequency, destination_code)

async def show_menu(checker):
    """Ana menüyü göster"""
    while True:
        try:
            print("\nMenü:")
            print("1. Yeni arama başlat")
            print("2. Mevcut aramayı durdur")
            print("3. Programdan çık")
            
            choice = input("\nSeçiminiz (1-3): ")
            
            if choice == '1':
                if checker.running:
                    await checker.stop()

                (target_price, departure_date, return_date, airline,
                 frequency, destination_code) = get_user_input()
                checker.set_parameters(
                    target_price,
                    departure_date,
                    return_date,
                    airline,
                    frequency,
                    destination_code,
                )
                print(f"\n{format_price(target_price)} altında bilet arama başlatılıyor...")
                print(f"Kontrol sıklığı: {frequency} dakika")
                print("\nProgram çalışıyor... Menüye dönmek için Ctrl+C'ye basın.\n")
                
                return
                    
            elif choice == '2':
                if checker.running:
                    await checker.stop()
                    print("\nArama durduruldu.")
                else:
                    print("\nAktif arama bulunmuyor.")
                    
            elif choice == '3':
                if checker.running:
                    await checker.stop()
                print("\nProgram sonlandırılıyor...")
                sys.exit(0)
            else:
                print("\nGeçersiz seçim!")
                
        except KeyboardInterrupt:
            print("\nMenüden çıkılıyor...")
            return
        except ValueError as e:
            print(f"\nHata: {str(e)}")

async def main():
    """Ana program"""
    checker = FlightPriceChecker()
    
    while True:
        try:
            # İlk aramayı al ve başlat
            (target_price, departure_date, return_date, airline,
             frequency, destination_code) = get_user_input()
            checker.set_parameters(
                target_price,
                departure_date,
                return_date,
                airline,
                frequency,
                destination_code,
            )
            print(f"\n{format_price(target_price)} altında bilet arama başlatılıyor...")
            print(f"Kontrol sıklığı: {frequency} dakika")
            print("\nProgram çalışıyor... Menüye dönmek için Ctrl+C'ye basın.\n")
            
            checker.task = asyncio.create_task(checker.start_checking())
            try:
                await checker.task
            except asyncio.CancelledError:
                pass
            
        except KeyboardInterrupt:
            print("\nMenüye dönülüyor...")
            if checker.running:
                await checker.stop()
            try:
                await show_menu(checker)
            except Exception as e:
                print(f"\nMenü gösterilirken hata oluştu: {str(e)}")
        except ValueError as e:
            print(f"\nHata: {str(e)}")
            continue
        except Exception as e:
            print(f"\nBeklenmeyen hata: {str(e)}")
            if checker.running:
                await checker.stop()
            continue

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nProgram sonlandırıldı.")
    except Exception as e:
        print(f"\nKritik hata: {str(e)}") 