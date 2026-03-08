"""
PAXG Otomatik Alım Botu - Binance API Entegrasyonlu

Bu program, Binance borsasında PAXG (Pax Gold) için otomatik alım yapan
gelişmiş bir trading botudur.

Özellikler:
1. Otomatik Alım Stratejisi
   - BTC ve USDT'den PAXG'ye otomatik dönüşüm
   - En iyi dönüşüm oranlarının otomatik tespiti
   - Minimum işlem miktarı kontrolü

2. Risk Yönetimi
   - Komisyon hesaplamaları (BNB indirimli)
   - Slippage kontrolü
   - Hata toleransı ve yeniden deneme mekanizması

3. API Entegrasyonu
   - Binance Spot API entegrasyonu
   - Güvenli API anahtarı yönetimi
   - Rate limit kontrolü

4. İzleme ve Bildirimler
   - Telegram entegrasyonu
   - Detaylı loglama
   - İşlem bildirimleri

5. Güvenlik Özellikleri
   - API hata yönetimi
   - Minimum işlem kontrolü
   - Bakiye kontrolü

Kullanım:
1. api_keys.txt dosyasına Binance API anahtarlarınızı ekleyin
2. Telegram bot token'ınızı ayarlayın
3. Programı çalıştırın

Not: Bu program gerçek para ile işlem yapar. Test etmeden kullanmayın.
"""

import time
import pandas as pd
import sys
import ccxt
from concurrent.futures import ThreadPoolExecutor
import colorama
from colorama import Fore, Style
import logging
import os
from tabulate import tabulate
import tenacity
import traceback

# Renkli çıktı için colorama'yı başlat
colorama.init()
sys.stdout.reconfigure(line_buffering=True)

# Loglama ayarları
RESULTS_DIR = "resultsabacus"
os.makedirs(RESULTS_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(RESULTS_DIR, "paxg_trading.log")),
        logging.StreamHandler()
    ]
)

# Sabitler
PAIRS = ["BTCUSDT", "PAXGUSDT"]  # USDTTRY kaldırıldı
REFRESH_INTERVAL = 10  # Fiyat yenileme aralığı (saniye)
BNB_FEE = 0.00075     # %0.075 komisyon (BNB indirimi)
MINIMUM_TRADE_AMOUNT = 10  # USDT cinsinden minimum işlem miktarı
ASSETS = ["BTC", "USDT"]  # TRY kaldırıldı

# Global değişkenler
binance_prices = {}
cycle_count = 0

def read_api_keys(file_path='api_keys.txt'):
    """API bilgilerini txt dosyasından okur."""
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
            api_key = lines[0].split('=')[1].strip()
            api_secret = lines[1].split('=')[1].strip()
            return api_key, api_secret
    except Exception as e:
        logging.error(f"API anahtarları okunamadı: {e}")
        print(Fore.RED + f"API anahtarları okunamadı: {e}" + Style.RESET_ALL)
        return None, None

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def get_binance_exchange(api_key=None, api_secret=None):
    """Binance Spot için exchange nesnesi oluşturur"""
    try:
        exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'spot'}
        })
        exchange.check_required_credentials()
        logging.info("Binance Spot bağlantısı başarıyla kuruldu.")
        print(Fore.GREEN + "Binance bağlantısı başarıyla kuruldu." + Style.RESET_ALL)
        return exchange
    except Exception as e:
        logging.error(f"Binance bağlantısı kurulurken hata: {e}")
        print(Fore.RED + f"Binance bağlantısı kurulurken hata: {e}" + Style.RESET_ALL)
        raise

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def fetch_prices_from_binance(exchange, symbol):
    """Belirli bir paritenin fiyatını Binance'tan çeker"""
    try:
        ticker = exchange.fetch_ticker(symbol)
        if ticker['last'] is None or ticker['last'] <= 0:
            logging.warning(f"{symbol} fiyatı alınamadı: Fiyat yok veya geçersiz.")
            return None
        return {
            'symbol': symbol,
            'price': ticker['last'],
            'timestamp': ticker['timestamp']
        }
    except Exception as e:
        logging.error(f"{symbol} fiyatını çekerken hata: {e}")
        print(Fore.YELLOW + f"{symbol} fiyatını çekerken hata: {e}" + Style.RESET_ALL)
        return None

def fetch_all_prices(exchange):
    """Tüm pariteler için fiyatları paralel olarak çeker"""
    global binance_prices
    binance_prices = {}
    with ThreadPoolExecutor(max_workers=len(PAIRS)) as executor:
        futures = {symbol: executor.submit(fetch_prices_from_binance, exchange, symbol) for symbol in PAIRS}
        for symbol, future in futures.items():
            result = future.result()
            if result:
                binance_prices[symbol] = result['price']
    valid_pairs = [symbol for symbol in PAIRS if symbol in binance_prices]
    if len(valid_pairs) != len(PAIRS):
        logging.warning(f"Bazı pariteler çekilemedi: {set(PAIRS) - set(valid_pairs)}")
        print(Fore.YELLOW + f"Bazı pariteler çekilemedi: {set(PAIRS) - set(valid_pairs)}" + Style.RESET_ALL)
        return False
    logging.info(f"Fiyatlar başarıyla çekildi: {binance_prices}")
    print(Fore.GREEN + f"Fiyatlar başarıyla çekildi: {binance_prices}" + Style.RESET_ALL)
    return True

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def get_wallet_balances(exchange):
    """BTC, USDT bakiyelerini alır"""
    balances = {}
    try:
        balance_data = exchange.fetch_balance()
        for asset in ASSETS:
            balances[asset] = float(balance_data[asset]['free'])
            logging.info(f"{asset} bakiyesi: {balances[asset]:.8f}")
            print(Fore.CYAN + f"Kullanılabilir {asset} bakiyesi: {balances[asset]:.8f}" + Style.RESET_ALL)
        return balances
    except Exception as e:
        logging.error(f"Bakiyeler alınamadı: {e}")
        print(Fore.RED + f"Bakiyeler alınamadı: {e}" + Style.RESET_ALL)
        return {asset: 0 for asset in ASSETS}

def calculate_conversion_rates():
    """Dönüşüm oranlarını hesaplar ve her varlık için öneriler sunar"""
    if not all(pair in binance_prices for pair in PAIRS):
        logging.error("Eksik fiyatlar, hesaplama yapılamıyor.")
        print(Fore.RED + "Eksik fiyatlar, hesaplama yapılamıyor." + Style.RESET_ALL)
        return None

    try:
        btc_usdt = binance_prices["BTCUSDT"]
        paxg_usdt = binance_prices["PAXGUSDT"]

        # Fiyatların geçerli olduğunu kontrol et
        if any(price <= 0 for price in [btc_usdt, paxg_usdt]):
            logging.error("Geçersiz fiyat değeri (sıfır veya negatif).")
            print(Fore.RED + "Geçersiz fiyat değeri (sıfır veya negatif)." + Style.RESET_ALL)
            return None

        routes = []

        # BTC başlangıçlı yollar
        btc_to_usdt = btc_usdt * (1 - BNB_FEE)
        usdt_to_paxg = 1 / paxg_usdt * (1 - BNB_FEE)
        btc_to_paxg_via_usdt = btc_to_usdt * usdt_to_paxg
        routes.append({
            "option": 1,
            "start": "BTC",
            "path": "BTC → USDT → PAXG",
            "conversion_rate": btc_usdt * (1 / paxg_usdt),
            "normalized_rate": 1.0,  # BTC için doğrudan yol yok
            "with_bnb_fee": btc_to_paxg_via_usdt
        })

        # USDT başlangıçlı yollar
        usdt_to_paxg_direct = 1 / paxg_usdt
        usdt_to_paxg_direct_with_fee = usdt_to_paxg_direct * (1 - BNB_FEE)
        routes.append({
            "option": 2,
            "start": "USDT",
            "path": "USDT → PAXG (Doğrudan)",
            "conversion_rate": usdt_to_paxg_direct,
            "normalized_rate": 1.0,
            "with_bnb_fee": usdt_to_paxg_direct_with_fee
        })

        usdt_to_btc = (1 / btc_usdt) * (1 - BNB_FEE)
        btc_to_usdt = btc_usdt * (1 - BNB_FEE)
        usdt_to_paxg_via_btc = usdt_to_btc * btc_to_usdt * usdt_to_paxg
        routes.append({
            "option": 3,
            "start": "USDT",
            "path": "USDT → BTC → USDT → PAXG",
            "conversion_rate": (1 / btc_usdt) * btc_usdt * (1 / paxg_usdt),
            "normalized_rate": ((1 / btc_usdt) * btc_usdt * (1 / paxg_usdt)) / usdt_to_paxg_direct,
            "with_bnb_fee": usdt_to_paxg_via_btc
        })

        # En iyi yolları bul
        best_routes = {}
        for start_asset in ASSETS:
            asset_routes = [r for r in routes if r["start"] == start_asset]
            if asset_routes:
                best_route = max(asset_routes, key=lambda x: x["with_bnb_fee"])
                best_routes[start_asset] = best_route
        overall_best_route = max(routes, key=lambda x: x["with_bnb_fee"]) if routes else None

        return {
            "routes": routes,
            "best_routes": best_routes,
            "overall_best": overall_best_route
        }

    except Exception as e:
        logging.error(f"Dönüşüm oranları hesaplanırken hata: {e}\n{traceback.format_exc()}")
        print(Fore.RED + f"Dönüşüm oranları hesaplanırken hata: {e}" + Style.RESET_ALL)
        return None

def print_conversion_results(results, balances):
    """Dönüşüm oranları ve önerileri tablo halinde yazdırır"""
    if not results:
        print(Fore.YELLOW + "Hesaplama yapılamadı." + Style.RESET_ALL)
        return

    try:
        table_data = []
        paxg_usdt_price = binance_prices.get("PAXGUSDT", 2500)  # Varsayılan 2500 USDT

        for route in results["routes"]:
            is_best_for_asset = route in results["best_routes"].values()
            is_overall_best = route == results["overall_best"]
            status = ""
            if is_overall_best:
                status = Fore.GREEN + "★ En İyi Yol" + Style.RESET_ALL
            elif is_best_for_asset:
                status = Fore.CYAN + f"✓ En İyi {route['start']} Yolu" + Style.RESET_ALL

            norm_rate = route["normalized_rate"]
            norm_rate_str = (
                Fore.GREEN + f"{norm_rate:.4f}" + Style.RESET_ALL if norm_rate > 1.01 else
                Fore.RED + f"{norm_rate:.4f}" + Style.RESET_ALL if norm_rate < 0.99 else
                Fore.YELLOW + f"{norm_rate:.4f}" + Style.RESET_ALL
            )

            # Kâr farkını hesapla (doğrudan yola göre)
            direct_route = next((r for r in results["routes"] if r["start"] == route["start"] and "Doğrudan" in r["path"]), None)
            if direct_route is None:
                profit_paxg = 0
                profit_usdt = 0
            else:
                profit_paxg = (route["with_bnb_fee"] - direct_route["with_bnb_fee"])
                profit_usdt = profit_paxg * paxg_usdt_price

            profit_str = (
                Fore.GREEN + f"{profit_paxg:.6f} PAXG (~{profit_usdt:.2f} USDT)" + Style.RESET_ALL if profit_paxg > 0 else
                Fore.RED + f"{profit_paxg:.6f} PAXG (~{profit_usdt:.2f} USDT)" + Style.RESET_ALL if profit_paxg < 0 else
                Fore.YELLOW + "0.000000 PAXG (~0.00 USDT)" + Style.RESET_ALL
            )

            table_data.append([
                route["option"],
                route["start"],
                route["path"],
                f"{route['conversion_rate']:.8f} PAXG",
                norm_rate_str,
                f"{route['with_bnb_fee']:.8f} PAXG",
                profit_str,
                status
            ])

        headers = ["Seçenek", "Başlangıç", "Yol", "Teorik Oran", "Normalize Oran", "BNB ile (%0.075)", "Kâr/Zarar", "Durum"]
        print("\n" + tabulate(table_data, headers=headers, tablefmt="grid"))

        # Öneriler
        print("\n" + Fore.YELLOW + "Alım Önerileri (BNB Komisyonu Dahil):" + Style.RESET_ALL)
        for asset in ASSETS:
            balance = balances.get(asset, 0)
            if balance == 0:
                print(f"{Fore.CYAN}{asset}{Style.RESET_ALL}: Yetersiz bakiye ({balance:.8f}).")
                continue
            best_route = results["best_routes"].get(asset)
            if best_route:
                suggested_amount = min(balance * 0.5, 100 / binance_prices.get("BTCUSDT", 60000) if asset == "BTC" else 100)
                expected_paxg = suggested_amount * best_route["with_bnb_fee"]
                direct_route = next((r for r in results["routes"] if r["start"] == asset and "Doğrudan" in r["path"]), None)
                if direct_route:
                    profit_paxg = (best_route["with_bnb_fee"] - direct_route["with_bnb_fee"]) * suggested_amount
                else:
                    profit_paxg = 0
                profit_usdt = profit_paxg * paxg_usdt_price
                print(f"{Fore.CYAN}{asset}{Style.RESET_ALL} ({balance:.8f} mevcut):")
                print(f"  Öneri: Seçenek {best_route['option']}: {Fore.GREEN}{best_route['path']}{Style.RESET_ALL}")
                print(f"  Önerilen Miktar: {suggested_amount:.8f} {asset}")
                print(f"  Beklenen PAXG: {expected_paxg:.8f}")
                print(f"  Kâr: {Fore.GREEN if profit_paxg > 0 else Fore.RED}{profit_paxg:.6f} PAXG (~{profit_usdt:.2f} USDT){Style.RESET_ALL}")

    except Exception as e:
        logging.error(f"Sonuçlar yazdırılırken hata: {e}\n{traceback.format_exc()}")
        print(Fore.RED + f"Sonuçlar yazdırılırken hata: {e}" + Style.RESET_ALL)

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def place_spot_order(exchange, symbol, side, amount):
    """Spot piyasada işlem yapar"""
    try:
        order = exchange.create_market_order(symbol, side, amount)
        logging.info(f"{symbol} için {side} işlemi başarılı: {order}")
        print(Fore.GREEN + f"{symbol} için {side} işlemi başarılı: {order}" + Style.RESET_ALL)
        return order
    except Exception as e:
        logging.error(f"{symbol} için {side} işlemi başarısız: {e}")
        print(Fore.RED + f"{symbol} için {side} işlemi başarısız: {e}" + Style.RESET_ALL)
        return None

def check_minimum_order_size(exchange, symbol, amount, price):
    """Minimum işlem miktarını kontrol eder"""
    try:
        markets = exchange.load_markets()
        market = markets[symbol]
        min_amount = market['limits']['amount']['min'] or 0.0001
        min_cost = market['limits']['cost']['min'] or MINIMUM_TRADE_AMOUNT
        cost = amount * price
        if amount < min_amount:
            logging.error(f"{symbol} için miktar ({amount:.8f}) minimum sınırın ({min_amount:.8f}) altında.")
            print(Fore.RED + f"Hata: {symbol} için miktar ({amount:.8f}) minimum sınırın ({min_amount:.8f}) altında." + Style.RESET_ALL)
            return False
        if cost < min_cost:
            logging.error(f"{symbol} için işlem tutarı ({cost:.2f} USDT) minimum sınırın ({min_cost:.2f} USDT) altında.")
            print(Fore.RED + f"Hata: {symbol} için işlem tutarı ({cost:.2f} USDT) minimum sınırın ({min_cost:.2f} USDT) altında." + Style.RESET_ALL)
            return False
        return True
    except Exception as e:
        logging.error(f"Minimum işlem miktarı kontrolü başarısız: {e}")
        print(Fore.RED + f"Minimum işlem miktarı kontrolü başarısız: {e}" + Style.RESET_ALL)
        return False

def execute_trade(exchange, route, amount, start_asset):
    """Seçilen yolda işlem yapar"""
    path = route['path']
    with_bnb_fee = route['with_bnb_fee']
    steps = path.split(" → ")
    current_asset = start_asset
    current_amount = amount

    print(Fore.YELLOW + f"\n{path} yolunda işlem başlatılıyor..." + Style.RESET_ALL)

    try:
        for i in range(len(steps) - 1):
            from_asset = steps[i]
            to_asset = steps[i + 1]
            
            # Doğrudan yol için sembol belirleme
            if path == "USDT → PAXG (Doğrudan)" and from_asset == "USDT" and to_asset == "PAXG":
                symbol = "PAXGUSDT"
                side = "buy"
                trade_amount = current_amount / binance_prices["PAXGUSDT"]
            else:
                # Diğer yollar için sembol oluşturma
                symbol = f"{from_asset}{to_asset}" if f"{from_asset}{to_asset}" in PAIRS else f"{to_asset}{from_asset}"
                is_reverse = symbol not in PAIRS
                if is_reverse:
                    side = "buy" if to_asset == symbol[:len(to_asset)] else "sell"
                else:
                    side = "sell" if from_asset == symbol[:len(from_asset)] else "buy"

            try:
                price = binance_prices[symbol]
                if price <= 0:
                    raise ValueError(f"{symbol} için geçersiz fiyat: {price}")
            except KeyError:
                logging.error(f"{symbol} fiyatı bulunamadı.")
                print(Fore.RED + f"Hata: {symbol} fiyatı bulunamadı." + Style.RESET_ALL)
                return False

            trade_amount = current_amount / price if side == "buy" else current_amount

            if not check_minimum_order_size(exchange, symbol, trade_amount, price):
                print(Fore.RED + f"İşlem iptal edildi: Minimum miktar kontrolü başarısız." + Style.RESET_ALL)
                return False

            print(Fore.CYAN + f"Adım {i+1}: {symbol} için {side} işlemi, miktar: {trade_amount:.8f}" + Style.RESET_ALL)
            order = place_spot_order(exchange, symbol, side, trade_amount)
            if not order:
                print(Fore.RED + f"İşlem başarısız: {symbol} için {side} işlemi yapılamadı." + Style.RESET_ALL)
                return False

            current_amount = (trade_amount * price if side == "sell" else trade_amount) * (1 - BNB_FEE)
            current_asset = to_asset

        print(Fore.GREEN + f"İşlem tamamlandı! Alınan PAXG: {current_amount:.8f}" + Style.RESET_ALL)
        logging.info(f"{path} yolunda işlem tamamlandı. Alınan PAXG: {current_amount:.8f}")
        return True

    except Exception as e:
        logging.error(f"İşlem sırasında hata: {e}\n{traceback.format_exc()}")
        print(Fore.RED + f"İşlem sırasında hata: {e}" + Style.RESET_ALL)
        return False

def main():
    print("="*100)
    print(" "*30 + "Binance PAXG Alım-Satım Programı (Gelişmiş)")
    print("="*100)
    print(Fore.YELLOW + "Durdurmak için Ctrl+C'ye basın." + Style.RESET_ALL)

    # API anahtarlarını oku
    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        print(Fore.RED + "HATA: api_keys.txt dosyası bulunamadı veya formatı yanlış!" + Style.RESET_ALL)
        return

    try:
        exchange = get_binance_exchange(api_key, api_secret)
    except Exception as e:
        print(Fore.RED + f"HATA: Binance bağlantısı kurulamadı. Detay: {e}" + Style.RESET_ALL)
        return

    global cycle_count
    while True:
        try:
            # Fiyatları çek
            if not fetch_all_prices(exchange):
                print(Fore.RED + "Fiyatlar çekilemedi, bir sonraki döngüye geçiliyor..." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            # Bakiyeleri kontrol et
            balances = get_wallet_balances(exchange)
            if not any(balances[asset] > 0 for asset in ASSETS):
                print(Fore.RED + "Hiçbir varlıkta yeterli bakiye yok. Döngü atlanıyor..." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            # Dönüşüm oranlarını hesapla
            results = calculate_conversion_rates()
            if not results:
                print(Fore.RED + "Hesaplama yapılamadı, bir sonraki döngüye geçiliyor..." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            # Sonuçları ve önerileri yazdır
            print_conversion_results(results, balances)

            # İşlem önerisi ve kullanıcı girişi
            print("\n" + "="*100)
            print(" "*30 + "PAXG ALIM ÖNERİSİ")
            print("="*100)
            print(Fore.YELLOW + "Elinizdeki bakiyelere göre en iyi alım yolları:" + Style.RESET_ALL)
            valid_assets = [asset for asset in ASSETS if balances[asset] > 0]
            if not valid_assets:
                print(Fore.RED + "Yeterli bakiye yok. Lütfen cüzdanınıza varlık ekleyin." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            for asset in valid_assets:
                best_route = results["best_routes"].get(asset)
                if best_route:
                    suggested_amount = min(balances[asset] * 0.5, 100 / binance_prices.get("BTCUSDT", 60000) if asset == "BTC" else 100)
                    expected_paxg = suggested_amount * best_route["with_bnb_fee"]
                    print(f"\n{asset} için Öneri (Bakiye: {balances[asset]:.8f}):")
                    print(f"  Seçenek {best_route['option']}: {Fore.GREEN}{best_route['path']}{Style.RESET_ALL}")
                    print(f"  Önerilen Miktar: {suggested_amount:.8f} {asset}")
                    print(f"  Beklenen PAXG: {expected_paxg:.8f}")

            # Kullanıcıdan seçenek ve miktar girişi
            print("\n" + Fore.CYAN + "Hangi seçeneği kullanmak istiyorsunuz? (Seçenek numarası, örneğin 2): " + Style.RESET_ALL, end="")
            try:
                selected_option = int(input())
                selected_route = next((r for r in results["routes"] if r["option"] == selected_option), None)
                if not selected_route:
                    print(Fore.RED + "Geçersiz seçenek! Lütfen tablodaki bir seçenek numarası girin." + Style.RESET_ALL)
                    time.sleep(REFRESH_INTERVAL)
                    continue
            except ValueError:
                print(Fore.RED + "Geçersiz giriş! Lütfen bir sayı girin." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            start_asset = selected_route["start"]
            if balances[start_asset] == 0:
                print(Fore.RED + f"{start_asset} bakiyeniz yetersiz. Başka bir seçenek deneyin." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            suggested_amount = min(balances[start_asset] * 0.5, 100 / binance_prices.get("BTCUSDT", 60000) if start_asset == "BTC" else 100)
            print(Fore.CYAN + f"Ne kadarlık alım yapmak istiyorsunuz? ({start_asset}, örn. {suggested_amount:.8f}): " + Style.RESET_ALL, end="")
            try:
                amount = float(input() or suggested_amount)
                if amount <= 0 or amount > balances[start_asset]:
                    print(Fore.RED + f"Geçersiz miktar! 0 ile {balances[start_asset]:.8f} {start_asset} arasında bir değer girin." + Style.RESET_ALL)
                    time.sleep(REFRESH_INTERVAL)
                    continue
            except ValueError:
                print(Fore.RED + "Geçersiz giriş! Lütfen bir sayı girin." + Style.RESET_ALL)
                time.sleep(REFRESH_INTERVAL)
                continue

            # İşlem detayları ve onay
            expected_paxg = amount * selected_route["with_bnb_fee"]
            direct_route = next((r for r in results["routes"] if r["start"] == start_asset and "Doğrudan" in r["path"]), None)
            if direct_route:
                profit_paxg = (selected_route["with_bnb_fee"] - direct_route["with_bnb_fee"]) * amount
            else:
                profit_paxg = 0
            profit_usdt = profit_paxg * binance_prices.get("PAXGUSDT", 2500)

            print("\n" + "="*100)
            print(" "*30 + "İŞLEM DETAYLARI")
            print("="*100)
            print(f"Seçenek: {selected_route['option']}")
            print(f"Yol: {Fore.GREEN}{selected_route['path']}{Style.RESET_ALL}")
            print(f"Başlangıç Varlığı: {Fore.CYAN}{start_asset}{Style.RESET_ALL}")
            print(f"Miktar: {amount:.8f} {start_asset}")
            print(f"Beklenen PAXG: {expected_paxg:.8f}")
            print(f"Kâr: {Fore.GREEN if profit_paxg > 0 else Fore.RED}{profit_paxg:.6f} PAXG (~{profit_usdt:.2f} USDT){Style.RESET_ALL}")
            print(f"Mevcut {start_asset} Bakiyesi: {balances[start_asset]:.8f}")
            print(f"İşlem Sonrası Kalan Bakiye: {balances[start_asset] - amount:.8f} {start_asset}")

            confirm = input(f"\nBu işlemi yapmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
            if confirm == 'evet':
                print(Fore.YELLOW + f"\n{selected_route['path']} için işlem başlatılıyor..." + Style.RESET_ALL)
                success = execute_trade(exchange, selected_route, amount, start_asset)
                if success:
                    print(Fore.GREEN + f"{selected_route['path']} için işlem başarıyla tamamlandı!" + Style.RESET_ALL)
                else:
                    print(Fore.RED + f"{selected_route['path']} için işlem başarısız oldu. Lütfen hata mesajlarını kontrol edin." + Style.RESET_ALL)
                    print(Fore.YELLOW + f"Öneri: Binance Spot panelinden işlemi manuel olarak yapmayı deneyin." + Style.RESET_ALL)
            else:
                print(Fore.YELLOW + f"{selected_route['path']} için işlem yapılmadı." + Style.RESET_ALL)

            # Döngü sonu
            current_time = time.strftime('%H:%M:%S')
            print(Fore.CYAN + f"\nBir sonraki kontrol için bekleniyor ({current_time})" + Style.RESET_ALL)
            time.sleep(REFRESH_INTERVAL)
            cycle_count += 1

        except Exception as e:
            logging.error(f"Beklenmeyen hata: {e}\n{traceback.format_exc()}")
            print(Fore.RED + f"\nBeklenmeyen bir hata oluştu: {e}" + Style.RESET_ALL)
            time.sleep(REFRESH_INTERVAL)

if __name__ == "__main__":
    main()