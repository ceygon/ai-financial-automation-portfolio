import pandas as pd
import numpy as np
from binance.client import Client
from binance.exceptions import BinanceAPIException
import logging
import time
from tqdm import tqdm

# Logging ayarları
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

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
        return None, None

api_key, api_secret = read_api_keys()
if not api_key or not api_secret:
    print("HATA: api_keys.txt dosyası bulunamadı veya formatı yanlış!")
    exit()

client = Client(api_key=api_key, api_secret=api_secret, testnet=False)

def get_active_futures_symbols(client):
    """Aktif futures sembollerini getirir."""
    try:
        exchange_info = client.futures_exchange_info()
        return [s['symbol'] for s in exchange_info['symbols']
                if s['status'] == 'TRADING' and s['symbol'].endswith('USDT')]
    except Exception as e:
        logging.error(f"Aktif semboller alınamadı: {e}")
        return []

def get_highest_volume_symbols(client, limit=20):
    """En yüksek hacimli futures sembolleri."""
    try:
        tickers = client.futures_ticker()
        active_symbols = get_active_futures_symbols(client)
        symbols = []

        for ticker in tqdm(tickers, desc="Semboller işleniyor"):
            symbol = ticker['symbol']
            if symbol in active_symbols and float(ticker['volume']) > 0:
                symbols.append({
                    'symbol': symbol.replace('USDT', ''),
                    'volume': float(ticker['volume'])
                })

        symbols.sort(key=lambda x: x['volume'], reverse=True)
        return [sym['symbol'] for sym in symbols[:limit]]
    except Exception as e:
        logging.error(f"Hacim verileri alınamadı: {e}")
        return []

def get_price_data(client, symbol, days=200):
    """200 günlük fiyat verilerini alır."""
    try:
        interval = Client.KLINE_INTERVAL_1DAY
        klines = client.futures_klines(
            symbol=f"{symbol}USDT",
            interval=interval,
            limit=days
        )
        df = pd.DataFrame(klines, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', *['_']*6])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df = df[['timestamp', 'close']].astype({'close': float})
        return df.set_index('timestamp')
    except BinanceAPIException as e:
        logging.error(f"{symbol} için veri çekilemedi: {e}")
        return None
    except Exception as e:
        logging.error(f"Beklenmeyen hata ({symbol}): {e}")
        return None

def calculate_z_score(df1, df2):
    """İki sembol arasındaki Z-Score'u hesaplar."""
    spread = df1['close'] - df2['close'] * (df1['close'].iloc[-1] / df2['close'].iloc[-1])
    mean = spread.mean()
    std = spread.std()
    if std == 0:
        return 0
    return (spread.iloc[-1] - mean) / std

def get_open_positions(client):
    """Açık pozisyonları döndürür."""
    if not client:
        return []
    try:
        account_info = client.futures_position_information()
        open_positions = []
        for pos in account_info:
            if float(pos['positionAmt']) != 0:
                symbol = pos['symbol'].replace('USDT', '')
                amount = float(pos['positionAmt'])
                entry_price = float(pos['entryPrice'])
                current_price = float(pos['markPrice'])
                open_positions.append({
                    'symbol': symbol,
                    'amount': amount,
                    'entry_price': entry_price,
                    'current_price': current_price,
                    'position_side': 'LONG' if amount > 0 else 'SHORT'
                })
        return open_positions
    except Exception as e:
        logging.error(f"Açık pozisyonlar okunamadı: {e}")
        return []

def check_close_position(z_score, current_profit, threshold=1.5, close_threshold=0.5, loss_limit=-5):
    """Kapatma kararı verir."""
    if (z_score >= threshold or z_score <= -threshold) or (abs(z_score) <= close_threshold and current_profit <= loss_limit):
        return True
    return False

def analyze_specific_pair(client, pair1, pair2, days=200):
    df1 = get_price_data(client, pair1, days)
    df2 = get_price_data(client, pair2, days)

    if df1 is None or df2 is None:
        return None

    correlation = df1['close'].corr(df2['close'])
    z_score = calculate_z_score(df1, df2)
    hedge_ratio = df1['close'].iloc[-1] / df2['close'].iloc[-1] if df2['close'].iloc[-1] != 0 else 0

    return {
        'Pair': f"{pair1}-{pair2}",
        'Korelasyon': correlation,
        'Z-Score': z_score,
        'Hedge Oranı': hedge_ratio
    }

def check_pair_viability(z_score, hedge_ratio):
    if abs(z_score) > 2:
        return "Yüksek Risk - Z-Score aşırı sapmış"
    elif not (0.1 < hedge_ratio < 10):
        return "Dengesiz Hedge Oranı"
    else:
        return "Uygun"

def find_best_pair_for_symbol(client, symbol, exclude_symbols=None, min_correlation=0.7, days=200):
    if exclude_symbols is None:
        exclude_symbols = []
    all_symbols = get_highest_volume_symbols(client, limit=50)
    best_pair = None
    best_corr = 0

    for other_symbol in all_symbols:
        if other_symbol == symbol or other_symbol in exclude_symbols:
            continue

        pair_data = analyze_specific_pair(client, symbol, other_symbol, days)
        if pair_data and pair_data['Korelasyon'] > best_corr:
            best_corr = pair_data['Korelasyon']
            best_pair = pair_data

    return best_pair if best_corr >= min_correlation else None

def prompt_user_close(position_info):
    print(f"\nPozisyon: {position_info['symbol']}/USDT")
    print(f"  Parite: {position_info['pair']}")
    print(f"  Yön: {position_info['position_side']}")
    print(f"  Miktar: {abs(position_info['amount']):.4f}")
    print(f"  Giriş Fiyatı: {position_info['entry_price']:.4f} USDT")
    print(f"  Mevcut Fiyat: {position_info['current_price']:.4f} USDT")
    print(f"  Gerçekleşmemiş Kâr/Zarar: {position_info['profit']:.4f} USDT")
    print(f"  Mevcut Z-Score: {position_info['z_score']:.4f}")
    while True:
        choice = input("Pozisyonu kapatmak istiyor musunuz? (E/H): ").strip().upper()
        if choice in ['E', 'H']:
            return choice == 'E'
        print("Lütfen 'E' (Evet) veya 'H' (Hayır) giriniz.")

def main():
    logging.info("Futures piyasasında işlem gören en yüksek hacimli coin'ler belirleniyor...")
    symbols = get_highest_volume_symbols(client, limit=30)

    open_positions = get_open_positions(client)
    open_symbols = list(set([pos['symbol'] for pos in open_positions]))

    for sym in open_symbols:
        if sym not in symbols:
            symbols.append(sym)
            logging.info(f"Açık pozisyon sembolü eklendi: {sym}")

    logging.info(f"Analiz edilecek semboller: {', '.join(symbols)}")

    price_data = {}
    for symbol in tqdm(symbols, desc="Fiyat verileri çekiliyor"):
        df = get_price_data(client, symbol)
        if df is not None and len(df) > 0:
            price_data[symbol] = df
            logging.info(f"{symbol}/USDT için {len(df)} veri noktası çekildi.")
        else:
            logging.warning(f"{symbol} için veri çekilemedi, atlanıyor...")

    # Tüm pairs'i oluştur
    all_pairs = []
    for i in range(len(symbols)):
        for j in range(i+1, len(symbols)):
            sym1, sym2 = symbols[i], symbols[j]
            if sym1 not in price_data or sym2 not in price_data:
                continue
            df1, df2 = price_data[sym1], price_data[sym2]

            correlation = df1['close'].corr(df2['close'])
            z_score = calculate_z_score(df1, df2)

            hedge_ratio = df1['close'].iloc[-1] / df2['close'].iloc[-1] if df2['close'].iloc[-1] != 0 else 0

            all_pairs.append({
                'Pair': f"{sym1}-{sym2}",
                'Korelasyon': correlation,
                'Z-Score': z_score,
                'Hedge Oranı': hedge_ratio
            })

    # Açılan pozisyon sembolleri ile ilgili pairs'i öncelikli olarak sırala
    all_pairs.sort(
        key=lambda x: (
            -any(s in open_symbols for s in x['Pair'].split('-')),
            -x['Korelasyon']
        )
    )

    top_pairs = all_pairs[:10]  # En iyi 10'u göster

    print("\n" + "="*110)
    print("                                             AÇIK POZİSYONLARI OTOMATİK ANALİZ")
    print("="*110)

    if not client:
        print("API anahtarı girilmediği için açık pozisyon kontrolü yapılamıyor.")
        return

    for pos in open_positions:
        symbol = pos['symbol']
        matching_pairs = [p for p in all_pairs if symbol in p['Pair'].split('-')]
        if not matching_pairs:
            print(f"{symbol} için uygun bir pairs bulunamadı. Pozisyon kontrol edilemedi.")
            continue

        pair_info = matching_pairs[0]
        pair_symbols = pair_info['Pair'].split('-')

        if pair_symbols[0] not in price_data or pair_symbols[1] not in price_data:
            print(f"{pair_info['Pair']} için fiyat verisi eksik, pozisyon kontrolü atlandı.")
            continue

        df1 = price_data[pair_symbols[0]]
        df2 = price_data[pair_symbols[1]]
        current_z_score = calculate_z_score(df1, df2)

        current_profit = (pos['current_price'] - pos['entry_price']) * pos['amount']

        should_close = check_close_position(current_z_score, current_profit)

        position_info = {
            'symbol': symbol,
            'pair': pair_info['Pair'],
            'position_side': pos['position_side'],
            'amount': pos['amount'],
            'entry_price': pos['entry_price'],
            'current_price': pos['current_price'],
            'profit': current_profit,
            'z_score': current_z_score
        }

        print(f"\nPozisyon: {symbol}/USDT")
        print(f"  Parite: {pair_info['Pair']}")
        print(f"  Yön: {pos['position_side']}")
        print(f"  Miktar: {abs(pos['amount']):.4f}")
        print(f"  Giriş Fiyatı: {pos['entry_price']:.4f} USDT")
        print(f"  Mevcut Fiyat: {pos['current_price']:.4f} USDT")
        print(f"  Gerçekleşmemiş Kâr/Zarar: {current_profit:.4f} USDT")
        print(f"  Mevcut Z-Score: {current_z_score:.4f}")

        if should_close:
            print(f"Z-Score ({current_z_score:.4f}) eşiği veya kapanma eşiği ile uyumlu. Pozisyonu kapatmayı düşünebilirsiniz.")
            if prompt_user_close(position_info):
                print(f"Pozisyonu kapatma işlemi onaylandı: {symbol}")
                # Burada pozisyon kapatma kodu eklenebilir (Binance API ile)
            else:
                print(f"Pozisyon kapatma reddedildi: {symbol}")
        else:
            print(f"Z-Score henüz eşiğe ulaşmadı. Pozisyonu açık tutabilirsiniz.")

    print("\n" + "="*110)
    print("                                             EN KARLI 10 PAIRS TRADING FIRSATI")
    print("="*110)
    for i, pair in enumerate(top_pairs, 1):
        print(f"{i}. {pair['Pair']} - Korelasyon: {pair['Korelasyon']:.4f}, Z-Score: {pair['Z-Score']:.4f}, Hedge Oranı: {pair['Hedge Oranı']:.4f}")

    # Manuel çiftlerin güncel durumunu göster
    manual_pairs = [('ETH','BNB'), ('AVAX','GAS'), ('LINK','SOL'), ('CRV','SUI')]
    print("\n" + "="*50)
    print("  MANUEL TANIMLI ÇİFTLERİN GÜNCEL ANALİZİ")
    print("="*50)
    for pair1, pair2 in manual_pairs:
        data = analyze_specific_pair(client, pair1, pair2)
        if data:
            status = "✅ Uygun" if data['Korelasyon'] >= 0.8 else "❌ Riskli"
            print(f"{pair1}-{pair2}:")
            print(f"  Korelasyon: {data['Korelasyon']:.2f} | Z-Score: {data['Z-Score']:.2f} | Durum: {status}")
            print("-"*40)

if __name__ == "__main__":
    main()