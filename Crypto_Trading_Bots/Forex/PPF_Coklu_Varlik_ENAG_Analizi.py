#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🔥 PPF vs Çoklu Varlık Performans Analizi (ENAG ENFLASYONlu) 🔥
==============================================================

Bu program, Para Piyasa Fonu (PPF) performansınızı geniş bir varlık yelpazesi
ile karşılaştırır ve ENAG gerçek enflasyon verileri ile satın alma gücü analizi yapar.

🎯 ANA ÖZELLİKLER:
=================
• 10 farklı varlık karşılaştırması (USD, EUR, Altın, Gümüş, Petrol, BTC, ETH, S&P500, NASDAQ, XU100)
• ENAG gerçek aylık enflasyon verileri (2023 Ocak - 2025 Mayıs)
• Gerçekçi PPF performans modelleri (volatilite + kriz simülasyonu)
• İki analiz modu: Geçmişten günümüze / Günümüzden geçmişe
• Enflasyon ayarlı gerçek satın alma gücü hesaplaması
• Vergi hesaplaması (%15 PPF vergisi)
• Otomatik veri kaydetme ve yükleme

📊 KARŞILAŞTIRMA VARLIKLARI:
===========================
💰 Geleneksel Varlıklar:
   • USD/TRY - Amerikan Doları
   • EUR/TRY - Euro
   • ALTIN - Gram altın (TL)
   • GÜMÜŞ - Gram gümüş (TL)

🛢️ Emtialar:
   • PETROL - Ham petrol (varil/TL)

₿ Kripto Paralar:
   • BTC - Bitcoin (TL)
   • ETH - Ethereum (TL)

📈 Endeksler:
   • S&P 500 - Amerika borsası
   • NASDAQ 100 - Teknoloji endeksi
   • XU100 - Türkiye BIST 100 endeksi

🎯 PPF PERFORMANS MODELLERİ:
===========================
1. 🟢 MUHAFAZAKAR: %30/yıl + %15 volatilite + %2 kriz riski
2. 🟡 ORTA: %45/yıl + %25 volatilite + %3 kriz riski
3. 🔴 AGRESİF: %60/yıl + %35 volatilite + %5 kriz riski
4. 🔵 GERÇEKÇİ: %37/yıl + %20 volatilite + %4 kriz riski

Her model günlük rastgele volatilite ve kriz günleri simüle eder.

📊 ENAG ENFLASYON ANALİZİ:
=========================
• Gerçek ENAG aylık enflasyon verileri (2023-2025)
• Manuel yıllık enflasyon oranı girişi seçeneği
• Aylık detaylı enflasyon raporları
• Gerçek satın alma gücü hesaplaması
• Enflasyon kaybı analizi

🔄 ANALİZ MODLARI:
=================
1. 📈 Geçmişten Günümüze: Geçmişteki paranızla bugüne ne kazanırdınız?
2. 📉 Günümüzden Geçmişe: Şimdiki paranızla geçmişte farklı yatırımlar yapsaydınız?

📡 VERİ KAYNAKLARI:
==================
• Yahoo Finance (yfinance): Geleneksel varlıklar, emtialar, endeksler
• Binance API: Kripto para verileri (BTC, ETH)
• ENAG: Gerçek aylık enflasyon verileri
• Gerçek geçmiş veriler (hafta sonları için en yakın işlem günü)

⚙️ HESAPLAMA MANTIĞI:
====================
• PPF: Gerçekçi performans modelleri ile günlük değişken oranlar
• Diğer varlıklar: Geçmiş fiyattan alıp bugün fiyattan satma simülasyonu
• Kripto: USD bazında çevrilerek TL'ye dönüştürülür
• Vergi: PPF kazançlarından %15 kesinti
• Enflasyon: Gerçek satın alma gücü hesaplaması

🚀 KULLANIM:
===========
1. Analiz modunu seçin (Geçmişten-Günümüze veya Günümüzden-Geçmişe)
2. Kaç gün geriye bakılacağını belirtin (örn: 365)
3. TL miktarınızı girin
4. Enflasyon analizi isteyip istemediğinizi seçin
5. ENAG gerçek verileri veya manuel oran seçin
6. PPF performans modelini seçin
7. Program otomatik olarak tüm hesaplamaları yapar ve karşılaştırır

📝 NOTLAR:
==========
• Gün sayısı "takvim günü" bazındadır (hafta sonları ve tatiller dahil)
• Veriler gerçek zamanlı çekilir (internet bağlantısı gerekli)
• Son girilen değerler otomatik kaydedilir
• Performans sıralaması ve detaylı öneriler sunulur

⚠️ UYARILAR:
============
• Bu program sadece analiz amaçlıdır, yatırım tavsiyesi değildir
• Geçmiş performans gelecek performansın garantisi değildir
• Yatırım kararlarınızı alırken profesyonel danışmanlık alın

📅 Güncelleme: 2025-06-14
👨‍💻 Geliştirici: PPF Analiz Sistemi v3.0
"""

import requests
import json
from datetime import datetime, timedelta
import os
import random
import time
import math

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
except ImportError:
    class Dummy:
        def __getattr__(self, attr): return ''
    Fore = Style = Dummy()

try:
    import yfinance as yf
except ImportError:
    print("yfinance kütüphanesi yüklü değil. 'pip install yfinance' komutu ile yükleyebilirsiniz.")
    yf = None

try:
    import pandas as pd
    import openpyxl
except ImportError:
    print("Excel export için pandas ve openpyxl kütüphaneleri gerekli.")
    print("Yüklemek için: pip install pandas openpyxl")
    pd = None

try:
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    from matplotlib import font_manager
    plt.rcParams['font.family'] = ['DejaVu Sans', 'Arial', 'sans-serif']
    plt.rcParams['axes.unicode_minus'] = False
except ImportError:
    print("Grafik gösterimi için matplotlib kütüphanesi gerekli.")
    print("Yüklemek için: pip install matplotlib")
    plt = None

# Default değerler dosyası
DEFAULT_VALUES_FILE = "ppf_defaults.json"

# Gerçek ENAG aylık enflasyon verileri (2023 Ocak - 2025 Mayıs)
REAL_ENAG_INFLATION = {
    # 2023
    '2023-01': 9.26, '2023-02': 7.21, '2023-03': 5.00, '2023-04': 4.86,
    '2023-05': 7.35, '2023-06': 8.54, '2023-07': 13.18, '2023-08': 8.59,
    '2023-09': 6.24, '2023-10': 5.09, '2023-11': 5.58, '2023-12': 4.12,
    
    # 2024
    '2024-01': 9.38, '2024-02': 4.32, '2024-03': 5.68, '2024-04': 5.02,
    '2024-05': 5.66, '2024-06': 4.27, '2024-07': 3.23, '2024-08': 3.47,
    '2024-09': 5.34, '2024-10': 5.57, '2024-11': 4.06, '2024-12': 2.34,
    
    # 2025
    '2025-01': 8.22, '2025-02': 3.37, '2025-03': 3.91, '2025-04': 4.46,
    '2025-05': 3.66
}

def calculate_enag_real_inflation(start_date, end_date):
    """Gerçek ENAG aylık enflasyon verilerini kullanarak toplam enflasyonu hesapla."""
    from datetime import datetime, timedelta
    
    # Tarih aralığındaki ayları bul
    current_date = start_date.replace(day=1)  # Ayın ilk günü
    total_inflation_factor = 1.0
    monthly_inflations = []
    
    while current_date <= end_date:
        month_key = current_date.strftime('%Y-%m')
        
        if month_key in REAL_ENAG_INFLATION:
            monthly_rate = REAL_ENAG_INFLATION[month_key]
            monthly_inflations.append((month_key, monthly_rate))
            total_inflation_factor *= (1 + monthly_rate/100)
        else:
            # Veri yoksa son 6 ayın ortalamasını kullan
            recent_rates = list(REAL_ENAG_INFLATION.values())[-6:]
            avg_rate = sum(recent_rates) / len(recent_rates)
            monthly_inflations.append((month_key, avg_rate))
            total_inflation_factor *= (1 + avg_rate/100)
        
        # Bir sonraki aya geç
        if current_date.month == 12:
            current_date = current_date.replace(year=current_date.year + 1, month=1)
        else:
            current_date = current_date.replace(month=current_date.month + 1)
    
    total_inflation_percent = (total_inflation_factor - 1) * 100
    
    return {
        'total_inflation_factor': total_inflation_factor,
        'total_inflation_percent': total_inflation_percent,
        'monthly_inflations': monthly_inflations,
        'average_monthly': total_inflation_percent / len(monthly_inflations) if monthly_inflations else 0,
        'data_source': 'ENAG Gerçek Veriler'
    }

def calculate_inflation_impact_with_choice(initial_amount, inflation_rate_annual, days_back, use_enag_data=False, start_date=None, end_date=None):
    """Kullanıcı seçimine göre enflasyon etkisini hesapla."""
    
    if use_enag_data and start_date and end_date:
        # Gerçek ENAG verilerini kullan
        enag_inflation = calculate_enag_real_inflation(start_date, end_date)
        
        # Bugünkü paranın geçmişteki satın alma gücü
        purchasing_power_equivalent = initial_amount * enag_inflation['total_inflation_factor']
        
        # Günlük enflasyon hesapla (yaklaşık)
        if days_back > 0:
            daily_inflation_rate = (math.pow(enag_inflation['total_inflation_factor'], 1/days_back) - 1) * 100
        else:
            daily_inflation_rate = 0
        
        return {
            'daily_inflation_rate': daily_inflation_rate,
            'total_inflation_factor': enag_inflation['total_inflation_factor'],
            'purchasing_power_equivalent': purchasing_power_equivalent,
            'inflation_loss': purchasing_power_equivalent - initial_amount,
            'real_value_factor': 1 / enag_inflation['total_inflation_factor'],
            'total_inflation_percent': enag_inflation['total_inflation_percent'],
            'monthly_inflations': enag_inflation['monthly_inflations'],
            'average_monthly': enag_inflation['average_monthly'],
            'data_source': 'ENAG Gerçek Veriler'
        }
    else:
        # Manuel yıllık oran kullan (eski fonksiyon)
        daily_inflation_rate = (math.pow(1 + inflation_rate_annual/100, 1/365) - 1) * 100
        total_inflation_factor = math.pow(1 + daily_inflation_rate/100, days_back)
        purchasing_power_equivalent = initial_amount * total_inflation_factor
        
        return {
            'daily_inflation_rate': daily_inflation_rate,
            'total_inflation_factor': total_inflation_factor,
            'purchasing_power_equivalent': purchasing_power_equivalent,
            'inflation_loss': purchasing_power_equivalent - initial_amount,
            'real_value_factor': 1 / total_inflation_factor,
            'total_inflation_percent': (total_inflation_factor - 1) * 100,
            'data_source': 'Manuel Yıllık Oran'
        }

def display_enag_monthly_details(inflation_impact):
    """ENAG aylık enflasyon detaylarını göster."""
    if 'monthly_inflations' not in inflation_impact:
        return
        
    print(f"\n{Fore.CYAN}📊 GERÇEK ENAG AYLIK ENFLASYON DETAYLARI:{Style.RESET_ALL}")
    print("="*60)
    
    monthly_data = inflation_impact['monthly_inflations']
    
    # Yıllık gruplandırma
    years = {}
    for month_key, rate in monthly_data:
        year = month_key.split('-')[0]
        if year not in years:
            years[year] = []
        years[year].append((month_key, rate))
    
    for year, months in years.items():
        year_total = 1.0
        print(f"\n{Fore.YELLOW}{year} YILI:{Style.RESET_ALL}")
        
        for month_key, rate in months:
            month_name = {
                '01': 'Ocak', '02': 'Şubat', '03': 'Mart', '04': 'Nisan',
                '05': 'Mayıs', '06': 'Haziran', '07': 'Temmuz', '08': 'Ağustos',
                '09': 'Eylül', '10': 'Ekim', '11': 'Kasım', '12': 'Aralık'
            }[month_key.split('-')[1]]
            
            color = Fore.RED if rate > 8 else Fore.YELLOW if rate > 5 else Fore.GREEN
            print(f"  {month_name:>8}: {color}%{rate:>5.2f}{Style.RESET_ALL}")
            year_total *= (1 + rate/100)
        
        year_inflation = (year_total - 1) * 100
        year_color = Fore.RED if year_inflation > 50 else Fore.YELLOW if year_inflation > 30 else Fore.GREEN
        print(f"  {year} Toplam: {year_color}%{year_inflation:>5.2f}{Style.RESET_ALL}")
    
    print(f"\n{Fore.GREEN}📈 GENEL ÖZET:{Style.RESET_ALL}")
    print(f"• Toplam dönem enflasyonu: %{inflation_impact['total_inflation_percent']:.2f}")
    print(f"• Ortalama aylık enflasyon: %{inflation_impact['average_monthly']:.2f}")
    print(f"• Günlük ortalama enflasyon: %{inflation_impact['daily_inflation_rate']:.4f}")
    print(f"• Veri kaynağı: {inflation_impact['data_source']}")

def save_defaults(amount, rate, inflation_rate=None, use_enag=None):
    """Son girilen değerleri kaydet."""
    try:
        defaults = {
            'last_amount': amount,
            'last_rate': rate,
            'last_inflation_rate': inflation_rate,
            'last_use_enag': use_enag,
            'last_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        with open(DEFAULT_VALUES_FILE, 'w', encoding='utf-8') as f:
            json.dump(defaults, f, ensure_ascii=False, indent=2)
    except Exception as e:
        pass

def calculate_realistic_ppf_performance(days_back, scenario="realistic"):
    """
    🎯 GERÇEKÇİ PPF PERFORMANS MODELİ
    
    Bu fonksiyon PPF'nin gerçek hayattaki performansını simüle eder:
    
    📊 SENARYOLAR:
    • MUHAFAZAKAR: %30/yıl baz + %15 volatilite + %2 kriz riski
    • ORTA: %45/yıl baz + %25 volatilite + %3 kriz riski  
    • AGRESİF: %60/yıl baz + %35 volatilite + %5 kriz riski
    • GERÇEKÇİ: %37/yıl baz + %20 volatilite + %4 kriz riski
    
    🔄 NASIL ÇALIŞIR:
    1. Her gün için rastgele volatilite ekler/çıkarır
    2. Kriz günlerinde %0.5-2.0 düşüş yapar
    3. Normal günlerde baz oran ± volatilite uygular
    4. Günlük maksimum %1, minimum %0 sınırı koyar
    
    📈 ÖRNEK (730 gün, Gerçekçi model):
    • Baz: %37/yıl = günlük %0.088
    • Volatilite: ±%20 (bazı günler %0.11, bazı günler %0.07)
    • Kriz: 730 günde ~29 kriz günü (%4 olasılık)
    • Sonuç: Ortalama günlük %0.0416 (%35.4 toplam)
    """
    import random
    
    # Senaryo parametreleri
    scenarios = {
        "conservative": {"base_annual": 30, "volatility": 0.15, "crisis_prob": 0.02, "name": "Muhafazakar"},
        "moderate": {"base_annual": 45, "volatility": 0.25, "crisis_prob": 0.03, "name": "Orta"},
        "aggressive": {"base_annual": 60, "volatility": 0.35, "crisis_prob": 0.05, "name": "Agresif"},
        "realistic": {"base_annual": 37, "volatility": 0.20, "crisis_prob": 0.04, "name": "Gerçekçi"}
    }
    
    params = scenarios.get(scenario, scenarios["realistic"])
    base_daily = (math.pow(1 + params["base_annual"]/100, 1/365) - 1) * 100
    
    daily_rates = []
    total_factor = 1.0
    crisis_days = 0
    
    print(f"\n{Fore.CYAN}🎯 PPF {params['name'].upper()} MODEL DETAYLARI:{Style.RESET_ALL}")
    print(f"• Yıllık baz oran: %{params['base_annual']}")
    print(f"• Günlük baz oran: %{base_daily:.4f}")
    print(f"• Volatilite: ±%{params['volatility']*100:.0f}")
    print(f"• Kriz olasılığı: %{params['crisis_prob']*100:.1f}/gün")
    print(f"• Beklenen kriz günü: {int(days_back * params['crisis_prob'])} gün")
    
    for day in range(days_back):
        # Kriz günü kontrolü
        if random.random() < params["crisis_prob"]:
            # Kriz günü: %0.5-2.0 düşüş
            daily_rate = -random.uniform(0.5, 2.0)
            crisis_days += 1
        else:
            # Normal gün: base ± volatilite
            volatility_factor = random.gauss(0, params["volatility"])
            daily_rate = base_daily * (1 + volatility_factor)
            
            # Minimum %0, maksimum günlük %1 sınırı
            daily_rate = max(0, min(daily_rate, 1.0))
        
        daily_rates.append(daily_rate)
        total_factor *= (1 + daily_rate/100)
    
    # Ortalama günlük oran
    avg_daily_rate = (total_factor ** (1/days_back) - 1) * 100
    total_performance = (total_factor - 1) * 100
    
    print(f"• Gerçekleşen kriz günü: {crisis_days} gün")
    print(f"• Ortalama günlük performans: %{avg_daily_rate:.4f}")
    print(f"• Toplam performans: %{total_performance:.2f}")
    
    return avg_daily_rate, daily_rates

def load_defaults():
    """Kaydedilen default değerleri yükle."""
    try:
        if os.path.exists(DEFAULT_VALUES_FILE):
            with open(DEFAULT_VALUES_FILE, 'r', encoding='utf-8') as f:
                defaults = json.load(f)
            return (defaults.get('last_amount'), 
                   defaults.get('last_rate'),
                   defaults.get('last_inflation_rate'),
                   defaults.get('last_use_enag'))
    except Exception as e:
        pass
    return None, None, None, None

def get_binance_crypto_data(symbol, days_back):
    """Binance'dan kripto verilerini çeker."""
    try:
        # Güncel fiyat
        url = f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}USDT"
        response = requests.get(url, timeout=10)
        current_price_usd = float(response.json()['price'])
        
        # Geçmiş fiyat - days_back gün önceki
        end_time = int(datetime.now().timestamp() * 1000)
        start_time = end_time - (days_back * 24 * 60 * 60 * 1000)  # TAKVİM GÜNÜ
        
        klines_url = f"https://api.binance.com/api/v3/klines?symbol={symbol}USDT&interval=1d&startTime={start_time}&endTime={end_time}&limit=1000"
        klines_response = requests.get(klines_url, timeout=10)
        klines_data = klines_response.json()
        
        if klines_data and len(klines_data) >= days_back:
            # days_back gün önceki kapanış fiyatı (TAKVİM GÜNÜ bazında)
            target_idx = -(days_back + 1)  # Son günden days_back kadar geriye
            if abs(target_idx) <= len(klines_data):
                previous_price_usd = float(klines_data[target_idx][4])  # Kapanış fiyatı
                previous_date = datetime.fromtimestamp(klines_data[target_idx][0] / 1000).strftime('%Y-%m-%d')
            else:
                # Eğer yeterli veri yoksa ilk mevcut veriyi kullan
                previous_price_usd = float(klines_data[0][4])
                previous_date = datetime.fromtimestamp(klines_data[0][0] / 1000).strftime('%Y-%m-%d')
        else:
            # Fallback: %5 düşük varsay
            previous_price_usd = current_price_usd * 0.95
            previous_date = "Tahmini"
        
        return {
            'current_usd': current_price_usd,
            'previous_usd': previous_price_usd,
            'previous_date': previous_date
        }
    except Exception as e:
        print(f"{Fore.RED}│   Binance {symbol} verisi alınamadı: {e}{Style.RESET_ALL}")
        return None

def get_rates_from_yfinance(days_back=1):
    """Yahoo Finance ve Binance'dan tüm varlık verilerini çeker."""
    if yf is None:
        print(f"{Fore.YELLOW}yfinance yüklü değil!")
        return None
        
    try:
        print(f"{Fore.CYAN}┌─ Veri Çekme Başlatılıyor ─┐{Style.RESET_ALL}")
        
        # Tüm ticker'ları hazırla
        print(f"{Fore.YELLOW}│ [1/6] Ticker'lar hazırlanıyor...{Style.RESET_ALL}")
        usdtry = yf.Ticker("USDTRY=X")        # USD/TRY
        eurtry = yf.Ticker("EURTRY=X")        # EUR/TRY
        xauusd = yf.Ticker("GC=F")            # Altın vadeli (ons/USD)
        xagusd = yf.Ticker("SI=F")            # Gümüş vadeli (ons/USD)
        crude_oil = yf.Ticker("CL=F")         # Ham Petrol vadeli (varil/USD)
        sp500 = yf.Ticker("^GSPC")            # S&P 500
        nasdaq100 = yf.Ticker("^NDX")         # NASDAQ 100
        xu100 = yf.Ticker("XU100.IS")         # BIST XU100
        
        # Güncel fiyatları al - Yahoo Finance
        print(f"{Fore.YELLOW}│ [2/6] Güncel fiyatlar çekiliyor...{Style.RESET_ALL}")
        usd_info = usdtry.info
        eur_info = eurtry.info
        gold_info = xauusd.info
        silver_info = xagusd.info
        oil_info = crude_oil.info
        sp500_info = sp500.info
        nasdaq_info = nasdaq100.info
        xu100_info = xu100.info
        
        current_usdtry = usd_info.get('regularMarketPrice', usd_info.get('previousClose'))
        current_eurtry = eur_info.get('regularMarketPrice', eur_info.get('previousClose'))
        current_gold_usd = gold_info.get('regularMarketPrice', gold_info.get('previousClose'))  # Ons/USD
        current_silver_usd = silver_info.get('regularMarketPrice', silver_info.get('previousClose'))  # Ons/USD
        current_oil_usd = oil_info.get('regularMarketPrice', oil_info.get('previousClose'))  # Varil/USD
        current_sp500 = sp500_info.get('regularMarketPrice', sp500_info.get('previousClose'))
        current_nasdaq = nasdaq_info.get('regularMarketPrice', nasdaq_info.get('previousClose'))
        current_xu100 = xu100_info.get('regularMarketPrice', xu100_info.get('previousClose'))  # TL bazında
        
        if not current_usdtry or not current_eurtry or not current_gold_usd:
            print(f"{Fore.RED}└─ Temel fiyatlar alınamadı! ─┘{Style.RESET_ALL}")
            return None
        
        # Altını gram/TL'ye çevir (1 ons = 31.1035 gram)
        current_gold_gram_usd = current_gold_usd / 31.1035  # Gram başına USD
        current_gold_try = current_gold_gram_usd * current_usdtry  # Gram başına TL
        
        # Gümüşü gram/TL'ye çevir (1 ons = 31.1035 gram)
        current_silver_gram_usd = current_silver_usd / 31.1035 if current_silver_usd else 0
        current_silver_try = current_silver_gram_usd * current_usdtry if current_silver_gram_usd else 0
        
        # Petrolü TL'ye çevir (varil/TL)
        current_oil_try = current_oil_usd * current_usdtry if current_oil_usd else 0
        
        # Kripto verilerini Binance'dan çek
        print(f"{Fore.YELLOW}│ [3/6] Kripto verileri çekiliyor...{Style.RESET_ALL}")
        btc_data = get_binance_crypto_data('BTC', days_back)
        eth_data = get_binance_crypto_data('ETH', days_back)
        
        # Kripto fiyatlarını TL'ye çevir
        current_btc_try = btc_data['current_usd'] * current_usdtry if btc_data else 0
        current_eth_try = eth_data['current_usd'] * current_usdtry if eth_data else 0
        
        # TAKVİM GÜNÜ bazında geçmiş verileri çek
        print(f"{Fore.YELLOW}│ [4/6] Geçmiş veriler çekiliyor...{Style.RESET_ALL}")
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back + 30)  # Daha fazla veri çek (hafta sonları için)
        
        def get_closest_historical_value(hist_data, target_date, current_value):
            """En yakın tarihli geçmiş değeri bulur."""
            if len(hist_data) >= 1:
                closest_idx = None
                min_diff = float('inf')
                for i, date in enumerate(hist_data.index):
                    diff = abs((date.date() - target_date.date()).days)
                    if diff < min_diff:
                        min_diff = diff
                        closest_idx = i
                
                if closest_idx is not None:
                    return hist_data['Close'].iloc[closest_idx], hist_data.index[closest_idx].strftime('%Y-%m-%d')
            
            # Fallback: %0.5 düşük varsay
            return current_value * 0.995, "Tahmini"
        
        try:
            target_date = end_date - timedelta(days=days_back)
            
            # USD/TRY geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ USD/TRY verisi...{Style.RESET_ALL}", end='\r')
            usd_hist = usdtry.history(start=start_date, end=end_date)
            previous_usdtry, previous_usd_date = get_closest_historical_value(usd_hist, target_date, current_usdtry)
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ USD/TRY ✓        {Style.RESET_ALL}")
            
            # EUR/TRY geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ EUR/TRY verisi...{Style.RESET_ALL}", end='\r')
            eur_hist = eurtry.history(start=start_date, end=end_date)
            previous_eurtry, previous_eur_date = get_closest_historical_value(eur_hist, target_date, current_eurtry)
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ EUR/TRY ✓        {Style.RESET_ALL}")
            
            # Altın geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ ALTIN verisi...  {Style.RESET_ALL}", end='\r')
            gold_hist = xauusd.history(start=start_date, end=end_date)
            previous_gold_usd, previous_gold_date = get_closest_historical_value(gold_hist, target_date, current_gold_usd)
            # O tarihteki USD/TRY kurunu bul
            usd_at_gold_date, _ = get_closest_historical_value(usd_hist, 
                                                             datetime.strptime(previous_gold_date, '%Y-%m-%d'), 
                                                             previous_usdtry)
            previous_gold_gram_usd = previous_gold_usd / 31.1035
            previous_gold_try = previous_gold_gram_usd * usd_at_gold_date
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ ALTIN ✓          {Style.RESET_ALL}")
            
            # Gümüş geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ GÜMÜŞ verisi...  {Style.RESET_ALL}", end='\r')
            if current_silver_usd:
                silver_hist = xagusd.history(start=start_date, end=end_date)
                previous_silver_usd, previous_silver_date = get_closest_historical_value(silver_hist, target_date, current_silver_usd)
                previous_silver_gram_usd = previous_silver_usd / 31.1035
                previous_silver_try = previous_silver_gram_usd * usd_at_gold_date
            else:
                previous_silver_try = 0
                previous_silver_date = "Veri Yok"
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ GÜMÜŞ ✓          {Style.RESET_ALL}")
            
            # Petrol geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ PETROL verisi... {Style.RESET_ALL}", end='\r')
            if current_oil_usd:
                oil_hist = crude_oil.history(start=start_date, end=end_date)
                previous_oil_usd, previous_oil_date = get_closest_historical_value(oil_hist, target_date, current_oil_usd)
                previous_oil_try = previous_oil_usd * usd_at_gold_date
            else:
                previous_oil_try = 0
                previous_oil_date = "Veri Yok"
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ PETROL ✓         {Style.RESET_ALL}")
            
            # S&P 500 geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ S&P 500 verisi...{Style.RESET_ALL}", end='\r')
            if current_sp500:
                sp500_hist = sp500.history(start=start_date, end=end_date)
                previous_sp500, previous_sp500_date = get_closest_historical_value(sp500_hist, target_date, current_sp500)
            else:
                previous_sp500 = 0
                previous_sp500_date = "Veri Yok"
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ S&P 500 ✓        {Style.RESET_ALL}")
            
            # NASDAQ 100 geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ NASDAQ verisi... {Style.RESET_ALL}", end='\r')
            if current_nasdaq:
                nasdaq_hist = nasdaq100.history(start=start_date, end=end_date)
                previous_nasdaq, previous_nasdaq_date = get_closest_historical_value(nasdaq_hist, target_date, current_nasdaq)
            else:
                previous_nasdaq = 0
                previous_nasdaq_date = "Veri Yok"
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ NASDAQ ✓         {Style.RESET_ALL}")
            
            # XU100 geçmiş verileri
            print(f"{Fore.BLUE}│   ██░░░░░░░░ XU100 verisi...  {Style.RESET_ALL}", end='\r')
            if current_xu100:
                xu100_hist = xu100.history(start=start_date, end=end_date)
                previous_xu100, previous_xu100_date = get_closest_historical_value(xu100_hist, target_date, current_xu100)
            else:
                previous_xu100 = 0
                previous_xu100_date = "Veri Yok"
            time.sleep(0.1)
            print(f"{Fore.BLUE}│   ██████████ XU100 ✓          {Style.RESET_ALL}")
                
        except Exception as hist_error:
            print(f"{Fore.RED}│   ❌ Geçmiş veri hatası: {hist_error}{Style.RESET_ALL}")
            # Fallback değerler
            previous_usdtry = current_usdtry * 0.995
            previous_eurtry = current_eurtry * 0.995
            previous_gold_try = current_gold_try * 0.995
            previous_silver_try = current_silver_try * 0.995 if current_silver_try else 0
            previous_oil_try = current_oil_try * 0.995 if current_oil_try else 0
            previous_sp500 = current_sp500 * 0.995 if current_sp500 else 0
            previous_nasdaq = current_nasdaq * 0.995 if current_nasdaq else 0
            previous_xu100 = current_xu100 * 0.995 if current_xu100 else 0
            previous_usd_date = previous_eur_date = previous_gold_date = "Tahmini"
            previous_silver_date = previous_oil_date = previous_sp500_date = previous_nasdaq_date = previous_xu100_date = "Tahmini"
        
        # Kripto geçmiş verileri Binance'dan (TL'ye çevir)
        print(f"{Fore.YELLOW}│ [5/6] Kripto geçmiş verileri çekiliyor...{Style.RESET_ALL}")
        previous_btc_try = btc_data['previous_usd'] * previous_usdtry if btc_data else 0
        previous_eth_try = eth_data['previous_usd'] * previous_usdtry if eth_data else 0
        btc_previous_date = btc_data['previous_date'] if btc_data else "Veri Yok"
        eth_previous_date = eth_data['previous_date'] if eth_data else "Veri Yok"
        
        print(f"{Fore.YELLOW}│ [6/6] Veriler işleniyor...{Style.RESET_ALL}")
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        print(f"{Fore.GREEN}└─ ✓ Tüm veriler başarıyla çekildi! ─┘{Style.RESET_ALL}")
        
        return {
            # Geleneksel varlıklar
            'current_usdtry': current_usdtry,
            'current_eurtry': current_eurtry,
            'current_gold_try': current_gold_try,
            'previous_usdtry': previous_usdtry,
            'previous_eurtry': previous_eurtry,
            'previous_gold_try': previous_gold_try,
            
            # Yeni varlıklar
            'current_silver_try': current_silver_try,
            'current_oil_try': current_oil_try,
            'current_btc_try': current_btc_try,
            'current_eth_try': current_eth_try,
            'current_sp500': current_sp500,
            'current_nasdaq': current_nasdaq,
            'current_xu100': current_xu100,
            
            'previous_silver_try': previous_silver_try,
            'previous_oil_try': previous_oil_try,
            'previous_btc_try': previous_btc_try,
            'previous_eth_try': previous_eth_try,
            'previous_sp500': previous_sp500,
            'previous_nasdaq': previous_nasdaq,
            'previous_xu100': previous_xu100,
            
            # Tarih bilgileri
            'previous_usd_date': previous_usd_date,
            'previous_eur_date': previous_eur_date,
            'previous_gold_date': previous_gold_date,
            'previous_silver_date': previous_silver_date if current_silver_try else "Veri Yok",
            'previous_oil_date': previous_oil_date if current_oil_try else "Veri Yok",
            'previous_btc_date': btc_previous_date,
            'previous_eth_date': eth_previous_date,
            'previous_sp500_date': previous_sp500_date if current_sp500 else "Veri Yok",
            'previous_nasdaq_date': previous_nasdaq_date if current_nasdaq else "Veri Yok",
            'previous_xu100_date': previous_xu100_date if current_xu100 else "Veri Yok",
            
            # Meta bilgiler
            'fetch_time': current_time,
            'data_source': 'Yahoo Finance + Binance'
        }
        
    except Exception as e:
        print(f"{Fore.RED}└─ ❌ Yahoo Finance'dan veri alınamadı: {e} ─┘{Style.RESET_ALL}")
        return None

def analyze_ppf_performance(current_amount, daily_ppf_rate, rates, days_back=1):
    """PPF performansını tüm varlıklarla karşılaştırır."""
    
    # İşlem maliyetleri
    PPF_TAX_RATE = 0.15  # %15 vergi kesintisi
    
    # TÜM ENSTRÜMANLAR İÇİN TAKVİM GÜNÜ hesabı
    daily_growth_factor = 1 + (daily_ppf_rate / 100)
    total_growth_factor = daily_growth_factor ** days_back  # TAKVİM günü bazında
    
    # X takvim günü önceki miktar (bileşik faiz ile geriye hesap)
    previous_amount = current_amount / total_growth_factor
    
    # PPF kazancı (brüt ve net)
    ppf_gain_gross = current_amount - previous_amount
    ppf_gain_net = ppf_gain_gross * (1 - PPF_TAX_RATE)
    ppf_total_performance_gross = ((current_amount / previous_amount) - 1) * 100
    ppf_total_performance_net = ((previous_amount + ppf_gain_net) / previous_amount - 1) * 100
    
    # USD işlemleri
    previous_usd_amount = previous_amount / rates['previous_usdtry']
    if_was_usd_today = previous_usd_amount * rates['current_usdtry']
    usd_gain = if_was_usd_today - previous_amount
    usd_performance = (usd_gain / previous_amount) * 100
    
    # EUR işlemleri
    previous_eur_amount = previous_amount / rates['previous_eurtry']
    if_was_eur_today = previous_eur_amount * rates['current_eurtry']
    eur_gain = if_was_eur_today - previous_amount
    eur_performance = (eur_gain / previous_amount) * 100
    
    # ALTIN işlemleri
    previous_gold_grams = previous_amount / rates['previous_gold_try']
    if_was_gold_today = previous_gold_grams * rates['current_gold_try']
    gold_gain = if_was_gold_today - previous_amount
    gold_performance = (gold_gain / previous_amount) * 100
    
    # GÜMÜŞ işlemleri
    if rates['current_silver_try'] > 0 and rates['previous_silver_try'] > 0:
        previous_silver_grams = previous_amount / rates['previous_silver_try']
        if_was_silver_today = previous_silver_grams * rates['current_silver_try']
        silver_gain = if_was_silver_today - previous_amount
        silver_performance = (silver_gain / previous_amount) * 100
    else:
        previous_silver_grams = if_was_silver_today = silver_gain = silver_performance = 0
    
    # PETROL işlemleri
    if rates['current_oil_try'] > 0 and rates['previous_oil_try'] > 0:
        previous_oil_barrels = previous_amount / rates['previous_oil_try']
        if_was_oil_today = previous_oil_barrels * rates['current_oil_try']
        oil_gain = if_was_oil_today - previous_amount
        oil_performance = (oil_gain / previous_amount) * 100
    else:
        previous_oil_barrels = if_was_oil_today = oil_gain = oil_performance = 0
    
    # BTC işlemleri
    if rates['current_btc_try'] > 0 and rates['previous_btc_try'] > 0:
        previous_btc_amount = previous_amount / rates['previous_btc_try']
        if_was_btc_today = previous_btc_amount * rates['current_btc_try']
        btc_gain = if_was_btc_today - previous_amount
        btc_performance = (btc_gain / previous_amount) * 100
    else:
        previous_btc_amount = if_was_btc_today = btc_gain = btc_performance = 0
    
    # ETH işlemleri
    if rates['current_eth_try'] > 0 and rates['previous_eth_try'] > 0:
        previous_eth_amount = previous_amount / rates['previous_eth_try']
        if_was_eth_today = previous_eth_amount * rates['current_eth_try']
        eth_gain = if_was_eth_today - previous_amount
        eth_performance = (eth_gain / previous_amount) * 100
    else:
        previous_eth_amount = if_was_eth_today = eth_gain = eth_performance = 0
    
    # S&P 500 işlemleri (TL bazında)
    if rates['current_sp500'] > 0 and rates['previous_sp500'] > 0:
        # S&P 500 endeks değerini TL'ye çevir
        current_sp500_try = rates['current_sp500'] * rates['current_usdtry']
        previous_sp500_try = rates['previous_sp500'] * rates['previous_usdtry']
        previous_sp500_shares = previous_amount / previous_sp500_try
        if_was_sp500_today = previous_sp500_shares * current_sp500_try
        sp500_gain = if_was_sp500_today - previous_amount
        sp500_performance = (sp500_gain / previous_amount) * 100
    else:
        previous_sp500_shares = if_was_sp500_today = sp500_gain = sp500_performance = 0
    
    # NASDAQ 100 işlemleri (TL bazında)
    if rates['current_nasdaq'] > 0 and rates['previous_nasdaq'] > 0:
        # NASDAQ 100 endeks değerini TL'ye çevir
        current_nasdaq_try = rates['current_nasdaq'] * rates['current_usdtry']
        previous_nasdaq_try = rates['previous_nasdaq'] * rates['previous_usdtry']
        previous_nasdaq_shares = previous_amount / previous_nasdaq_try
        if_was_nasdaq_today = previous_nasdaq_shares * current_nasdaq_try
        nasdaq_gain = if_was_nasdaq_today - previous_amount
        nasdaq_performance = (nasdaq_gain / previous_amount) * 100
    else:
        previous_nasdaq_shares = if_was_nasdaq_today = nasdaq_gain = nasdaq_performance = 0
    
    # XU100 işlemleri (TL bazında - çevrim yok)
    if rates['current_xu100'] > 0 and rates['previous_xu100'] > 0:
        previous_xu100_shares = previous_amount / rates['previous_xu100']
        if_was_xu100_today = previous_xu100_shares * rates['current_xu100']
        xu100_gain = if_was_xu100_today - previous_amount
        xu100_performance = (xu100_gain / previous_amount) * 100
    else:
        previous_xu100_shares = if_was_xu100_today = xu100_gain = xu100_performance = 0
    
    return {
        'previous_amount': previous_amount,
        'current_amount': current_amount,
        'ppf_gain_gross': ppf_gain_gross,
        'ppf_gain_net': ppf_gain_net,
        'ppf_performance_gross': ppf_total_performance_gross,
        'ppf_performance_net': ppf_total_performance_net,
        'daily_ppf_rate': daily_ppf_rate,
        'total_growth_factor': total_growth_factor,
        'days_back': days_back,
        
        # Geleneksel varlıklar
        'previous_usd_amount': previous_usd_amount,
        'usd_gain': usd_gain,
        'usd_performance': usd_performance,
        'if_was_usd_today': if_was_usd_today,
        
        'previous_eur_amount': previous_eur_amount,
        'eur_gain': eur_gain,
        'eur_performance': eur_performance,
        'if_was_eur_today': if_was_eur_today,
        
        'previous_gold_grams': previous_gold_grams,
        'gold_gain': gold_gain,
        'gold_performance': gold_performance,
        'if_was_gold_today': if_was_gold_today,
        
        # Yeni varlıklar
        'previous_silver_grams': previous_silver_grams,
        'silver_gain': silver_gain,
        'silver_performance': silver_performance,
        'if_was_silver_today': if_was_silver_today,
        
        'previous_oil_barrels': previous_oil_barrels,
        'oil_gain': oil_gain,
        'oil_performance': oil_performance,
        'if_was_oil_today': if_was_oil_today,
        
        'previous_btc_amount': previous_btc_amount,
        'btc_gain': btc_gain,
        'btc_performance': btc_performance,
        'if_was_btc_today': if_was_btc_today,
        
        'previous_eth_amount': previous_eth_amount,
        'eth_gain': eth_gain,
        'eth_performance': eth_performance,
        'if_was_eth_today': if_was_eth_today,
        
        'previous_sp500_shares': previous_sp500_shares,
        'sp500_gain': sp500_gain,
        'sp500_performance': sp500_performance,
        'if_was_sp500_today': if_was_sp500_today,
        
        'previous_nasdaq_shares': previous_nasdaq_shares,
        'nasdaq_gain': nasdaq_gain,
        'nasdaq_performance': nasdaq_performance,
        'if_was_nasdaq_today': if_was_nasdaq_today,
        
        'previous_xu100_shares': previous_xu100_shares,
        'xu100_gain': xu100_gain,
        'xu100_performance': xu100_performance,
        'if_was_xu100_today': if_was_xu100_today,
        
        'ppf_tax_amount': ppf_gain_gross * PPF_TAX_RATE,
        'analysis_mode': 'backward'
    }

def analyze_forward_performance(initial_amount, daily_ppf_rate, rates, days_back=1):
    """Geçmişten günümüze performans analizi yapar."""
    
    # İşlem maliyetleri
    PPF_TAX_RATE = 0.15  # %15 vergi kesintisi
    
    # TÜM ENSTRÜMANLAR İÇİN TAKVİM GÜNÜ hesabı
    daily_growth_factor = 1 + (daily_ppf_rate / 100)
    total_growth_factor = daily_growth_factor ** days_back  # TAKVİM günü bazında
    
    # PPF: Geçmişteki miktardan bugüne bileşik faiz ile büyüme
    ppf_current_amount = initial_amount * total_growth_factor
    ppf_gain_gross = ppf_current_amount - initial_amount
    ppf_gain_net = ppf_gain_gross * (1 - PPF_TAX_RATE)
    ppf_final_amount = initial_amount + ppf_gain_net
    ppf_performance_gross = ((ppf_current_amount / initial_amount) - 1) * 100
    ppf_performance_net = ((ppf_final_amount / initial_amount) - 1) * 100
    
    # USD: Geçmişte alıp bugün satma
    initial_usd_amount = initial_amount / rates['previous_usdtry']  # Geçmişte aldığımız USD
    usd_current_value = initial_usd_amount * rates['current_usdtry']  # Bugünkü değeri
    usd_gain = usd_current_value - initial_amount
    usd_performance = (usd_gain / initial_amount) * 100
    
    # EUR: Geçmişte alıp bugün satma
    initial_eur_amount = initial_amount / rates['previous_eurtry']  # Geçmişte aldığımız EUR
    eur_current_value = initial_eur_amount * rates['current_eurtry']  # Bugünkü değeri
    eur_gain = eur_current_value - initial_amount
    eur_performance = (eur_gain / initial_amount) * 100
    
    # ALTIN: Geçmişte alıp bugün satma
    initial_gold_grams = initial_amount / rates['previous_gold_try']  # Geçmişte aldığımız altın (gram)
    gold_current_value = initial_gold_grams * rates['current_gold_try']  # Bugünkü değeri
    gold_gain = gold_current_value - initial_amount
    gold_performance = (gold_gain / initial_amount) * 100
    
    # GÜMÜŞ: Geçmişte alıp bugün satma
    if rates['current_silver_try'] > 0 and rates['previous_silver_try'] > 0:
        initial_silver_grams = initial_amount / rates['previous_silver_try']
        silver_current_value = initial_silver_grams * rates['current_silver_try']
        silver_gain = silver_current_value - initial_amount
        silver_performance = (silver_gain / initial_amount) * 100
    else:
        initial_silver_grams = silver_current_value = silver_gain = silver_performance = 0
    
    # PETROL: Geçmişte alıp bugün satma
    if rates['current_oil_try'] > 0 and rates['previous_oil_try'] > 0:
        initial_oil_barrels = initial_amount / rates['previous_oil_try']
        oil_current_value = initial_oil_barrels * rates['current_oil_try']
        oil_gain = oil_current_value - initial_amount
        oil_performance = (oil_gain / initial_amount) * 100
    else:
        initial_oil_barrels = oil_current_value = oil_gain = oil_performance = 0
    
    # BTC: Geçmişte alıp bugün satma
    if rates['current_btc_try'] > 0 and rates['previous_btc_try'] > 0:
        initial_btc_amount = initial_amount / rates['previous_btc_try']
        btc_current_value = initial_btc_amount * rates['current_btc_try']
        btc_gain = btc_current_value - initial_amount
        btc_performance = (btc_gain / initial_amount) * 100
    else:
        initial_btc_amount = btc_current_value = btc_gain = btc_performance = 0
    
    # ETH: Geçmişte alıp bugün satma
    if rates['current_eth_try'] > 0 and rates['previous_eth_try'] > 0:
        initial_eth_amount = initial_amount / rates['previous_eth_try']
        eth_current_value = initial_eth_amount * rates['current_eth_try']
        eth_gain = eth_current_value - initial_amount
        eth_performance = (eth_gain / initial_amount) * 100
    else:
        initial_eth_amount = eth_current_value = eth_gain = eth_performance = 0
    
    # S&P 500: Geçmişte alıp bugün satma
    if rates['current_sp500'] > 0 and rates['previous_sp500'] > 0:
        # S&P 500 endeks değerini TL'ye çevir
        previous_sp500_try = rates['previous_sp500'] * rates['previous_usdtry']
        current_sp500_try = rates['current_sp500'] * rates['current_usdtry']
        initial_sp500_shares = initial_amount / previous_sp500_try
        sp500_current_value = initial_sp500_shares * current_sp500_try
        sp500_gain = sp500_current_value - initial_amount
        sp500_performance = (sp500_gain / initial_amount) * 100
    else:
        initial_sp500_shares = sp500_current_value = sp500_gain = sp500_performance = 0
    
    # NASDAQ 100: Geçmişte alıp bugün satma
    if rates['current_nasdaq'] > 0 and rates['previous_nasdaq'] > 0:
        # NASDAQ 100 endeks değerini TL'ye çevir
        previous_nasdaq_try = rates['previous_nasdaq'] * rates['previous_usdtry']
        current_nasdaq_try = rates['current_nasdaq'] * rates['current_usdtry']
        initial_nasdaq_shares = initial_amount / previous_nasdaq_try
        nasdaq_current_value = initial_nasdaq_shares * current_nasdaq_try
        nasdaq_gain = nasdaq_current_value - initial_amount
        nasdaq_performance = (nasdaq_gain / initial_amount) * 100
    else:
        initial_nasdaq_shares = nasdaq_current_value = nasdaq_gain = nasdaq_performance = 0
    
    # XU100: Geçmişte alıp bugün satma (TL bazında - çevrim yok)
    if rates['current_xu100'] > 0 and rates['previous_xu100'] > 0:
        initial_xu100_shares = initial_amount / rates['previous_xu100']
        xu100_current_value = initial_xu100_shares * rates['current_xu100']
        xu100_gain = xu100_current_value - initial_amount
        xu100_performance = (xu100_gain / initial_amount) * 100
    else:
        initial_xu100_shares = xu100_current_value = xu100_gain = xu100_performance = 0
    
    return {
        'initial_amount': initial_amount,
        'ppf_current_amount': ppf_current_amount,
        'ppf_final_amount': ppf_final_amount,
        'ppf_gain_gross': ppf_gain_gross,
        'ppf_gain_net': ppf_gain_net,
        'ppf_performance_gross': ppf_performance_gross,
        'ppf_performance_net': ppf_performance_net,
        'daily_ppf_rate': daily_ppf_rate,
        'total_growth_factor': total_growth_factor,
        'days_back': days_back,
        
        # Geleneksel varlıklar
        'initial_usd_amount': initial_usd_amount,
        'usd_current_value': usd_current_value,
        'usd_gain': usd_gain,
        'usd_performance': usd_performance,
        
        'initial_eur_amount': initial_eur_amount,
        'eur_current_value': eur_current_value,
        'eur_gain': eur_gain,
        'eur_performance': eur_performance,
        
        'initial_gold_grams': initial_gold_grams,
        'gold_current_value': gold_current_value,
        'gold_gain': gold_gain,
        'gold_performance': gold_performance,
        
        # Yeni varlıklar
        'initial_silver_grams': initial_silver_grams,
        'silver_current_value': silver_current_value,
        'silver_gain': silver_gain,
        'silver_performance': silver_performance,
        
        'initial_oil_barrels': initial_oil_barrels,
        'oil_current_value': oil_current_value,
        'oil_gain': oil_gain,
        'oil_performance': oil_performance,
        
        'initial_btc_amount': initial_btc_amount,
        'btc_current_value': btc_current_value,
        'btc_gain': btc_gain,
        'btc_performance': btc_performance,
        
        'initial_eth_amount': initial_eth_amount,
        'eth_current_value': eth_current_value,
        'eth_gain': eth_gain,
        'eth_performance': eth_performance,
        
        'initial_sp500_shares': initial_sp500_shares,
        'sp500_current_value': sp500_current_value,
        'sp500_gain': sp500_gain,
        'sp500_performance': sp500_performance,
        
        'initial_nasdaq_shares': initial_nasdaq_shares,
        'nasdaq_current_value': nasdaq_current_value,
        'nasdaq_gain': nasdaq_gain,
        'nasdaq_performance': nasdaq_performance,
        
        'initial_xu100_shares': initial_xu100_shares,
        'xu100_current_value': xu100_current_value,
        'xu100_gain': xu100_gain,
        'xu100_performance': xu100_performance,
        
        'ppf_tax_amount': ppf_gain_gross * PPF_TAX_RATE,
        'analysis_mode': 'forward'  # Mod belirteci
    }

def export_to_excel(results, rates, days_back, analysis_mode, inflation_impact=None):
    """Analiz sonuçlarını Excel dosyasına export eder."""
    if pd is None:
        print(f"{Fore.RED}Excel export için pandas ve openpyxl kütüphaneleri gerekli!")
        print("Yüklemek için: pip install pandas openpyxl")
        return None
    
    try:
        # Dosya adı oluştur
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        mode_name = "GecmistenGunumuze" if analysis_mode == 1 else "GunumuzdenGecmise"
        filename = f"PPF_Analiz_{mode_name}_{days_back}gun_{timestamp}.xlsx"
        
        # Excel writer oluştur
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            
            # 1. VARI FIYATLARI SHEET
            asset_data = []
            
            # Değişim hesapla
            def calc_change(current, previous):
                if previous > 0:
                    return ((current - previous) / previous) * 100
                return 0
            
            # Geleneksel varlıklar
            asset_data.append({
                'Kategori': 'Geleneksel',
                'Varlık': 'USD/TRY',
                'Güncel Fiyat': f"{rates['current_usdtry']:.4f} TL",
                'Geçmiş Fiyat': f"{rates['previous_usdtry']:.4f} TL",
                'Değişim %': f"{calc_change(rates['current_usdtry'], rates['previous_usdtry']):.2f}%",
                'Tarih': rates['previous_usd_date']
            })
            
            asset_data.append({
                'Kategori': 'Geleneksel',
                'Varlık': 'EUR/TRY',
                'Güncel Fiyat': f"{rates['current_eurtry']:.4f} TL",
                'Geçmiş Fiyat': f"{rates['previous_eurtry']:.4f} TL",
                'Değişim %': f"{calc_change(rates['current_eurtry'], rates['previous_eurtry']):.2f}%",
                'Tarih': rates['previous_eur_date']
            })
            
            asset_data.append({
                'Kategori': 'Geleneksel',
                'Varlık': 'ALTIN (gram)',
                'Güncel Fiyat': f"{rates['current_gold_try']:.2f} TL",
                'Geçmiş Fiyat': f"{rates['previous_gold_try']:.2f} TL",
                'Değişim %': f"{calc_change(rates['current_gold_try'], rates['previous_gold_try']):.2f}%",
                'Tarih': rates['previous_gold_date']
            })
            
            # Diğer varlıklar
            if rates['current_silver_try'] > 0:
                asset_data.append({
                    'Kategori': 'Emtia',
                    'Varlık': 'GÜMÜŞ (gram)',
                    'Güncel Fiyat': f"{rates['current_silver_try']:.2f} TL",
                    'Geçmiş Fiyat': f"{rates['previous_silver_try']:.2f} TL",
                    'Değişim %': f"{calc_change(rates['current_silver_try'], rates['previous_silver_try']):.2f}%",
                    'Tarih': rates['previous_silver_date']
                })
            
            if rates['current_oil_try'] > 0:
                asset_data.append({
                    'Kategori': 'Emtia',
                    'Varlık': 'PETROL (varil)',
                    'Güncel Fiyat': f"{rates['current_oil_try']:.2f} TL",
                    'Geçmiş Fiyat': f"{rates['previous_oil_try']:.2f} TL",
                    'Değişim %': f"{calc_change(rates['current_oil_try'], rates['previous_oil_try']):.2f}%",
                    'Tarih': rates['previous_oil_date']
                })
            
            if rates['current_btc_try'] > 0:
                asset_data.append({
                    'Kategori': 'Kripto',
                    'Varlık': 'BTC',
                    'Güncel Fiyat': f"{rates['current_btc_try']:,.2f} TL",
                    'Geçmiş Fiyat': f"{rates['previous_btc_try']:,.2f} TL",
                    'Değişim %': f"{calc_change(rates['current_btc_try'], rates['previous_btc_try']):.2f}%",
                    'Tarih': rates['previous_btc_date']
                })
            
            if rates['current_eth_try'] > 0:
                asset_data.append({
                    'Kategori': 'Kripto',
                    'Varlık': 'ETH',
                    'Güncel Fiyat': f"{rates['current_eth_try']:,.2f} TL",
                    'Geçmiş Fiyat': f"{rates['previous_eth_try']:,.2f} TL",
                    'Değişim %': f"{calc_change(rates['current_eth_try'], rates['previous_eth_try']):.2f}%",
                    'Tarih': rates['previous_eth_date']
                })
            
            if rates['current_sp500'] > 0:
                asset_data.append({
                    'Kategori': 'Endeks',
                    'Varlık': 'S&P 500',
                    'Güncel Fiyat': f"{rates['current_sp500']:,.2f} USD",
                    'Geçmiş Fiyat': f"{rates['previous_sp500']:,.2f} USD",
                    'Değişim %': f"{calc_change(rates['current_sp500'], rates['previous_sp500']):.2f}%",
                    'Tarih': rates['previous_sp500_date']
                })
            
            if rates['current_nasdaq'] > 0:
                asset_data.append({
                    'Kategori': 'Endeks',
                    'Varlık': 'NASDAQ 100',
                    'Güncel Fiyat': f"{rates['current_nasdaq']:,.2f} USD",
                    'Geçmiş Fiyat': f"{rates['previous_nasdaq']:,.2f} USD",
                    'Değişim %': f"{calc_change(rates['current_nasdaq'], rates['previous_nasdaq']):.2f}%",
                    'Tarih': rates['previous_nasdaq_date']
                })
            
            if rates['current_xu100'] > 0:
                asset_data.append({
                    'Kategori': 'Endeks',
                    'Varlık': 'XU100',
                    'Güncel Fiyat': f"{rates['current_xu100']:,.2f} TL",
                    'Geçmiş Fiyat': f"{rates['previous_xu100']:,.2f} TL",
                    'Değişim %': f"{calc_change(rates['current_xu100'], rates['previous_xu100']):.2f}%",
                    'Tarih': rates['previous_xu100_date']
                })
            
            asset_df = pd.DataFrame(asset_data)
            asset_df.to_excel(writer, sheet_name='Varlık Fiyatları', index=False)
            
            # 2. PERFORMANS ANALİZİ SHEET
            performance_data = []
            
            # PPF performansı
            if analysis_mode == 1:
                performance_data.append({
                    'Varlık': 'PPF',
                    'Başlangıç (TL)': f"{results['initial_amount']:,.2f}",
                    'Güncel Değer (TL)': f"{results['ppf_final_amount']:,.2f}",
                    'Brüt Kazanç (TL)': f"{results['ppf_gain_gross']:,.2f}",
                    'Net Kazanç (TL)': f"{results['ppf_gain_net']:,.2f}",
                    'Brüt Performans %': f"{results['ppf_performance_gross']:.2f}%",
                    'Net Performans %': f"{results['ppf_performance_net']:.2f}%",
                    'Vergi (TL)': f"{results['ppf_tax_amount']:,.2f}"
                })
                
                # Diğer varlıklar
                assets = [
                    ('USD', results['usd_performance'], results['usd_current_value'], results['usd_gain']),
                    ('EUR', results['eur_performance'], results['eur_current_value'], results['eur_gain']),
                    ('ALTIN', results['gold_performance'], results['gold_current_value'], results['gold_gain'])
                ]
                
                # Varsa diğer varlıkları ekle
                if 'silver_performance' in results and rates['current_silver_try'] > 0:
                    assets.append(('GÜMÜŞ', results['silver_performance'], results['silver_current_value'], results['silver_gain']))
                if 'oil_performance' in results and rates['current_oil_try'] > 0:
                    assets.append(('PETROL', results['oil_performance'], results['oil_current_value'], results['oil_gain']))
                if 'btc_performance' in results and rates['current_btc_try'] > 0:
                    assets.append(('BTC', results['btc_performance'], results['btc_current_value'], results['btc_gain']))
                if 'eth_performance' in results and rates['current_eth_try'] > 0:
                    assets.append(('ETH', results['eth_performance'], results['eth_current_value'], results['eth_gain']))
                if 'sp500_performance' in results and rates['current_sp500'] > 0:
                    assets.append(('S&P500', results['sp500_performance'], results['sp500_current_value'], results['sp500_gain']))
                if 'nasdaq_performance' in results and rates['current_nasdaq'] > 0:
                    assets.append(('NASDAQ', results['nasdaq_performance'], results['nasdaq_current_value'], results['nasdaq_gain']))
                if 'xu100_performance' in results and rates['current_xu100'] > 0:
                    assets.append(('XU100', results['xu100_performance'], results['xu100_current_value'], results['xu100_gain']))
                
            else:  # Günümüzden geçmişe
                performance_data.append({
                    'Varlık': 'PPF',
                    'Başlangıç (TL)': f"{results['previous_amount']:,.2f}",
                    'Güncel Değer (TL)': f"{results['current_amount']:,.2f}",
                    'Brüt Kazanç (TL)': f"{results['ppf_gain_gross']:,.2f}",
                    'Net Kazanç (TL)': f"{results['ppf_gain_net']:,.2f}",
                    'Brüt Performans %': f"{results['ppf_performance_gross']:.2f}%",
                    'Net Performans %': f"{results['ppf_performance_net']:.2f}%",
                    'Vergi (TL)': f"{results['ppf_tax_amount']:,.2f}"
                })
                
                # Diğer varlıklar
                assets = [
                    ('USD', results['usd_performance'], results['if_was_usd_today'], results['usd_gain']),
                    ('EUR', results['eur_performance'], results['if_was_eur_today'], results['eur_gain']),
                    ('ALTIN', results['gold_performance'], results['if_was_gold_today'], results['gold_gain'])
                ]
                
                # Varsa diğer varlıkları ekle
                if 'silver_performance' in results and rates['current_silver_try'] > 0:
                    assets.append(('GÜMÜŞ', results['silver_performance'], results['if_was_silver_today'], results['silver_gain']))
                if 'oil_performance' in results and rates['current_oil_try'] > 0:
                    assets.append(('PETROL', results['oil_performance'], results['if_was_oil_today'], results['oil_gain']))
                if 'btc_performance' in results and rates['current_btc_try'] > 0:
                    assets.append(('BTC', results['btc_performance'], results['if_was_btc_today'], results['btc_gain']))
                if 'eth_performance' in results and rates['current_eth_try'] > 0:
                    assets.append(('ETH', results['eth_performance'], results['if_was_eth_today'], results['eth_gain']))
                if 'sp500_performance' in results and rates['current_sp500'] > 0:
                    assets.append(('S&P500', results['sp500_performance'], results['if_was_sp500_today'], results['sp500_gain']))
                if 'nasdaq_performance' in results and rates['current_nasdaq'] > 0:
                    assets.append(('NASDAQ', results['nasdaq_performance'], results['if_was_nasdaq_today'], results['nasdaq_gain']))
                if 'xu100_performance' in results and rates['current_xu100'] > 0:
                    assets.append(('XU100', results['xu100_performance'], results['if_was_xu100_today'], results['xu100_gain']))
            
            for name, perf, current_val, gain in assets:
                initial_amount = results.get('initial_amount', results.get('previous_amount', 0))
                performance_data.append({
                    'Varlık': name,
                    'Başlangıç (TL)': f"{initial_amount:,.2f}",
                    'Güncel Değer (TL)': f"{current_val:,.2f}",
                    'Brüt Kazanç (TL)': f"{gain:,.2f}",
                    'Net Kazanç (TL)': f"{gain:,.2f}",  # Diğer varlıklarda vergi yok
                    'Brüt Performans %': f"{perf:.2f}%",
                    'Net Performans %': f"{perf:.2f}%",
                    'Vergi (TL)': "0,00"
                })
            
            performance_df = pd.DataFrame(performance_data)
            performance_df.to_excel(writer, sheet_name='Performans Analizi', index=False)
            
            # 3. SIRALAMA SHEET
            performances = [(row['Varlık'], float(row['Net Performans %'].replace('%', ''))) 
                          for row in performance_data]
            performances.sort(key=lambda x: x[1], reverse=True)
            
            ranking_data = []
            for i, (name, perf) in enumerate(performances, 1):
                ranking_data.append({
                    'Sıra': i,
                    'Varlık': name,
                    'Net Performans %': f"{perf:.2f}%",
                    'PPF ile Fark %': f"{perf - performances[next(j for j, (n, p) in enumerate(performances) if n == 'PPF')][1]:.2f}%"
                })
            
            ranking_df = pd.DataFrame(ranking_data)
            ranking_df.to_excel(writer, sheet_name='Performans Sıralaması', index=False)
            
            # 4. ENFLASYON ANALİZİ SHEET (varsa)
            if inflation_impact:
                inflation_data = [{
                    'Parametre': 'Günlük Ortalama Enflasyon %',
                    'Değer': f"{inflation_impact['daily_inflation_rate']:.4f}%"
                }, {
                    'Parametre': f'{days_back} Günlük Toplam Enflasyon %',
                    'Değer': f"{inflation_impact['total_inflation_percent']:.2f}%"
                }, {
                    'Parametre': 'Enflasyon Kaybı (TL)',
                    'Değer': f"{inflation_impact['inflation_loss']:,.0f} TL"
                }, {
                    'Parametre': 'Gerçek Değer Çarpanı',
                    'Değer': f"{inflation_impact['real_value_factor']:.4f}"
                }, {
                    'Parametre': 'Veri Kaynağı',
                    'Değer': inflation_impact['data_source']
                }]
                
                inflation_df = pd.DataFrame(inflation_data)
                inflation_df.to_excel(writer, sheet_name='Enflasyon Analizi', index=False)
                
                # ENAG aylık veriler (varsa)
                if 'monthly_inflations' in inflation_impact:
                    monthly_data = []
                    for month_key, rate in inflation_impact['monthly_inflations']:
                        year, month = month_key.split('-')
                        month_names = {
                            '01': 'Ocak', '02': 'Şubat', '03': 'Mart', '04': 'Nisan',
                            '05': 'Mayıs', '06': 'Haziran', '07': 'Temmuz', '08': 'Ağustos',
                            '09': 'Eylül', '10': 'Ekim', '11': 'Kasım', '12': 'Aralık'
                        }
                        monthly_data.append({
                            'Yıl': year,
                            'Ay': month_names.get(month, month),
                            'Aylık Enflasyon %': f"{rate:.2f}%"
                        })
                    
                    monthly_df = pd.DataFrame(monthly_data)
                    monthly_df.to_excel(writer, sheet_name='ENAG Aylık Enflasyon', index=False)
            
            # 5. ANALİZ BİLGİLERİ SHEET
            info_data = [{
                'Parametre': 'Analiz Modu',
                'Değer': 'Geçmişten Günümüze' if analysis_mode == 1 else 'Günümüzden Geçmişe'
            }, {
                'Parametre': 'Analiz Süresi (Gün)',
                'Değer': str(days_back)
            }, {
                'Parametre': 'Günlük PPF Oranı %',
                'Değer': f"{results['daily_ppf_rate']:.4f}%"
            }, {
                'Parametre': 'Toplam PPF Artışı %',
                'Değer': f"{((results['total_growth_factor'] - 1) * 100):.3f}%"
            }, {
                'Parametre': 'PPF Vergi Oranı %',
                'Değer': "15%"
            }, {
                'Parametre': 'Veri Çekilme Tarihi',
                'Değer': rates['fetch_time']
            }, {
                'Parametre': 'Veri Kaynağı',
                'Değer': rates['data_source']
            }]
            
            info_df = pd.DataFrame(info_data)
            info_df.to_excel(writer, sheet_name='Analiz Bilgileri', index=False)
        
        print(f"\n{Fore.GREEN}✅ Excel dosyası başarıyla oluşturuldu: {filename}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}📊 İçindekiler:{Style.RESET_ALL}")
        print(f"  • Varlık Fiyatları")
        print(f"  • Performans Analizi") 
        print(f"  • Performans Sıralaması")
        if inflation_impact:
            print(f"  • Enflasyon Analizi")
            if 'monthly_inflations' in inflation_impact:
                print(f"  • ENAG Aylık Enflasyon")
        print(f"  • Analiz Bilgileri")
        
        return filename
        
    except Exception as e:
        print(f"{Fore.RED}❌ Excel export hatası: {e}{Style.RESET_ALL}")
        return None

def create_performance_charts(results, rates, days_back, analysis_mode, inflation_impact=None):
    """Performans analizi grafiklerini oluşturur ve gösterir."""
    if plt is None:
        print(f"{Fore.RED}Grafik gösterimi için matplotlib kütüphanesi gerekli!")
        print("Yüklemek için: pip install matplotlib")
        return
    
    try:
        # Performans verilerini topla
        performances = []
        assets = []
        colors = []
        
        # PPF performansı
        ppf_perf = results['ppf_performance_net']
        performances.append(ppf_perf)
        assets.append('PPF')
        colors.append('#2E8B57' if ppf_perf > 0 else '#DC143C')  # Yeşil/Kırmızı
        
        # Diğer varlıklar
        asset_data = [
            ('USD', results['usd_performance'], '#1E90FF'),
            ('EUR', results['eur_performance'], '#4169E1'),
            ('ALTIN', results['gold_performance'], '#FFD700')
        ]
        
        # Varsa diğer varlıkları ekle
        if 'silver_performance' in results and rates['current_silver_try'] > 0:
            asset_data.append(('GÜMÜŞ', results['silver_performance'], '#C0C0C0'))
        if 'oil_performance' in results and rates['current_oil_try'] > 0:
            asset_data.append(('PETROL', results['oil_performance'], '#000000'))
        if 'btc_performance' in results and rates['current_btc_try'] > 0:
            asset_data.append(('BTC', results['btc_performance'], '#F7931A'))
        if 'eth_performance' in results and rates['current_eth_try'] > 0:
            asset_data.append(('ETH', results['eth_performance'], '#627EEA'))
        if 'sp500_performance' in results and rates['current_sp500'] > 0:
            asset_data.append(('S&P500', results['sp500_performance'], '#800080'))
        if 'nasdaq_performance' in results and rates['current_nasdaq'] > 0:
            asset_data.append(('NASDAQ', results['nasdaq_performance'], '#FF1493'))
        if 'xu100_performance' in results and rates['current_xu100'] > 0:
            asset_data.append(('XU100', results['xu100_performance'], '#E74C3C'))
        
        for name, perf, color in asset_data:
            performances.append(perf)
            assets.append(name)
            colors.append(color if perf > 0 else '#DC143C')
        
        # 2x2 subplot layout
        fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle(f'PPF Performans Analizi - {days_back} Gün {"(Geçmişten Günümüze)" if analysis_mode == 1 else "(Günümüzden Geçmişe)"}', 
                     fontsize=16, fontweight='bold')
        
        # 1. PERFORMANS KARŞILAŞTIRMA BAR GRAFİĞİ
        bars = ax1.bar(assets, performances, color=colors, alpha=0.8, edgecolor='black', linewidth=0.5)
        ax1.set_title('Varlık Performans Karşılaştırması (%)', fontweight='bold')
        ax1.set_ylabel('Performans (%)')
        ax1.axhline(y=0, color='black', linestyle='-', alpha=0.3)
        ax1.grid(True, alpha=0.3)
        
        # Bar değerlerini göster
        for bar, perf in zip(bars, performances):
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height + (0.5 if height > 0 else -1.5),
                    f'{perf:.1f}%', ha='center', va='bottom' if height > 0 else 'top', fontweight='bold')
        
        # X etiketlerini döndür
        ax1.tick_params(axis='x', rotation=45)
        
        # 2. PPF vs DİĞERLERİ FARK GRAFİĞİ
        differences = [perf - ppf_perf for perf in performances[1:]]  # PPF hariç
        diff_colors = ['#2E8B57' if diff > 0 else '#DC143C' for diff in differences]
        
        bars2 = ax2.bar(assets[1:], differences, color=diff_colors, alpha=0.8, edgecolor='black', linewidth=0.5)
        ax2.set_title('PPF ile Performans Farkı (%)', fontweight='bold')
        ax2.set_ylabel('Fark (%)')
        ax2.axhline(y=0, color='black', linestyle='-', alpha=0.8, linewidth=2)
        ax2.grid(True, alpha=0.3)
        
        # Bar değerlerini göster
        for bar, diff in zip(bars2, differences):
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height + (0.3 if height > 0 else -0.8),
                    f'{diff:+.1f}%', ha='center', va='bottom' if height > 0 else 'top', fontweight='bold')
        
        ax2.tick_params(axis='x', rotation=45)
        
        # 3. VARLIK FİYAT DEĞİŞİMLERİ
        price_changes = []
        price_assets = []
        
        def calc_change(current, previous):
            if previous > 0:
                return ((current - previous) / previous) * 100
            return 0
        
        price_data = [
            ('USD/TRY', calc_change(rates['current_usdtry'], rates['previous_usdtry'])),
            ('EUR/TRY', calc_change(rates['current_eurtry'], rates['previous_eurtry'])),
            ('ALTIN', calc_change(rates['current_gold_try'], rates['previous_gold_try']))
        ]
        
        # Varsa diğer varlıkları ekle
        if rates['current_silver_try'] > 0:
            price_data.append(('GÜMÜŞ', calc_change(rates['current_silver_try'], rates['previous_silver_try'])))
        if rates['current_oil_try'] > 0:
            price_data.append(('PETROL', calc_change(rates['current_oil_try'], rates['previous_oil_try'])))
        if rates['current_btc_try'] > 0:
            price_data.append(('BTC', calc_change(rates['current_btc_try'], rates['previous_btc_try'])))
        if rates['current_eth_try'] > 0:
            price_data.append(('ETH', calc_change(rates['current_eth_try'], rates['previous_eth_try'])))
        if rates['current_sp500'] > 0:
            price_data.append(('S&P500', calc_change(rates['current_sp500'], rates['previous_sp500'])))
        if rates['current_nasdaq'] > 0:
            price_data.append(('NASDAQ', calc_change(rates['current_nasdaq'], rates['previous_nasdaq'])))
        if rates['current_xu100'] > 0:
            price_data.append(('XU100', calc_change(rates['current_xu100'], rates['previous_xu100'])))
        
        price_assets = [item[0] for item in price_data]
        price_changes = [item[1] for item in price_data]
        price_colors = ['#2E8B57' if change > 0 else '#DC143C' for change in price_changes]
        
        bars3 = ax3.bar(price_assets, price_changes, color=price_colors, alpha=0.8, edgecolor='black', linewidth=0.5)
        ax3.set_title('Varlık Fiyat Değişimleri (%)', fontweight='bold')
        ax3.set_ylabel('Fiyat Değişimi (%)')
        ax3.axhline(y=0, color='black', linestyle='-', alpha=0.3)
        ax3.grid(True, alpha=0.3)
        
        # Bar değerlerini göster
        for bar, change in zip(bars3, price_changes):
            height = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width()/2., height + (0.1 if height > 0 else -0.3),
                    f'{change:+.1f}%', ha='center', va='bottom' if height > 0 else 'top', fontweight='bold')
        
        ax3.tick_params(axis='x', rotation=45)
        
        # 4. SIRALAMALI PERFORMANS GRAFİĞİ
        # Performansları sırala
        sorted_data = sorted(zip(assets, performances), key=lambda x: x[1], reverse=True)
        sorted_assets = [item[0] for item in sorted_data]
        sorted_perfs = [item[1] for item in sorted_data]
        sorted_colors = ['#FFD700' if i == 0 else '#C0C0C0' if i == 1 else '#CD7F32' if i == 2 else '#4682B4' 
                        for i in range(len(sorted_assets))]
        
        # Yatay bar grafiği
        bars4 = ax4.barh(sorted_assets, sorted_perfs, color=sorted_colors, alpha=0.8, edgecolor='black', linewidth=0.5)
        ax4.set_title('Performans Sıralaması', fontweight='bold')
        ax4.set_xlabel('Performans (%)')
        ax4.axvline(x=0, color='black', linestyle='-', alpha=0.3)
        ax4.grid(True, alpha=0.3)
        
        # Bar değerlerini göster
        for bar, perf in zip(bars4, sorted_perfs):
            width = bar.get_width()
            ax4.text(width + (1 if width > 0 else -1), bar.get_y() + bar.get_height()/2.,
                    f'{perf:.1f}%', ha='left' if width > 0 else 'right', va='center', fontweight='bold')
        
        # PPF'yi vurgula
        ppf_index = sorted_assets.index('PPF')
        bars4[ppf_index].set_edgecolor('red')
        bars4[ppf_index].set_linewidth(3)
        
        # Layout ayarlamaları
        plt.tight_layout()
        
        # Renk açıklaması
        legend_elements = [
            mpatches.Patch(color='#FFD700', label='1. Sıra'),
            mpatches.Patch(color='#C0C0C0', label='2. Sıra'),
            mpatches.Patch(color='#CD7F32', label='3. Sıra'),
            mpatches.Patch(color='red', alpha=0.3, label='PPF (Kalın Çerçeve)')
        ]
        fig.legend(handles=legend_elements, loc='lower center', bbox_to_anchor=(0.5, -0.02), ncol=4)
        
        print(f"\n{Fore.GREEN}📊 Grafikler gösteriliyor...{Style.RESET_ALL}")
        plt.show()
        
        # Enflasyon grafiği (varsa)
        if inflation_impact and 'monthly_inflations' in inflation_impact:
            create_inflation_chart(inflation_impact, days_back)
        
    except Exception as e:
        print(f"{Fore.RED}❌ Grafik oluşturma hatası: {e}{Style.RESET_ALL}")

def create_inflation_chart(inflation_impact, days_back):
    """ENAG enflasyon verilerini grafik olarak gösterir."""
    if plt is None:
        return
    
    try:
        monthly_data = inflation_impact['monthly_inflations']
        
        if len(monthly_data) > 1:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
            fig.suptitle(f'ENAG Enflasyon Analizi - {days_back} Gün', fontsize=14, fontweight='bold')
            
            # 1. AYLIK ENFLASYON TRENDİ
            months = []
            rates = []
            colors = []
            
            for month_key, rate in monthly_data:
                year, month = month_key.split('-')
                month_names = {
                    '01': 'Oca', '02': 'Şub', '03': 'Mar', '04': 'Nis',
                    '05': 'May', '06': 'Haz', '07': 'Tem', '08': 'Ağu',
                    '09': 'Eyl', '10': 'Eki', '11': 'Kas', '12': 'Ara'
                }
                months.append(f"{month_names.get(month, month)}\n{year}")
                rates.append(rate)
                colors.append('#DC143C' if rate > 8 else '#FF8C00' if rate > 5 else '#2E8B57')
            
            bars = ax1.bar(months, rates, color=colors, alpha=0.8, edgecolor='black', linewidth=0.5)
            ax1.set_title('Aylık Enflasyon Oranları (%)', fontweight='bold')
            ax1.set_ylabel('Aylık Enflasyon (%)')
            ax1.grid(True, alpha=0.3)
            
            # Ortalama çizgisi
            avg_rate = sum(rates) / len(rates)
            ax1.axhline(y=avg_rate, color='blue', linestyle='--', alpha=0.7, 
                       label=f'Ortalama: {avg_rate:.1f}%')
            ax1.legend()
            
            # Bar değerlerini göster
            for bar, rate in zip(bars, rates):
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height + 0.1,
                        f'{rate:.1f}%', ha='center', va='bottom', fontsize=9, fontweight='bold')
            
            ax1.tick_params(axis='x', rotation=45)
            
            # 2. KÜMÜLATIF ENFLASYON ETKİSİ
            cumulative_factor = 1.0
            cumulative_factors = [1.0]
            
            for rate in rates:
                cumulative_factor *= (1 + rate/100)
                cumulative_factors.append(cumulative_factor)
            
            months_extended = ['Başlangıç'] + months
            cumulative_percentages = [(factor - 1) * 100 for factor in cumulative_factors]
            
            ax2.plot(months_extended, cumulative_percentages, marker='o', linewidth=2, 
                    markersize=6, color='#E74C3C', markerfacecolor='white', markeredgecolor='#E74C3C')
            ax2.fill_between(months_extended, cumulative_percentages, alpha=0.3, color='#E74C3C')
            ax2.set_title('Kümülatif Enflasyon Etkisi (%)', fontweight='bold')
            ax2.set_ylabel('Kümülatif Enflasyon (%)')
            ax2.grid(True, alpha=0.3)
            
            # Değerleri göster
            for i, (month, perc) in enumerate(zip(months_extended, cumulative_percentages)):
                if i % 2 == 0:  # Her iki ayda bir göster
                    ax2.text(i, perc + 1, f'{perc:.1f}%', ha='center', va='bottom', 
                            fontsize=9, fontweight='bold')
            
            ax2.tick_params(axis='x', rotation=45)
            
            # Renk açıklaması
            legend_elements = [
                mpatches.Patch(color='#2E8B57', label='Düşük (≤5%)'),
                mpatches.Patch(color='#FF8C00', label='Orta (5-8%)'),
                mpatches.Patch(color='#DC143C', label='Yüksek (>8%)')
            ]
            fig.legend(handles=legend_elements, loc='lower center', bbox_to_anchor=(0.5, -0.1), ncol=3)
            
            plt.tight_layout()
            plt.show()
            
    except Exception as e:
        print(f"{Fore.RED}❌ Enflasyon grafiği hatası: {e}{Style.RESET_ALL}")

def display_results(results, rates, days_back, analysis_mode, inflation_impact=None):
    """Kapsamlı sonuçları görüntüler."""
    
    # Değişim oranlarını hesapla
    def calc_change(current, previous):
        if previous > 0:
            return ((current - previous) / previous) * 100
        return 0
    
    usd_rate_change = calc_change(rates['current_usdtry'], rates['previous_usdtry'])
    eur_rate_change = calc_change(rates['current_eurtry'], rates['previous_eurtry'])
    gold_rate_change = calc_change(rates['current_gold_try'], rates['previous_gold_try'])
    silver_rate_change = calc_change(rates['current_silver_try'], rates['previous_silver_try'])
    oil_rate_change = calc_change(rates['current_oil_try'], rates['previous_oil_try'])
    btc_rate_change = calc_change(rates['current_btc_try'], rates['previous_btc_try'])
    eth_rate_change = calc_change(rates['current_eth_try'], rates['previous_eth_try'])
    
    # Endeksler için değişim hesapla
    sp500_change = calc_change(rates['current_sp500'], rates['previous_sp500']) if rates['current_sp500'] > 0 else 0
    nasdaq_change = calc_change(rates['current_nasdaq'], rates['previous_nasdaq']) if rates['current_nasdaq'] > 0 else 0
    xu100_change = calc_change(rates['current_xu100'], rates['previous_xu100']) if rates['current_xu100'] > 0 else 0
    
    # Veri kaynağı bilgileri
    print("\n" + "="*70)
    print(f"{Fore.CYAN}{Style.BRIGHT}VERİ KAYNAĞI BİLGİLERİ{Style.RESET_ALL}")
    print("="*70)
    print(f"Kaynak:        {Fore.WHITE}{rates['data_source']}")
    print(f"Veri Tarihi:   {Fore.WHITE}Gerçek geçmiş veriler")
    print(f"Çekilme Saati: {Fore.WHITE}{rates['fetch_time']}")
    
    # Kapsamlı kur bilgileri
    print("\n" + "="*70)
    print(f"{Fore.CYAN}{Style.BRIGHT}VARLIK FİYATLARI ({days_back} TAKVİM GÜNÜ KARŞILAŞTIRMA){Style.RESET_ALL}")
    print("="*70)
    
    # Geleneksel varlıklar
    print(f"{Fore.YELLOW}💰 GELENEKSEl VARLIKLAR:{Style.RESET_ALL}")
    print(f"  USD/TRY: {Fore.WHITE}{rates['current_usdtry']:.4f} TL {Fore.YELLOW}({usd_rate_change:+.2f}%){Style.RESET_ALL}")
    print(f"  EUR/TRY: {Fore.WHITE}{rates['current_eurtry']:.4f} TL {Fore.YELLOW}({eur_rate_change:+.2f}%){Style.RESET_ALL}")
    print(f"  ALTIN:   {Fore.WHITE}{rates['current_gold_try']:.2f} TL/gram {Fore.YELLOW}({gold_rate_change:+.2f}%){Style.RESET_ALL}")
    if rates['current_silver_try'] > 0:
        print(f"  GÜMÜŞ:   {Fore.WHITE}{rates['current_silver_try']:.2f} TL/gram {Fore.YELLOW}({silver_rate_change:+.2f}%){Style.RESET_ALL}")
    
    # Emtialar
    print(f"\n{Fore.YELLOW}🛢️ EMTİALAR:{Style.RESET_ALL}")
    if rates['current_oil_try'] > 0:
        print(f"  PETROL:  {Fore.WHITE}{rates['current_oil_try']:.2f} TL/varil {Fore.YELLOW}({oil_rate_change:+.2f}%){Style.RESET_ALL}")
    
    # Kripto paralar
    print(f"\n{Fore.YELLOW}₿ KRİPTO PARALAR:{Style.RESET_ALL}")
    if rates['current_btc_try'] > 0:
        print(f"  BTC:     {Fore.WHITE}{rates['current_btc_try']:,.2f} TL {Fore.YELLOW}({btc_rate_change:+.2f}%){Style.RESET_ALL}")
    if rates['current_eth_try'] > 0:
        print(f"  ETH:     {Fore.WHITE}{rates['current_eth_try']:,.2f} TL {Fore.YELLOW}({eth_rate_change:+.2f}%){Style.RESET_ALL}")
    
    # Endeksler
    print(f"\n{Fore.YELLOW}📈 ENDEKSLER:{Style.RESET_ALL}")
    if rates['current_sp500'] > 0:
        print(f"  S&P 500: {Fore.WHITE}{rates['current_sp500']:,.2f} USD {Fore.YELLOW}({sp500_change:+.2f}%){Style.RESET_ALL}")
    if rates['current_nasdaq'] > 0:
        print(f"  NASDAQ:  {Fore.WHITE}{rates['current_nasdaq']:,.2f} USD {Fore.YELLOW}({nasdaq_change:+.2f}%){Style.RESET_ALL}")
    if rates['current_xu100'] > 0:
        print(f"  XU100:   {Fore.WHITE}{rates['current_xu100']:,.2f} TL {Fore.YELLOW}({xu100_change:+.2f}%){Style.RESET_ALL}")
    
    # Performans analizi - moda göre
    print("\n" + "="*70)
    if analysis_mode == 1:
        print(f"{Fore.CYAN}{Style.BRIGHT}GEÇMIŞTEN GÜNÜMÜZE PERFORMANS ANALİZİ ({days_back} TAKVİM GÜNÜ){Style.RESET_ALL}")
        print("="*70)
        print(f"{Fore.YELLOW}Mod: {days_back} gün önceki paranızla bugüne kadar ne kazandınız?{Style.RESET_ALL}")
        print(f"Başlangıç miktarı: {Fore.WHITE}{results['initial_amount']:,.2f} TL{Style.RESET_ALL}")
        print()
        
        # Performans listesi
        performances = []
        
        # PPF
        ppf_color = Fore.GREEN if results['ppf_performance_net'] > 0 else Fore.RED
        print(f"💰 {ppf_color}PPF:      {results['initial_amount']:,.2f} TL → {results['ppf_final_amount']:,.2f} TL")
        print(f"   Net Kazanç: {ppf_color}{results['ppf_gain_net']:+,.2f} TL ({results['ppf_performance_net']:+.2f}%) [%15 vergi düşülmüş]{Style.RESET_ALL}")
        performances.append(("PPF", results['ppf_performance_net']))
        print()
        
        # Geleneksel varlıklar
        assets = [
            ("USD", "💵", results['usd_performance'], results['usd_current_value'], results['usd_gain']),
            ("EUR", "💶", results['eur_performance'], results['eur_current_value'], results['eur_gain']),
            ("ALTIN", "🥇", results['gold_performance'], results['gold_current_value'], results['gold_gain'])
        ]
        
        # Yeni varlıkları ekle (varsa)
        if 'silver_performance' in results and rates['current_silver_try'] > 0:
            assets.append(("GÜMÜŞ", "🥈", results['silver_performance'], results['silver_current_value'], results['silver_gain']))
        if 'oil_performance' in results and rates['current_oil_try'] > 0:
            assets.append(("PETROL", "🛢️", results['oil_performance'], results['oil_current_value'], results['oil_gain']))
        if 'btc_performance' in results and rates['current_btc_try'] > 0:
            assets.append(("BTC", "₿", results['btc_performance'], results['btc_current_value'], results['btc_gain']))
        if 'eth_performance' in results and rates['current_eth_try'] > 0:
            assets.append(("ETH", "Ξ", results['eth_performance'], results['eth_current_value'], results['eth_gain']))
        if 'sp500_performance' in results and rates['current_sp500'] > 0:
            assets.append(("S&P500", "📊", results['sp500_performance'], results['sp500_current_value'], results['sp500_gain']))
        if 'nasdaq_performance' in results and rates['current_nasdaq'] > 0:
            assets.append(("NASDAQ", "📈", results['nasdaq_performance'], results['nasdaq_current_value'], results['nasdaq_gain']))
        if 'xu100_performance' in results and rates['current_xu100'] > 0:
            assets.append(("XU100", "🇹🇷", results['xu100_performance'], results['xu100_current_value'], results['xu100_gain']))
        
        for name, emoji, perf, current_val, gain in assets:
            color = Fore.GREEN if perf > 0 else Fore.RED
            print(f"{emoji} {color}{name}:{'':>6} {results['initial_amount']:,.2f} TL → {current_val:,.2f} TL")
            print(f"   Net Kazanç: {color}{gain:+,.2f} TL ({perf:+.2f}%){Style.RESET_ALL}")
            performances.append((name, perf))
            print()
            
    else:  # Günümüzden geçmişe
        print(f"{Fore.CYAN}{Style.BRIGHT}GÜNÜMÜZDEN GEÇMİŞE PERFORMANS ANALİZİ ({days_back} TAKVİM GÜNÜ){Style.RESET_ALL}")
        print("="*70)
        print(f"{Fore.YELLOW}Mod: Şimdiki paranızla geçmişte farklı yatırımlar yapsaydınız?{Style.RESET_ALL}")
        print(f"Geçmiş miktar: {Fore.WHITE}{results['previous_amount']:,.2f} TL{Style.RESET_ALL}")
        print(f"Bugünkü miktar: {Fore.GREEN}{results['current_amount']:,.2f} TL{Style.RESET_ALL}")
        print()
        
        # Performans listesi
        performances = []
        
        # PPF
        ppf_color = Fore.GREEN if results['ppf_performance_net'] > 0 else Fore.RED
        print(f"💰 {ppf_color}PPF:      {results['previous_amount']:,.2f} TL → {results['current_amount']:,.2f} TL")
        print(f"   Net Kazanç: {ppf_color}{results['ppf_gain_net']:+,.2f} TL ({results['ppf_performance_net']:+.2f}%) [%15 vergi düşülmüş]{Style.RESET_ALL}")
        performances.append(("PPF", results['ppf_performance_net']))
        print()
        
        # Diğer varlıklar
        assets = [
            ("USD", "💵", results['usd_performance'], results['if_was_usd_today'], results['usd_gain']),
            ("EUR", "💶", results['eur_performance'], results['if_was_eur_today'], results['eur_gain']),
            ("ALTIN", "🥇", results['gold_performance'], results['if_was_gold_today'], results['gold_gain'])
        ]
        
        # Yeni varlıkları ekle (varsa)
        if 'silver_performance' in results and rates['current_silver_try'] > 0:
            assets.append(("GÜMÜŞ", "🥈", results['silver_performance'], results['if_was_silver_today'], results['silver_gain']))
        if 'oil_performance' in results and rates['current_oil_try'] > 0:
            assets.append(("PETROL", "🛢️", results['oil_performance'], results['if_was_oil_today'], results['oil_gain']))
        if 'btc_performance' in results and rates['current_btc_try'] > 0:
            assets.append(("BTC", "₿", results['btc_performance'], results['if_was_btc_today'], results['btc_gain']))
        if 'eth_performance' in results and rates['current_eth_try'] > 0:
            assets.append(("ETH", "Ξ", results['eth_performance'], results['if_was_eth_today'], results['eth_gain']))
        if 'sp500_performance' in results and rates['current_sp500'] > 0:
            assets.append(("S&P500", "📊", results['sp500_performance'], results['if_was_sp500_today'], results['sp500_gain']))
        if 'nasdaq_performance' in results and rates['current_nasdaq'] > 0:
            assets.append(("NASDAQ", "📈", results['nasdaq_performance'], results['if_was_nasdaq_today'], results['nasdaq_gain']))
        if 'xu100_performance' in results and rates['current_xu100'] > 0:
            assets.append(("XU100", "🇹🇷", results['xu100_performance'], results['if_was_xu100_today'], results['xu100_gain']))
        
        for name, emoji, perf, current_val, gain in assets:
            color = Fore.GREEN if perf > 0 else Fore.RED
            print(f"{emoji} {color}{name}:{'':>6} {results['previous_amount']:,.2f} TL → {current_val:,.2f} TL")
            print(f"   Net Kazanç: {color}{gain:+,.2f} TL ({perf:+.2f}%){Style.RESET_ALL}")
            performances.append((name, perf))
            print()
    
    # Sonuç ve sıralama
    print("="*70)
    print(f"{Fore.CYAN}{Style.BRIGHT}PERFORMANS SIRALAMASI{Style.RESET_ALL}")
    print("="*70)
    
    # Performansları sırala
    performances.sort(key=lambda x: x[1], reverse=True)
    
    for i, (name, perf) in enumerate(performances, 1):
        if i == 1:
            emoji = "��"
            color = Fore.YELLOW
        elif i == 2:
            emoji = "🥈"
            color = Fore.WHITE
        elif i == 3:
            emoji = "🥉"
            color = Fore.RED
        else:
            emoji = f"{i}."
            color = Fore.WHITE
        
        perf_color = Fore.GREEN if perf > 0 else Fore.RED
        print(f"{emoji} {color}{name:>8}: {perf_color}{perf:+7.2f}%{Style.RESET_ALL}")
    
    # PPF karşılaştırması
    ppf_perf = next(x[1] for x in performances if x[0] == "PPF")
    print(f"\n{Fore.CYAN}{Style.BRIGHT}PPF KARŞILAŞTIRMASI:{Style.RESET_ALL}")
    
    for name, perf in performances:
        if name != "PPF":
            diff = ppf_perf - perf
            color = Fore.GREEN if diff > 0 else Fore.RED
            print(f"PPF vs {name:>7}: {color}{diff:+7.2f}% fark{Style.RESET_ALL}")
    
    # Öneriler
    best = performances[0]
    worst = performances[-1]
    
    print(f"\n{Fore.CYAN}{Style.BRIGHT}ÖNERİLER:{Style.RESET_ALL}")
    if best[0] == "PPF":
        print(f"💡 PPF bu {days_back} günlük dönemde en iyi performansı göstermiş!")
        print(f"💪 PPF, en yakın rakibinden {best[1] - performances[1][1]:.2f}% daha iyi performans göstermiş.")
    else:
        print(f"💡 {best[0]} yatırımı bu {days_back} günlük dönemde PPF'den {best[1] - ppf_perf:.2f}% daha kazançlı olmuş.")
        print(f"⚠️  PPF, en iyi performansa {best[1] - ppf_perf:.2f}% farkla ulaşamadı.")
    
    print(f"\n{Fore.YELLOW}⚡ En oynak varlık: {performances[0][0]} ile {worst[0]} arasında {performances[0][1] - worst[1]:.2f}% fark var!")
    
    if analysis_mode == 1:
        print(f"\n{Fore.WHITE}Not: Bu analiz {days_back} gün öncesinden bugüne kadar gerçek performansı gösterir.")
    else:
        print(f"\n{Fore.WHITE}Not: Bu analiz şimdiki durumdan {days_back} gün öncesi ile karşılaştırmayı gösterir.")
    
    print(f"Uzun vadeli yatırım kararları için daha kapsamlı analiz önerilir.{Style.RESET_ALL}")
    print("="*70)
    
    # Grafik gösterimi seçeneği
    print(f"\n{Fore.YELLOW}📊 GRAFİK GÖSTERİMİ:{Style.RESET_ALL}")
    graph_choice = input(f"{Fore.GREEN}Sonuçları grafik olarak görmek ister misiniz? [e/h, varsayılan: e]: {Style.RESET_ALL}").strip().lower()
    
    if graph_choice != 'h':
        create_performance_charts(results, rates, days_back, analysis_mode, inflation_impact)
    else:
        print(f"{Fore.WHITE}Grafik gösterimi atlandı.{Style.RESET_ALL}")
    
    # Excel export seçeneği
    print(f"\n{Fore.YELLOW}📊 EXCEL EXPORT:{Style.RESET_ALL}")
    export_choice = input(f"{Fore.GREEN}Bu analizi Excel dosyası olarak kaydetmek ister misiniz? [e/h, varsayılan: h]: {Style.RESET_ALL}").strip().lower()
    
    if export_choice == 'e':
        print(f"\n{Fore.CYAN}📄 Excel dosyası oluşturuluyor...{Style.RESET_ALL}")
        filename = export_to_excel(results, rates, days_back, analysis_mode, inflation_impact)
        
        if filename:
            print(f"{Fore.GREEN}🎉 Excel export başarıyla tamamlandı!{Style.RESET_ALL}")
        else:
            print(f"{Fore.RED}❌ Excel export başarısız oldu.{Style.RESET_ALL}")
    else:
        print(f"{Fore.WHITE}Excel export atlandı.{Style.RESET_ALL}")
    
    print("="*70)

def main():
    """Ana program fonksiyonu."""
    print(f"{Style.BRIGHT}🔥 PPF vs Çoklu Varlık Performans Analizi (ENAG ENFLASYONlu) 🔥{Style.RESET_ALL}")
    print(f"{Fore.CYAN}Para Piyasa Fonu performansınızı ENAG ENFLASYON AYARLI gerçek kazanç bazında karşılaştırın!{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}📊 10 Varlık | 4 PPF Modeli | Gerçek ENAG Verileri | 2 Analiz Modu{Style.RESET_ALL}\n")
    
    # Default değerleri yükle
    default_amount, default_rate, default_inflation_rate, default_use_enag = load_defaults()
    
    try:
        # Analiz modu seçimi
        print(f"{Fore.YELLOW}Hangi analiz modunu kullanmak istiyorsunuz?{Style.RESET_ALL}")
        print(f"{Fore.WHITE}1 - Geçmişten Günümüze Analiz: {Fore.CYAN}Geçmişteki paranızla bugüne ne kazanırdınız?{Style.RESET_ALL}")
        print(f"{Fore.WHITE}2 - Günümüzden Geçmişe Analiz: {Fore.CYAN}Şimdiki paranızla geçmişte farklı yatırımlar yapsaydınız?{Style.RESET_ALL}")
        
        while True:
            mode_choice = input(f"\n{Fore.GREEN}Seçiminizi yapın [1/2]: {Style.RESET_ALL}").strip()
            if mode_choice in ['1', '2']:
                break
            print(f"{Fore.RED}Lütfen 1 veya 2 girin!{Style.RESET_ALL}")
        
        analysis_mode = int(mode_choice)
        
        if analysis_mode == 1:
            print(f"\n{Fore.GREEN}✓ Geçmişten Günümüze Analiz Modu seçildi.{Style.RESET_ALL}")
            print(f"{Fore.CYAN}Bu modda: Geçmişteki paranızla başlayıp bugüne kadar ne kazanacağınızı hesaplayacağız.{Style.RESET_ALL}")
        else:
            print(f"\n{Fore.GREEN}✓ Günümüzden Geçmişe Analiz Modu seçildi.{Style.RESET_ALL}")
            print(f"{Fore.CYAN}Bu modda: Şimdiki paranızla geçmişte farklı yatırımlar yapsaydınız ne olacağını hesaplayacağız.{Style.RESET_ALL}")
        
        # Kaç gün geriye bakılacağını sor
        days_back_input = input(f"\nKaç gün {('geriden başlayalım' if analysis_mode == 1 else 'geriye bakalım')}? [1]: ").strip()
        days_back = int(days_back_input) if days_back_input else 1
        
        if days_back < 1:
            print(f"{Fore.RED}En az 1 gün geriye bakılmalı!")
            return
        
        if analysis_mode == 1:
            print(f"{Fore.GREEN}✓ {days_back} gün öncesinden başlayarak günümüze analiz yapılacak.{Style.RESET_ALL}\n")
        else:
            print(f"{Fore.GREEN}✓ Şimdiki durumdan {days_back} gün öncesi ile karşılaştırma yapılacak.{Style.RESET_ALL}\n")
        
        # Miktar sorusu moda göre değişir
        if analysis_mode == 1:
            # Geçmişten günümüze: geçmişteki miktar
            if default_amount:
                amount_prompt = f"{days_back} gün önceki elinizde bulunan TL miktarını girin [{default_amount:,.0f}]: "
            else:
                amount_prompt = f"{days_back} gün önceki elinizde bulunan TL miktarını girin: "
        else:
            # Günümüzden geçmişe: bugünkü miktar (mevcut mod)
            if default_amount:
                amount_prompt = f"Bugün elinizde bulunan TL miktarını girin [{default_amount:,.0f}]: "
            else:
                amount_prompt = "Bugün elinizde bulunan TL miktarını girin: "
        
        amount_input = input(amount_prompt).replace(',', '.')
        input_amount = float(amount_input) if amount_input.strip() else (default_amount or 0)
        
        if input_amount <= 0:
            print(f"{Fore.RED}Lütfen pozitif bir miktar girin!")
            return
        
        # ENFLASYONlu ANALİZ SEÇENEĞİ
        print(f"\n{Fore.YELLOW}🔥 ENFLASYON AYARLI ANALİZ İSTER MİSİNİZ?{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Enflasyon ayarlı analiz, gerçek satın alma gücü bazında kazanç gösterir.{Style.RESET_ALL}")
        inflation_choice = input(f"{Fore.GREEN}Enflasyon dahil edilsin mi? [e/h, varsayılan: h]: {Style.RESET_ALL}").strip().lower()
        
        use_inflation = inflation_choice == 'e'
        inflation_rate = None
        use_enag_data = False
        
        if use_inflation:
            print(f"\n{Fore.CYAN}📊 ENFLASYON VERİSİ SEÇİMİ{Style.RESET_ALL}")
            print(f"{Fore.WHITE}1 - ENAG Gerçek Aylık Veriler (2023 Ocak - 2025 Mayıs){Style.RESET_ALL}")
            print(f"{Fore.WHITE}2 - Manuel Yıllık Enflasyon Oranı Girişi{Style.RESET_ALL}")
            
            if default_use_enag is not None:
                default_choice = "1" if default_use_enag else "2"
                data_choice = input(f"{Fore.GREEN}Enflasyon veri kaynağını seçin [1/2, varsayılan: {default_choice}]: {Style.RESET_ALL}").strip()
            else:
                data_choice = input(f"{Fore.GREEN}Enflasyon veri kaynağını seçin [1/2, varsayılan: 1]: {Style.RESET_ALL}").strip()
            
            if not data_choice:
                data_choice = default_choice if default_use_enag is not None else "1"
            
            use_enag_data = data_choice == "1"
            
            if use_enag_data:
                print(f"{Fore.GREEN}✓ ENAG Gerçek Aylık Veriler seçildi{Style.RESET_ALL}")
                print(f"{Fore.CYAN}Dönem içindeki gerçek aylık enflasyon oranları kullanılacak.{Style.RESET_ALL}")
                
                # Tarih hesaplaması
                end_date = datetime.now()
                start_date = end_date - timedelta(days=days_back)
                
                # ENAG verilerini kullanarak enflasyon hesapla
                inflation_impact = calculate_inflation_impact_with_choice(
                    input_amount, 0, days_back, 
                    use_enag_data=True, 
                    start_date=start_date, 
                    end_date=end_date
                )
                
                print(f"\n{Fore.YELLOW}💰 ENAG GERÇEK ENFLASYON ETKİSİ:{Style.RESET_ALL}")
                print(f"• Günlük ortalama enflasyon: %{inflation_impact['daily_inflation_rate']:.4f}")
                print(f"• {days_back} günlük toplam enflasyon: %{inflation_impact['total_inflation_percent']:.2f}")
                print(f"• Enflasyon kaybı: {inflation_impact['inflation_loss']:,.0f} TL")
                print(f"• Gerçek değer çarpanı: {inflation_impact['real_value_factor']:.4f}")
                print(f"• Veri kaynağı: {inflation_impact['data_source']}")
                
                # ENAG aylık detaylarını göster
                display_enag_monthly_details(inflation_impact)
                
            else:
                print(f"{Fore.GREEN}✓ Manuel Yıllık Enflasyon Oranı seçildi{Style.RESET_ALL}")
                
                if default_inflation_rate:
                    inflation_prompt = f"Yıllık enflasyon oranını girin (%, örn: 65) [{default_inflation_rate}]: "
                else:
                    inflation_prompt = "Yıllık enflasyon oranını girin (%, örn: 65): "
                
                inflation_input = input(inflation_prompt).strip()
                inflation_rate = float(inflation_input) if inflation_input else (default_inflation_rate or 65.0)
                
                if inflation_rate < 0:
                    print(f"{Fore.RED}Enflasyon oranı negatif olamaz!")
                    return
                
                # Manuel enflasyon oranını kullanarak hesapla
                inflation_impact = calculate_inflation_impact_with_choice(
                    input_amount, inflation_rate, days_back, 
                    use_enag_data=False
                )
                
                print(f"\n{Fore.YELLOW}💰 MANUEL ENFLASYON ETKİSİ:{Style.RESET_ALL}")
                print(f"• Günlük enflasyon: %{inflation_impact['daily_inflation_rate']:.4f}")
                print(f"• {days_back} günlük toplam enflasyon: %{inflation_impact['total_inflation_percent']:.2f}")
                print(f"• Enflasyon kaybı: {inflation_impact['inflation_loss']:,.0f} TL")
                print(f"• Gerçek değer çarpanı: {inflation_impact['real_value_factor']:.4f}")
                print(f"• Veri kaynağı: {inflation_impact['data_source']}")
        else:
            inflation_impact = None
        
        # PPF Performans Modu Seçimi
        print(f"\n{Fore.YELLOW}🎯 PPF PERFORMANS MODELİ{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Sabit oran yerine gerçekçi değişken performans kullanmak ister misiniz?{Style.RESET_ALL}")
        print(f"1 - Manuel giriş (sabit oran)")
        print(f"2 - Muhafazakar model (~%30/yıl + volatilite)")
        print(f"3 - Orta model (~%45/yıl + volatilite)")
        print(f"4 - Agresif model (~%60/yıl + volatilite)")
        print(f"5 - Gerçekçi model (~%37/yıl + krizler)")
        
        ppf_model_choice = input(f"{Fore.GREEN}PPF modeli seçin [1-5, varsayılan: 1]: {Style.RESET_ALL}").strip()
        
        if ppf_model_choice in ['2', '3', '4', '5']:
            # Gerçekçi PPF modeli
            scenario_map = {"2": "conservative", "3": "moderate", "4": "aggressive", "5": "realistic"}
            ppf_scenario = scenario_map[ppf_model_choice]
            
            daily_ppf_rate, daily_rates = calculate_realistic_ppf_performance(days_back, ppf_scenario)
            print(f"{Fore.GREEN}✓ {ppf_scenario.title()} PPF modeli seçildi - Ortalama günlük: %{daily_ppf_rate:.4f}{Style.RESET_ALL}")
        else:
            # Manuel giriş
            if default_rate:
                rate_prompt = f"Günlük PPF artış oranını yüzde olarak girin [{default_rate}]: "
            else:
                rate_prompt = f"Günlük PPF artış oranını yüzde olarak girin (örn: 0.13): "
            
            rate_input = input(rate_prompt).replace(',', '.')
            daily_ppf_rate = float(rate_input) if rate_input.strip() else (default_rate or 0)
            
            if daily_ppf_rate < 0:
                print(f"{Fore.RED}PPF artış oranı negatif olamaz!")
                return
        
        # Toplam PPF artışını hesapla ve göster
        total_ppf_growth = ((1 + daily_ppf_rate/100) ** days_back - 1) * 100
        print(f"{Fore.GREEN}✓ {days_back} gün için toplam PPF artışı: %{total_ppf_growth:.3f}{Style.RESET_ALL}")
        
        # Girilen değerleri kaydet
        save_defaults(input_amount, daily_ppf_rate, inflation_rate, use_enag_data if use_inflation else None)
        
        print(f"\n{Fore.YELLOW}Kur bilgileri çekiliyor... Lütfen bekleyin.{Style.RESET_ALL}")
        
        # Sadece Yahoo Finance'dan kur verilerini çek
        rates = get_rates_from_yfinance(days_back)
        
        if not rates:
            print(f"{Fore.RED}❌ Yahoo Finance'dan kur bilgileri alınamadı.")
            print(f"{Fore.RED}Lütfen internet bağlantınızı kontrol edin ve yfinance kütüphanesinin yüklü olduğundan emin olun.")
            print(f"{Fore.YELLOW}Yüklemek için: pip install yfinance")
            return
        
        # Analiz moduna göre farklı hesaplamalar
        if analysis_mode == 1:
            # Geçmişten günümüze: input_amount geçmişteki miktar
            results = analyze_forward_performance(input_amount, daily_ppf_rate, rates, days_back)
        else:
            # Günümüzden geçmişe: input_amount bugünkü miktar (mevcut mod)
            results = analyze_ppf_performance(input_amount, daily_ppf_rate, rates, days_back)
        
        # Sonuçları göster
        display_results(results, rates, days_back, analysis_mode, inflation_impact if use_inflation else None)
        
    except ValueError:
        print(f"{Fore.RED}Lütfen geçerli bir sayı girin!")
    except Exception as e:
        print(f"{Fore.RED}Beklenmedik bir hata oluştu: {e}")

def calculate_realistic_ppf_performance(days_back, scenario="realistic"):
    """Gerçekçi PPF performansı hesapla - değişken oranlar ve volatilite ile."""
    import random
    
    # Senaryo parametreleri
    scenarios = {
        "conservative": {"base_annual": 30, "volatility": 0.15, "crisis_prob": 0.02},
        "moderate": {"base_annual": 45, "volatility": 0.25, "crisis_prob": 0.03},
        "aggressive": {"base_annual": 60, "volatility": 0.35, "crisis_prob": 0.05},
        "realistic": {"base_annual": 37, "volatility": 0.20, "crisis_prob": 0.04}
    }
    
    params = scenarios.get(scenario, scenarios["realistic"])
    base_daily = (math.pow(1 + params["base_annual"]/100, 1/365) - 1) * 100
    
    daily_rates = []
    total_factor = 1.0
    
    for day in range(days_back):
        # Kriz günü kontrolü
        if random.random() < params["crisis_prob"]:
            # Kriz günü: %0.5-2.0 düşüş
            daily_rate = -random.uniform(0.5, 2.0)
        else:
            # Normal gün: base ± volatilite
            volatility_factor = random.gauss(0, params["volatility"])
            daily_rate = base_daily * (1 + volatility_factor)
            
            # Minimum %0, maksimum günlük %1 sınırı
            daily_rate = max(0, min(daily_rate, 1.0))
        
        daily_rates.append(daily_rate)
        total_factor *= (1 + daily_rate/100)
    
    # Ortalama günlük oran
    avg_daily_rate = (total_factor ** (1/days_back) - 1) * 100
    
    return avg_daily_rate, daily_rates

if __name__ == "__main__":
    main() 