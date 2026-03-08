import os
import asyncio
import logging
import json
from datetime import datetime, timedelta, timezone
import pandas as pd
import numpy as np
import ccxt.async_support as ccxt
import tenacity
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint
from arch import arch_model
from tqdm import tqdm
from tabulate import tabulate
from colorama import Fore, Style, init
import telegram
import sys
import warnings

# Windows için asyncio politikası
if sys.platform.startswith('win'):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Colorama ve uyarı ayarları
init()
warnings.filterwarnings('ignore')

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("resultsabacus/pairs_trading_v9_enhanced.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# Klasör ve dosya tanımları
RESULTS_DIR = "resultsabacus"
CACHE_DIR = "cache"
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

# Sabitler
TIMEFRAME = '1d'
FEE_RATE = 0.001
MIN_CORRELATION = 0.65
MAX_P_VALUE = 0.1
ZSCORE_THRESHOLD = 1.8
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_DATA_POINTS = 25
MAX_LEVERAGE = 10
MIN_LEVERAGE = 2
HEDGE_RATIO_MIN = 0.1
HEDGE_RATIO_MAX = 10.0
MAX_POSITION_PER_SYMBOL = 1.0
SLIPPAGE_TOLERANCE = 0.01
MIN_POSITION_SIZE = 5.0

# API anahtarlarını oku
def read_api_keys(file_path='api_keys.txt'):
    """API anahtarlarını txt dosyasından okur."""
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
            api_key = lines[0].split('=')[1].strip()
            api_secret = lines[1].split('=')[1].strip()
            return api_key, api_secret
    except Exception as e:
        logging.error(f"API anahtarları okunamadı: {e}")
        return None, None

# Önbellek yönetimi
def cache_file_path(symbol, timeframe):
    """Önbellek dosya yolunu döndürür."""
    return os.path.join(CACHE_DIR, f"{symbol}_{timeframe}.pkl")

def save_to_cache(symbol, timeframe, df):
    """Veriyi önbelleğe kaydeder."""
    path = cache_file_path(symbol, timeframe)
    df.to_pickle(path)
    logging.info(f"{symbol} verisi önbelleğe kaydedildi.")

def load_from_cache(symbol, timeframe):
    """Önbellekten veri yükler."""
    path = cache_file_path(symbol, timeframe)
    if os.path.exists(path):
        return pd.read_pickle(path)
    return None

def is_cache_fresh(symbol, timeframe, max_age_seconds=3600):
    """Önbellek verisinin taze olup olmadığını kontrol eder."""
    path = cache_file_path(symbol, timeframe)
    if not os.path.exists(path):
        return False
    mtime = datetime.fromtimestamp(os.path.getmtime(path))
    age = (datetime.utcnow() - mtime).total_seconds()
    return age < max_age_seconds

# Telegram bildirimi
async def send_notification(message, chat_id='1647470077'):
    """Telegram'a bildirim gönderir."""
    try:
        bot = telegram.Bot(token='7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0')
        await bot.send_message(chat_id=chat_id, text=message)
        logging.info(f"Telegram bildirimi gönderildi: {message}")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilemedi: {e}")

# Açık parite yönetimi
def save_open_pair(pair, symbol1, symbol2, action, hedge_ratio, z_score, leverage, position_size):
    """Açılan pariteyi kaydeder."""
    try:
        pairs = []
        if os.path.exists(OPEN_PAIRS_FILE):
            with open(OPEN_PAIRS_FILE, 'r', encoding='utf-8') as f:
                pairs = json.load(f)
        
        pair_data = {
            "pair": pair,
            "symbol1": symbol1,
            "symbol2": symbol2,
            "action": action,
            "hedge_ratio": hedge_ratio,
            "initial_z_score": z_score,
            "leverage": leverage,
            "position_size": position_size,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "max_profit": 0.0,
            "max_drawdown": 0.0
        }
        pairs.append(pair_data)
        
        with open(OPEN_PAIRS_FILE, 'w', encoding='utf-8') as f:
            json.dump(pairs, f, indent=2, ensure_ascii=False)
        logging.info(f"{pair} parite işlemi kaydedildi: {action}")
    except Exception as e:
        logging.error(f"Parite kaydedilemedi: {e}")

def remove_closed_pair(symbol1, symbol2):
    """Kapanan pariteyi kayıttan siler."""
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            return
        
        with open(OPEN_PAIRS_FILE, 'r', encoding='utf-8') as f:
            pairs = json.load(f)
        
        pairs = [p for p in pairs if not ((p['symbol1'] == symbol1 and p['symbol2'] == symbol2) or
                                          (p['symbol2'] == symbol1 and p['symbol1'] == symbol2))]
        
        with open(OPEN_PAIRS_FILE, 'w', encoding='utf-8') as f:
            json.dump(pairs, f, indent=2, ensure_ascii=False)
        logging.info(f"{symbol1}-{symbol2} parite kaydı silindi.")
    except Exception as e:
        logging.error(f"Parite kaydı silinirken hata: {e}")

def get_open_pairs():
    """Açık pariteleri döndürür."""
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            return []
        with open(OPEN_PAIRS_FILE, 'r', encoding='utf-8') as f:
            pairs = json.load(f)
        seen_pairs = set()
        cleaned_pairs = []
        for pair in pairs:
            pair_key = f"{pair['symbol1']}-{pair['symbol2']}"
            if pair_key not in seen_pairs:
                seen_pairs.add(pair_key)
                cleaned_pairs.append(pair)
            else:
                logging.warning(f"Tekrar eden parite bulundu ve temizlendi: {pair_key}")
        with open(OPEN_PAIRS_FILE, 'w', encoding='utf-8') as f:
            json.dump(cleaned_pairs, f, indent=2, ensure_ascii=False)
        return cleaned_pairs
    except Exception as e:
        logging.error(f"Açık pariteler alınamadı: {e}")
        return []

# Spread grafiği
def plot_spread_graph(spread, window=20):
    """Spread'in son window gün için ASCII grafiğini çizer."""
    try:
        spread = spread[-window:]
        min_spread = np.min(spread)
        max_spread = np.max(spread)
        current_spread = spread[-1]
        
        if max_spread == min_spread:
            return "Spread grafiği çizilemedi: Sabit spread değeri."
        
        normalized_spread = (spread - min_spread) / (max_spread - min_spread)
        current_normalized = (current_spread - min_spread) / (max_spread - min_spread)
        
        graph_length = 10
        graph = ['-'] * graph_length
        current_pos = min(int(current_normalized * graph_length), graph_length - 1)
        graph[current_pos] = '|'
        
        graph_str = f"Spread Grafiği (Son {window} Gün):\n"
        graph_str += f"[{' '.join(graph)}]  Mevcut: {current_spread:.4f}, Min: {min_spread:.4f}, Max: {max_spread:.4f}"
        return graph_str
    except Exception as e:
        logging.error(f"Spread grafiği çizilemedi: {e}")
        return "Spread grafiği çizilemedi."

# Binance Futures bağlantısı
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_exchange(api_key=None, api_secret=None):
    """Futures piyasası için exchange nesnesi oluşturur."""
    try:
        logging.info("Binance Futures bağlantısı kuruluyor...")
        exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
        await exchange.load_markets()
        exchange.check_required_credentials()
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulamadı: {e}")
        raise

# En hacimli semboller
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_symbols(exchange, limit=60):
    """En yüksek hacimli futures sembollerini alır."""
    try:
        await exchange.load_markets()
        tickers = await exchange.fetch_tickers()
        volumes = [
            {'symbol': symbol.split('/')[0].upper(), 'volume': tickers.get(symbol, {}).get('quoteVolume', 0)}
            for symbol in exchange.markets
            if symbol.endswith('USDT:USDT') and exchange.markets[symbol].get('info', {}).get('contractType') == 'PERPETUAL'
        ]
        volumes.sort(key=lambda x: x['volume'], reverse=True)
        top_symbols = [v['symbol'] for v in volumes if v['volume'] > 50000000][:limit]
        logging.info(f"En yüksek hacimli {len(top_symbols)} futures sembolü: {top_symbols}")
        return top_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınırken hata: {e}")
        return []

# Tarihi veri çekme
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def fetch_historical_data(exchange, symbol, days=200, timeframe=TIMEFRAME, fallback_timeframe='4h'):
    """Binance'tan geçmiş fiyat verilerini çeker, önbellek kullanır."""
    symbol = symbol.upper()
    market_symbol = f"{symbol}/USDT:USDT"
    
    if is_cache_fresh(symbol, timeframe):
        df = load_from_cache(symbol, timeframe)
        if df is not None:
            logging.info(f"{symbol} verisi önbellekten yüklendi.")
            return df
    
    if market_symbol not in exchange.markets:
        logging.warning(f"{symbol}/USDT piyasası mevcut değil, atlanıyor.")
        return None
    
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
    try:
        ohlcv = await exchange.fetch_ohlcv(market_symbol, timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
        df.set_index('timestamp', inplace=True)
        df = df['close'].resample('1D').last().ffill().rename(symbol)
        if len(df) < MIN_DATA_POINTS:
            logging.warning(f"{symbol}/USDT için yeterli veri yok ({len(df)}), {fallback_timeframe} deneniyor.")
            ohlcv = await exchange.fetch_ohlcv(market_symbol, fallback_timeframe, since=since, limit=1000)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
            df.set_index('timestamp', inplace=True)
            df = df['close'].resample('1D').last().ffill().rename(symbol)
            if len(df) < MIN_DATA_POINTS:
                logging.warning(f"{symbol}/USDT için {fallback_timeframe} ile de yeterli veri yok ({len(df)}).")
                return None
        save_to_cache(symbol, timeframe, df)
        logging.info(f"{symbol}/USDT için {len(df)} veri noktası çekildi ve önbelleğe kaydedildi.")
        return df
    except Exception as e:
        logging.error(f"{symbol} verisi çekilemedi: {e}")
        return None

# Tüm semboller için veri çekme
async def fetch_all_historical_data(exchange, symbols, days=200):
    """Tüm semboller için veri çeker."""
    data = {}
    print(f"Geçmiş fiyat verileri çekiliyor ({days} gün)...")
    for symbol in tqdm(symbols, desc="Veri çekiliyor"):
        result = await fetch_historical_data(exchange, symbol, days)
        if result is not None:
            data[symbol] = result
    price_data = pd.DataFrame(data)
    price_data = price_data.fillna(method='ffill').fillna(method='bfill')
    return price_data

# Z-score hesaplama
def calculate_zscore(spread, window=20):
    """Rolling window ile Z-score hesaplar."""
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

# Hedge oranı stabilite kontrolü
def is_hedge_ratio_stable(hedge_ratios, threshold=0.2):
    """Hedge oranlarının stabilitesini kontrol eder."""
    if len(hedge_ratios) < 10:
        return True
    recent = hedge_ratios[-10:]
    max_val = max(recent)
    min_val = min(recent)
    if min_val == 0:
        return False
    if (max_val - min_val) / abs(min_val) > threshold:
        return False
    return True

# GARCH volatilite hesaplama
def calculate_garch_volatility(returns):
    """GARCH modeli ile volatilite hesaplar."""
    try:
        am = arch_model(returns * 100, vol='Garch', p=1, q=1)
        res = am.fit(disp='off')
        forecast = res.forecast(horizon=1)
        vol = np.sqrt(forecast.variance.values[-1, :][0]) / 100
        return vol
    except Exception as e:
        logging.warning(f"GARCH volatilite hesaplanamadı: {e}")
        return np.std(returns)

# Parite analizi
async def analyze_pair(exchange, price_data, symbol1, symbol2):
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

        # Hedge oranı stabilite kontrolü
        hedge_ratios = []
        window = 30
        for i in range(len(S1) - window, len(S1)):
            model = sm.OLS(S1[i - window:i], sm.add_constant(S2[i - window:i])).fit()
            hedge_ratios.append(model.params[1])
        if not is_hedge_ratio_stable(hedge_ratios):
            logging.warning(f"{symbol1}-{symbol2} için hedge oranı stabil değil, atlanıyor.")
            return None

        hedge_ratio = hedge_ratios[-1]
        if not HEDGE_RATIO_MIN < abs(hedge_ratio) < HEDGE_RATIO_MAX:
            logging.warning(f"{symbol1}-{symbol2} için hedge oranı ({hedge_ratio:.4f}) dengesiz, atlanıyor.")
            return None

        spread = S1 - hedge_ratio * S2
        z_score = calculate_zscore(spread, window=20)
        if np.isnan(z_score).all():
            return None
        current_z = z_score[-1]

        ticker1 = await exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
        ticker2 = await exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
        price1 = ticker1['last']
        price2 = ticker2['last']

        returns1 = price_data[symbol1].pct_change().dropna()
        returns2 = price_data[symbol2].pct_change().dropna()
        vol1 = calculate_garch_volatility(returns1)
        vol2 = calculate_garch_volatility(returns2)
        avg_vol = (vol1 + vol2) / 2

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
            'price2': price2,
            'volatility': avg_vol
        }
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analiz edilirken hata: {e}")
        return None

# Backtest fonksiyonu
def backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio, entry_zscore=ZSCORE_THRESHOLD, exit_zscore=ZSCORE_CLOSE_THRESHOLD):
    """Parite için geçmiş verilerle backtest yapar."""
    S1 = price_data[symbol1].values
    S2 = price_data[symbol2].values
    spread = S1 - hedge_ratio * S2
    rolling_mean = pd.Series(spread).rolling(window=20).mean()
    rolling_std = pd.Series(spread).rolling(window=20).std()
    zscore = (spread - rolling_mean) / rolling_std
    zscore = zscore.fillna(0).values

    position = 0
    entry_price = 0
    pnl = 0
    trades = []

    for i in range(len(zscore)):
        if position == 0:
            if zscore[i] > entry_zscore:
                position = -1
                entry_price = spread[i]
            elif zscore[i] < -entry_zscore:
                position = 1
                entry_price = spread[i]
        elif position == 1:
            if zscore[i] >= -exit_zscore:
                pnl += spread[i] - entry_price
                trades.append(pnl)
                position = 0
        elif position == -1:
            if zscore[i] <= exit_zscore:
                pnl += entry_price - spread[i]
                trades.append(pnl)
                position = 0

    total_pnl = sum(trades)
    return total_pnl, trades

# Açık pozisyonlar
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_open_positions(exchange):
    """Açık pozisyonları döndürür."""
    try:
        positions = await exchange.fetch_positions()
        open_positions = []
        for pos in positions:
            if float(pos['contracts']) != 0:
                symbol = pos['symbol'].split('/')[0].upper()
                open_positions.append({
                    'symbol': symbol,
                    'amount': float(pos['contracts']),
                    'entry_price': float(pos['entryPrice']),
                    'current_price': float(pos['markPrice']),
                    'unrealized_pnl': float(pos['unrealizedPnl']),
                    'side': pos['side'].upper()
                })
        return open_positions
    except Exception as e:
        logging.error(f"Açık pozisyonlar alınamadı: {e}")
        return []

# Z-score hesaplama (mevcut pozisyonlar için)
async def calculate_zscore_for_pair(exchange, price_data, symbol1, symbol2):
    """Parite için mevcut Z-score'u hesaplar."""
    try:
        symbol1, symbol2 = symbol1.upper(), symbol2.upper()
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            df1 = await fetch_historical_data(exchange, symbol1)
            df2 = await fetch_historical_data(exchange, symbol2)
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
        return current_zscore, hedge_ratio, spread
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} için Z-score hesaplanırken hata: {e}")
        return None, None, None

# En iyi parite bulma
async def find_best_pair_for_symbol(exchange, price_data, symbol, all_pairs):
    """Sembol için en uygun pariteyi bulur."""
    try:
        symbol = symbol.upper()
        matching_pairs = [p for p in all_pairs if symbol in [p['symbol1'], p['symbol2']]]
        if not matching_pairs:
            logging.warning(f"{symbol} için uygun parite bulunamadı.")
            return None
        return max(matching_pairs, key=lambda x: x['correlation'], default=None)
    except Exception as e:
        logging.error(f"{symbol} için en iyi parite bulunurken hata: {e}")
        return None

# Pozisyon kapatma
async def close_position(exchange, symbol, side, amount):
    """Pozisyonu kapatır."""
    try:
        symbol = symbol.upper()
        close_side = "buy" if side.lower() == "sell" else "sell"
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        params = {'positionSide': position_side}

        positions = await exchange.fetch_positions([f"{symbol}/USDT:USDT"])
        position_exists = False
        actual_amount = 0
        for pos in positions:
            if pos['symbol'].split('/')[0].upper() == symbol and float(pos['contracts']) != 0:
                if pos['side'].upper() == side:
                    position_exists = True
                    actual_amount = float(pos['contracts'])
                    break

        if not position_exists:
            logging.info(f"{symbol} için kapatılacak açık pozisyon bulunamadı.")
            return False

        if abs(actual_amount) < abs(amount):
            amount = actual_amount

        params['reduceOnly'] = True
        order = await exchange.create_market_order(
            symbol=f"{symbol}/USDT:USDT",
            side=close_side,
            amount=abs(amount),
            params=params
        )
        logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
        
        open_pairs = get_open_pairs()
        for pair in open_pairs:
            if symbol in [pair['symbol1'], pair['symbol2']]:
                remove_closed_pair(pair['symbol1'], pair['symbol2'])
                break
        
        return True
    except Exception as e:
        if "reduceonly" in str(e).lower():
            try:
                params.pop('reduceOnly', None)
                order = await exchange.create_market_order(
                    symbol=f"{symbol}/USDT:USDT",
                    side=close_side,
                    amount=abs(amount),
                    params=params
                )
                logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
                
                open_pairs = get_open_pairs()
                for pair in open_pairs:
                    if symbol in [pair['symbol1'], pair['symbol2']]:
                        remove_closed_pair(pair['symbol1'], pair['symbol2'])
                        break
                return True
            except Exception as e2:
                logging.error(f"{symbol} için alternatif kapatma yöntemi başarısız: {e2}")
                return False
        else:
            logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
            return False

# Bozulmuş pozisyonlar
async def list_broken_pairs(exchange, price_data, all_pairs):
    """Bozulmuş pozisyonları tespit eder ve bildirir."""
    open_positions = await get_open_positions(exchange)
    open_pairs = get_open_pairs()
    broken_positions = []
    paired_symbols = set()
    for pair in open_pairs:
        paired_symbols.add(pair['symbol1'])
        paired_symbols.add(pair['symbol2'])
    
    for pos in open_positions:
        symbol = pos['symbol']
        if symbol not in paired_symbols:
            broken_positions.append(pos)

    for pos in broken_positions:
        message = (f"⚠️ Bozulmuş Pozisyon: {pos['symbol']} {pos['side']}\n"
                   f"Kâr/Zarar: {pos['unrealized_pnl']:.4f} USDT")
        print(message)
        await send_notification(message)

# Pozisyon kontrolü
async def check_and_close_positions(exchange, price_data, all_pairs):
    """Açık pozisyonları kontrol eder ve Z-score'a göre kapatır."""
    print("\n" + "="*80)
    print(" "*30 + "AÇIK POZİSYONLARI KONTROL ETME")
    print("="*80 + "\n")
    
    open_positions = await get_open_positions(exchange)
    if not open_positions:
        print("Açık pozisyon bulunamadı.")
        return
    
    open_pairs = get_open_pairs()
    open_position_symbols = set(pos['symbol'] for pos in open_positions)
    
    updated_pairs = []
    for pair in open_pairs:
        symbol1 = pair['symbol1']
        symbol2 = pair['symbol2']
        if symbol1 in open_position_symbols and symbol2 in open_position_symbols:
            updated_pairs.append(pair)
        else:
            logging.info(f"{symbol1}-{symbol2} paritesi açık pozisyonlar arasında bulunamadı, listeden kaldırılıyor.")
    
    with open(OPEN_PAIRS_FILE, 'w', encoding='utf-8') as f:
        json.dump(updated_pairs, f, indent=2, ensure_ascii=False)
    
    open_pairs = updated_pairs
    open_positions_by_pair = {}
    
    for pos in open_positions:
        symbol = pos['symbol']
        matched_pair = None
        for pair in open_pairs:
            if symbol in [pair['symbol1'], pair['symbol2']]:
                matched_pair = pair
                break
        if matched_pair:
            pair_key = matched_pair['pair']
        else:
            best_pair = await find_best_pair_for_symbol(exchange, price_data, symbol, all_pairs)
            if best_pair:
                pair_key = f"{best_pair['symbol1']}-{best_pair['symbol2']}"
            else:
                print(f"{symbol} için uygun bir parite bulunamadı. Kontrol atlanıyor.")
                continue
        
        if pair_key not in open_positions_by_pair:
            open_positions_by_pair[pair_key] = []
        open_positions_by_pair[pair_key].append(pos)
    
    for pair_key, positions in open_positions_by_pair.items():
        if len(positions) < 2:
            print(f"Hata: {pair_key} paritesi için eksik pozisyon ({len(positions)}). Kontrol atlanıyor.")
            continue
        
        symbol1, symbol2 = pair_key.split('-')
        zscore, hedge_ratio, spread = await calculate_zscore_for_pair(exchange, price_data, symbol1, symbol2)
        if zscore is None:
            print(f"Hata: {pair_key} için Z-score hesaplanamadı. Pozisyon kontrolü atlanıyor.")
            continue
        
        total_pnl = sum(pos['unrealized_pnl'] for pos in positions)
        position_details = []
        for pos in positions:
            details = (f"    - {pos['symbol']} {pos['side']}: "
                      f"Miktar: {abs(pos['amount']):.4f}, "
                      f"Giriş: {pos['entry_price']:.4f} USDT, "
                      f"Mevcut: {pos['current_price']:.4f} USDT, "
                      f"Kâr/Zarar: {pos['unrealized_pnl']:.4f} USDT")
            position_details.append(details)
        
        print(f"\n{pair_key} Parite Önerisi:")
        print("  Pozisyonlar:")
        for detail in position_details:
            print(detail)
        print(f"  Toplam Kâr/Zarar: {total_pnl:.4f} USDT")
        print(f"  Mevcut Z-Score: {zscore:.4f}")
        print(f"\n{plot_spread_graph(spread, window=20)}\n")
        
        if abs(zscore) <= ZSCORE_CLOSE_THRESHOLD:
            message = (f"🚨 Kapanma Sinyali: {pair_key}\n"
                       f"Z-Skoru: {zscore:.4f}\n"
                       f"Kâr/Zarar: {total_pnl:.4f} USDT\n"
                       f"Spread: {spread[-1]:.4f} (Min: {np.min(spread):.4f}, Max: {np.max(spread):.4f})\n"
                       f"Kapatmak istiyor musunuz?")
            await send_notification(message)
            print(f"Z-Score ({zscore:.4f}) kapanma eşiğine ulaştı.")
            confirm = input(f"{pair_key} paritesindeki pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
            if confirm == 'evet':
                success = True
                for pos in positions:
                    if not await close_position(exchange, pos['symbol'], pos['side'], pos['amount']):
                        success = False
                if success:
                    print(f"{pair_key} paritesindeki pozisyonlar başarıyla kapatıldı.")
                    await send_notification(f"✅ {pair_key} kapatıldı: Kâr/Zarar: {total_pnl:.4f} USDT")
                    remove_closed_pair(symbol1, symbol2)
                else:
                    print(f"{pair_key} paritesindeki pozisyonlar kapatılamadı.")
            else:
                print(f"{pair_key} paritesindeki pozisyonlar kapatılmadı.")
        else:
            print(f"Z-Score ({zscore:.4f}) henüz kapanma eşiğine ulaşmadı.")
            print(f"{pair_key} paritesindeki pozisyonlar açık tutuluyor.")

# Cüzdan bakiyesi
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_wallet_balance(exchange):
    """Cüzdan bakiyesini alır."""
    try:
        balance = await exchange.fetch_balance(params={'type': 'future'})
        available_balance = float(balance['USDT']['free'])
        total_balance = float(balance['USDT']['total'])
        if available_balance < 0 or total_balance < 0:
            raise ValueError("Negatif bakiye tespit edildi.")
        print(f"Cüzdanınızdaki kullanılabilir USDT bakiyesi: {available_balance:.2f} USDT (Toplam: {total_balance:.2f} USDT)")
        return available_balance, total_balance
    except Exception as e:
        logging.error(f"Cüzdan bakiyesi alınırken hata: {e}")
        print(f"Hata: Cüzdan bakiyesi alınamadı. Detay: {e}")
        return 0, 0

# Kaldıraç önerisi
def suggest_leverage(zscore, volatility):
    """Z-score ve volatiliteye göre kaldıraç önerir."""
    try:
        leverage = min(5, 10 / abs(zscore)) if abs(zscore) > 0 else 3
        if volatility > 0.01:
            leverage = max(MIN_LEVERAGE, leverage * 0.8)
        elif volatility < 0.005:
            leverage = min(MAX_LEVERAGE, leverage * 1.2)
        return max(MIN_LEVERAGE, min(round(leverage), MAX_LEVERAGE))
    except Exception as e:
        logging.error(f"Kaldıraç hesaplama hatası: {e}")
        return MIN_LEVERAGE

# Pozisyon büyüklüğü hesaplama
def calculate_position_sizes(position_size_usdt, hedge_ratio, leverage):
    """Pozisyon büyüklüklerini ve teminatı hesaplar."""
    short_position_usdt = position_size_usdt
    long_position_usdt = position_size_usdt * abs(hedge_ratio)
    
    if long_position_usdt < MIN_POSITION_SIZE:
        long_position_usdt = MIN_POSITION_SIZE
        short_position_usdt = long_position_usdt / abs(hedge_ratio)
    
    short_margin = short_position_usdt / leverage
    long_margin = long_position_usdt / leverage
    total_margin = short_margin + long_margin
    return short_position_usdt, long_position_usdt, total_margin

# Minimum işlem kontrolü
def check_minimum_order_size(exchange, symbol, amount_usdt):
    """Minimum işlem miktarını kontrol eder."""
    try:
        markets = exchange.markets
        market = markets[symbol]
        min_amount = market['limits']['cost']['min'] or 5.0
        if amount_usdt < min_amount:
            print(f"Hata: {symbol} için işlem miktarı ({amount_usdt:.2f} USDT) minimum sınırın ({min_amount:.2f} USDT) altında.")
            return False
        return True
    except Exception as e:
        logging.error(f"Minimum işlem miktarı kontrolü sırasında hata: {e}")
        return False

# Fiyat kayması kontrolü
async def check_slippage(exchange, symbol1, symbol2, expected_price1, expected_price2):
    """Fiyat kaymasını kontrol eder."""
    try:
        ticker1 = await exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
        ticker2 = await exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
        current_price1 = ticker1['last']
        current_price2 = ticker2['last']
        if current_price1 == 0 or current_price2 == 0 or expected_price1 == 0 or expected_price2 == 0:
            print(f"Hata: {symbol1} veya {symbol2} için geçersiz fiyat.")
            return False
        slippage1 = abs(current_price1 - expected_price1) / expected_price1
        slippage2 = abs(current_price2 - expected_price2) / expected_price2
        if slippage1 > SLIPPAGE_TOLERANCE or slippage2 > SLIPPAGE_TOLERANCE:
            print(f"Hata: Fiyat kayması toleransı aşıldı. {symbol1}: {slippage1:.4f}, {symbol2}: {slippage2:.4f}")
            return False
        return True
    except Exception as e:
        logging.error(f"Fiyat kayması kontrolü sırasında hata: {e}")
        return False

# İşlem açma
async def place_futures_order(exchange, symbol, side, amount, leverage):
    """Futures işlemi açar."""
    try:
        symbol = symbol.upper()
        await exchange.set_leverage(leverage, f"{symbol}/USDT:USDT")
        print(f"{symbol} için kaldıraç {leverage}x olarak ayarlandı.")
        
        amount = exchange.amount_to_precision(f"{symbol}/USDT:USDT", amount)
        
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        order = await exchange.create_market_order(
            symbol=f"{symbol}/USDT:USDT",
            side=side.lower(),
            amount=float(amount),
            params={'positionSide': position_side}
        )
        commission = order.get('cost', 0) * FEE_RATE
        if order.get('id'):
            try:
                order_details = await exchange.fetch_order(order['id'], f"{symbol}/USDT:USDT")
                if order_details and isinstance(order_details.get('fee'), dict):
                    commission = order_details['fee'].get('cost', commission)
            except Exception as e:
                logging.warning(f"Komisyon bilgisi alınamadı: {e}")
        print(f"{symbol} için {side} pozisyonu başarıyla açıldı: {order}")
        print(f"Komisyon: {commission:.4f} USDT")
        logging.info(f"{symbol} için {side} pozisyonu açıldı: {order}, Komisyon: {commission:.4f} USDT")
        return True
    except Exception as e:
        logging.error(f"{symbol} için {side} pozisyonu açılırken hata: {e}")
        return False

# İşlem yürütme
async def execute_trade(exchange, pair_data, action, position_size_usdt, leverage):
    """Parite için işlem yapar."""
    available_balance_before, total_balance_before = await get_wallet_balance(exchange)
    print(f"İşlem öncesi bakiye: Kullanılabilir: {available_balance_before:.2f} USDT, Toplam: {total_balance_before:.2f} USDT")
    
    symbol1 = pair_data['symbol1']
    symbol2 = pair_data['symbol2']
    hedge_ratio = pair_data['hedge_ratio']
    price1 = pair_data['price1']
    price2 = pair_data['price2']
    pair = f"{symbol1}-{symbol2}"

    if not await check_slippage(exchange, symbol1, symbol2, price1, price2):
        print(f"{pair} için işlem iptal edildi: Fiyat kayması.")
        return False

    action_parts = action.split(", ")
    short_part = action_parts[0].split(" ")
    long_part = action_parts[1].split(" ")
    short_symbol = short_part[0].upper()
    long_symbol = long_part[0].upper()

    short_position_usdt, long_position_usdt, total_margin = calculate_position_sizes(position_size_usdt, hedge_ratio, leverage)

    if not check_minimum_order_size(exchange, f"{short_symbol}/USDT:USDT", short_position_usdt) or \
       not check_minimum_order_size(exchange, f"{long_symbol}/USDT:USDT", long_position_usdt):
        print(f"{pair} için işlem iptal edildi: Minimum işlem miktarı sağlanamadı.")
        return False

    available_balance, _ = await get_wallet_balance(exchange)
    if available_balance < total_margin:
        print(f"Yetersiz bakiye! Gerekli teminat: {total_margin:.2f} USDT, Mevcut bakiye: {available_balance:.2f} USDT")
        return False

    short_amount = short_position_usdt / price1 if short_symbol == symbol1 else short_position_usdt / price2
    long_amount = long_position_usdt / price2 if long_symbol == symbol2 else long_position_usdt / price1

    short_success = await place_futures_order(exchange, short_symbol, 'sell', short_amount, leverage)
    if not short_success:
        return False
    
    long_success = await place_futures_order(exchange, long_symbol, 'buy', long_amount, leverage)
    if not long_success:
        logging.info(f"{short_symbol} pozisyonu geri alınıyor...")
        await close_position(exchange, short_symbol, 'sell', short_amount)
        return False
    
    if short_success and long_success:
        available_balance_after, total_balance_after = await get_wallet_balance(exchange)
        print(f"İşlem sonrası bakiye: Kullanılabilir: {available_balance_after:.2f} USDT, Toplam: {total_balance_after:.2f} USDT")
        save_open_pair(pair, symbol1, symbol2, action, hedge_ratio, pair_data['current_zscore'], leverage, position_size_usdt)
        message = (f"📈 Yeni Pozisyon Açıldı: {pair}\n"
                   f"İşlem: {action}\n"
                   f"Pozisyon: {short_position_usdt:.2f} USDT (short), {long_position_usdt:.2f} USDT (long)\n"
                   f"Kaldıraç: {leverage}x\n"
                   f"Z-Skoru: {pair_data['current_zscore']:.4f}")
        await send_notification(message)
    return short_success and long_success

# Risk yoğunlaşma kontrolü
def check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, existing_positions):
    """Açık pozisyonları kontrol eder ve risk sınırlarını uygular."""
    open_symbols = set(pos['symbol'] for pos in existing_positions)
    
    filtered_pairs = []
    for ap in actionable_pairs:
        symbol1, symbol2 = ap['pair'].split('-')
        if symbol1 in open_symbols or symbol2 in open_symbols:
            print(f"{Fore.LIGHTYELLOW_EX}UYARI: {symbol1} veya {symbol2} için açık pozisyon mevcut. Parite önerisi atlanıyor: {ap['pair']}{Style.RESET_ALL}")
            continue
        filtered_pairs.append(ap)
    
    symbol_positions = {}
    for pos in existing_positions:
        symbol = pos['symbol']
        amount = pos['amount'] * pos['current_price']
        side = pos['side'].lower()
        if symbol not in symbol_positions:
            symbol_positions[symbol] = {'short': 0, 'long': 0}
        symbol_positions[symbol][side] += abs(amount)
    
    high_cap_symbols = ['BTC', 'ETH', 'BNB', 'SOL']
    symbol_limits = {s: 1.5 for s in high_cap_symbols}
    symbol_limits.update({s: 1.0 for s in set(top_symbols) - set(high_cap_symbols)})
    
    final_pairs = []
    for ap in filtered_pairs:
        symbol1, symbol2 = ap['pair'].split('-')
        hedge_ratio = ap['pair_data']['hedge_ratio']
        short_symbol = symbol1 if ap['action'].startswith(f"{symbol1} SHORT") else symbol2
        long_symbol = symbol2 if ap['action'].endswith(f"{symbol2} LONG") else symbol1
        
        short_position_usdt, long_position_usdt, _ = calculate_position_sizes(position_size_usdt, hedge_ratio, ap['leverage'])
        
        if short_symbol not in symbol_positions:
            symbol_positions[short_symbol] = {'short': 0, 'long': 0}
        if long_symbol not in symbol_positions:
            symbol_positions[long_symbol] = {'short': 0, 'long': 0}
        
        symbol_positions[short_symbol]['short'] += short_position_usdt
        symbol_positions[long_symbol]['long'] += long_position_usdt
        
        max_position_usdt_short = available_balance * symbol_limits.get(short_symbol, 1.0)
        max_position_usdt_long = available_balance * symbol_limits.get(long_symbol, 1.0)
        total_short = symbol_positions[short_symbol]['short'] + symbol_positions[short_symbol]['long']
        total_long = symbol_positions[long_symbol]['short'] + symbol_positions[long_symbol]['long']
        
        if total_short > max_position_usdt_short or total_long > max_position_usdt_long:
            print(f"{Fore.LIGHTYELLOW_EX}UYARI: {short_symbol} veya {long_symbol} için pozisyon sınırı aşıldı. Parite önerisi atlanıyor: {ap['pair']}{Style.RESET_ALL}")
            continue
        
        final_pairs.append(ap)
    
    return final_pairs

# Bakiye özeti
async def print_balance_summary(exchange, opened_trades):
    """Bakiye ve işlem özetini yazdırır."""
    print("\n" + "="*80)
    print(" "*30 + "BAKİYE VE İŞLEM ÖZETİ")
    print("="*80 + "\n")

    available_balance, total_balance = await get_wallet_balance(exchange)
    table_data = []
    total_margin = 0
    total_commission = 0
    for trade in opened_trades:
        short_position, long_position, margin = calculate_position_sizes(
            trade['position_size'], trade['hedge_ratio'], trade['leverage']
        )
        total_margin += margin
        commission = (short_position + long_position) * FEE_RATE
        total_commission += commission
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

    print(f"\nToplam Komisyon Maliyeti: {total_commission:.2f} USDT")
    print(f"Toplam Kullanılan Teminat: {total_margin:.2f} USDT")
    print(f"Kalan Kullanılabilir Bakiye: {available_balance:.2f} USDT")
    print(f"Toplam Cüzdan Bakiyesi: {total_balance:.2f} USDT")

# Ana program
async def main():
    global top_symbols
    print("\n" + "="*80)
    print(" "*20 + "FUTURES PAIRS TRADING ANALİZ PROGRAMI V9 ENHANCED")
    print("="*80 + "\n")

    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        print("HATA: api_keys.txt dosyası bulunamadı veya formatı yanlış!")
        return

    try:
        futures_exchange = await get_futures_exchange(api_key, api_secret)
    except Exception as e:
        print(f"HATA: Binance Futures bağlantısı kurulamadı. Detay: {e}")
        return

    try:
        top_symbols = await get_futures_symbols(futures_exchange, limit=60)
    except Exception as e:
        print(f"HATA: Futures sembolleri alınamadı. Detay: {e}")
        return

    open_positions = await get_open_positions(futures_exchange)
    open_symbols = list(set([pos['symbol'] for pos in open_positions]))
    for sym in open_symbols:
        if sym not in top_symbols:
            top_symbols.append(sym)
            logging.info(f"Açık pozisyon sembolü eklendi: {sym}")

    print(f"Futures piyasasında işlem gören coin’ler: {', '.join(top_symbols)}")

    price_data = await fetch_all_historical_data(futures_exchange, top_symbols, days=200)
    if price_data.empty or price_data.shape[0] < MIN_DATA_POINTS:
        print("Yeterli veri yok veya veriler geçersiz.")
        return

    print(f"Veri boyutu: {price_data.shape}")

    await list_broken_pairs(futures_exchange, price_data, [])

    pairs = [(s1, s2) for i, s1 in enumerate(price_data.columns) for s2 in price_data.columns[i+1:]]
    all_pairs = []
    print(f"\nToplam {len(pairs)} parite kombinasyonu analiz ediliyor...")
    for symbol1, symbol2 in tqdm(pairs, desc="Pariteler analiz ediliyor"):
        pair_data = await analyze_pair(futures_exchange, price_data, symbol1, symbol2)
        if pair_data:
            all_pairs.append(pair_data)

    await check_and_close_positions(futures_exchange, price_data, all_pairs)

    actionable_pairs = []
    opened_trades = []
    for pair_data in tqdm(all_pairs, desc="Yeni işlem fırsatları değerlendiriliyor"):
        symbol1 = pair_data['symbol1']
        symbol2 = pair_data['symbol2']
        pair = f"{symbol1}-{symbol2}"
        current_z = pair_data['current_zscore']
        hedge_ratio = pair_data['hedge_ratio']
        volatility = pair_data['volatility']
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
            suggested_leverage = suggest_leverage(current_z, volatility)
            actionable_pairs.append({
                'pair_data': pair_data,
                'pair': pair,
                'action': action,
                'z_score': current_z,
                'hedge_ratio': hedge_ratio,
                'volatility': volatility,
                'correlation': correlation,
                'p_value': p_value,
                'price1': price1,
                'price2': price2,
                'leverage': suggested_leverage
            })

    if actionable_pairs:
        print("\n" + "="*80)
        print(" "*25 + "YENİ İŞLEM AÇMA ÖNERİLERİ")
        print("="*80 + "\n")

        available_balance, total_balance = await get_wallet_balance(futures_exchange)
        if available_balance <= 0:
            print("Hata: Yetersiz bakiye! İşlem açılamaz.")
            return

        position_size_usdt = min(available_balance * 0.5, 1000)
        actionable_pairs = check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, open_positions)

        actionable_pairs.sort(key=lambda x: abs(x['z_score']), reverse=True)

        table_data = []
        for idx, ap in enumerate(actionable_pairs[:5]):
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

            # Backtest
            pnl, trades = backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio)

            print(f"\n{pair} için İşlem Önerisi:")
            print(f"   İşlem: {action}")
            print(f"   Z-Skoru: {z_score:.4f}")
            print(f"   Önerilen Kaldıraç: {suggested_leverage}x")
            print(f"   Önerilen Pozisyon Büyüklüğü: Short: {short_position_usdt:.2f} USDT, Long: {long_position_usdt:.2f} USDT")
            print(f"   Gerekli Teminat: {total_margin:.2f} USDT")
            print(f"   Mevcut Bakiye: {available_balance:.2f} USDT")
            print(f"   İşlem Sonrası Kalan Bakiye: {(available_balance - total_margin):.2f} USDT")
            print(f"   Backtest Sonuçları: Toplam PnL: {pnl:.2f} USDT, İşlem Sayısı: {len(trades)}")
            print(f"   Spread Tarihsel Bilgisi: Min: {np.min(pair_data['spread']):.4f}, Max: {np.max(pair_data['spread']):.4f}, Şu Anki: {pair_data['spread'][-1]:.4f}")
            print(f"\n{plot_spread_graph(pair_data['spread'], window=20)}\n")

            confirm = input(f"\n{pair} için bu işlemi açmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
            if confirm == 'evet':
                print(f"\n{pair} için işlem açılıyor...")
                success = await execute_trade(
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
                    available_balance, total_balance = await get_wallet_balance(futures_exchange)
                else:
                    print(f"{pair} için işlem açılamadı.")
            else:
                print(f"{pair} için işlem açılmadı.")

    try:
        await print_balance_summary(futures_exchange, opened_trades)
    finally:
        logging.info("Binance Futures bağlantısı kapatılıyor...")
        await futures_exchange.close()
        logging.info("Binance Futures bağlantısı başarıyla kapatıldı.")

if __name__ == "__main__":
    asyncio.run(main())