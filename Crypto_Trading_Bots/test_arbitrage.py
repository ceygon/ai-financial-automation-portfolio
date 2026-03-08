#!/usr/bin/env python3
"""
Basit arbitraj testi - gerçek bakiyelerinizle
"""

import sys
sys.path.append('./binance_best_pair')

from binance_best_pair_v2 import (
    get_spot_balances, load_api_keys_from_file, 
    get_all_prices_map, get_all_book_bids_map
)

def p_header(msg): print(f"\n=== {msg} ===")
def p_info(msg): print(f"[INFO] {msg}")
def p_success(msg): print(f"[SUCCESS] {msg}")
def p_warning(msg): print(f"[WARNING] {msg}")

def main():
    p_header("Basit Arbitraj Testi")
    
    try:
        # API anahtarları
        key, secret = load_api_keys_from_file()
        if not key or not secret:
            p_warning("API anahtarları bulunamadı!")
            return
        
        p_info("Veriler çekiliyor...")
        
        # Piyasa verileri
        all_prices = get_all_prices_map()
        all_bids = get_all_book_bids_map() 
        
        # Bakiyeler
        balances = get_spot_balances(key, secret)
        
    except Exception as e:
        p_warning(f"Hata: {e}")
        return
    
    p_info(f"Toplam {len(all_prices)} parite fiyatı alındı")
    p_info(f"Toplam {len(balances)} varlık bakiyesi bulundu")
    
    # Sadece büyük bakiyeleri analiz et
    big_balances = []
    for asset, amount in balances:
        if asset in ["PAXG", "ETH", "BTC", "BNB", "USDT"]:
            price = all_prices.get(f"{asset}USDT", 1.0 if asset == "USDT" else 0)
            usdt_value = amount * price
            if usdt_value > 50:  # 50 USDT üzeri
                big_balances.append((asset, amount, usdt_value))
    
    p_header("📊 BÜYÜK BAKİYELER")
    for asset, amount, value in big_balances:
        p_info(f"{asset}: {amount:.6f} ({value:.2f} USDT)")
    
    if len(big_balances) < 2:
        p_warning("Arbitraj için yeterli varlık yok")
        return
    
    p_header("🔄 ARBİTRAJ TESTİ")
    
    # Basit test: İlk iki varlık arası döngü
    asset1 = big_balances[0][0]
    asset2 = big_balances[1][0] 
    amount1 = big_balances[0][1]
    
    p_info(f"Test: {asset1} → {asset2} → {asset1}")
    
    # Adım 1: asset1 → asset2
    symbol1 = f"{asset1}{asset2}"
    symbol2 = f"{asset2}{asset1}"
    
    rate1 = None
    if symbol1 in all_bids:
        rate1 = all_bids[symbol1] * 0.999  # %0.1 komisyon
        p_info(f"  1. {symbol1} bid: {rate1:.8f}")
    elif symbol2 in all_prices:
        rate1 = (1 / all_prices[symbol2]) * 0.999
        p_info(f"  1. {symbol2} (ters) rate: {rate1:.8f}")
    
    if not rate1:
        p_warning(f"  ❌ {asset1}/{asset2} paritesi bulunamadı")
        return
    
    amount2 = amount1 * rate1
    p_info(f"  → {amount1:.6f} {asset1} = {amount2:.6f} {asset2}")
    
    # Adım 2: asset2 → asset1
    symbol3 = f"{asset2}{asset1}"
    symbol4 = f"{asset1}{asset2}"
    
    rate2 = None
    if symbol3 in all_bids:
        rate2 = all_bids[symbol3] * 0.999
        p_info(f"  2. {symbol3} bid: {rate2:.8f}")
    elif symbol4 in all_prices:
        rate2 = (1 / all_prices[symbol4]) * 0.999
        p_info(f"  2. {symbol4} (ters) rate: {rate2:.8f}")
    
    if not rate2:
        p_warning(f"  ❌ {asset2}/{asset1} paritesi bulunamadı")
        return
    
    final_amount = amount2 * rate2
    p_info(f"  → {amount2:.6f} {asset2} = {final_amount:.6f} {asset1}")
    
    # Sonuç
    profit = final_amount - amount1
    profit_percent = (profit / amount1) * 100
    
    # USDT değeri hesapla
    asset1_price = all_prices.get(f"{asset1}USDT", 1.0 if asset1 == "USDT" else 0)
    profit_usdt = profit * asset1_price
    
    p_header("📈 SONUÇ")
    if profit > 0:
        p_success(f"✅ KÂR: +{profit:.6f} {asset1} (+{profit_usdt:.2f} USDT) %{profit_percent:+.3f}")
    else:
        p_warning(f"❌ ZARAR: {profit:.6f} {asset1} ({profit_usdt:.2f} USDT) %{profit_percent:+.3f}")

if __name__ == "__main__":
    main()
