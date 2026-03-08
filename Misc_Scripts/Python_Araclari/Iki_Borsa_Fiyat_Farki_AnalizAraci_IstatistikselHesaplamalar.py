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

# API URLs
BINANCE_BASE_URL = "https://api.binance.com"
OKEX_BASE_URL = "https://www.okx.com"

# Global değişkenler
binance_prices = {}
okex_prices = {}
coin_pairs = []
fee_rate_binance = 0.001  # %0.1 işlem ücreti (Binance)
fee_rate_okex = 0.001     # %0.1 işlem ücreti (OKEx)
min_profit_threshold = 1.0  # Minimum %1.0 kâr eşiği
refresh_pairs_interval = 5  # Kaç döngüde bir parite listesini yenileme (örn: 5 döngüde bir)
cycle_count = 0  # Döngü sayacı

# CCXT kütüphanesi ile borsa bağlantıları
try:
    binance = ccxt.binance({
        'enableRateLimit': True,  # API rate limit aşımını önlemek için
    })

    okex = ccxt.okx({  # okex5 yerine okx kullanın
        'enableRateLimit': True,
    })

    print(Fore.GREEN + "Borsa bağlantıları başarıyla kuruldu." + Style.RESET_ALL)
except Exception as e:
    print(Fore.RED + f"Borsa bağlantıları kurulurken hata: {e}" + Style.RESET_ALL)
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

        # İşlem hacmine göre sıralama yapmak için veri topla
        pairs_with_volume = []
        print(Fore.CYAN + f"Toplam {len(usdt_pairs)} ortak USDT paritesi bulundu. Hacim bilgileri toplanıyor..." + Style.RESET_ALL)

        # Örnek olarak ilk 50 parite için hacim bilgisi topla (hız için)
        sample_pairs = usdt_pairs[:50]

        with ThreadPoolExecutor(max_workers=10) as executor:
            binance_futures = {symbol: executor.submit(fetch_prices_from_exchange, binance, symbol)
                              for symbol in sample_pairs}

            for symbol, future in binance_futures.items():
                result = future.result()
                if result and result.get('volume', 0) > 0:
                    pairs_with_volume.append((symbol, result.get('volume', 0)))

        # Hacme göre sırala (büyükten küçüğe)
        pairs_with_volume.sort(key=lambda x: x[1], reverse=True)

        # En yüksek işlem hacmine sahip 20 parite ile çalış
        coin_pairs = [pair[0] for pair in pairs_with_volume[:40]]

        print(Fore.CYAN + f"Analiz edilecek en yüksek hacimli 20 parite: {coin_pairs}" + Style.RESET_ALL)
        return True
    except Exception as e:
        print(Fore.RED + f"Ortak pariteleri alırken hata: {e}" + Style.RESET_ALL)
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

        print(Fore.CYAN + f"{coin} için analiz edilecek ortak pariteler: {coin_pairs}" + Style.RESET_ALL)
        return True
    except Exception as e:
        print(Fore.RED + f"{coin} için pariteleri alırken hata: {e}" + Style.RESET_ALL)
        return False

def fetch_random_pairs(count=20):
    """Rastgele pariteleri seçer ve analiz eder"""
    global coin_pairs
    try:
        # Binance'den tüm pariteleri al
        binance_markets = binance.load_markets()
        binance_symbols = set([symbol for symbol in binance_markets.keys() if symbol.endswith('/USDT')])

        # OKEx'den tüm pariteleri al
        okex_markets = okex.load_markets()
        okex_symbols = set([symbol for symbol in okex_markets.keys() if symbol.endswith('/USDT')])

        # Ortak pariteleri bul
        common_symbols = binance_symbols.intersection(okex_symbols)

        # Rastgele pariteler seç
        import random
        random_pairs = random.sample(list(common_symbols), min(count, len(common_symbols)))

        # Mevcut paritelerle birleştir ve benzersiz yap
        coin_pairs = list(set(coin_pairs + random_pairs))[:count]

        print(Fore.CYAN + f"Analiz edilecek rastgele pariteler eklendi. Toplam: {len(coin_pairs)}" + Style.RESET_ALL)
        return True
    except Exception as e:
        print(Fore.RED + f"Rastgele pariteleri alırken hata: {e}" + Style.RESET_ALL)
        return False

def fetch_prices_from_exchange(exchange, symbol):
    """Belirli bir borsadan belirli bir paritenin fiyatını çeker"""
    try:
        ticker = exchange.fetch_ticker(symbol)

        # Fiyatların None olmadığından emin ol
        if ticker['bid'] is None or ticker['ask'] is None:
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
        # Hata mesajını yazdırma (çok fazla çıktı üretebilir)
        # print(Fore.YELLOW + f"{exchange.id} borsasından {symbol} fiyatını çekerken hata: {e}" + Style.RESET_ALL)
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

    print(Fore.GREEN + f"Fiyatları başarıyla çekilen pariteler: {valid_pairs}" + Style.RESET_ALL)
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
                    'strategy': 'Binance -> OKEx',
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
                    'strategy': 'OKEx -> Binance',
                    'buy_price': okex_buy_price,
                    'sell_price': binance_sell_price,
                    'profit': profit_reverse,
                    'profit_percentage': profit_percentage_reverse,
                    'binance_volume': binance_data.get('volume', 0),
                    'okex_volume': okex_data.get('volume', 0)
                })
        except Exception as e:
            # Hata mesajını yazdırma (çok fazla çıktı üretebilir)
            # print(Fore.YELLOW + f"{symbol} için arbitraj analizi yapılırken hata: {e}" + Style.RESET_ALL)
            continue

    return opportunities

def print_arbitrage_opportunities(opportunities):
    """Arbitraj fırsatlarını tablo halinde yazdırır"""
    if not opportunities:
        print(Fore.YELLOW + "Kârlı arbitraj fırsatı bulunamadı." + Style.RESET_ALL)
        return

    # Fırsatları kâr yüzdesine göre sırala
    opportunities.sort(key=lambda x: x['profit_percentage'], reverse=True)

    # Tablo için verileri hazırla
    table_data = []
    for opp in opportunities:
        table_data.append([
            Fore.GREEN + opp['symbol'] + Style.RESET_ALL,
            Fore.CYAN + opp['strategy'] + Style.RESET_ALL,
            f"{opp['buy_price']:.8f}",
            f"{opp['sell_price']:.8f}",
            Fore.YELLOW + f"{opp['profit']:.2f} USDT" + Style.RESET_ALL,
            Fore.YELLOW + f"{opp['profit_percentage']:.2f}%" + Style.RESET_ALL,
            f"{opp['binance_volume']:.2f} USDT",
            f"{opp['okex_volume']:.2f} USDT"
        ])

    headers = ["Parite", "Strateji", "Alış Fiyatı", "Satış Fiyatı", "Kâr", "Kâr %", "Binance Hacim", "OKEx Hacim"]
    print("\n" + tabulate(table_data, headers=headers, tablefmt="grid"))
    sys.stdout.flush()

def execute_arbitrage(opportunity):
    """Tespit edilen arbitraj fırsatını değerlendirir (Test modu)"""
    symbol = opportunity['symbol']
    strategy = opportunity['strategy']

    print(Fore.MAGENTA + f"\n{symbol} için {strategy} stratejisi uygulanıyor..." + Style.RESET_ALL)

    try:
        if strategy == 'Binance -> OKEx':
            # 1. Binance'den al
            print(Fore.CYAN + f"Binance'den {symbol} alınıyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(1)  # İşlem süresini simüle et

            # 2. OKX'e transfer et (gerçek senaryoda)
            print(Fore.CYAN + f"Coinler OKX'e transfer ediliyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(2)  # Transfer süresini simüle et

            # 3. OKX'de sat
            print(Fore.CYAN + f"OKX'de {symbol} satılıyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(1)  # İşlem süresini simüle et

        elif strategy == 'OKX -> Binance':
            # 1. OKX'den al
            print(Fore.CYAN + f"OKX'den {symbol} alınıyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(1)  # İşlem süresini simüle et

            # 2. Binance'e transfer et (gerçek senaryoda)
            print(Fore.CYAN + f"Coinler Binance'e transfer ediliyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(2)  # Transfer süresini simüle et

            # 3. Binance'de sat
            print(Fore.CYAN + f"Binance'de {symbol} satılıyor (simülasyon)..." + Style.RESET_ALL)
            time.sleep(1)  # İşlem süresini simüle et

        print(Fore.GREEN + f"Arbitraj işlemi tamamlandı. Beklenen kâr: {opportunity['profit']:.2f} USDT ({opportunity['profit_percentage']:.2f}%)" + Style.RESET_ALL)
        return True

    except Exception as e:
        print(Fore.RED + f"Arbitraj işlemi sırasında hata: {e}" + Style.RESET_ALL)
        return False

def main():
    print(Fore.GREEN + "Binance ve OKX Arbitraj Analiz Programı" + Style.RESET_ALL)
    print(Fore.GREEN + "----------------------------------------" + Style.RESET_ALL)

    # Kullanıcıdan analiz türünü seç
    print("Analiz türünü seçin:")
    print("1. Tüm ortak pariteler için arbitraj analizi")
    print("2. Belirli bir coin için arbitraj analizi")
    print("3. Test modu (simülasyon işlemleri)")
    print("4. Dinamik mod (sürekli yeni pariteler ekler)")
    choice = input("Seçiminiz (1/2/3/4): ").strip()

    if choice == "1":
        print(Fore.CYAN + "Tüm ortak pariteler analiz ediliyor..." + Style.RESET_ALL)
        if not fetch_common_pairs():
            print(Fore.RED + "Ortak pariteler alınamadı. Program sonlandırılıyor." + Style.RESET_ALL)
            return
    elif choice == "2":
        coin = input("Hangi coini analiz edelim? (Örnek: BTC): ").strip().upper()
        print(Fore.CYAN + f"{coin} için pariteler alınıyor..." + Style.RESET_ALL)
        if not fetch_specific_pairs(coin):
            print(Fore.RED + f"{coin} için pariteler alınamadı. Program sonlandırılıyor." + Style.RESET_ALL)
            return
    elif choice == "3":
        print(Fore.MAGENTA + "Test modu seçildi. Simülasyon işlemleri yapılacak." + Style.RESET_ALL)
        if not fetch_common_pairs():
            print(Fore.RED + "Ortak pariteler alınamadı. Program sonlandırılıyor." + Style.RESET_ALL)
            return
    elif choice == "4":
        print(Fore.MAGENTA + "Dinamik mod seçildi. Sürekli yeni pariteler eklenecek." + Style.RESET_ALL)
        if not fetch_common_pairs():
            print(Fore.RED + "Ortak pariteler alınamadı. Program sonlandırılıyor." + Style.RESET_ALL)
            return

        # Dinamik mod için yenileme aralığını sor
        try:
            refresh_input = input("Kaç döngüde bir parite listesi yenilensin? (varsayılan: 5): ").strip()
            if refresh_input:
                global refresh_pairs_interval
                refresh_pairs_interval = int(refresh_input)
        except ValueError:
            print(Fore.YELLOW + "Geçersiz değer. Varsayılan değer (5) kullanılacak." + Style.RESET_ALL)
    else:
        print(Fore.RED + "Geçersiz seçim. Program sonlandırılıyor." + Style.RESET_ALL)
        return

    # Minimum kâr eşiğini kullanıcıdan al
    try:
        min_profit_input = input("Minimum kâr eşiği % (varsayılan: 1.0): ").strip()
        if min_profit_input:
            global min_profit_threshold
            min_profit_threshold = float(min_profit_input)
    except ValueError:
        print(Fore.YELLOW + "Geçersiz değer. Varsayılan değer (1.0%) kullanılacak." + Style.RESET_ALL)

    print(Fore.GREEN + f"Program çalışıyor... Minimum kâr eşiği: %{min_profit_threshold}" + Style.RESET_ALL)
    print(Fore.YELLOW + "Durdurmak için Ctrl+C'ye basın." + Style.RESET_ALL)

    try:
        global cycle_count
        while True:
            # Dinamik modda belirli aralıklarla parite listesini yenile
            if choice == "4" and cycle_count % refresh_pairs_interval == 0:
                print(Fore.MAGENTA + "Parite listesi yenileniyor..." + Style.RESET_ALL)
                fetch_random_pairs(10)  # Her seferinde 10 rastgele parite ekle

            # Fiyatları çek
            valid_pairs = fetch_all_prices()

            # Arbitraj fırsatlarını analiz et
            opportunities = analyze_arbitrage_opportunities(valid_pairs)

            # Sonuçları yazdır
            print_arbitrage_opportunities(opportunities)

            # Test modunda işlem simülasyonu
            if choice == "3" and opportunities:
                execute_arbitrage(opportunities[0])  # En kârlı fırsatı değerlendir

            # Belirli bir süre bekle
            current_time = time.strftime('%H:%M:%S')
            print(Fore.CYAN + f"\nBir sonraki kontrol için bekleniyor ({current_time})" + Style.RESET_ALL)
            time.sleep(2)  # 10 saniye bekle

            cycle_count += 1

    except KeyboardInterrupt:
        print(Fore.YELLOW + "\nProgram kullanıcı tarafından durduruldu." + Style.RESET_ALL)
    except Exception as e:
        print(Fore.RED + f"\nBeklenmeyen bir hata oluştu: {e}" + Style.RESET_ALL)

if __name__ == "__main__":
    main()