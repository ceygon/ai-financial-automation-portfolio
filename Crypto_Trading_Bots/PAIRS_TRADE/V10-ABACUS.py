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
import asyncio

if sys.platform.startswith('win'):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
# Başlangıç ayarları
init()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)

RESULTS_DIR = "resultsabacus"
CACHE_DIR = "cache"
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

# Sabitler
TIMEFRAME = '1d'
MIN_DATA_POINTS = 25
ZSCORE_THRESHOLD = 1.8
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_LEVERAGE = 2
MAX_LEVERAGE = 10
MIN_POSITION_SIZE = 5.0
SLIPPAGE_TOLERANCE = 0.01

# API anahtarlarını oku
def read_api_keys(file_path='api_keys.txt'):
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
            api_key = lines[0].split('=')[1].strip()
            api_secret = lines[1].split('=')[1].strip()
            return api_key, api_secret
    except Exception as e:
        logging.error(f"API anahtarları okunamadı: {e}")
        return None, None

# Cache dosya yolu
def cache_file_path(symbol, timeframe):
    return os.path.join(CACHE_DIR, f"{symbol}_{timeframe}.pkl")

def save_to_cache(symbol, timeframe, df):
    path = cache_file_path(symbol, timeframe)
    df.to_pickle(path)

def load_from_cache(symbol, timeframe):
    path = cache_file_path(symbol, timeframe)
    if os.path.exists(path):
        return pd.read_pickle(path)
    return None

def is_cache_fresh(symbol, timeframe, max_age_seconds=3600):
    path = cache_file_path(symbol, timeframe)
    if not os.path.exists(path):
        return False
    mtime = datetime.fromtimestamp(os.path.getmtime(path))
    age = (datetime.utcnow() - mtime).total_seconds()
    return age < max_age_seconds

# Binance Futures exchange oluştur
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_exchange(api_key=None, api_secret=None):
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

# En yüksek hacimli futures sembolleri al
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_symbols(exchange, limit=60):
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

# Geçmiş fiyat verisi çek (cache destekli)
async def fetch_historical_data(exchange, symbol, days=200, timeframe=TIMEFRAME):
    symbol = symbol.upper()
    market_symbol = f"{symbol}/USDT:USDT"
    if market_symbol not in exchange.markets:
        logging.warning(f"{symbol}/USDT piyasası mevcut değil, atlanıyor.")
        return None

    if is_cache_fresh(symbol, timeframe):
        df = load_from_cache(symbol, timeframe)
        if df is not None:
            logging.info(f"{symbol} verisi önbellekten yüklendi.")
            return df

    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
    try:
        ohlcv = await exchange.fetch_ohlcv(market_symbol, timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', utc=True)
        df.set_index('timestamp', inplace=True)
        df = df['close'].resample('1D').last().ffill()
        save_to_cache(symbol, timeframe, df)
        logging.info(f"{symbol} verisi API'den çekildi ve önbelleğe kaydedildi.")
        return df
    except Exception as e:
        logging.error(f"{symbol} verisi çekilemedi: {e}")
        return None

# Tüm semboller için veri çek
async def fetch_all_historical_data(exchange, symbols, days=200):
    data = {}
    for symbol in tqdm(symbols, desc="Veri çekiliyor"):
        df = await fetch_historical_data(exchange, symbol, days)
        if df is not None:
            data[symbol] = df
    price_data = pd.DataFrame(data)
    price_data = price_data.fillna(method='ffill').fillna(method='bfill')
    return price_data

# Z-score hesapla
def calculate_zscore(spread, window=20):
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

# Hedge oranı stabilizasyon kontrolü
def is_hedge_ratio_stable(hedge_ratios, threshold=0.2):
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
    try:
        am = arch_model(returns * 100, vol='Garch', p=1, q=1)
        res = am.fit(disp='off')
        forecast = res.forecast(horizon=1)
        vol = np.sqrt(forecast.variance.values[-1, :][0]) / 100
        return vol
    except Exception as e:
        logging.warning(f"GARCH volatilite hesaplanamadı: {e}")
        return np.std(returns)

# Parite analiz fonksiyonu
async def analyze_pair(exchange, price_data, symbol1, symbol2):
    symbol1, symbol2 = symbol1.upper(), symbol2.upper()
    if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
        return None

    S1 = price_data[symbol1].values
    S2 = price_data[symbol2].values
    if len(S1) < MIN_DATA_POINTS or len(S2) < MIN_DATA_POINTS or np.std(S1) < 1e-10 or np.std(S2) < 1e-10:
        return None

    correlation = np.corrcoef(S1, S2)[0, 1]
    if abs(correlation) < 0.65:
        return None

    score, pvalue, _ = coint(S1, S2)
    if pvalue > 0.1:
        return None

    # Hedge oranı geçmiş 30 gün için hesaplanıp stabilitesi kontrol ediliyor
    hedge_ratios = []
    window = 30
    for i in range(len(S1) - window, len(S1)):
        model = sm.OLS(S1[i - window:i], sm.add_constant(S2[i - window:i])).fit()
        hedge_ratios.append(model.params[1])
    if not is_hedge_ratio_stable(hedge_ratios):
        logging.warning(f"{symbol1}-{symbol2} için hedge oranı stabil değil, atlanıyor.")
        return None

    hedge_ratio = hedge_ratios[-1]
    spread = S1 - hedge_ratio * S2
    z_score = calculate_zscore(spread, window=20)
    current_z = z_score[-1]

    ticker1 = await exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
    ticker2 = await exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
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

# Backtest fonksiyonu
def backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio, entry_zscore=ZSCORE_THRESHOLD, exit_zscore=ZSCORE_CLOSE_THRESHOLD):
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

# Ana program
async def main():
    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        print("API anahtarları bulunamadı veya hatalı.")
        return

    try:
        exchange = await get_futures_exchange(api_key, api_secret)
    except Exception as e:
        print(f"Exchange bağlantısı kurulamadı: {e}")
        return

    symbols = await get_futures_symbols(exchange)
    if not symbols:
        print("Sembol listesi alınamadı.")
        await exchange.close()
        return

    price_data = await fetch_all_historical_data(exchange, symbols)
    if price_data.empty or price_data.shape[0] < MIN_DATA_POINTS:
        print("Yeterli veri yok.")
        await exchange.close()
        return

    pairs = [(s1, s2) for i, s1 in enumerate(price_data.columns) for s2 in price_data.columns[i+1:]]
    all_pairs = []
    for s1, s2 in tqdm(pairs, desc="Pariteler analiz ediliyor"):
        pair_data = await analyze_pair(exchange, price_data, s1, s2)
        if pair_data:
            all_pairs.append(pair_data)

    actionable_pairs = []
    for pair_data in all_pairs:
        z = pair_data['current_zscore']
        if abs(z) > ZSCORE_THRESHOLD:
            # GARCH volatilite hesapla
            returns1 = price_data[pair_data['symbol1']].pct_change().dropna()
            returns2 = price_data[pair_data['symbol2']].pct_change().dropna()
            vol1 = calculate_garch_volatility(returns1)
            vol2 = calculate_garch_volatility(returns2)
            avg_vol = (vol1 + vol2) / 2

            action = f"{pair_data['symbol1']} {'SHORT' if z > 0 else 'LONG'}, {pair_data['symbol2']} {'LONG' if z > 0 else 'SHORT'}"
            actionable_pairs.append({
                'pair_data': pair_data,
                'action': action,
                'volatility': avg_vol
            })

    # Backtest ve kullanıcı onayı
    for ap in actionable_pairs:
        pd_ = ap['pair_data']
        pnl, trades = backtest_pairs_trading(price_data, pd_['symbol1'], pd_['symbol2'], pd_['hedge_ratio'])
        print(f"\n{pd_['symbol1']}-{pd_['symbol2']} Backtest PnL: {pnl:.2f} USDT, İşlem sayısı: {len(trades)}")
        confirm = input(f"{pd_['symbol1']}-{pd_['symbol2']} için işlem açmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
        if confirm == 'evet':
            print("İşlem açma fonksiyonu burada çağrılabilir (senin kodunda execute_trade vb.)")
            # await execute_trade(...)  # Burada canlı işlem açma fonksiyonunu çağırabilirsin

    await exchange.close()

if __name__ == "__main__":
    asyncio.run(main())