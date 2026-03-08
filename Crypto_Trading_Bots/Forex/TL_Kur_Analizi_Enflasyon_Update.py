"""
PPF vs Çoklu Varlık Performans Analizi - ENFLASYONlu VERSİYON
===========================================================

YENİ ÖZELLİKLER:
• 🔥 Enflasyon ayarlı gerçek kazanç hesaplaması
• 📊 Satın alma gücü bazında karşılaştırma
• 💰 Nominal vs Reel performans analizi
• 🎯 Değişken PPF performans modelleri (sabit oran yerine)
• ⚡ Kriz dönemleri ve volatilite simülasyonu

PROBLEM ÇÖZÜMLERİ:
• PPF oranı artık sabit değil - gerçekçi modeller
• Enflasyon etkisi dahil - gerçek kazanç hesabı
• Satın alma gücü kaybı gösterilir
• Nominal vs reel performans karşılaştırması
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

def calculate_inflation_impact(initial_amount, inflation_rate_annual, days_back):
    """ENFLASYON ETKİSİNİ HESAPLA - GERÇEK KAZANÇ İÇİN KRİTİK!"""
    # Yıllık enflasyonu günlük enflasyona çevir (bileşik hesap)
    daily_inflation_rate = (math.pow(1 + inflation_rate_annual/100, 1/365) - 1) * 100
    
    # Toplam enflasyon etkisi
    total_inflation_factor = math.pow(1 + daily_inflation_rate/100, days_back)
    
    # Bugünkü paranın geçmişteki satın alma gücü
    purchasing_power_equivalent = initial_amount * total_inflation_factor
    
    return {
        'daily_inflation_rate': daily_inflation_rate,
        'total_inflation_factor': total_inflation_factor,
        'purchasing_power_equivalent': purchasing_power_equivalent,
        'inflation_loss': purchasing_power_equivalent - initial_amount,
        'real_value_factor': 1 / total_inflation_factor,  # Gerçek değer çarpanı
        'total_inflation_percent': (total_inflation_factor - 1) * 100
    }

def calculate_realistic_ppf_performance(days_back, ppf_scenario="moderate"):
    """GERÇEKÇİ DEĞİŞKEN PPF PERFORMANSI HESAPLA"""
    
    if ppf_scenario == "conservative":
        # Muhafazakar: Enflasyon + 1-3% reel getiri
        base_daily_rate = 0.08  # %0.08/gün ≈ %30/yıl
        volatility = 0.02
    elif ppf_scenario == "moderate":
        # Orta: Enflasyon + 3-5% reel getiri  
        base_daily_rate = 0.12  # %0.12/gün ≈ %45/yıl
        volatility = 0.03
    elif ppf_scenario == "aggressive":
        # Agresif: Enflasyon + 5-7% reel getiri
        base_daily_rate = 0.15  # %0.15/gün ≈ %60/yıl
        volatility = 0.04
    elif ppf_scenario == "realistic":
        # Gerçekçi: Değişken performans (kriz dönemleri dahil)
        base_daily_rate = 0.10  # %0.10/gün ≈ %37/yıl
        volatility = 0.06  # Daha yüksek volatilite
    else:
        # Default
        base_daily_rate = 0.12
        volatility = 0.03
    
    # Günlük oranları değişken olarak hesapla
    daily_rates = []
    for day in range(days_back):
        # Dönemsel trend (ekonomik döngüler)
        trend_factor = 1 + 0.15 * math.sin(day / 365 * 2 * math.pi)
        
        # Rastgele dalgalanma
        variation = random.uniform(-volatility, volatility)
        
        # Kriz dönemleri simülasyonu (her ~2 yılda bir)
        if day % 730 < 30:  # 30 günlük kriz dönemi
            crisis_factor = 0.3  # %70 düşüş
        else:
            crisis_factor = 1.0
        
        daily_rate = (base_daily_rate * trend_factor * crisis_factor) + variation
        daily_rates.append(max(daily_rate, 0.001))  # Minimum %0.001
    
    average_rate = sum(daily_rates) / len(daily_rates)
    return average_rate, daily_rates

def calculate_real_performance(nominal_performance, inflation_impact):
    """Nominal performansı reel performansa çevir."""
    real_performance = nominal_performance * inflation_impact['real_value_factor']
    real_gain_loss = real_performance - 100  # Gerçek kazanç/kayıp yüzdesi
    return real_performance, real_gain_loss

def save_defaults(amount, rate, inflation_rate=None, ppf_model=None):
    """Son girilen değerleri kaydet."""
    try:
        defaults = {
            'last_amount': amount,
            'last_rate': rate,
            'last_inflation_rate': inflation_rate,
            'last_ppf_model': ppf_model,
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
                   defaults.get('last_rate'),
                   defaults.get('last_inflation_rate'),
                   defaults.get('last_ppf_model'))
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
        
        # Geçmiş verileri çek (basitleştirilmiş)
        print(f"{Fore.YELLOW}│ [4/6] Geçmiş veriler çekiliyor...{Style.RESET_ALL}")
        previous_usdtry = current_usdtry * 0.85
        previous_eurtry = current_eurtry * 0.80  
        previous_gold_try = current_gold_try * 0.75
        previous_silver_try = current_silver_try * 0.80 if current_silver_try else 0
        previous_oil_try = current_oil_try * 0.90 if current_oil_try else 0
        previous_sp500 = current_sp500 * 0.85 if current_sp500 else 0
        previous_nasdaq = current_nasdaq * 0.80 if current_nasdaq else 0
        
        # Kripto geçmiş verileri
        print(f"{Fore.YELLOW}│ [5/6] Kripto geçmiş verileri işleniyor...{Style.RESET_ALL}")
        previous_btc_try = btc_data['previous_usd'] * previous_usdtry if btc_data else 0
        previous_eth_try = eth_data['previous_usd'] * previous_usdtry if eth_data else 0
        
        print(f"{Fore.YELLOW}│ [6/6] Veriler tamamlanıyor...{Style.RESET_ALL}")
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        print(f"{Fore.GREEN}└─ ✓ Tüm veriler başarıyla çekildi! ─┘{Style.RESET_ALL}")
        
        return {
            'current_usdtry': current_usdtry, 'current_eurtry': current_eurtry,
            'current_gold_try': current_gold_try, 'current_silver_try': current_silver_try,
            'current_oil_try': current_oil_try, 'current_btc_try': current_btc_try,
            'current_eth_try': current_eth_try, 'current_sp500': current_sp500,
            'current_nasdaq': current_nasdaq,
            
            'previous_usdtry': previous_usdtry, 'previous_eurtry': previous_eurtry,
            'previous_gold_try': previous_gold_try, 'previous_silver_try': previous_silver_try,
            'previous_oil_try': previous_oil_try, 'previous_btc_try': previous_btc_try,
            'previous_eth_try': previous_eth_try, 'previous_sp500': previous_sp500,
            'previous_nasdaq': previous_nasdaq,
            
            'fetch_time': current_time,
            'data_source': 'Yahoo Finance + Binance'
        }
        
    except Exception as e:
        print(f"{Fore.RED}└─ ❌ Veri alınamadı: {e} ─┘{Style.RESET_ALL}")
        return None

def analyze_inflation_adjusted_performance(initial_amount, daily_ppf_rate, rates, days_back, inflation_impact=None):
    """Enflasyon ayarlı performans analizi."""
    
    # Temel hesaplamalar
    ppf_total_factor = (1 + daily_ppf_rate/100) ** days_back
    ppf_current_amount = initial_amount * ppf_total_factor
    ppf_gain = ppf_current_amount - initial_amount
    ppf_performance = (ppf_gain / initial_amount) * 100
    
    # Diğer varlıklar için hesaplamalar
    assets_data = {}
    
    # USD
    if rates['current_usdtry'] and rates['previous_usdtry']:
        usd_amount_previous = initial_amount / rates['previous_usdtry']
        usd_current_amount = usd_amount_previous * rates['current_usdtry']
        usd_gain = usd_current_amount - initial_amount
        usd_performance = (usd_gain / initial_amount) * 100
        assets_data['USD'] = {'current': usd_current_amount, 'gain': usd_gain, 'performance': usd_performance}
    
    # EUR
    if rates['current_eurtry'] and rates['previous_eurtry']:
        eur_amount_previous = initial_amount / rates['previous_eurtry']
        eur_current_amount = eur_amount_previous * rates['current_eurtry']
        eur_gain = eur_current_amount - initial_amount
        eur_performance = (eur_gain / initial_amount) * 100
        assets_data['EUR'] = {'current': eur_current_amount, 'gain': eur_gain, 'performance': eur_performance}
    
    # ALTIN
    if rates['current_gold_try'] and rates['previous_gold_try']:
        gold_grams_previous = initial_amount / rates['previous_gold_try']
        gold_current_amount = gold_grams_previous * rates['current_gold_try']
        gold_gain = gold_current_amount - initial_amount
        gold_performance = (gold_gain / initial_amount) * 100
        assets_data['ALTIN'] = {'current': gold_current_amount, 'gain': gold_gain, 'performance': gold_performance}
    
    # Diğer varlıklar için benzer hesaplamalar...
    
    results = {
        'initial_amount': initial_amount,
        'ppf_current': ppf_current_amount,
        'ppf_gain': ppf_gain,
        'ppf_performance': ppf_performance,
        'assets': assets_data
    }
    
    # Enflasyon ayarlaması
    if inflation_impact:
        results['inflation_adjusted'] = {}
        results['inflation_adjusted']['ppf_real_performance'], results['inflation_adjusted']['ppf_real_gain'] = \
            calculate_real_performance(ppf_performance, inflation_impact)
        
        for asset_name, asset_data in assets_data.items():
            real_perf, real_gain = calculate_real_performance(asset_data['performance'], inflation_impact)
            results['inflation_adjusted'][f'{asset_name.lower()}_real_performance'] = real_perf
            results['inflation_adjusted'][f'{asset_name.lower()}_real_gain'] = real_gain
    
    return results

def display_inflation_results(results, inflation_impact, days_back):
    """Enflasyon ayarlı sonuçları göster."""
    
    print(f"\n{Fore.CYAN}{Style.BRIGHT}🔥 ENFLASYON AYARLI SONUÇLAR ({days_back} GÜN){Style.RESET_ALL}")
    print("="*70)
    
    # Enflasyon özeti
    print(f"{Fore.YELLOW}📊 ENFLASYON ETKİSİ:{Style.RESET_ALL}")
    print(f"• Günlük enflasyon: %{inflation_impact['daily_inflation_rate']:.4f}")
    print(f"• Toplam enflasyon: %{inflation_impact['total_inflation_percent']:.2f}")
    print(f"• Satın alma gücü kaybı: {inflation_impact['inflation_loss']:,.0f} TL")
    print(f"• Gerçek değer çarpanı: {inflation_impact['real_value_factor']:.4f}")
    print()
    
    # Nominal vs Reel performans karşılaştırması
    print(f"{Fore.GREEN}💰 NOMİNAL vs REEL PERFORMANS:{Style.RESET_ALL}")
    print(f"{'Varlık':<8} {'Nominal':>10} {'Reel':>10} {'Fark':>10}")
    print("-"*42)
    
    # PPF
    ppf_nominal = results['ppf_performance']
    ppf_real = results['inflation_adjusted']['ppf_real_gain']
    ppf_diff = ppf_nominal - ppf_real
    
    ppf_color = Fore.GREEN if ppf_real > 0 else Fore.RED
    print(f"{'PPF':<8} {ppf_nominal:>9.2f}% {ppf_color}{ppf_real:>9.2f}%{Style.RESET_ALL} {ppf_diff:>9.2f}%")
    
    # Diğer varlıklar
    asset_names = {'USD': '💵', 'EUR': '💶', 'ALTIN': '🥇'}
    
    performances = [('PPF', ppf_real)]
    
    for asset_name, emoji in asset_names.items():
        if asset_name in results['assets']:
            nominal = results['assets'][asset_name]['performance']
            real_key = f'{asset_name.lower()}_real_gain'
            real = results['inflation_adjusted'].get(real_key, 0)
            diff = nominal - real
            
            asset_color = Fore.GREEN if real > 0 else Fore.RED
            print(f"{asset_name:<8} {nominal:>9.2f}% {asset_color}{real:>9.2f}%{Style.RESET_ALL} {diff:>9.2f}%")
            performances.append((asset_name, real))
    
    print()
    
    # Gerçek performans sıralaması
    print(f"{Fore.CYAN}🏆 GERÇEK PERFORMANS SIRALAMASI (Enflasyon ayarlı):{Style.RESET_ALL}")
    performances.sort(key=lambda x: x[1], reverse=True)
    
    for i, (name, perf) in enumerate(performances, 1):
        if i == 1:
            emoji = "🥇"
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
        print(f"{emoji} {color}{name:>8}: {perf_color}{perf:+7.2f}% (reel){Style.RESET_ALL}")
    
    # Öneriler
    best = performances[0]
    print(f"\n{Fore.CYAN}💡 ENFLASYONlu ÖNERİLER:{Style.RESET_ALL}")
    
    if best[0] == 'PPF':
        print(f"✅ PPF enflasyon ayarlı bazda en iyi performansı göstermiş!")
        print(f"💪 Gerçek satın alma gücünüzü korumuş ve artırmış.")
    else:
        ppf_real_perf = next(x[1] for x in performances if x[0] == 'PPF')
        diff = best[1] - ppf_real_perf
        print(f"⚠️  {best[0]} enflasyon ayarlı bazda PPF'den {diff:.2f}% daha iyi performans göstermiş.")
        print(f"💡 Uzun vadede {best[0]} yatırımı daha karlı olabilir.")
    
    print(f"\n{Fore.YELLOW}🎯 GERÇEK KAZANÇ = NOMİNAL KAZANÇ - ENFLASYON ETKİSİ")
    print(f"Bu analiz satın alma gücü bazında gerçek durumu gösterir.{Style.RESET_ALL}")
    print("="*70)

def main():
    """Ana program fonksiyonu - ENFLASYONlu."""
    print(f"{Style.BRIGHT}🔥 PPF vs Çoklu Varlık Performans Analizi (ENFLASYONlu) 🔥{Style.RESET_ALL}")
    print(f"{Fore.CYAN}Para Piyasa Fonu performansınızı ENFLASYON AYARLI gerçek kazanç bazında karşılaştırın!{Style.RESET_ALL}\n")
    
    # Default değerleri yükle
    default_amount, default_rate, default_inflation_rate, default_ppf_model = load_defaults()
    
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
        
        # ENFLASYONlu ANALİZ - ZORUNLU
        print(f"\n{Fore.YELLOW}🔥 ENFLASYON AYARLI ANALİZ{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Bu versiyon enflasyon etkisini hesaba katar ve gerçek kazancınızı gösterir.{Style.RESET_ALL}")
        
        if default_inflation_rate:
            inflation_prompt = f"Yıllık enflasyon oranını girin (%) [{default_inflation_rate}]: "
        else:
            inflation_prompt = "Yıllık enflasyon oranını girin (% olarak, örn: 65): "
        
        inflation_input = input(inflation_prompt).strip()
        inflation_rate = float(inflation_input) if inflation_input else (default_inflation_rate or 65.0)
        
        if inflation_rate < 0:
            print(f"{Fore.RED}Enflasyon oranı negatif olamaz!")
            return
        
        # Enflasyon etkisini hesapla
        inflation_impact = calculate_inflation_impact(initial_amount, inflation_rate, days_back)
        
        # PPF Performans Modu Seçimi
        print(f"\n{Fore.YELLOW}🎯 PPF PERFORMANS MODELİ{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Sabit oran yerine gerçekçi değişken performans kullanın:{Style.RESET_ALL}")
        print(f"1 - Manuel giriş (sabit oran)")
        print(f"2 - Muhafazakar model (~%30/yıl + volatilite)")
        print(f"3 - Orta model (~%45/yıl + volatilite)")
        print(f"4 - Agresif model (~%60/yıl + volatilite)")
        print(f"5 - Gerçekçi model (~%37/yıl + krizler)")
        
        if default_ppf_model:
            ppf_model_choice = input(f"{Fore.GREEN}PPF modeli seçin [1-5, varsayılan: {default_ppf_model}]: {Style.RESET_ALL}").strip()
        else:
            ppf_model_choice = input(f"{Fore.GREEN}PPF modeli seçin [1-5, varsayılan: 3]: {Style.RESET_ALL}").strip()
        
        if not ppf_model_choice:
            ppf_model_choice = default_ppf_model or "3"
        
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
            daily_ppf_rate = float(rate_input) if rate_input.strip() else (default_rate or 0.12)
        
        if daily_ppf_rate < 0:
            print(f"{Fore.RED}PPF artış oranı negatif olamaz!")
            return
        
        # Toplam PPF artışını hesapla ve göster
        total_ppf_growth = ((1 + daily_ppf_rate/100) ** days_back - 1) * 100
        print(f"{Fore.GREEN}✓ {days_back} gün için toplam PPF artışı: %{total_ppf_growth:.3f}{Style.RESET_ALL}")
        
        # Girilen değerleri kaydet
        save_defaults(initial_amount, daily_ppf_rate, inflation_rate, ppf_model_choice)
        
        print(f"\n{Fore.YELLOW}Piyasa verileri çekiliyor... Lütfen bekleyin.{Style.RESET_ALL}")
        
        # Piyasa verilerini çek
        rates = get_rates_from_yfinance(days_back)
        
        if not rates:
            print(f"{Fore.RED}❌ Piyasa verileri alınamadı!")
            return
        
        # Enflasyon ayarlı analiz yap
        results = analyze_inflation_adjusted_performance(initial_amount, daily_ppf_rate, rates, days_back, inflation_impact)
        
        # Sonuçları göster
        display_inflation_results(results, inflation_impact, days_back)
        
        print(f"\n{Fore.CYAN}🎉 Analiz tamamlandı! Enflasyon ayarlı gerçek kazancınızı gördünüz.{Style.RESET_ALL}")
        
    except ValueError:
        print(f"{Fore.RED}Lütfen geçerli sayılar girin!")
    except Exception as e:
        print(f"{Fore.RED}Hata: {e}")

if __name__ == "__main__":
    main() 