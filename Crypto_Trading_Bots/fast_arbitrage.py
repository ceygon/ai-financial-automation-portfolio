#!/usr/bin/env python3
"""
Hızlı Arbitraj Analizi - En Hacimli 20 Coin + USDT
100 USDT ile tüm üçlü arbitraj kombinasyonlarını test eder
"""

import requests
import time
from itertools import permutations

def get_top_volume_coins(limit=20):
    """En yüksek hacimli coinleri al"""
    print("[INFO] En hacimli coinler çekiliyor...")
    
    url = "https://api.binance.com/api/v3/ticker/24hr"
    response = requests.get(url, timeout=10)
    data = response.json()
    
    # USDT çiftlerini filtrele ve hacme göre sırala
    usdt_pairs = []
    for item in data:
        if item['symbol'].endswith('USDT') and float(item['quoteVolume']) > 0:
            symbol = item['symbol'].replace('USDT', '')
            # Bazı özel tokenları hariç tut
            if symbol not in ['USDC', 'BUSD', 'TUSD', 'FDUSD']:
                usdt_pairs.append({
                    'symbol': symbol,
                    'volume': float(item['quoteVolume']),
                    'price': float(item['lastPrice'])
                })
    
    # Hacme göre sırala ve en büyük 20'sini al
    usdt_pairs.sort(key=lambda x: x['volume'], reverse=True)
    top_coins = [pair['symbol'] for pair in usdt_pairs[:limit]]
    
    # USDT'yi de ekle
    if 'USDT' not in top_coins:
        top_coins.append('USDT')
    
    print(f"[INFO] En hacimli {len(top_coins)} coin: {', '.join(top_coins[:10])}...")
    return top_coins

def get_all_prices():
    """Tüm parite fiyatlarını al"""
    print("[INFO] Parite fiyatları çekiliyor...")
    
    url = "https://api.binance.com/api/v3/ticker/price"
    response = requests.get(url, timeout=10)
    data = response.json()
    
    prices = {}
    for item in data:
        prices[item['symbol']] = float(item['price'])
    
    print(f"[INFO] {len(prices)} parite fiyatı alındı")
    return prices

def test_arbitrage_cycle(coin1, coin2, coin3, amount_usdt, prices, fee_rate=0.001):
    """3'lü arbitraj döngüsünü test et: coin1 -> coin2 -> coin3 -> coin1"""
    
    # Başlangıç miktarı (USDT cinsinden)
    if coin1 == 'USDT':
        start_amount = amount_usdt
    else:
        coin1_price = prices.get(f"{coin1}USDT")
        if not coin1_price:
            return None
        start_amount = amount_usdt / coin1_price
    
    current_amount = start_amount
    steps = []
    
    # Adım 1: coin1 -> coin2
    if coin1 == coin2:
        return None
    
    conversion_rate = get_conversion_rate(coin1, coin2, prices)
    if not conversion_rate:
        return None
    
    new_amount = current_amount * conversion_rate * (1 - fee_rate)
    steps.append(f"{current_amount:.6f} {coin1} → {new_amount:.6f} {coin2}")
    current_amount = new_amount
    
    # Adım 2: coin2 -> coin3  
    if coin2 == coin3:
        return None
        
    conversion_rate = get_conversion_rate(coin2, coin3, prices)
    if not conversion_rate:
        return None
    
    new_amount = current_amount * conversion_rate * (1 - fee_rate)
    steps.append(f"{current_amount:.6f} {coin2} → {new_amount:.6f} {coin3}")
    current_amount = new_amount
    
    # Adım 3: coin3 -> coin1
    if coin3 == coin1:
        return None
        
    conversion_rate = get_conversion_rate(coin3, coin1, prices)
    if not conversion_rate:
        return None
    
    final_amount = current_amount * conversion_rate * (1 - fee_rate)
    steps.append(f"{current_amount:.6f} {coin3} → {final_amount:.6f} {coin1}")
    
    # USDT değerlerini hesapla
    if coin1 == 'USDT':
        initial_usdt = start_amount
        final_usdt = final_amount
    else:
        coin1_price = prices.get(f"{coin1}USDT", 0)
        initial_usdt = start_amount * coin1_price
        final_usdt = final_amount * coin1_price
    
    profit_usdt = final_usdt - initial_usdt
    profit_percent = (profit_usdt / initial_usdt) * 100 if initial_usdt > 0 else 0
    
    return {
        'cycle': f"{coin1} → {coin2} → {coin3} → {coin1}",
        'initial_amount': start_amount,
        'final_amount': final_amount,
        'initial_usdt': initial_usdt,
        'final_usdt': final_usdt,
        'profit_usdt': profit_usdt,
        'profit_percent': profit_percent,
        'steps': steps
    }

def get_conversion_rate(from_coin, to_coin, prices):
    """İki coin arası dönüşüm oranını hesapla"""
    if from_coin == to_coin:
        return 1.0
    
    # Doğrudan parite var mı?
    direct_pair = f"{from_coin}{to_coin}"
    if direct_pair in prices:
        return prices[direct_pair]
    
    # Ters parite var mı?
    reverse_pair = f"{to_coin}{from_coin}"
    if reverse_pair in prices:
        return 1.0 / prices[reverse_pair]
    
    # USDT üzerinden dönüşüm
    from_usdt = f"{from_coin}USDT"
    to_usdt = f"{to_coin}USDT"
    
    if from_coin == 'USDT' and to_usdt in prices:
        return 1.0 / prices[to_usdt]
    elif to_coin == 'USDT' and from_usdt in prices:
        return prices[from_usdt]
    elif from_usdt in prices and to_usdt in prices:
        return prices[from_usdt] / prices[to_usdt]
    
    return None

def main():
    print("\n=== 🚀 HIZLI ARBİTRAJ ANALİZİ ===")
    print("En hacimli 20 coin + USDT ile üçlü arbitraj testi")
    print("Test miktarı: 100 USDT")
    
    try:
        # Veri çekme
        start_time = time.time()
        coins = get_top_volume_coins(20)
        prices = get_all_prices()
        
        fetch_time = time.time() - start_time
        print(f"[INFO] Veriler {fetch_time:.1f} saniyede çekildi")
        
        # Arbitraj testi
        print(f"\n=== 🔄 ARBİTRAJ TESTİ BAŞLIYOR ===")
        print(f"Test edilecek coin sayısı: {len(coins)}")
        
        results = []
        total_tests = 0
        
        # Tüm 3'lü kombinasyonları test et
        for perm in permutations(coins, 3):
            coin1, coin2, coin3 = perm
            result = test_arbitrage_cycle(coin1, coin2, coin3, 100, prices)
            if result:
                results.append(result)
            total_tests += 1
            
            # Her 1000 testte bir progress göster
            if total_tests % 1000 == 0:
                print(f"[INFO] {total_tests} test tamamlandı...")
        
        print(f"[INFO] Toplam {total_tests} kombinasyon test edildi")
        print(f"[INFO] {len(results)} geçerli sonuç bulundu")
        
        # Sonuçları sırala (en kârlıdan en zararlıya)
        results.sort(key=lambda x: x['profit_usdt'], reverse=True)
        
        # En iyi 10 sonucu göster
        print(f"\n=== 📈 EN İYİ 10 SONUÇ ===")
        for i, result in enumerate(results[:10], 1):
            status = "KÂR" if result['profit_usdt'] > 0 else "ZARAR"
            print(f"\n{i:2d}. {result['cycle']}")
            print(f"    Sonuç: {status} {result['profit_usdt']:+.4f} USDT (%{result['profit_percent']:+.3f})")
            print(f"    100 USDT → {result['final_usdt']:.4f} USDT")
        
        # En kötü 5 sonucu da göster
        print(f"\n=== 📉 EN KÖTÜ 5 SONUÇ ===")
        for i, result in enumerate(results[-5:], 1):
            print(f"\n{i}. {result['cycle']}")
            print(f"    ZARAR: {result['profit_usdt']:+.4f} USDT (%{result['profit_percent']:+.3f})")
            print(f"    100 USDT → {result['final_usdt']:.4f} USDT")
        
        # İstatistikler
        if results:
            profitable = [r for r in results if r['profit_usdt'] > 0]
            print(f"\n=== 📊 İSTATİSTİKLER ===")
            print(f"Toplam test: {len(results)}")
            print(f"Kârlı: {len(profitable)} (%{len(profitable)/len(results)*100:.1f})")
            print(f"Zararlı: {len(results)-len(profitable)}")
            print(f"En iyi: {results[0]['profit_usdt']:+.4f} USDT")
            print(f"En kötü: {results[-1]['profit_usdt']:+.4f} USDT")
        
    except Exception as e:
        print(f"[ERROR] Hata: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
