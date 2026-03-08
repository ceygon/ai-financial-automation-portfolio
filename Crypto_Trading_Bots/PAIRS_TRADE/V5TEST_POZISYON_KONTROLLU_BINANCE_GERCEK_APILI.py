import time
import pandas as pd
import numpy as np
from statsmodels.tsa.stattools import coint
import statsmodels.api as sm
from datetime import datetime, timedelta
import warnings
import ccxt
import logging
import os
from colorama import Fore, Style, init
from tabulate import tabulate
from tqdm import tqdm
import tenacity

# Colorama’yı başlat
init()
warnings.filterwarnings('ignore')

# Sonuçlar için klasör oluştur
RESULTS_DIR = "resultsabacus"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(RESULTS_DIR, "pairs_trading_v8.log")),
        logging.StreamHandler()
    ]
)

# Sabitler
TIMEFRAME = '1d'  # Günlük veri
FEE_RATE = 0.001  # %0.1 komisyon oranı
MIN_CORRELATION = 0.6  # Minimum korelasyon eşiği
MAX_P_VALUE = 0.1  # Maksimum p-değeri eşiği
ZSCORE_THRESHOLD = 1.0  # Z-score açma eşiği
ZSCORE_CLOSE_THRESHOLD = 0.5  # Z-score kapanma eşiği
MIN_DATA_POINTS = 30  # Minimum veri noktası
MAX_LEVERAGE = 10  # Maksimum kaldıraç
MIN_LEVERAGE = 2   # Minimum kaldıraç
HEDGE_RATIO_MIN = 0.001  # Minimum hedge oranı
HEDGE_RATIO_MAX = 1000   # Maksimum hedge oranı
MAX_POSITION_PER_SYMBOL = 0.5  # Bir sembol için maksimum pozisyon (cüzdan bakiyesinin %50’si)
SLIPPAGE_TOLERANCE = 0.005  # Fiyat kayması toleransı (%0.5)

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

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def get_futures_exchange(api_key=None, api_secret=None):
    """Futures piyasası için exchange nesnesi oluşturur."""
    try:
        exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
        exchange.check_required_credentials()
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulurken hata: {e}")
        raise

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def get_futures_symbols(exchange, limit=60):
    """Futures piyasasında en hacimli sembolleri alır."""
    try:
        markets = exchange.load_markets()
        tickers = exchange.fetch_tickers()
        volumes = [
            {'symbol': symbol.split('/')[0].upper(), 'volume': tickers.get(symbol, {}).get('quoteVolume', 0)}
            for symbol in markets
            if symbol.endswith('USDT:USDT') and markets[symbol].get('info', {}).get('contractType') == 'PERPETUAL'
        ]
        volumes.sort(key=lambda x: x['volume'], reverse=True)
        top_symbols = [v['symbol'] for v in volumes if v['volume'] > 50000000][:limit]
        logging.info(f"En yüksek hacimli {len(top_symbols)} futures sembolü: {top_symbols}")
        return top_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınırken hata: {e}")
        return []

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def fetch_historical_data(exchange, symbol, days=200, timeframe=TIMEFRAME, fallback_timeframe='4h'):
    """Binance’tan geçmiş fiyat verilerini çeker, veri eksikse daha kısa zaman dilimi dener."""
    try:
        symbol = symbol.upper()
        market_symbol = f"{symbol}/USDT:USDT"
        if market_symbol not in exchange.markets:
            logging.warning(f"{symbol}/USDT piyasası mevcut değil, atlanıyor.")
            return None
        since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
        ohlcv = exchange.fetch_ohlcv(market_symbol, timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        if len(df) < MIN_DATA_POINTS:
            logging.warning(f"{symbol}/USDT için yeterli veri yok ({len(df)}), {fallback_timeframe} deneniyor.")
            ohlcv = exchange.fetch_ohlcv(market_symbol, fallback_timeframe, since=since, limit=1000)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            df = df['close'].resample('1D').last().to_frame()
            if len(df) < MIN_DATA_POINTS:
                logging.warning(f"{symbol}/USDT için {fallback_timeframe} ile de yeterli veri yok ({len(df)}), atlanıyor.")
                return None
        logging.info(f"{symbol}/USDT için {len(df)} veri noktası çekildi.")
        return df['close'].rename(symbol)
    except Exception as e:
        logging.error(f"{symbol} verisi çekilemedi: {e}")
        return None

def fetch_all_historical_data(exchange, symbols, days=200):
    """Tüm semboller için geçmiş verileri çeker."""
    data = {}
    print(f"Geçmiş fiyat verileri çekiliyor ({days} gün)...")
    for symbol in tqdm(symbols, desc="Veri çekiliyor"):
        result = fetch_historical_data(exchange, symbol, days)
        if result is not None:
            data[symbol] = result
            logging.info(f"{symbol} için veri başarıyla çekildi.")
        else:
            logging.warning(f"{symbol} için veri çekilemedi, atlanıyor.")
    price_data = pd.DataFrame(data)
    price_data = price_data.fillna(method='ffill').fillna(method='bfill')
    return price_data

def calculate_zscore(spread, window=20):
    """Rolling window ile Z-score hesaplar."""
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

def calculate_expected_pnl(pair_data, leverage, amount_usdt):
    """Tahmini kâr/zarar hesaplar, volatiliteye dayalı güven aralığı ile."""
    try:
        spread = pair_data['spread']
        mean_spread = np.mean(spread[-20:])
        current_spread = spread[-1]
        std_spread = np.std(spread[-20:])
        expected_reversion = mean_spread - current_spread
        price1 = pair_data['price1']
        position_value = amount_usdt * leverage
        expected_pnl = (expected_reversion / price1) * position_value
        confidence_interval = 1.96 * std_spread / price1 * position_value  # %95 güven aralığı
        return max(expected_pnl - confidence_interval, 0)  # Negatif PNL’yi sıfırlıyoruz
    except Exception as e:
        logging.error(f"Tahmini PNL hesaplanamadı: {e}")
        return 0

def calculate_stop_loss_take_profit(spread):
    """Spread’in tarihsel standart sapmasına dayalı stop-loss ve take-profit seviyeleri hesaplar."""
    try:
        spread_series = pd.Series(spread)
        mean_spread = spread_series[-20:].mean()
        std_spread = spread_series[-20:].std()
        take_profit = mean_spread
        stop_loss = mean_spread + 2 * std_spread if spread[-1] < mean_spread else mean_spread - 2 * std_spread
        return stop_loss, take_profit
    except Exception as e:
        logging.error(f"Stop-loss/take-profit hesaplanamadı: {e}")
        return None, None

def analyze_pair(exchange, price_data, symbol1, symbol2):
    """İki sembol arasındaki pairs trading potansiyelini analiz eder."""
    try:
        symbol1, symbol2 = symbol1.upper(), symbol2.upper()
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            return None

        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        if len(S1) < MIN_DATA_POINTS or len(S2) < MIN_DATA_POINTS or np.std(S1) < 1e-10 or np.std(S2) < 1e-10:
            return None

        correlation = np.corrcoef(S1, S2)[0, 1]
        if abs(correlation) < MIN_CORRELATION:
            return None

        score, pvalue, _ = coint(S1, S2)
        if pvalue > MAX_P_VALUE:
            return None

        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        if not HEDGE_RATIO_MIN < abs(hedge_ratio) < HEDGE_RATIO_MAX:
            logging.warning(f"{symbol1}-{symbol2} için hedge oranı ({hedge_ratio:.4f}) dengesiz, atlanıyor.")
            return None

        spread = S1 - hedge_ratio * S2
        z_score = calculate_zscore(spread, window=20)
        if np.isnan(z_score).all():
            return None
        current_z = z_score[-1]

        ticker1 = exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
        ticker2 = exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
        price1 = ticker1['last']
        price2 = ticker2['last']

        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'p_value': pvalue,
            'hedge_ratio': hedge_ratio,
            'current_zscore': current_z,
            'spread': spread,
            'zscore': z_score,
            'price1': price1,
            'price2': price2
        }
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analiz edilirken hata: {e}")
        return None

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
def get_open_positions(exchange):
    """Açık pozisyonları döndürür."""
    try:
        positions = exchange.fetch_positions()
        open_positions = []
        for pos in positions:
            if float(pos['contracts']) != 0:
                symbol = pos['symbol'].split('/')[0].upper()
                amount = float(pos['contracts'])
                entry_price = float(pos['entryPrice'])
                current_price = float(pos['markPrice'])
                unrealized_pnl = float(pos['unrealizedPnl'])
                side = pos['side'].upper()
                open_positions.append({
                    'symbol': symbol,
                    'amount': amount,
                    'entry_price': entry_price,
                    'current_price': current_price,
                    'unrealized_pnl': unrealized_pnl,
                    'side': side
                })
        return open_positions
    except Exception as e:
        logging.error(f"Açık pozisyonlar alınamadı: {e}")
        return []

def calculate_zscore_for_pair(exchange, price_data, symbol1, symbol2):
    """Belirtilen parite için mevcut Z-score’u hesaplar."""
    try:
        symbol1, symbol2 = symbol1.upper(), symbol2.upper()
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            df1 = fetch_historical_data(exchange, symbol1)
            df2 = fetch_historical_data(exchange, symbol2)
            if df1 is None or df2 is None:
                raise ValueError(f"{symbol1} veya {symbol2} için veri çekilemedi.")
            price_data[symbol1] = df1
            price_data[symbol2] = df2

        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=20)
        current_zscore = zscore[-1]
        return current_zscore, hedge_ratio
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} için Z-score hesaplanırken hata: {e}")
        return None, None

def find_best_pair_for_symbol(exchange, price_data, symbol, all_pairs):
    """Belirtilen sembol için en uygun pariteyi bulur."""
    try:
        symbol = symbol.upper()
        matching_pairs = [p for p in all_pairs if symbol in [p['symbol1'], p['symbol2']]]
        if not matching_pairs:
            logging.warning(f"{symbol} için uygun parite bulunamadı.")
            return None
        best_pair = max(matching_pairs, key=lambda x: x['correlation'], default=None)
        return best_pair
    except Exception as e:
        logging.error(f"{symbol} için en iyi parite bulunurken hata: {e}")
        return None

def close_position(exchange, symbol, side, amount):
    """Belirtilen pozisyonu kapatır."""
    try:
        symbol = symbol.upper()
        close_side = "buy" if side.lower() == "sell" else "sell"
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        params = {'positionSide': position_side}

        # Mevcut pozisyon miktarını kontrol et
        positions = exchange.fetch_positions([f"{symbol}/USDT:USDT"])
        position_exists = False
        actual_amount = 0
        for pos in positions:
            if pos['symbol'].split('/')[0].upper() == symbol and float(pos['contracts']) != 0:
                if pos['side'].upper() == side:
                    position_exists = True
                    actual_amount = float(pos['contracts'])
                    break

        if not position_exists:
            print(f"{symbol} için kapatılacak açık pozisyon bulunamadı.")
            logging.info(f"{symbol} için kapatılacak açık pozisyon bulunamadı.")
            return False

        if abs(actual_amount) < abs(amount):
            amount = actual_amount  # Sadece mevcut pozisyon miktarıyla kapat

        params['reduceOnly'] = True
        order = exchange.create_market_order(
            symbol=f"{symbol}/USDT:USDT",
            side=close_side,
            amount=abs(amount),
            params=params
        )
        print(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
        logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
        return True
    except Exception as e:
        if "reduceonly" in str(e).lower():
            print(f"reduceOnly hatası alındı, alternatif yöntem deneniyor...")
            try:
                params.pop('reduceOnly', None)
                order = exchange.create_market_order(
                    symbol=f"{symbol}/USDT:USDT",
                    side=close_side,
                    amount=abs(amount),
                    params=params
                )
                print(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
                logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
                return True
            except Exception as e2:
                logging.error(f"{symbol} için alternatif kapatma yöntemi başarısız: {e2}")
                print(f"Hata: {symbol} için pozisyon kapatılamadı. Detay: {e2}")
                return False
        else:
            logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
            print(f"Hata: {symbol} için pozisyon kapatılamadı. Detay: {e}")
            return False

def check_and_close_positions(exchange, price_data, all_pairs):
    """Açık pozisyonları kontrol eder ve Z-score’a göre kapatır."""
    print("\n" + "="*80)
    print(" "*30 + "AÇIK POZİSYONLARI KONTROL ETME")
    print("="*80 + "\n")

    open_positions = get_open_positions(exchange)
    if not open_positions:
        print("Açık pozisyon bulunamadı.")
        return

    for pos in open_positions:
        symbol = pos['symbol']
        best_pair = find_best_pair_for_symbol(exchange, price_data, symbol, all_pairs)
        if not best_pair:
            print(f"{symbol} için uygun bir parite bulunamadı. Pozisyon kontrolü atlanıyor.")
            continue

        symbol1, symbol2 = best_pair['symbol1'], best_pair['symbol2']
        pair = f"{symbol1}-{symbol2}"
        zscore, hedge_ratio = calculate_zscore_for_pair(exchange, price_data, symbol1, symbol2)
        if zscore is None:
            print(f"Hata: {pair} için Z-score hesaplanamadı. Pozisyon kontrolü atlanıyor.")
            continue

        print(f"\nAçık Pozisyon: {symbol}/USDT")
        print(f"  Parite: {pair}")
        print(f"  Yön: {pos['side']}")
        print(f"  Miktar: {abs(pos['amount']):.4f}")
        print(f"  Giriş Fiyatı: {pos['entry_price']:.4f} USDT")
        print(f"  Mevcut Fiyat: {pos['current_price']:.4f} USDT")
        print(f"  Gerçekleşmemiş Kâr/Zarar: {pos['unrealized_pnl']:.4f} USDT")
        print(f"  Mevcut Z-Score: {zscore:.4f}")

        if abs(zscore) <= ZSCORE_CLOSE_THRESHOLD or abs(zscore) >= ZSCORE_THRESHOLD:
            print(f"Z-Score ({zscore:.4f}) kapanma eşiğine ({ZSCORE_CLOSE_THRESHOLD}) ulaştı veya işlem açma eşiğini ({ZSCORE_THRESHOLD}) geçti.")
            if pos['unrealized_pnl'] > 0:
                print(f"{Fore.LIGHTBLUE_EX}Pozisyon kârda! Önerilen: Pozisyonu kapat.{Style.RESET_ALL}")
            else:
                print(f"{Fore.LIGHTRED_EX}Pozisyon zararda. Önerilen: Kapanmayı değerlendirin.{Style.RESET_ALL}")
            confirm = input("Pozisyonu kapatmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
            if confirm == 'evet':
                success = close_position(exchange, symbol, pos['side'], pos['amount'])
                if success:
                    print(f"{symbol} pozisyonu başarıyla kapatıldı.")
                else:
                    print(f"{symbol} pozisyonu kapatılamadı.")
            else:
                print("Pozisyon kapatılmadı.")
        else:
            print(f"Z-Score ({zscore:.4f}) henüz kapanma eşiğine ulaşmadı.")
            print("Pozisyon açık tutuluyor.")

def get_wallet_balance(exchange):
    """Binance Futures cüzdan bakiyesini alır."""
    try:
        balance = exchange.fetch_balance(params={'type': 'future'})
        available_balance = float(balance['USDT']['free'])
        total_balance = float(balance['USDT']['total'])
        print(f"Cüzdanınızdaki kullanılabilir USDT bakiyesi: {available_balance:.2f} USDT (Toplam: {total_balance:.2f} USDT)")
        return available_balance, total_balance
    except Exception as e:
        logging.error(f"Cüzdan bakiyesi alınırken hata: {e}")
        print(f"Hata: Cüzdan bakiyesi alınamadı. Detay: {e}")
        return 0, 0

def suggest_leverage(zscore, volatility):
    """Z-score ve volatiliteye göre kaldıraç önerir."""
    try:
        leverage = min(5, 10 / abs(zscore)) if abs(zscore) > 0 else 3
        if volatility > 1.0:
            leverage = max(MIN_LEVERAGE, leverage * 0.8)
        elif volatility < 0.5:
            leverage = min(MAX_LEVERAGE, leverage * 1.2)
        return max(MIN_LEVERAGE, min(round(leverage), MAX_LEVERAGE))
    except Exception as e:
        logging.error(f"Kaldıraç hesaplama hatası: {e}")
        return MIN_LEVERAGE

def calculate_position_sizes(position_size_usdt, hedge_ratio, leverage):
    """Pozisyon büyüklüklerini ve teminatı hesaplar."""
    short_position_usdt = position_size_usdt
    long_position_usdt = position_size_usdt * abs(hedge_ratio)
    short_margin = short_position_usdt / leverage
    long_margin = long_position_usdt / leverage
    total_margin = short_margin + long_margin
    return short_position_usdt, long_position_usdt, total_margin

def check_minimum_order_size(exchange, symbol, amount_usdt):
    """Binance Futures’ta minimum işlem miktarını kontrol eder."""
    try:
        markets = exchange.load_markets()
        market = markets[symbol]
        min_amount = market['limits']['cost']['min'] or 5.0
        if amount_usdt < min_amount:
            print(f"Hata: {symbol} için işlem miktarı ({amount_usdt:.2f} USDT) minimum sınırın ({min_amount:.2f} USDT) altında.")
            return False
        return True
    except Exception as e:
        logging.error(f"Minimum işlem miktarı kontrolü sırasında hata: {e}")
        print(f"Hata: Minimum işlem miktarı kontrolü yapılamadı. Detay: {e}")
        return False

def check_slippage(exchange, symbol1, symbol2, expected_price1, expected_price2):
    """Fiyat kaymasını kontrol eder."""
    try:
        ticker1 = exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
        ticker2 = exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
        current_price1 = ticker1['last']
        current_price2 = ticker2['last']
        slippage1 = abs(current_price1 - expected_price1) / expected_price1
        slippage2 = abs(current_price2 - expected_price2) / expected_price2
        if slippage1 > SLIPPAGE_TOLERANCE or slippage2 > SLIPPAGE_TOLERANCE:
            print(f"Hata: Fiyat kayması toleransı aşıldı. {symbol1}: {slippage1:.4f}, {symbol2}: {slippage2:.4f}")
            return False
        return True
    except Exception as e:
        logging.error(f"Fiyat kayması kontrolü sırasında hata: {e}")
        return False

def place_futures_order(exchange, symbol, side, amount, leverage):
    """Binance Futures’ta işlem açar."""
    try:
        symbol = symbol.upper()
        exchange.set_leverage(leverage, f"{symbol}/USDT:USDT")
        print(f"{symbol} için kaldıraç {leverage}x olarak ayarlandı.")
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        order = exchange.create_market_order(
            symbol=f"{symbol}/USDT:USDT",
            side=side.lower(),
            amount=amount,
            params={'positionSide': position_side}
        )
        print(f"{symbol} için {side} pozisyonu başarıyla açıldı: {order}")
        logging.info(f"{symbol} için {side} pozisyonu açıldı: {order}")
        return True
    except Exception as e:
        logging.error(f"{symbol} için {side} pozisyonu açılırken hata: {e}")
        print(f"Hata: {symbol} için {side} pozisyonu açılamadı. Detay: {e}")
        return False

def execute_trade(exchange, pair_data, action, position_size_usdt, leverage):
    """Seçilen parite için işlem yapar."""
    symbol1 = pair_data['symbol1']
    symbol2 = pair_data['symbol2']
    hedge_ratio = pair_data['hedge_ratio']
    price1 = pair_data['price1']
    price2 = pair_data['price2']

    # Fiyat kaymasını kontrol et
    if not check_slippage(exchange, symbol1, symbol2, price1, price2):
        print(f"{symbol1}-{symbol2} için işlem iptal edildi: Fiyat kayması.")
        return False

    # Action string’ini doğru parse et
    action_parts = action.split(", ")
    short_part = action_parts[0].split(" ")
    long_part = action_parts[1].split(" ")
    short_symbol = short_part[0].upper()
    long_symbol = long_part[0].upper()

    short_position_usdt, long_position_usdt, total_margin = calculate_position_sizes(position_size_usdt, hedge_ratio, leverage)

    available_balance, _ = get_wallet_balance(exchange)
    if available_balance < total_margin:
        print(f"Yetersiz bakiye! Gerekli teminat: {total_margin:.2f} USDT, Mevcut bakiye: {available_balance:.2f} USDT")
        return False

    short_amount = short_position_usdt / price1 if short_symbol == symbol1 else short_position_usdt / price2
    long_amount = long_position_usdt / price2 if long_symbol == symbol2 else long_position_usdt / price1

    short_pair = f"{short_symbol}/USDT:USDT"
    long_pair = f"{long_symbol}/USDT:USDT"

    if not check_minimum_order_size(exchange, short_pair, short_position_usdt):
        return False
    if not check_minimum_order_size(exchange, long_pair, long_position_usdt):
        return False

    short_success = place_futures_order(exchange, short_symbol, 'sell', short_amount, leverage)
    if not short_success:
        return False
    long_success = place_futures_order(exchange, long_symbol, 'buy', long_amount, leverage)
    return short_success and long_success

def check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, existing_positions):
    """Aynı sembolün birden fazla paritede önerilmesi durumunda risk konsantrasyonu kontrol eder."""
    symbol_positions = {}
    for pos in existing_positions:
        symbol = pos['symbol']
        amount = pos['amount'] * pos['current_price']
        side = pos['side'].lower()
        if symbol not in symbol_positions:
            symbol_positions[symbol] = {'short': 0, 'long': 0}
        symbol_positions[symbol][side] += abs(amount)

    for ap in actionable_pairs:
        symbol1, symbol2 = ap['pair'].split('-')
        hedge_ratio = ap['pair_data']['hedge_ratio']
        short_position_usdt, long_position_usdt, _ = calculate_position_sizes(position_size_usdt, hedge_ratio, ap['leverage'])
        
        action_parts = ap['action'].split(", ")
        short_symbol = action_parts[0].split(" ")[0].upper()
        long_symbol = action_parts[1].split(" ")[0].upper()
        
        if short_symbol not in symbol_positions:
            symbol_positions[short_symbol] = {'short': 0, 'long': 0}
        if long_symbol not in symbol_positions:
            symbol_positions[long_symbol] = {'short': 0, 'long': 0}
        
        symbol_positions[short_symbol]['short'] += short_position_usdt
        symbol_positions[long_symbol]['long'] += long_position_usdt

    max_position_usdt = available_balance * MAX_POSITION_PER_SYMBOL
    filtered_pairs = []
    for ap in actionable_pairs:
        symbol1, symbol2 = ap['pair'].split('-')
        action_parts = ap['action'].split(", ")
        short_symbol = action_parts[0].split(" ")[0].upper()
        long_symbol = action_parts[1].split(" ")[0].upper()
        
        short_position_usdt, long_position_usdt, _ = calculate_position_sizes(position_size_usdt, ap['pair_data']['hedge_ratio'], ap['leverage'])
        
        total_short = symbol_positions[short_symbol]['short'] + symbol_positions[short_symbol]['long']
        total_long = symbol_positions[long_symbol]['short'] + symbol_positions[long_symbol]['long']
        
        if total_short > max_position_usdt or total_long > max_position_usdt:
            print(f"{Fore.LIGHTYELLOW_EX}UYARI: {short_symbol} veya {long_symbol} için pozisyon sınırı aşıldı. Parite önerisi atlanıyor: {ap['pair']}{Style.RESET_ALL}")
            continue
        
        filtered_pairs.append(ap)
        symbol_positions[short_symbol]['short'] += short_position_usdt
        symbol_positions[long_symbol]['long'] += long_position_usdt

    return filtered_pairs

def print_balance_summary(exchange, opened_trades):
    """İşlem sonrası bakiye özetini yazdırır."""
    print("\n" + "="*80)
    print(" "*30 + "BAKİYE VE İŞLEM ÖZETİ")
    print("="*80 + "\n")

    available_balance, total_balance = get_wallet_balance(exchange)
    table_data = []
    total_margin = 0
    for trade in opened_trades:
        short_position, long_position, margin = calculate_position_sizes(
            trade['position_size'], trade['hedge_ratio'], trade['leverage']
        )
        total_margin += margin
        table_data.append([
            trade['pair'],
            trade['action'],
            f"{trade['position_size']:.2f} USDT",
            f"{trade['leverage']}x",
            f"{margin:.2f} USDT"
        ])

    if table_data:
        headers = ["Parite", "İşlem", "Pozisyon Büyüklüğü", "Kaldıraç", "Kullanılan Teminat"]
        print(tabulate(table_data, headers=headers, tablefmt="grid"))
    else:
        print("Hiçbir işlem açılmadı.")

    print(f"\nToplam Kullanılan Teminat: {total_margin:.2f} USDT")
    print(f"Kalan Kullanılabilir Bakiye: {available_balance:.2f} USDT")
    print(f"Toplam Cüzdan Bakiyesi: {total_balance:.2f} USDT")

def main():
    print("\n" + "="*80)
    print(" "*20 + "FUTURES PAIRS TRADING ANALİZ PROGRAMI V8")
    print("="*80 + "\n")

    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        print("HATA: api_keys.txt dosyası bulunamadı veya formatı yanlış!")
        return

    try:
        futures_exchange = get_futures_exchange(api_key, api_secret)
    except Exception as e:
        print(f"HATA: Binance Futures bağlantısı kurulamadı. Lütfen API anahtarlarını kontrol edin. Detay: {e}")
        return

    try:
        top_symbols = get_futures_symbols(futures_exchange, limit=60)
    except Exception as e:
        print(f"HATA: Futures sembolleri alınamadı. Detay: {e}")
        return

    open_positions = get_open_positions(futures_exchange)
    open_symbols = list(set([pos['symbol'] for pos in open_positions]))
    for sym in open_symbols:
        if sym not in top_symbols:
            top_symbols.append(sym)
            logging.info(f"Açık pozisyon sembolü eklendi: {sym}")

    print(f"Futures piyasasında işlem gören coin’ler: {', '.join(top_symbols)}")

    price_data = fetch_all_historical_data(futures_exchange, top_symbols, days=200)
    if price_data.empty or price_data.shape[0] < MIN_DATA_POINTS:
        logging.error("Yeterli veri yok veya veriler geçersiz.")
        print("Yeterli veri yok veya veriler geçersiz.")
        return

    print(f"Veri boyutu: {price_data.shape}")

    # Tüm pariteleri analiz et
    pairs = [(s1, s2) for i, s1 in enumerate(price_data.columns) for s2 in price_data.columns[i+1:]]
    all_pairs = []
    print(f"\nToplam {len(pairs)} parite kombinasyonu analiz ediliyor...")
    for symbol1, symbol2 in tqdm(pairs, desc="Pariteler analiz ediliyor"):
        pair_data = analyze_pair(futures_exchange, price_data, symbol1, symbol2)
        if pair_data:
            all_pairs.append(pair_data)

    # Açık pozisyonları kontrol et ve kapat
    check_and_close_positions(futures_exchange, price_data, all_pairs)

    # Yeni işlem fırsatlarını analiz et
    actionable_pairs = []
    opened_trades = []
    for pair_data in tqdm(all_pairs, desc="Yeni işlem fırsatları değerlendiriliyor"):
        symbol1 = pair_data['symbol1']
        symbol2 = pair_data['symbol2']
        pair = f"{symbol1}-{symbol2}"
        current_z = pair_data['current_zscore']
        hedge_ratio = pair_data['hedge_ratio']
        correlation = pair_data['correlation']
        p_value = pair_data['p_value']
        price1 = pair_data['price1']
        price2 = pair_data['price2']

        recommendation = "Nötr"
        action = ""
        if abs(current_z) > ZSCORE_THRESHOLD:
            recommendation = "İşlem Aç"
            action = f"{symbol1} {'SHORT' if current_z > 0 else 'LONG'}, {symbol2} {'LONG' if current_z > 0 else 'SHORT'}"

        if recommendation == "İşlem Aç":
            volatility_s1 = np.std(np.diff(price_data[symbol1]) / price_data[symbol1][:-1]) * np.sqrt(252)
            volatility_s2 = np.std(np.diff(price_data[symbol2]) / price_data[symbol2][:-1]) * np.sqrt(252)
            avg_volatility = (volatility_s1 + volatility_s2) / 2
            suggested_leverage = suggest_leverage(current_z, avg_volatility)
            actionable_pairs.append({
                'pair_data': pair_data,
                'pair': pair,
                'action': action,
                'z_score': current_z,
                'hedge_ratio': hedge_ratio,
                'volatility': avg_volatility,
                'correlation': correlation,
                'p_value': p_value,
                'price1': price1,
                'price2': price2,
                'leverage': suggested_leverage
            })

    # Yeni işlem açma önerileri
    if actionable_pairs:
        print("\n" + "="*80)
        print(" "*25 + "YENİ İŞLEM AÇMA ÖNERİLERİ")
        print("="*80 + "\n")

        available_balance, total_balance = get_wallet_balance(futures_exchange)
        if available_balance <= 0:
            print("Hata: Yetersiz bakiye! İşlem açılamaz.")
            return

        # Risk konsantrasyonu kontrolü ve filtreleme
        position_size_usdt = min(available_balance * 0.5, 1000)
        actionable_pairs = check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, open_positions)

        # Pariteleri Z-skoruna göre sırala
        actionable_pairs.sort(key=lambda x: abs(x['z_score']), reverse=True)

        table_data = []
        for idx, ap in enumerate(actionable_pairs[:5]):  # En iyi 5 fırsatı göster
            table_data.append([
                idx + 1,
                ap['pair'],
                f"{ap['correlation']:.4f}",
                f"{ap['p_value']:.6f}",
                f"{abs(ap['z_score']):.4f}",
                ap['action'],
                f"{ap['pair_data']['symbol1']}: {ap['price1']:.4f}, {ap['pair_data']['symbol2']}: {ap['price2']:.4f}"
            ])

        headers = ["Sıra", "Parite", "Korelasyon", "P-Değeri", "Z-Skoru", "İşlem", "Fiyatlar"]
        print(tabulate(table_data, headers=headers, tablefmt="grid"))

        for ap in actionable_pairs[:5]:
            pair = ap['pair']
            action = ap['action']
            z_score = ap['z_score']
            hedge_ratio = ap['hedge_ratio']
            volatility = ap['volatility']
            pair_data = ap['pair_data']
            suggested_leverage = ap['leverage']

            max_position_size = available_balance * 0.5
            suggested_position_size = min(max_position_size, 1000)

            short_position_usdt, long_position_usdt, total_margin = calculate_position_sizes(
                suggested_position_size, hedge_ratio, suggested_leverage
            )

            expected_pnl = calculate_expected_pnl(pair_data, suggested_leverage, suggested_position_size)
            stop_loss, take_profit = calculate_stop_loss_take_profit(pair_data['spread'])

            print(f"\n{pair} için İşlem Önerisi:")
            print(f"   İşlem: {action}")
            print(f"   Z-Skoru: {z_score:.4f}")
            print(f"   Önerilen Kaldıraç: {suggested_leverage}x")
            print(f"   Önerilen Pozisyon Büyüklüğü: Short: {short_position_usdt:.2f} USDT, Long: {long_position_usdt:.2f} USDT")
            print(f"   Gerekli Teminat: {total_margin:.2f} USDT")
            print(f"   Mevcut Bakiye: {available_balance:.2f} USDT")
            print(f"   İşlem Sonrası Kalan Bakiye: {(available_balance - total_margin):.2f} USDT")
            print(f"   Tahmini Kâr/Zarar (Spread Düzeltmesi): {expected_pnl:.2f} USDT")
            print(f"   Risk/Ödül Oranı: {abs(expected_pnl / total_margin):.2f}")
            if stop_loss and take_profit:
                print(f"   Önerilen Stop-Loss Spread: {stop_loss:.4f}")
                print(f"   Önerilen Take-Profit Spread: {take_profit:.4f}")
            print(f"   Spread Tarihsel Bilgisi: Min: {np.min(pair_data['spread']):.4f}, Max: {np.max(pair_data['spread']):.4f}, Şu Anki: {pair_data['spread'][-1]:.4f}")

            confirm = input(f"\n{pair} için bu işlemi açmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
            if confirm == 'evet':
                print(f"\n{pair} için işlem açılıyor...")
                success = execute_trade(
                    futures_exchange, pair_data, action, suggested_position_size, suggested_leverage
                )
                if success:
                    print(f"{pair} için işlem başarıyla açıldı!")
                    logging.info(f"{pair} için işlem açıldı: {action}, Pozisyon: {suggested_position_size:.2f} USDT, Kaldıraç: {suggested_leverage}x")
                    opened_trades.append({
                        'pair': pair,
                        'action': action,
                        'position_size': suggested_position_size,
                        'hedge_ratio': hedge_ratio,
                        'leverage': suggested_leverage
                    })
                    available_balance, total_balance = get_wallet_balance(futures_exchange)
                else:
                    print(f"{pair} için işlem açılamadı. Lütfen hata mesajlarını kontrol edin.")
            else:
                print(f"{pair} için işlem açılmadı.")
    else:
        print(f"\nHiçbir işlem açma fırsatı bulunamadı (Z-Skoru eşiği: ±{ZSCORE_THRESHOLD}).")

    # Bakiye özetini yazdır
    print_balance_summary(futures_exchange, opened_trades)

if __name__ == "__main__":
    main()