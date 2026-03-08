"""
Veri Kaynaklarının Tarihi Sınırlarını Test Eden Script
====================================================

Bu script, Yahoo Finance ve Binance'dan ne kadar geriye gidebileceğimizi test eder.
"""

import yfinance as yf
import requests
from datetime import datetime, timedelta
import json

def test_yahoo_finance_limits():
    """Yahoo Finance verilerinin tarihi sınırlarını test eder."""
    print("🔍 YAHOO FINANCE TARİHİ SINIRLAR")
    print("="*50)
    
    # Test edilecek ticker'lar
    tickers = {
        "USD/TRY": "USDTRY=X",
        "EUR/TRY": "EURTRY=X", 
        "ALTIN": "GC=F",
        "GÜMÜŞ": "SI=F",
        "PETROL": "CL=F",
        "S&P 500": "^GSPC",
        "NASDAQ": "^NDX"
    }
    
    # Farklı zaman dilimlerini test et
    test_periods = [
        (30, "30 gün"),
        (90, "3 ay"),
        (365, "1 yıl"), 
        (365*2, "2 yıl"),
        (365*5, "5 yıl"),
        (365*10, "10 yıl"),
        (365*20, "20 yıl")
    ]
    
    results = {}
    
    for name, ticker in tickers.items():
        print(f"\n📊 {name} ({ticker}) test ediliyor...")
        results[name] = {}
        
        for days, desc in test_periods:
            try:
                end_date = datetime.now()
                start_date = end_date - timedelta(days=days)
                
                stock = yf.Ticker(ticker)
                hist = stock.history(start=start_date, end=end_date)
                
                if len(hist) > 0:
                    oldest_date = hist.index[0].strftime('%Y-%m-%d')
                    data_count = len(hist)
                    results[name][desc] = {
                        'success': True,
                        'oldest_date': oldest_date,
                        'data_count': data_count
                    }
                    print(f"  ✅ {desc}: {data_count} veri noktası (en eski: {oldest_date})")
                else:
                    results[name][desc] = {'success': False}
                    print(f"  ❌ {desc}: Veri bulunamadı")
                    
            except Exception as e:
                results[name][desc] = {'success': False, 'error': str(e)}
                print(f"  ❌ {desc}: Hata - {e}")
    
    return results

def test_binance_limits():
    """Binance verilerinin tarihi sınırlarını test eder."""
    print("\n\n🔍 BINANCE TARİHİ SINIRLAR") 
    print("="*50)
    
    cryptos = ["BTC", "ETH"]
    test_periods = [
        (30, "30 gün"),
        (90, "3 ay"), 
        (365, "1 yıl"),
        (365*2, "2 yıl"),
        (365*3, "3 yıl"),
        (365*5, "5 yıl")
    ]
    
    results = {}
    
    for crypto in cryptos:
        print(f"\n₿ {crypto}/USDT test ediliyor...")
        results[crypto] = {}
        
        for days, desc in test_periods:
            try:
                end_time = int(datetime.now().timestamp() * 1000)
                start_time = end_time - (days * 24 * 60 * 60 * 1000)
                
                url = f"https://api.binance.com/api/v3/klines?symbol={crypto}USDT&interval=1d&startTime={start_time}&endTime={end_time}&limit=1000"
                response = requests.get(url, timeout=10)
                
                if response.status_code == 200:
                    klines_data = response.json()
                    
                    if klines_data and len(klines_data) > 0:
                        oldest_timestamp = klines_data[0][0] / 1000
                        oldest_date = datetime.fromtimestamp(oldest_timestamp).strftime('%Y-%m-%d')
                        data_count = len(klines_data)
                        
                        results[crypto][desc] = {
                            'success': True,
                            'oldest_date': oldest_date,
                            'data_count': data_count
                        }
                        print(f"  ✅ {desc}: {data_count} veri noktası (en eski: {oldest_date})")
                    else:
                        results[crypto][desc] = {'success': False}
                        print(f"  ❌ {desc}: Veri bulunamadı")
                else:
                    results[crypto][desc] = {'success': False, 'error': f"HTTP {response.status_code}"}
                    print(f"  ❌ {desc}: HTTP {response.status_code}")
                    
            except Exception as e:
                results[crypto][desc] = {'success': False, 'error': str(e)}
                print(f"  ❌ {desc}: Hata - {e}")
    
    return results

def analyze_limits(yahoo_results, binance_results):
    """Sonuçları analiz eder ve önerileri verir."""
    print("\n\n📋 ANALİZ SONUÇLARI")
    print("="*50)
    
    # En uzun süreli veri kaynaklarını bul
    max_periods = {}
    
    # Yahoo Finance analizi
    print(f"\n🏦 YAHOO FINANCE LİMİTLERİ:")
    for asset, periods in yahoo_results.items():
        successful_periods = []
        for period, result in periods.items():
            if result.get('success', False):
                successful_periods.append(period)
        
        if successful_periods:
            max_period = successful_periods[-1]  # En son başarılı olan en uzun
            max_periods[asset] = max_period
            print(f"  {asset}: {max_period} geriye gidebilir")
        else:
            print(f"  {asset}: Veri alınamadı")
    
    # Binance analizi
    print(f"\n₿ BINANCE LİMİTLERİ:")
    for crypto, periods in binance_results.items():
        successful_periods = []
        for period, result in periods.items():
            if result.get('success', False):
                successful_periods.append(period)
        
        if successful_periods:
            max_period = successful_periods[-1]
            max_periods[f"{crypto} (Binance)"] = max_period
            print(f"  {crypto}: {max_period} geriye gidebilir")
        else:
            print(f"  {crypto}: Veri alınamadı")
    
    # Genel öneriler
    print(f"\n💡 ÖNERİLER:")
    
    # En kısıtlayıcı faktörü bul
    all_assets = list(max_periods.keys())
    if all_assets:
        # Genelde en güvenli süreler
        print(f"• 🔒 Güvenli aralık: 30 gün - 1 yıl (tüm varlıklar için mevcut)")
        print(f"• ⚠️  1-5 yıl: Çoğu varlık için mevcut, test önerilen")
        print(f"• 🚫 5+ yıl: Bazı varlıklar için sınırlı, dikkatli kullanın")
    
    print(f"\n📊 PROGRAM İÇİN MAX ÖNERİ:")
    print(f"• Günlük kullanım: 1-365 gün arası")
    print(f"• Analiz amaçlı: 30-730 gün arası") 
    print(f"• Araştırma: 365-1825 gün arası (5 yıl)")
    
    return max_periods

def main():
    """Ana test fonksiyonu."""
    print("🧪 VERİ KAYNAKLARI TARİHİ SINIR TESTİ")
    print("="*60)
    print("Bu test, PPF analiz programında ne kadar geriye gidebileceğinizi gösterir.\n")
    
    # Yahoo Finance testleri
    yahoo_results = test_yahoo_finance_limits()
    
    # Binance testleri
    binance_results = test_binance_limits()
    
    # Analiz ve öneriler
    limits = analyze_limits(yahoo_results, binance_results)
    
    # JSON olarak kaydet
    all_results = {
        'test_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'yahoo_finance': yahoo_results,
        'binance': binance_results,
        'recommended_limits': limits
    }
    
    with open('historical_limits_test.json', 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\n💾 Sonuçlar 'historical_limits_test.json' dosyasına kaydedildi.")
    print("="*60)

if __name__ == "__main__":
    main() 