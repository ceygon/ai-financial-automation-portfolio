"""
PAXG Fiyat Takip ve Dönüşüm Hesaplama Aracı

Bu program, PAXG (Pax Gold) ve diğer kripto paralar arasındaki
fiyat ilişkilerini takip eden ve dönüşüm oranlarını hesaplayan
basit bir izleme aracıdır.

Özellikler:
1. Fiyat Takibi
   - PAXG, BTC, USDT ve TRY pariteleri
   - Gerçek zamanlı fiyat güncellemesi
   - Paralel fiyat çekme

2. Dönüşüm Hesaplamaları
   - Tüm olası dönüşüm yolları
   - Normal ve BNB indirimli komisyonlar
   - En iyi dönüşüm rotası tespiti

3. Kullanıcı Arayüzü
   - Renkli konsol çıktısı
   - Tablo formatında sonuçlar
   - Kolay okunabilir format

4. Veri Doğrulama
   - Fiyat geçerlilik kontrolü
   - Eksik veri tespiti
   - Hata yönetimi

Kullanım:
1. Programı çalıştırın
2. Fiyatları ve dönüşüm oranlarını konsolda görüntüleyin
3. Her 10 saniyede bir otomatik güncelleme yapılır

Not: Bu program sadece fiyat takibi yapar, işlem yapmaz.
"""

import time
import requests
import pandas as pd
from tabulate import tabulate
import sys
import ccxt
from concurrent.futures import ThreadPoolExecutor
import colorama
from colorama import Fore, Back, Style

# Renkli çıktı için colorama'yı başlat
colorama.init()

# Çıktı tamponlamasını kapat
sys.stdout.reconfigure(line_buffering=True)

# Binance API bağlantısı
BINANCE_BASE_URL = "https://api.binance.com"

# Sabit parite listesi (sadece PAXG, BTC, USDT, TRY ile ilgili pariteler)
PAIRS = ["BTCUSDT", "BTCTRY", "USDTTRY", "PAXGBTC", "PAXGUSDT", "PAXGTRY"]

# Global değişkenler
binance_prices = {}
cycle_count = 0  # Döngü sayacı
refresh_interval = 10  # Fiyat yenileme aralığı (saniye)

# CCXT ile Binance bağlantısı
try:
    binance = ccxt.binance({
        'enableRateLimit': True,  # API rate limit aşımını önlemek için
    })
    print(Fore.GREEN + "Binance bağlantısı başarıyla kuruldu." + Style.RESET_ALL)
except Exception as e:
    print(Fore.RED + f"Binance bağlantısı kurulurken hata: {e}" + Style.RESET_ALL)
    sys.exit(1)

def fetch_prices_from_binance(symbol):
    """Belirli bir paritenin fiyatını Binance'tan çeker"""
    try:
        ticker = binance.fetch_ticker(symbol)
        if ticker['last'] is None:
            return None
        return {
            'symbol': symbol,
            'price': ticker['last'],  # Son işlem fiyatı
            'timestamp': ticker['timestamp']
        }
    except Exception as e:
        print(Fore.YELLOW + f"{symbol} fiyatını çekerken hata: {e}" + Style.RESET_ALL)
        return None

def fetch_all_prices():
    """Tüm pariteler için Binance'tan fiyatları paralel olarak çeker"""
    global binance_prices
    binance_prices = {}

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {symbol: executor.submit(fetch_prices_from_binance, symbol) for symbol in PAIRS}
        for symbol, future in futures.items():
            result = future.result()
            if result:
                binance_prices[symbol] = result['price']

    # Tüm paritelerin fiyatlarının çekildiğinden emin ol
    valid_pairs = [symbol for symbol in PAIRS if symbol in binance_prices]
    if len(valid_pairs) != len(PAIRS):
        print(Fore.YELLOW + f"Bazı pariteler çekilemedi: {set(PAIRS) - set(valid_pairs)}" + Style.RESET_ALL)
        return False
    print(Fore.GREEN + f"Fiyatlar başarıyla çekildi: {binance_prices}" + Style.RESET_ALL)
    return True

def calculate_conversion_rates():
    """Farklı varlıklar arasındaki dönüşüm oranlarını hesaplar"""
    if not all(pair in binance_prices for pair in PAIRS):
        print(Fore.RED + "Eksik fiyatlar, hesaplama yapılamıyor." + Style.RESET_ALL)
        return None

    # Fiyatları kısaltma için değişkenlere ata
    btc_usdt = binance_prices["BTCUSDT"]
    btc_try = binance_prices["BTCTRY"]
    usdt_try = binance_prices["USDTTRY"]
    paxg_btc = binance_prices["PAXGBTC"]
    paxg_usdt = binance_prices["PAXGUSDT"]
    paxg_try = binance_prices["PAXGTRY"]

    # Komisyon oranları
    standard_fee = 0.001  # %0.10
    bnb_fee = 0.00075    # %0.075 (BNB ile %25 indirimli)

    # Tüm olası yolları hesapla (birim dönüşüm oranları)
    routes = []

    # BTC başlangıçlı yollar
    # BTC → PAXG (doğrudan)
    btc_to_paxg_direct = 1 / paxg_btc
    btc_to_paxg_direct_with_fee = btc_to_paxg_direct * (1 - standard_fee)
    btc_to_paxg_direct_with_bnb_fee = btc_to_paxg_direct * (1 - bnb_fee)

    routes.append({
        "start": "BTC",
        "path": "BTC → PAXG (Doğrudan)",
        "conversion_rate": btc_to_paxg_direct,
        "normalized_rate": 1.0,  # Kendi yolunda normalize edilmiş oran
        "with_fee": btc_to_paxg_direct_with_fee,
        "with_bnb_fee": btc_to_paxg_direct_with_bnb_fee
    })

    # BTC → USDT → PAXG
    btc_to_usdt = btc_usdt * (1 - standard_fee)  # İlk işlem komisyonu
    usdt_to_paxg = 1 / paxg_usdt * (1 - standard_fee)  # İkinci işlem komisyonu
    btc_to_paxg_via_usdt = btc_to_usdt * usdt_to_paxg

    # BNB ile komisyon
    btc_to_usdt_bnb = btc_usdt * (1 - bnb_fee)
    usdt_to_paxg_bnb = 1 / paxg_usdt * (1 - bnb_fee)
    btc_to_paxg_via_usdt_bnb = btc_to_usdt_bnb * usdt_to_paxg_bnb

    routes.append({
        "start": "BTC",
        "path": "BTC → USDT → PAXG",
        "conversion_rate": btc_usdt * (1 / paxg_usdt),  # Komisyonsuz teorik oran
        "normalized_rate": (btc_usdt * (1 / paxg_usdt)) / btc_to_paxg_direct,
        "with_fee": btc_to_paxg_via_usdt,
        "with_bnb_fee": btc_to_paxg_via_usdt_bnb
    })

    # BTC → TRY → PAXG
    btc_to_try = btc_try * (1 - standard_fee)
    try_to_paxg = 1 / paxg_try * (1 - standard_fee)
    btc_to_paxg_via_try = btc_to_try * try_to_paxg

    # BNB ile komisyon
    btc_to_try_bnb = btc_try * (1 - bnb_fee)
    try_to_paxg_bnb = 1 / paxg_try * (1 - bnb_fee)
    btc_to_paxg_via_try_bnb = btc_to_try_bnb * try_to_paxg_bnb

    routes.append({
        "start": "BTC",
        "path": "BTC → TRY → PAXG",
        "conversion_rate": btc_try * (1 / paxg_try),  # Komisyonsuz teorik oran
        "normalized_rate": (btc_try * (1 / paxg_try)) / btc_to_paxg_direct,
        "with_fee": btc_to_paxg_via_try,
        "with_bnb_fee": btc_to_paxg_via_try_bnb
    })

    # USDT başlangıçlı yollar
    # USDT → PAXG (doğrudan)
    usdt_to_paxg_direct = 1 / paxg_usdt
    usdt_to_paxg_direct_with_fee = usdt_to_paxg_direct * (1 - standard_fee)
    usdt_to_paxg_direct_with_bnb_fee = usdt_to_paxg_direct * (1 - bnb_fee)

    routes.append({
        "start": "USDT",
        "path": "USDT → PAXG (Doğrudan)",
        "conversion_rate": usdt_to_paxg_direct,
        "normalized_rate": 1.0,
        "with_fee": usdt_to_paxg_direct_with_fee,
        "with_bnb_fee": usdt_to_paxg_direct_with_bnb_fee
    })

    # USDT → BTC → PAXG
    usdt_to_btc = (1 / btc_usdt) * (1 - standard_fee)
    btc_to_paxg = (1 / paxg_btc) * (1 - standard_fee)
    usdt_to_paxg_via_btc = usdt_to_btc * btc_to_paxg

    # BNB ile komisyon
    usdt_to_btc_bnb = (1 / btc_usdt) * (1 - bnb_fee)
    btc_to_paxg_bnb = (1 / paxg_btc) * (1 - bnb_fee)
    usdt_to_paxg_via_btc_bnb = usdt_to_btc_bnb * btc_to_paxg_bnb

    routes.append({
        "start": "USDT",
        "path": "USDT → BTC → PAXG",
        "conversion_rate": (1 / btc_usdt) * (1 / paxg_btc),
        "normalized_rate": ((1 / btc_usdt) * (1 / paxg_btc)) / usdt_to_paxg_direct,
        "with_fee": usdt_to_paxg_via_btc,
        "with_bnb_fee": usdt_to_paxg_via_btc_bnb
    })

    # USDT → TRY → PAXG
    usdt_to_try = usdt_try * (1 - standard_fee)
    try_to_paxg = 1 / paxg_try * (1 - standard_fee)
    usdt_to_paxg_via_try = usdt_to_try * try_to_paxg

    # BNB ile komisyon
    usdt_to_try_bnb = usdt_try * (1 - bnb_fee)
    try_to_paxg_bnb = 1 / paxg_try * (1 - bnb_fee)
    usdt_to_paxg_via_try_bnb = usdt_to_try_bnb * try_to_paxg_bnb

    routes.append({
        "start": "USDT",
        "path": "USDT → TRY → PAXG",
        "conversion_rate": usdt_try * (1 / paxg_try),
        "normalized_rate": (usdt_try * (1 / paxg_try)) / usdt_to_paxg_direct,
        "with_fee": usdt_to_paxg_via_try,
        "with_bnb_fee": usdt_to_paxg_via_try_bnb
    })

    # TRY başlangıçlı yollar
    # TRY → PAXG (doğrudan)
    try_to_paxg_direct = 1 / paxg_try
    try_to_paxg_direct_with_fee = try_to_paxg_direct * (1 - standard_fee)
    try_to_paxg_direct_with_bnb_fee = try_to_paxg_direct * (1 - bnb_fee)

    routes.append({
        "start": "TRY",
        "path": "TRY → PAXG (Doğrudan)",
        "conversion_rate": try_to_paxg_direct,
        "normalized_rate": 1.0,
        "with_fee": try_to_paxg_direct_with_fee,
        "with_bnb_fee": try_to_paxg_direct_with_bnb_fee
    })

    # TRY → BTC → PAXG
    try_to_btc = (1 / btc_try) * (1 - standard_fee)
    btc_to_paxg = (1 / paxg_btc) * (1 - standard_fee)
    try_to_paxg_via_btc = try_to_btc * btc_to_paxg

    # BNB ile komisyon
    try_to_btc_bnb = (1 / btc_try) * (1 - bnb_fee)
    btc_to_paxg_bnb = (1 / paxg_btc) * (1 - bnb_fee)
    try_to_paxg_via_btc_bnb = try_to_btc_bnb * btc_to_paxg_bnb

    routes.append({
        "start": "TRY",
        "path": "TRY → BTC → PAXG",
        "conversion_rate": (1 / btc_try) * (1 / paxg_btc),
        "normalized_rate": ((1 / btc_try) * (1 / paxg_btc)) / try_to_paxg_direct,
        "with_fee": try_to_paxg_via_btc,
        "with_bnb_fee": try_to_paxg_via_btc_bnb
    })

    # TRY → USDT → PAXG
    try_to_usdt = (1 / usdt_try) * (1 - standard_fee)
    usdt_to_paxg = (1 / paxg_usdt) * (1 - standard_fee)
    try_to_paxg_via_usdt = try_to_usdt * usdt_to_paxg

    # BNB ile komisyon
    try_to_usdt_bnb = (1 / usdt_try) * (1 - bnb_fee)
    usdt_to_paxg_bnb = (1 / paxg_usdt) * (1 - bnb_fee)
    try_to_paxg_via_usdt_bnb = try_to_usdt_bnb * usdt_to_paxg_bnb

    routes.append({
        "start": "TRY",
        "path": "TRY → USDT → PAXG",
        "conversion_rate": (1 / usdt_try) * (1 / paxg_usdt),
        "normalized_rate": ((1 / usdt_try) * (1 / paxg_usdt)) / try_to_paxg_direct,
        "with_fee": try_to_paxg_via_usdt,
        "with_bnb_fee": try_to_paxg_via_usdt_bnb
    })

    # Her başlangıç varlığı için en iyi yolu bul (komisyonlar dahil)
    best_routes = {}
    for start_asset in ["BTC", "USDT", "TRY"]:
        asset_routes = [r for r in routes if r["start"] == start_asset]
        best_route = max(asset_routes, key=lambda x: x["with_fee"])
        best_routes[start_asset] = best_route

    # Genel olarak en iyi yolu bul (komisyonlar dahil)
    overall_best_route = max(routes, key=lambda x: x["with_fee"])

    return {
        "routes": routes,
        "best_routes": best_routes,
        "overall_best": overall_best_route
    }

def print_conversion_results(results):
    """Dönüşüm oranları sonuçlarını tablo halinde yazdırır"""
    if not results:
        print(Fore.YELLOW + "Hesaplama yapılamadı." + Style.RESET_ALL)
        return

    # Tüm yolları tabloya hazırla
    table_data = []
    for route in results["routes"]:
        # Aynı başlangıç varlığı için en iyi yol mu?
        is_best_for_asset = route == results["best_routes"][route["start"]]
        # Genel olarak en iyi yol mu?
        is_overall_best = route == results["overall_best"]

        status = ""
        if is_overall_best:
            status = Fore.GREEN + "★ En İyi Yol" + Style.RESET_ALL
        elif is_best_for_asset:
            status = Fore.CYAN + "✓ En İyi " + route["start"] + " Yolu" + Style.RESET_ALL

        # Normalize edilmiş oran için renk
        norm_rate = route["normalized_rate"]
        if norm_rate > 1.01:  # %1'den fazla kârlı
            norm_rate_str = Fore.GREEN + f"{norm_rate:.4f}" + Style.RESET_ALL
        elif norm_rate < 0.99:  # %1'den fazla zararlı
            norm_rate_str = Fore.RED + f"{norm_rate:.4f}" + Style.RESET_ALL
        else:  # Yaklaşık aynı
            norm_rate_str = Fore.YELLOW + f"{norm_rate:.4f}" + Style.RESET_ALL

        table_data.append([
            route["start"],
            route["path"],
            f"{route['conversion_rate']:.8f} PAXG",
            norm_rate_str,
            f"{route['with_fee']:.8f} PAXG",
            f"{route['with_bnb_fee']:.8f} PAXG",
            status
        ])

    headers = ["Başlangıç", "Yol", "Teorik Oran", "Normalize Oran", "Komisyonlu (%0.10)", "BNB ile (%0.075)", "Durum"]
    print("\n" + tabulate(table_data, headers=headers, tablefmt="grid"))

    # Özet bilgi
    print("\n" + Fore.YELLOW + "Özet Bilgi (Komisyonlar Dahil):" + Style.RESET_ALL)
    for asset, route in results["best_routes"].items():
        print(f"Elinizde {Fore.CYAN}{asset}{Style.RESET_ALL} varsa, "
              f"{Fore.GREEN}{route['path']}{Style.RESET_ALL} yolunu kullanın.")

    # En iyi genel yol
    best = results["overall_best"]
    print(f"\n{Fore.GREEN}En kârlı yol:{Style.RESET_ALL} Elinizde {Fore.CYAN}{best['start']}{Style.RESET_ALL} varsa, "
          f"{Fore.GREEN}{best['path']}{Style.RESET_ALL} yolunu kullanın "
          f"(Komisyonlu oran: {Fore.GREEN}{best['with_fee']:.8f}{Style.RESET_ALL} PAXG)")

def main():
    print(Fore.GREEN + "Binance PAXG Dönüşüm Oranları Analizi" + Style.RESET_ALL)
    print(Fore.GREEN + "----------------------------------------" + Style.RESET_ALL)

    print(Fore.YELLOW + "Durdurmak için Ctrl+C'ye basın." + Style.RESET_ALL)

    try:
        global cycle_count
        while True:
            # Fiyatları çek
            if not fetch_all_prices():
                print(Fore.RED + "Fiyatlar çekilemedi, bir sonraki döngüye geçiliyor..." + Style.RESET_ALL)
                time.sleep(refresh_interval)
                continue

            # Dönüşüm oranlarını hesapla
            results = calculate_conversion_rates()

            # Sonuçları yazdır
            print_conversion_results(results)

            # Belirli bir süre bekle
            current_time = time.strftime('%H:%M:%S')
            print(Fore.CYAN + f"\nBir sonraki kontrol için bekleniyor ({current_time})" + Style.RESET_ALL)
            time.sleep(refresh_interval)

            cycle_count += 1

    except KeyboardInterrupt:
        print(Fore.YELLOW + "\nProgram kullanıcı tarafından durduruldu." + Style.RESET_ALL)
    except Exception as e:
        print(Fore.RED + f"\nBeklenmeyen bir hata oluştu: {e}" + Style.RESET_ALL)

if __name__ == "__main__":
    main()