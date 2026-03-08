import time
import requests
import pandas as pd
from tabulate import tabulate
import sys
import ccxt
from concurrent.futures import ThreadPoolExecutor

# Çıktı tamponlamasını kapat
sys.stdout.reconfigure(line_buffering=True)

# API URLs
BINANCE_BASE_URL = "https://api.binance.com"
OKEX_BASE_URL = "https://www.okex.com"

# Global değişkenler
binance_prices = {}
okex_prices = {}
coin_pairs = []
fee_rate_binance = 0.001  # %0.1 işlem ücreti (Binance)
fee_rate_okex = 0.001     # %0.1 işlem ücreti (OKEx)
min_profit_threshold = 1.0  # Minimum %1.0 kâr eşiği

# CCXT kütüphanesi ile borsa bağlantıları
try:
    binance = ccxt.binance({
        'enableRateLimit': True,  # API rate limit aşımını önlemek için
    })

    okex = ccxt.okx({  # okex5 yerine okx kullanın
        'enableRateLimit': True,
    })

    print("Borsa bağlantıları başarıyla kuruldu.")
except Exception as e:
    print(f"Borsa bağlantıları kurulurken hata: {e}")
    sys.exit(1)

def fetch_common_pairs():
    """Her iki borsada da bulunan ortak pariteleri bulur"""
    global coin_pairs
    try:
        # Binance'den tüm pariteleri al
        binance_markets = binance.load_markets()
        binance_symbols = set(binance_markets.keys())

        # OKEx'den tüm pariteleri al
        okex_markets = okex.load_markets()
        okex_symbols = set(okex_markets.keys())

        # Ortak pariteleri bul
        common_symbols = binance_symbols.intersection(okex_symbols)

        # Sadece USDT paritelerini filtrele
        usdt_pairs = [symbol for symbol in common_symbols if symbol.endswith('/USDT')]

        # En yüksek işlem hacmine sahip 20 parite ile çalış
        coin_pairs = usdt_pairs[:20]

        print(f"Analiz edilecek ortak pariteler: {coin_pairs}")
        return True
    except Exception as e:
        print(f"Ortak pariteleri alırken hata: {e}")
        return False

def fetch_specific_pairs(coin):
    """Belirli bir coin için her iki borsada da bulunan pariteleri bulur"""
    global coin_pairs
    try:
        # Binance'den tüm pariteleri al
        binance_markets = binance.load_markets()
        binance_symbols = [symbol for symbol in binance_markets.keys()
                          if coin.upper() in symbol.split('/')[0].upper()]

        # OKEx'den tüm pariteleri al
        okex_markets = okex.load_markets()
        okex_symbols = [symbol for symbol in okex_markets.keys()
                       if coin.upper() in symbol.split('/')[0].upper()]

        # Ortak pariteleri bul
        common_symbols = set(binance_symbols).intersection(set(okex_symbols))

        coin_pairs = list(common_symbols)

        print(f"{coin} için analiz edilecek ortak pariteler: {coin_pairs}")
        return True
    except Exception as e:
        print(f"{coin} için pariteleri alırken hata: {e}")
        return False

def fetch_prices_from_exchange(exchange, symbol):
    """Belirli bir borsadan belirli bir paritenin fiyatını çeker"""
    try:
        ticker = exchange.fetch_ticker(symbol)

        # Fiyatların None olmadığından emin ol
        if ticker['bid'] is None or ticker['ask'] is None:
            print(f"{exchange.id} borsasında {symbol} için alış/satış fiyatı bulunamadı.")
            return None

        return {
            'exchange': exchange.id,
            'symbol': symbol,
            'bid': ticker['bid'],  # Alış fiyatı
            'ask': ticker['ask'],  # Satış fiyatı
            'last': ticker['last'],  # Son işlem fiyatı
            'volume': ticker.get('quoteVolume', 0),  # 24 saatlik işlem hacmi (USDT cinsinden)
            'timestamp': ticker['timestamp']
        }
    except Exception as e:
        print(f"{exchange.id} borsasından {symbol} fiyatını çekerken hata: {e}")
        return None

def fetch_all_prices():
    """Tüm pariteler için her iki borsadan fiyatları paralel olarak çeker"""
    global binance_prices, okex_prices

    binance_prices = {}
    okex_prices = {}

    with ThreadPoolExecutor(max_workers=10) as executor:
        # Binance fiyatlarını çek
        binance_futures = {symbol: executor.submit(fetch_prices_from_exchange, binance, symbol)
                          for symbol in coin_pairs}

        # OKEx fiyatlarını çek
        okex_futures = {symbol: executor.submit(fetch_prices_from_exchange, okex, symbol)
                       for symbol in coin_pairs}

        # Sonuçları topla
        for symbol, future in binance_futures.items():
            result = future.result()
            if result:
                binance_prices[symbol] = result

        for symbol, future in okex_futures.items():
            result = future.result()
            if result:
                okex_prices[symbol] = result

    valid_pairs = [symbol for symbol in coin_pairs
                  if symbol in binance_prices and symbol in okex_prices
                  and binance_prices[symbol] is not None and okex_prices[symbol] is not None]

    print(f"Fiyatları başarıyla çekilen pariteler: {valid_pairs}")
    return valid_pairs

def analyze_arbitrage_opportunities(valid_pairs):
    """İki borsa arasındaki arbitraj fırsatlarını analiz eder"""
    opportunities = []

    for symbol in valid_pairs:
        try:
            binance_data = binance_prices[symbol]
            okex_data = okex_prices[symbol]

            # Fiyatların None olmadığından emin ol
            if (binance_data['ask'] is None or binance_data['bid'] is None or
                okex_data['ask'] is None or okex_data['bid'] is None):
                print(f"{symbol} için fiyat verisi eksik, bu parite atlanıyor.")
                continue

            # Binance'den al, OKEx'de sat
            binance_buy_price = binance_data['ask']  # Binance'den alış fiyatı
            okex_sell_price = okex_data['bid']       # OKEx'de satış fiyatı

            # İşlem maliyetlerini hesapla
            amount = 100 / binance_buy_price  # 100 USDT ile alınabilecek miktar
            amount_after_fee = amount * (1 - fee_rate_binance)  # Binance işlem ücreti sonrası

            sell_amount_usdt = amount_after_fee * okex_sell_price  # OKEx'de satış sonrası USDT
            final_amount = sell_amount_usdt * (1 - fee_rate_okex)  # OKEx işlem ücreti sonrası

            profit = final_amount - 100  # Net kâr
            profit_percentage = (profit / 100) * 100  # Kâr yüzdesi

            # OKEx'den al, Binance'de sat
            okex_buy_price = okex_data['ask']        # OKEx'den alış fiyatı
            binance_sell_price = binance_data['bid']  # Binance'de satış fiyatı

            # İşlem maliyetlerini hesapla
            amount_reverse = 100 / okex_buy_price  # 100 USDT ile alınabilecek miktar
            amount_after_fee_reverse = amount_reverse * (1 - fee_rate_okex)  # OKEx işlem ücreti sonrası

            sell_amount_usdt_reverse = amount_after_fee_reverse * binance_sell_price  # Binance'de satış sonrası USDT
            final_amount_reverse = sell_amount_usdt_reverse * (1 - fee_rate_binance)  # Binance işlem ücreti sonrası

            profit_reverse = final_amount_reverse - 100  # Net kâr
            profit_percentage_reverse = (profit_reverse / 100) * 100  # Kâr yüzdesi

            # Kârlı fırsatları kaydet
            if profit_percentage > min_profit_threshold:
                opportunities.append({
                    'symbol': symbol,
                    'strategy': 'Binance -> OKX',
                    'buy_price': binance_buy_price,
                    'sell_price': okex_sell_price,
                    'profit': profit,
                    'profit_percentage': profit_percentage,
                    'binance_volume': binance_data.get('volume', 0),
                    'okex_volume': okex_data.get('volume', 0)
                })

            if profit_percentage_reverse > min_profit_threshold:
                opportunities.append({
                    'symbol': symbol,
                    'strategy': 'OKX -> Binance',
                    'buy_price': okex_buy_price,
                    'sell_price': binance_sell_price,
                    'profit': profit_reverse,
                    'profit_percentage': profit_percentage_reverse,
                    'binance_volume': binance_data.get('volume', 0),
                    'okex_volume': okex_data.get('volume', 0)
                })
        except Exception as e:
            print(f"{symbol} için arbitraj analizi yapılırken hata: {e}")
            continue

    return opportunities

def print_arbitrage_opportunities(opportunities):
    """Arbitraj fırsatlarını tablo halinde yazdırır"""
    if not opportunities:
        print("Kârlı arbitraj fırsatı bulunamadı.")
        return

    # Fırsatları kâr yüzdesine göre sırala
    opportunities.sort(key=lambda x: x['profit_percentage'], reverse=True)

    # Tablo için verileri hazırla
    table_data = []
    for opp in opportunities:
        table_data.append([
            opp['symbol'],
            opp['strategy'],
            f"{opp['buy_price']:.8f}",
            f"{opp['sell_price']:.8f}",
            f"{opp['profit']:.2f} USDT",
            f"{opp['profit_percentage']:.2f}%",
            f"{opp['binance_volume']:.2f} USDT",
            f"{opp['okex_volume']:.2f} USDT"
        ])

    headers = ["Parite", "Strateji", "Alış Fiyatı", "Satış Fiyatı", "Kâr", "Kâr %", "Binance Hacim", "OKX Hacim"]
    print("\n" + tabulate(table_data, headers=headers, tablefmt="grid"))
    sys.stdout.flush()

def analyze_triangle_arbitrage():
    """Üçgen arbitraj fırsatlarını analiz eder"""
    # Bu fonksiyon, önceki kodunuzdaki üçgen arbitraj mantığını kullanabilir
    # Şimdilik boş bırakıyorum, ihtiyaç duyarsanız ekleyebilirsiniz
    pass

def main():
    print("Binance ve OKX Arbitraj Analiz Programı")
    print("----------------------------------------")

    # Kullanıcıdan analiz türünü seç
    print("Analiz türünü seçin:")
    print("1. Tüm ortak pariteler için arbitraj analizi")
    print("2. Belirli bir coin için arbitraj analizi")
    choice = input("Seçiminiz (1/2): ").strip()

    if choice == "1":
        print("Tüm ortak pariteler analiz ediliyor...")
        if not fetch_common_pairs():
            print("Ortak pariteler alınamadı. Program sonlandırılıyor.")
            return
    elif choice == "2":
        coin = input("Hangi coini analiz edelim? (Örnek: BTC): ").strip().upper()
        print(f"{coin} için pariteler alınıyor...")
        if not fetch_specific_pairs(coin):
            print(f"{coin} için pariteler alınamadı. Program sonlandırılıyor.")
            return
    else:
        print("Geçersiz seçim. Program sonlandırılıyor.")
        return

    # Minimum kâr eşiğini kullanıcıdan al
    try:
        min_profit_input = input("Minimum kâr eşiği % (varsayılan: 1.0): ").strip()
        if min_profit_input:
            global min_profit_threshold
            min_profit_threshold = float(min_profit_input)
    except ValueError:
        print("Geçersiz değer. Varsayılan değer (1.0%) kullanılacak.")

    print(f"Program çalışıyor... Minimum kâr eşiği: %{min_profit_threshold}")
    print("Durdurmak için Ctrl+C'ye basın.")

    try:
        while True:
            # Fiyatları çek
            valid_pairs = fetch_all_prices()

            # Arbitraj fırsatlarını analiz et
            opportunities = analyze_arbitrage_opportunities(valid_pairs)

            # Sonuçları yazdır
            print_arbitrage_opportunities(opportunities)

            # Belirli bir süre bekle
            print(f"\nBir sonraki kontrol için bekleniyor ({time.strftime('%H:%M:%S')})")
            time.sleep(10)  # 10 saniye bekle

    except KeyboardInterrupt:
        print("\nProgram kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(f"\nBeklenmeyen bir hata oluştu: {e}")

if __name__ == "__main__":
    main()