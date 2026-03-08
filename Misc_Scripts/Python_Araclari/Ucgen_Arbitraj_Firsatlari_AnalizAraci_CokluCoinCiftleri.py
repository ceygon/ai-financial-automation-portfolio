import time
import requests
from tabulate import tabulate
from itertools import combinations, permutations
import sys

# Binance REST API base URL
BASE_URL = "https://api.binance.com"

# Global değişkenler
prices = {}
coin_pairs = []
fee_rate = 0.001  # %0.1 işlem ücreti

def fetch_coin_pairs(coin):
    """Verilen coine ait pariteleri Binance'tan çeker"""
    global coin_pairs
    try:
        response = requests.get(f"{BASE_URL}/api/v3/exchangeInfo")
        response.raise_for_status()
        exchange_info = response.json()
        coin_pairs = []

        # Ana pariteleri ekle (BTC, ETH, USDT, BNB)
        main_quotes = ['btc', 'eth', 'usdt', 'bnb', 'busd', 'try']

        # Önce coin'in kendi paritelerini ekle
        for symbol_info in exchange_info['symbols']:
            if (symbol_info['baseAsset'].upper() == coin.upper() and
                symbol_info['status'] == 'TRADING'):
                coin_pairs.append(symbol_info['symbol'].lower())

        # Sonra ana paritelerin birbirleriyle olan paritelerini ekle
        for symbol_info in exchange_info['symbols']:
            base = symbol_info['baseAsset'].lower()
            quote = symbol_info['quoteAsset'].lower()

            # Ana pariteler arasındaki ilişkileri ekle
            if (base in main_quotes and quote in main_quotes and
                symbol_info['status'] == 'TRADING'):
                pair = symbol_info['symbol'].lower()
                if pair not in coin_pairs:
                    coin_pairs.append(pair)

        print(f"Analiz edilecek pariteler: {coin_pairs}")
        return True
    except requests.RequestException as e:
        print(f"Pariteleri alırken hata: {e}")
        coin_pairs = []
        return False

def fetch_prices():
    """Tüm pariteler için fiyatları REST API ile çeker"""
    global coin_pairs
    valid_pairs = []
    for pair in coin_pairs:
        try:
            response = requests.get(f"{BASE_URL}/api/v3/ticker/price", params={"symbol": pair.upper()})
            response.raise_for_status()
            data = response.json()
            prices[pair] = float(data['price'])
            valid_pairs.append(pair)
        except requests.RequestException as e:
            print(f"{pair} fiyatını çekerken hata: {e} - Bu parite listeden çıkarılıyor.")
    # Sadece geçerli paritelerle devam et
    coin_pairs[:] = valid_pairs
    print(f"Geçerli pariteler: {coin_pairs}")

def analyze_triangle(pair1, pair2, pair3):
    """Üçgen arbitrajı kontrol eder"""
    if all(pair in prices for pair in [pair1, pair2, pair3]):
        # İşlem süresini ölçmek için başlangıç zamanı
        start_time = time.time()

        # Parite isimlerini ayrıştır
        p1_base, p1_quote = split_pair(pair1)
        p2_base, p2_quote = split_pair(pair2)
        p3_base, p3_quote = split_pair(pair3)

        price1 = prices[pair1]
        price2 = prices[pair2]
        price3 = prices[pair3]

        initial_amount = 100  # Başlangıç miktarı
        amount = initial_amount

        # Arbitraj döngüsünü kontrol et: A -> B -> C -> A
        if (p1_quote == p2_base and p2_quote == p3_base and p3_quote == p1_base):
            # 1. İşlem: A -> B
            amount_b = amount * price1  # A ile B al
            amount_b_after_fee = amount_b * (1 - fee_rate)

            # 2. İşlem: B -> C
            amount_c = amount_b_after_fee * price2  # B ile C al
            amount_c_after_fee = amount_c * (1 - fee_rate)

            # 3. İşlem: C -> A
            final_amount = amount_c_after_fee * price3  # C ile A al
            final_amount_after_fee = final_amount * (1 - fee_rate)

            net_profit = final_amount_after_fee - initial_amount
            net_profit_percentage = (net_profit / initial_amount) * 100

            # İşlem süresini hesapla
            end_time = time.time()
            duration = end_time - start_time

            # Sadece kâr pozitifse tabloyu göster
            if net_profit > 0:
                print_arbitrage_details(
                    "Üçgen", [pair1, pair2, pair3], initial_amount, final_amount_after_fee,
                    net_profit, net_profit_percentage, [price1, price2, price3], duration
                )
                return True
    return False

def analyze_dual(pair1, pair2):
    """İkili arbitraj kontrol eder (A -> B -> A)"""
    if all(pair in prices for pair in [pair1, pair2]):
        # Parite isimlerini ayrıştır
        p1_base, p1_quote = split_pair(pair1)
        p2_base, p2_quote = split_pair(pair2)

        # İkili arbitraj için pariteler uygun mu kontrol et
        if p1_base == p2_base and p1_quote != p2_quote:
            start_time = time.time()

            # Fiyatları al
            price1 = prices[pair1]  # p1_base/p1_quote
            price2 = prices[pair2]  # p2_base/p2_quote

            # Çapraz kur hesapla
            cross_rate = 0

            # p1_quote/p2_quote paritesini bul
            cross_pair = f"{p1_quote}{p2_quote}"
            reverse_cross_pair = f"{p2_quote}{p1_quote}"

            if cross_pair in prices:
                cross_rate = prices[cross_pair]
                # A -> B -> A döngüsü
                initial_amount = 100  # Başlangıç miktarı (p1_base cinsinden)

                # 1. İşlem: p1_base -> p1_quote
                amount_quote1 = initial_amount * price1
                amount_quote1_after_fee = amount_quote1 * (1 - fee_rate)

                # 2. İşlem: p1_quote -> p2_quote
                amount_quote2 = amount_quote1_after_fee * cross_rate
                amount_quote2_after_fee = amount_quote2 * (1 - fee_rate)

                # 3. İşlem: p2_quote -> p1_base
                final_amount = amount_quote2_after_fee / price2
                final_amount_after_fee = final_amount * (1 - fee_rate)

                net_profit = final_amount_after_fee - initial_amount
                net_profit_percentage = (net_profit / initial_amount) * 100

                end_time = time.time()
                duration = end_time - start_time

                if net_profit > 0:
                    print_arbitrage_details(
                        "İkili", [pair1, cross_pair, pair2], initial_amount, final_amount_after_fee,
                        net_profit, net_profit_percentage, [price1, cross_rate, 1/price2], duration
                    )
                    return True

            elif reverse_cross_pair in prices:
                cross_rate = 1 / prices[reverse_cross_pair]
                # Benzer hesaplama...

    return False

def split_pair(pair):
    """Parite ismini base ve quote olarak ayırır"""
    for quote in ['usdt', 'btc', 'eth', 'bnb', 'busd', 'try']:
        if pair.endswith(quote):
            base = pair[:-len(quote)]
            return base, quote
    # Varsayılan olarak son 4 karakteri quote kabul et
    return pair[:-4], pair[-4:]

def print_arbitrage_details(arb_type, pairs, initial_amount, final_amount, net_profit, net_profit_percentage, prices, duration):
    """Arbitraj fırsatını detaylı olarak yazdırır"""
    data = [
        ["Arbitraj Tipi", arb_type],
        ["Pariteler", " -> ".join(pairs)],
        ["Başlangıç", f"{initial_amount:.2f}"],
        ["Sonuç", f"{final_amount:.2f}"],
        ["Net Kâr", f"{net_profit:.2f}"],
        ["Net Kâr (%)", f"{net_profit_percentage:.2f}%"],
        ["Fiyatlar", ", ".join([f"{p:.6f}" for p in prices])],
        ["Süre", f"{duration:.4f} saniye"]
    ]
    print("\n" + tabulate(data, headers=["Bilgi", "Değer"], tablefmt="grid"))
    sys.stdout.flush()

def main():
    # Kullanıcıdan coin al
    coin = input("Hangi coini analiz edelim? (Örnek: JASMY): ").strip().upper()
    print(f"{coin} için pariteler alınıyor...")
    fetch_coin_pairs(coin)

    print("Program çalışıyor... Durdurmak için Ctrl+C'ye basın.")

    arbitrage_found = False
    while True:
        fetch_prices()

        # Üçgen arbitraj kontrolü
        for pair1, pair2, pair3 in permutations(coin_pairs, 3):
            if analyze_triangle(pair1, pair2, pair3):
                arbitrage_found = True

        # İkili arbitraj kontrolü (üçgen bulunamazsa)
        if not arbitrage_found:
            for pair1, pair2 in combinations(coin_pairs, 2):
                if analyze_dual(pair1, pair2):
                    arbitrage_found = True

        if not arbitrage_found:
            print("Henüz kârlı arbitraj fırsatı bulunamadı...")

        time.sleep(5)
        arbitrage_found = False

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nProgram kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(f"\nBeklenmeyen bir hata oluştu: {e}")