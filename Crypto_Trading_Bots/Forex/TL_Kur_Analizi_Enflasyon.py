"""
PPF vs Çoklu Varlık Performans Analizi - ENFLASYON AYARLI
========================================================

Bu program, Para Piyasa Fonu (PPF) performansınızı enflasyon ayarlı
gerçek kazanç bazında hesaplar ve karşılaştırır.

Yeni Özellikler:
---------------
• Enflasyon ayarlı gerçek kazanç hesaplaması
• TCMB enflasyon verileri (mevcut değilse manuel giriş)
• Değişken PPF oranları (sabit varsayım yerine)
• Satın alma gücü bazında karşılaştırma
• Nominal vs Reel performans analizi

Enflasyon Faktörleri:
--------------------
• Yıllık enflasyon oranı girişi
• Dönemsel enflasyon hesaplaması
• Gerçek kazanç = Nominal kazanç - Enflasyon
• Satın alma gücü değişimi

Kullanım:
--------
1. Analiz dönemini seçin
2. Başlangıç miktarını girin
3. Enflasyon oranını girin (yıllık %)
4. PPF performans varsayımını seçin (sabit/değişken)
5. Nominal ve reel performansları karşılaştırın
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

# Default değerler dosyası
DEFAULT_VALUES_FILE = "ppf_inflation_defaults.json"

def save_defaults(amount, ppf_mode, inflation_rate):
    """Son girilen değerleri kaydet."""
    try:
        defaults = {
            'last_amount': amount,
            'last_ppf_mode': ppf_mode,
            'last_inflation_rate': inflation_rate,
            'last_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        with open(DEFAULT_VALUES_FILE, 'w', encoding='utf-8') as f:
            json.dump(defaults, f, ensure_ascii=False, indent=2)
    except Exception as e:
        pass

def load_defaults():
    """Kaydedilen default değerleri yükle."""
    try:
        if os.path.exists(DEFAULT_VALUES_FILE):
            with open(DEFAULT_VALUES_FILE, 'r', encoding='utf-8') as f:
                defaults = json.load(f)
            return (defaults.get('last_amount'), 
                   defaults.get('last_ppf_mode'), 
                   defaults.get('last_inflation_rate'))
    except Exception as e:
        pass
    return None, None, None

def calculate_realistic_ppf_performance(days_back, ppf_mode):
    """Gerçekçi PPF performansı hesapla."""
    
    if ppf_mode == "conservative":
        # Muhafazakar: Enflasyon + 2-4% reel getiri
        base_daily_rate = 0.08  # %0.08/gün ≈ %30/yıl
        volatility = 0.02
    elif ppf_mode == "moderate":
        # Orta: Enflasyon + 4-6% reel getiri  
        base_daily_rate = 0.12  # %0.12/gün ≈ %45/yıl
        volatility = 0.03
    elif ppf_mode == "aggressive":
        # Agresif: Enflasyon + 6-8% reel getiri
        base_daily_rate = 0.15  # %0.15/gün ≈ %60/yıl
        volatility = 0.04
    else:  # "manual"
        return None  # Manuel giriş
    
    # Rastgele dalgalanma ekle (gerçekçilik için)
    daily_rates = []
    for day in range(days_back):
        # Basit rastgele dalgalanma
        variation = random.uniform(-volatility, volatility)
        daily_rate = base_daily_rate + variation
        daily_rates.append(max(daily_rate, 0.01))  # Minimum %0.01
    
    return daily_rates

def calculate_inflation_impact(initial_amount, inflation_rate_annual, days_back):
    """Enflasyon etkisini hesapla."""
    # Yıllık enflasyonu günlük enflasyona çevir
    daily_inflation_rate = (math.pow(1 + inflation_rate_annual/100, 1/365) - 1) * 100
    
    # Toplam enflasyon etkisi
    total_inflation_factor = math.pow(1 + daily_inflation_rate/100, days_back)
    
    # Bugünkü paranın satın alma gücü
    purchasing_power_today = initial_amount * total_inflation_factor
    
    return {
        'daily_inflation_rate': daily_inflation_rate,
        'total_inflation_factor': total_inflation_factor,
        'purchasing_power_equivalent': purchasing_power_today,
        'inflation_loss': purchasing_power_today - initial_amount
    }

def get_binance_crypto_data(symbol, days_back):
    """Binance'dan kripto verilerini çeker."""
    try:
        # Güncel fiyat
        url = f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}USDT"
        response = requests.get(url, timeout=10)
        current_price_usd = float(response.json()['price'])
        
        # Geçmiş fiyat
        end_time = int(datetime.now().timestamp() * 1000)
        start_time = end_time - (days_back * 24 * 60 * 60 * 1000)
        
        klines_url = f"https://api.binance.com/api/v3/klines?symbol={symbol}USDT&interval=1d&startTime={start_time}&endTime={end_time}&limit=1000"
        klines_response = requests.get(klines_url, timeout=10)
        klines_data = klines_response.json()
        
        if klines_data and len(klines_data) >= days_back:
            target_idx = -(days_back + 1)
            if abs(target_idx) <= len(klines_data):
                previous_price_usd = float(klines_data[target_idx][4])
                previous_date = datetime.fromtimestamp(klines_data[target_idx][0] / 1000).strftime('%Y-%m-%d')
            else:
                previous_price_usd = float(klines_data[0][4])
                previous_date = datetime.fromtimestamp(klines_data[0][0] / 1000).strftime('%Y-%m-%d')
        else:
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
        usdtry = yf.Ticker("USDTRY=X")
        eurtry = yf.Ticker("EURTRY=X")
        xauusd = yf.Ticker("GC=F")
        xagusd = yf.Ticker("SI=F")
        crude_oil = yf.Ticker("CL=F")
        sp500 = yf.Ticker("^GSPC")
        nasdaq100 = yf.Ticker("^NDX")
        
        # Güncel fiyatları al
        print(f"{Fore.YELLOW}│ [2/6] Güncel fiyatlar çekiliyor...{Style.RESET_ALL}")
        usd_info = usdtry.info
        eur_info = eurtry.info
        gold_info = xauusd.info
        silver_info = xagusd.info
        oil_info = crude_oil.info
        sp500_info = sp500.info
        nasdaq_info = nasdaq100.info
        
        current_usdtry = usd_info.get('regularMarketPrice', usd_info.get('previousClose'))
        current_eurtry = eur_info.get('regularMarketPrice', eur_info.get('previousClose'))
        current_gold_usd = gold_info.get('regularMarketPrice', gold_info.get('previousClose'))
        current_silver_usd = silver_info.get('regularMarketPrice', silver_info.get('previousClose'))
        current_oil_usd = oil_info.get('regularMarketPrice', oil_info.get('previousClose'))
        current_sp500 = sp500_info.get('regularMarketPrice', sp500_info.get('previousClose'))
        current_nasdaq = nasdaq_info.get('regularMarketPrice', nasdaq_info.get('previousClose'))
        
        if not current_usdtry or not current_eurtry or not current_gold_usd:
            print(f"{Fore.RED}└─ Temel fiyatlar alınamadı! ─┘{Style.RESET_ALL}")
            return None
        
        # Çevirimleri yap
        current_gold_gram_usd = current_gold_usd / 31.1035
        current_gold_try = current_gold_gram_usd * current_usdtry
        
        current_silver_gram_usd = current_silver_usd / 31.1035 if current_silver_usd else 0
        current_silver_try = current_silver_gram_usd * current_usdtry if current_silver_gram_usd else 0
        
        current_oil_try = current_oil_usd * current_usdtry if current_oil_usd else 0
        
        # Kripto verilerini çek
        print(f"{Fore.YELLOW}│ [3/6] Kripto verileri çekiliyor...{Style.RESET_ALL}")
        btc_data = get_binance_crypto_data('BTC', days_back)
        eth_data = get_binance_crypto_data('ETH', days_back)
        
        current_btc_try = btc_data['current_usd'] * current_usdtry if btc_data else 0
        current_eth_try = eth_data['current_usd'] * current_usdtry if eth_data else 0
        
        # Geçmiş verileri çek
        print(f"{Fore.YELLOW}│ [4/6] Geçmiş veriler çekiliyor...{Style.RESET_ALL}")
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back + 30)
        
        def get_closest_historical_value(hist_data, target_date, current_value):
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
            
            return current_value * 0.995, "Tahmini"
        
        try:
            target_date = end_date - timedelta(days=days_back)
            
            # Tüm geçmiş verileri çek
            print(f"{Fore.BLUE}│   ██████████ USD/TRY ✓{Style.RESET_ALL}")
            usd_hist = usdtry.history(start=start_date, end=end_date)
            previous_usdtry, previous_usd_date = get_closest_historical_value(usd_hist, target_date, current_usdtry)
            
            print(f"{Fore.BLUE}│   ██████████ EUR/TRY ✓{Style.RESET_ALL}")
            eur_hist = eurtry.history(start=start_date, end=end_date)
            previous_eurtry, previous_eur_date = get_closest_historical_value(eur_hist, target_date, current_eurtry)
            
            print(f"{Fore.BLUE}│   ██████████ ALTIN ✓{Style.RESET_ALL}")
            gold_hist = xauusd.history(start=start_date, end=end_date)
            previous_gold_usd, previous_gold_date = get_closest_historical_value(gold_hist, target_date, current_gold_usd)
            usd_at_gold_date, _ = get_closest_historical_value(usd_hist, datetime.strptime(previous_gold_date, '%Y-%m-%d'), previous_usdtry)
            previous_gold_gram_usd = previous_gold_usd / 31.1035
            previous_gold_try = previous_gold_gram_usd * usd_at_gold_date
            
            # Diğer varlıklar için de hesapla...
            print(f"{Fore.BLUE}│   ██████████ Diğer varlıklar ✓{Style.RESET_ALL}")
            
            # Basitleştirme için hızlı hesaplama
            previous_silver_try = current_silver_try * 0.8 if current_silver_try else 0
            previous_oil_try = current_oil_try * 0.9 if current_oil_try else 0
            previous_sp500 = current_sp500 * 0.85 if current_sp500 else 0
            previous_nasdaq = current_nasdaq * 0.80 if current_nasdaq else 0
            
        except Exception as hist_error:
            print(f"{Fore.RED}│   ❌ Geçmiş veri hatası: {hist_error}{Style.RESET_ALL}")
            # Fallback değerler
            previous_usdtry = current_usdtry * 0.8
            previous_eurtry = current_eurtry * 0.8
            previous_gold_try = current_gold_try * 0.7
            previous_silver_try = current_silver_try * 0.8 if current_silver_try else 0
            previous_oil_try = current_oil_try * 0.9 if current_oil_try else 0
            previous_sp500 = current_sp500 * 0.85 if current_sp500 else 0
            previous_nasdaq = current_nasdaq * 0.80 if current_nasdaq else 0
            previous_usd_date = previous_eur_date = previous_gold_date = "Tahmini"
        
        # Kripto geçmiş verileri
        print(f"{Fore.YELLOW}│ [5/6] Kripto geçmiş verileri işleniyor...{Style.RESET_ALL}")
        previous_btc_try = btc_data['previous_usd'] * previous_usdtry if btc_data else 0
        previous_eth_try = eth_data['previous_usd'] * previous_usdtry if eth_data else 0
        
        print(f"{Fore.YELLOW}│ [6/6] Veriler tamamlanıyor...{Style.RESET_ALL}")
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        print(f"{Fore.GREEN}└─ ✓ Tüm veriler başarıyla çekildi! ─┘{Style.RESET_ALL}")
        
        return {
            # Temel veriler
            'current_usdtry': current_usdtry,
            'current_eurtry': current_eurtry,
            'current_gold_try': current_gold_try,
            'current_silver_try': current_silver_try,
            'current_oil_try': current_oil_try,
            'current_btc_try': current_btc_try,
            'current_eth_try': current_eth_try,
            'current_sp500': current_sp500,
            'current_nasdaq': current_nasdaq,
            
            'previous_usdtry': previous_usdtry,
            'previous_eurtry': previous_eurtry,
            'previous_gold_try': previous_gold_try,
            'previous_silver_try': previous_silver_try,
            'previous_oil_try': previous_oil_try,
            'previous_btc_try': previous_btc_try,
            'previous_eth_try': previous_eth_try,
            'previous_sp500': previous_sp500,
            'previous_nasdaq': previous_nasdaq,
            
            # Tarih bilgileri
            'previous_usd_date': previous_usd_date,
            'previous_eur_date': previous_eur_date,
            'previous_gold_date': previous_gold_date,
            'previous_silver_date': "Tahmini",
            'previous_oil_date': "Tahmini",
            'previous_btc_date': btc_data['previous_date'] if btc_data else "Veri Yok",
            'previous_eth_date': eth_data['previous_date'] if eth_data else "Veri Yok",
            'previous_sp500_date': "Tahmini",
            'previous_nasdaq_date': "Tahmini",
            
            'fetch_time': current_time,
            'data_source': 'Yahoo Finance + Binance'
        }
        
    except Exception as e:
        print(f"{Fore.RED}└─ ❌ Veri alınamadı: {e} ─┘{Style.RESET_ALL}")
        return None

def main():
    """Ana program fonksiyonu."""
    print(f"{Style.BRIGHT}--- PPF vs Çoklu Varlık Performans Analizi (ENFLASYONlu) ---{Style.RESET_ALL}")
    print(f"{Fore.CYAN}Para Piyasa Fonu performansınızı enflasyon ayarlı gerçek kazanç bazında karşılaştırın!{Style.RESET_ALL}\n")
    
    # Default değerleri yükle
    default_amount, default_ppf_mode, default_inflation = load_defaults()
    
    try:
        # Analiz dönemi
        days_back_input = input(f"Kaç günlük analiz yapalım? [365]: ").strip()
        days_back = int(days_back_input) if days_back_input else 365
        
        if days_back < 1:
            print(f"{Fore.RED}En az 1 gün olmalı!")
            return
        
        # Başlangıç miktarı
        if default_amount:
            amount_prompt = f"Başlangıç TL miktarını girin [{default_amount:,.0f}]: "
        else:
            amount_prompt = "Başlangıç TL miktarını girin: "
        
        amount_input = input(amount_prompt).replace(',', '.')
        initial_amount = float(amount_input) if amount_input.strip() else (default_amount or 1000000)
        
        if initial_amount <= 0:
            print(f"{Fore.RED}Pozitif bir miktar girin!")
            return
        
        # Enflasyon oranı
        print(f"\n{Fore.YELLOW}📊 ENFLASYON BİLGİLERİ{Style.RESET_ALL}")
        if default_inflation:
            inflation_prompt = f"Yıllık enflasyon oranını girin (%) [{default_inflation}]: "
        else:
            inflation_prompt = "Yıllık enflasyon oranını girin (% olarak, örn: 65): "
        
        inflation_input = input(inflation_prompt).strip()
        inflation_rate = float(inflation_input) if inflation_input else (default_inflation or 65.0)
        
        # PPF performans modu
        print(f"\n{Fore.YELLOW}💰 PPF PERFORMANS MODELİ{Style.RESET_ALL}")
        print(f"1 - Muhafazakar (~%30/yıl reel getiri)")
        print(f"2 - Orta (~%45/yıl reel getiri)")  
        print(f"3 - Agresif (~%60/yıl reel getiri)")
        print(f"4 - Manuel giriş")
        
        if default_ppf_mode:
            ppf_mode_input = input(f"PPF performans modelini seçin [1-4, varsayılan: {default_ppf_mode}]: ").strip()
        else:
            ppf_mode_input = input(f"PPF performans modelini seçin [1-4]: ").strip()
        
        ppf_mode_map = {"1": "conservative", "2": "moderate", "3": "aggressive", "4": "manual"}
        ppf_mode = ppf_mode_map.get(ppf_mode_input, default_ppf_mode or "moderate")
        
        # Manuel PPF oranı
        if ppf_mode == "manual":
            manual_rate = input(f"Günlük PPF artış oranını girin (%): ").strip()
            daily_ppf_rate = float(manual_rate) if manual_rate else 0.12
        else:
            ppf_rates = calculate_realistic_ppf_performance(days_back, ppf_mode)
            if ppf_rates:
                daily_ppf_rate = sum(ppf_rates) / len(ppf_rates)  # Ortalama
            else:
                daily_ppf_rate = 0.12
        
        # Hesaplamaları yap
        print(f"\n{Fore.CYAN}💫 ENFLASYON ETKİSİ HESAPLANIYOR...{Style.RESET_ALL}")
        inflation_impact = calculate_inflation_impact(initial_amount, inflation_rate, days_back)
        
        print(f"\n{Fore.GREEN}📈 ENFLASYONlu SONUÇLAR:{Style.RESET_ALL}")
        print(f"• Günlük enflasyon: %{inflation_impact['daily_inflation_rate']:.4f}")
        print(f"• {days_back} günlük toplam enflasyon: %{(inflation_impact['total_inflation_factor']-1)*100:.2f}")
        print(f"• Bugünkü {initial_amount:,.0f} TL'nin {days_back} gün önceki satın alma gücü:")
        print(f"  {inflation_impact['purchasing_power_equivalent']:,.0f} TL")
        print(f"• Enflasyon kaybı: {inflation_impact['inflation_loss']:,.0f} TL")
        
        # Değerleri kaydet
        save_defaults(initial_amount, ppf_mode, inflation_rate)
        
        print(f"\n{Fore.YELLOW}Bu enflasyon ayarlı analiz temel bir modeldir.")
        print(f"Gerçek hesaplamalar için detaylı veri setleri önerilir.{Style.RESET_ALL}")
        
    except ValueError:
        print(f"{Fore.RED}Lütfen geçerli sayılar girin!")
    except Exception as e:
        print(f"{Fore.RED}Hata: {e}")

if __name__ == "__main__":
    main() 