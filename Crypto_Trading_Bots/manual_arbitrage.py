#!/usr/bin/env python3
"""
Manuel Arbitraj Hesaplayıcı - Gerçek Binance Fiyatlarıyla
"""

import requests
import time
import json
import os
from typing import Dict, Optional

# Binance API URL'leri
BINANCE_API = "https://api.binance.com"

# Yalnızca bu coinler arasında hesap yapılacak
ALLOWED_COINS = ["BTC", "USDT", "USDC", "ETH", "PAXG", "BNB"]

def infer_user_coins() -> list:
    """Portföy dosyalarından eldeki coinleri algıla ve ALLOWED_COINS ile kesişimini döndür.

    Desteklenen dosyalar: real_portfolio.json, virtual_portfolio.json
    Sembol ayrıştırma: "BTCUSDT" → {"BTC", "USDT"}
    """
    portfolio_files = [
        os.path.join(os.getcwd(), "real_portfolio.json"),
        os.path.join(os.getcwd(), "virtual_portfolio.json"),
    ]

    owned: set = set()

    for path in portfolio_files:
        try:
            if not os.path.isfile(path):
                continue
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            positions = data.get("positions", []) or []
            for pos in positions:
                sym = str(pos.get("symbol", "")).upper()
                if not sym:
                    continue
                # Tipik formatlar: BTCUSDT, ETHUSDC
                for quote in ("USDT", "USDC"):
                    if sym.endswith(quote) and len(sym) > len(quote):
                        base = sym[:-len(quote)]
                        # Bazı tuhaf semboller (örn. 1000000BOB) olabilir, yine de al
                        owned.add(base)
                        owned.add(quote)
                        break
        except Exception:
            # Portföy okunamazsa sessizce geç
            continue

    # Sadece izin verilen coinlerle kesişim
    filtered = [c for c in ALLOWED_COINS if c in owned]

    # Eğer kesişim boşsa, izin verilenlerden USDT hariç default listeyi kullan
    if not filtered:
        filtered = [c for c in ALLOWED_COINS if c != "USDT"]

    # USDT'yi ara coin olarak döngülere dahil etmeyeceğiz, ama elde bulunsun diye döndürmeye devam edebiliriz
    return filtered

def fetch_binance_prices() -> Dict[str, float]:
    """Binance'den gerçek zamanlı fiyatları çek (bid fiyatlarıyla)"""
    print("📡 Binance'den güncel bid fiyatları çekiliyor...")
    
    try:
        # Bid fiyatlarını al (gerçek satış fiyatları)
        response = requests.get(f"{BINANCE_API}/api/v3/ticker/bookTicker", timeout=10)
        response.raise_for_status()
        data = response.json()
        
        prices = {}
        for item in data:
            symbol = item['symbol']
            # Bid fiyatını kullan (satış yapacağımız fiyat)
            bid_price = float(item['bidPrice'])
            if bid_price > 0:
                prices[symbol] = bid_price
        
        print(f"✅ {len(prices)} parite bid fiyatı başarıyla alındı")
        print("💡 Bid fiyatları kullanılıyor (gerçek satış fiyatları)")
        return prices
        
    except requests.exceptions.RequestException as e:
        print(f"❌ API Hatası: {e}")
        print("⚠️  Yedek fiyat verilerine geri dönülüyor...")
        return get_fallback_prices()
    except Exception as e:
        print(f"❌ Beklenmeyen hata: {e}")
        print("⚠️  Yedek fiyat verilerine geri dönülüyor...")
        return get_fallback_prices()

def get_fallback_prices() -> Dict[str, float]:
    """API başarısız olursa kullanılacak yedek fiyatlar"""
    return {
        # Major coinlerin USDT fiyatları (yedek değerler)
        'BTCUSDT': 113500.0,
        'ETHUSDT': 4015.0,
        'BNBUSDT': 1045.0,
        'SOLUSDT': 215.0,
        'XRPUSDT': 2.75,
        'ADAUSDT': 1.08,
        'DOGEUSDT': 0.42,
        'AVAXUSDT': 52.0,
        'LINKUSDT': 23.5,
        'DOTUSDT': 8.9,
        
        # Cross pariteleri (yedek değerler)
        'ETHBTC': 0.0354,
        'BNBBTC': 0.0092,
        'SOLBTC': 0.00189,
        'ADABTC': 0.0000095,
        'BNBETH': 0.260,
        'SOLETH': 0.0535,
        'ADAETH': 0.000269,
        'XRPETH': 0.000685,
    }

# Başlangıçta fiyatları çek
prices = fetch_binance_prices()

def calculate_arbitrage_2(coin1, coin2, start_usdt=100):
    """2'li arbitraj hesaplaması: USDT → coin1 → coin2 → USDT"""
    
    print(f"\n=== ARBİTRAJ HESABI (2'Lİ) ===")
    print(f"Rota: USDT → {coin1} → {coin2} → USDT")
    print(f"Başlangıç: {start_usdt} USDT")
    
    fee = 0.00075  # %0.075 komisyon (BNB ile indirim)
    current_amount = start_usdt
    
    # 1. USDT → coin1
    coin1_price = prices.get(f'{coin1}USDT')
    if not coin1_price:
        print(f"[ERROR] {coin1}/USDT fiyatı bulunamadı")
        return None
    
    coin1_amount = (current_amount / coin1_price) * (1 - fee)
    print(f"1. {current_amount:.2f} USDT → {coin1_amount:.6f} {coin1} (fiyat: {coin1_price})")
    
    # 2. coin1 → coin2
    rate_12 = get_conversion_rate(coin1, coin2)
    if not rate_12:
        print(f"[ERROR] {coin1}/{coin2} dönüşümü bulunamadı")
        return None
    
    coin2_amount = coin1_amount * rate_12 * (1 - fee)
    print(f"2. {coin1_amount:.6f} {coin1} → {coin2_amount:.6f} {coin2} (oran: {rate_12:.8f})")
    
    # 3. coin2 → USDT
    coin2_price = prices.get(f'{coin2}USDT')
    if not coin2_price:
        print(f"[ERROR] {coin2}/USDT fiyatı bulunamadı")
        return None
    
    final_usdt = coin2_amount * coin2_price * (1 - fee)
    print(f"3. {coin2_amount:.6f} {coin2} → {final_usdt:.4f} USDT (fiyat: {coin2_price})")
    
    # Sonuç
    profit = final_usdt - start_usdt
    profit_pct = (profit / start_usdt) * 100
    
    print(f"\n📊 SONUÇ:")
    print(f"Başlangıç: {start_usdt:.2f} USDT")
    print(f"Sonuç: {final_usdt:.4f} USDT")
    
    if profit > 0:
        print(f"[PROFIT] KAR: +{profit:.4f} USDT (%{profit_pct:+.3f})")
    else:
        print(f"[LOSS] ZARAR: {profit:.4f} USDT (%{profit_pct:+.3f})")
    
    return {
        'cycle': f"USDT→{coin1}→{coin2}→USDT",
        'profit': profit,
        'profit_pct': profit_pct,
        'final_usdt': final_usdt
    }

def calculate_arbitrage(coin1, coin2, coin3, start_usdt=100):
    """3'lü arbitraj hesaplaması: USDT → coin1 → coin2 → coin3 → USDT"""
    
    print(f"\n=== ARBİTRAJ HESABI ===")
    print(f"Rota: USDT → {coin1} → {coin2} → {coin3} → USDT")
    print(f"Başlangıç: {start_usdt} USDT")
    
    fee = 0.00075  # %0.075 komisyon (BNB ile indirim)
    current_amount = start_usdt
    
    # 1. USDT → coin1
    coin1_price = prices.get(f'{coin1}USDT')
    if not coin1_price:
        print(f"[ERROR] {coin1}/USDT fiyatı bulunamadı")
        return None
    
    coin1_amount = (current_amount / coin1_price) * (1 - fee)
    print(f"1. {current_amount:.2f} USDT → {coin1_amount:.6f} {coin1} (fiyat: {coin1_price})")
    
    # 2. coin1 → coin2
    rate_12 = get_conversion_rate(coin1, coin2)
    if not rate_12:
        print(f"[ERROR] {coin1}/{coin2} dönüşümü bulunamadı")
        return None
    
    coin2_amount = coin1_amount * rate_12 * (1 - fee)
    print(f"2. {coin1_amount:.6f} {coin1} → {coin2_amount:.6f} {coin2} (oran: {rate_12:.8f})")
    
    # 3. coin2 → coin3
    rate_23 = get_conversion_rate(coin2, coin3)
    if not rate_23:
        print(f"[ERROR] {coin2}/{coin3} dönüşümü bulunamadı")
        return None
    
    coin3_amount = coin2_amount * rate_23 * (1 - fee)
    print(f"3. {coin2_amount:.6f} {coin2} → {coin3_amount:.6f} {coin3} (oran: {rate_23:.8f})")
    
    # 4. coin3 → USDT
    coin3_price = prices.get(f'{coin3}USDT')
    if not coin3_price:
        print(f"[ERROR] {coin3}/USDT fiyatı bulunamadı")
        return None
    
    final_usdt = coin3_amount * coin3_price * (1 - fee)
    print(f"4. {coin3_amount:.6f} {coin3} → {final_usdt:.4f} USDT (fiyat: {coin3_price})")
    
    # Sonuç
    profit = final_usdt - start_usdt
    profit_pct = (profit / start_usdt) * 100
    
    print(f"\n📊 SONUÇ:")
    print(f"Başlangıç: {start_usdt:.2f} USDT")
    print(f"Sonuç: {final_usdt:.4f} USDT")
    
    if profit > 0:
        print(f"[PROFIT] KAR: +{profit:.4f} USDT (%{profit_pct:+.3f})")
    else:
        print(f"[LOSS] ZARAR: {profit:.4f} USDT (%{profit_pct:+.3f})")
    
    return {
        'cycle': f"USDT→{coin1}→{coin2}→{coin3}→USDT",
        'profit': profit,
        'profit_pct': profit_pct,
        'final_usdt': final_usdt
    }

def get_conversion_rate(from_coin, to_coin):
    """İki coin arası dönüşüm oranı"""
    if from_coin == to_coin:
        return 1.0
    
    # Doğrudan parite
    direct = f'{from_coin}{to_coin}'
    if direct in prices:
        return prices[direct]
    
    # Ters parite
    reverse = f'{to_coin}{from_coin}'
    if reverse in prices:
        return 1.0 / prices[reverse]
    
    # USDT üzerinden
    from_usdt = f'{from_coin}USDT'
    to_usdt = f'{to_coin}USDT'
    
    if from_usdt in prices and to_usdt in prices:
        return prices[from_usdt] / prices[to_usdt]
    
    return None

def refresh_prices():
    """Fiyatları yenile"""
    global prices
    print("\n🔄 Fiyatlar yenileniyor...")
    prices = fetch_binance_prices()

def get_top_volume_coins(limit=10):
    """En yüksek hacimli coinleri otomatik seç"""
    print("📊 En hacimli coinler belirleniyor...")
    
    try:
        # 24 saatlik hacim verilerini al
        response = requests.get(f"{BINANCE_API}/api/v3/ticker/24hr", timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # USDT çiftlerini filtrele ve hacme göre sırala
        usdt_pairs = []
        for item in data:
            if item['symbol'].endswith('USDT') and float(item['quoteVolume']) > 0:
                symbol = item['symbol'].replace('USDT', '')
                # Stablecoinları hariç tut
                if symbol not in ['USDC', 'BUSD', 'TUSD', 'FDUSD', 'DAI']:
                    usdt_pairs.append({
                        'symbol': symbol,
                        'volume': float(item['quoteVolume']),
                        'price': float(item['lastPrice'])
                    })
        
        # Hacme göre sırala ve en büyük N tanesini al
        usdt_pairs.sort(key=lambda x: x['volume'], reverse=True)
        top_coins = [pair['symbol'] for pair in usdt_pairs[:limit]]
        
        print(f"✅ En hacimli {len(top_coins)} coin seçildi:")
        for i, coin in enumerate(top_coins, 1):
            volume_m = usdt_pairs[i-1]['volume'] / 1_000_000
            print(f"  {i:2d}. {coin:<6} (Hacim: ${volume_m:,.0f}M)")
        
        return top_coins
        
    except Exception as e:
        print(f"❌ Hacim verisi alınamadı: {e}")
        print("⚠️  Varsayılan coinlere geri dönülüyor...")
        return ['BTC', 'ETH', 'BNB', 'SOL', 'ADA', 'XRP', 'DOGE', 'AVAX', 'LINK', 'DOT']

def generate_test_cycles(coins, max_cycles=10):
    """Seçilen coinlerle test döngüleri oluştur.

    Not: USDT ara para birimi olduğu için USDT bu döngülere dahil edilmez.
    """
    from itertools import combinations

    # USDT'yi hariç tut
    coins_no_usdt = [c for c in coins if c != 'USDT']

    cycles = []

    # 2'li döngüler ekle (daha az komisyon)
    for i in range(min(5, len(coins_no_usdt))):
        for j in range(i+1, min(5, len(coins_no_usdt))):
            cycles.append((coins_no_usdt[i], coins_no_usdt[j]))  # 2'li döngü

    # 3'lü kombinasyonları oluştur
    for combo in combinations(coins_no_usdt[:6], 3):  # İlk 6 coinden 3'lü kombinasyonlar
        cycles.append(combo)
        if len(cycles) >= max_cycles:
            break

    return cycles[:max_cycles]

def main():
    print("🚀 GERÇEK ZAMANLı ARBITRAJ HESAPLAYICI")
    print("Binance'den canlı fiyatlarla üçlü arbitraj testi")
    print("Test miktarı: 100 USDT")
    
    # Başlangıçta fiyat durumunu göster
    total_pairs = len(prices)
    usdt_pairs = len([p for p in prices.keys() if p.endswith('USDT')])
    print(f"📊 Toplam {total_pairs} parite yüklendi ({usdt_pairs} USDT çifti)")
    
    # Dinamik coin seçimi: eldeki coinler ∩ ALLOWED_COINS
    print(f"\n" + "="*50)
    selected_coins = infer_user_coins()
    # Son kullanıcı talebi gereği sadece BTC, USDT, USDC, ETH, PAXG, BNB
    # eldeki coinlerle sınırlı. Eğer boşsa default olarak BTC, ETH, PAXG, BNB kullanılacak.
    print(f"Kullanılacak coinler: {', '.join(selected_coins)}")
    test_cycles = generate_test_cycles(selected_coins, 10)
    
    print(f"\n🔄 Test edilecek {len(test_cycles)} döngü:")
    for i, cycle in enumerate(test_cycles, 1):
        print(f"  {i:2d}. USDT → {' → '.join(cycle)} → USDT")
    
    results = []
    
    print(f"\n{len(test_cycles)} farklı döngü test ediliyor...")
    
    for i, cycle in enumerate(test_cycles, 1):
        print(f"\n{'='*50}")
        print(f"TEST {i}/{len(test_cycles)}")
        
        if len(cycle) == 2:
            # 2'li döngü
            result = calculate_arbitrage_2(cycle[0], cycle[1], 100)
        else:
            # 3'lü döngü
            result = calculate_arbitrage(cycle[0], cycle[1], cycle[2], 100)
            
        if result:
            results.append(result)
    
    # Özet
    if results:
        print(f"\n{'='*50}")
        print("📈 GENEL ÖZET")
        print(f"{'='*50}")
        
        results.sort(key=lambda x: x['profit'], reverse=True)
        
        print("\n🏆 EN İYİ 3 FIRSAT:")
        for i, r in enumerate(results[:3], 1):
            status = "KÂR" if r['profit'] > 0 else "ZARAR"
            print(f"  {i}. {r['cycle']}")
            print(f"     {status}: {r['profit']:+.4f} USDT (%{r['profit_pct']:+.3f})")
        
        print("\n📉 EN KÖTÜ 3 SONUÇ:")
        for i, r in enumerate(results[-3:], 1):
            print(f"  {i}. {r['cycle']}")
            print(f"     ZARAR: {r['profit']:+.4f} USDT (%{r['profit_pct']:+.3f})")
        
        # İstatistik
        profitable = len([r for r in results if r['profit'] > 0])
        total = len(results)
        
        print(f"\n📊 İSTATİSTİK:")
        print(f"Toplam test: {total}")
        print(f"Kârlı: {profitable}")
        print(f"Zararlı: {total - profitable}")
        print(f"Kârlılık oranı: %{(profitable/total)*100:.1f}")
        
        if results:
            print(f"En iyi: {results[0]['profit']:+.4f} USDT")
            print(f"En kötü: {results[-1]['profit']:+.4f} USDT")
    
    print(f"\n💡 NOT: Bu hesaplamalar Binance'den çekilen gerçek fiyatlarla yapılmıştır.")
    print(f"Gerçek işlemlerde spread, slippage ve piyasa koşulları değişebilir.")
    print(f"⚠️  Arbitraj fırsatları çok hızlı kaybolabilir!")
    
    # Fiyatları yenileme seçeneği
    while True:
        choice = input(f"\n🔄 Fiyatları yenileyip tekrar test etmek ister misiniz? (e/h): ").lower().strip()
        if choice == 'e':
            refresh_prices()
            main()  # Tekrar çalıştır
            break
        elif choice == 'h':
            print("👋 Görüşmek üzere!")
            break
        else:
            print("Lütfen 'e' (evet) veya 'h' (hayır) yazın.")

if __name__ == "__main__":
    main()
