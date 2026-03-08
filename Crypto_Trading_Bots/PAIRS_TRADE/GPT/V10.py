# V10 Gelişmiş Pairs Trading Sistemi



import asyncio
import sys
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import ccxt.async_support as ccxt
import os
import json
import pickle
import logging
import asyncio
import ccxt.async_support as ccxt
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from statsmodels.tsa.stattools import coint
from statsmodels.api import OLS, add_constant
from arch import arch_model
from colorama import init, Fore
from tabulate import tabulate
from tqdm.asyncio import tqdm
from tenacity import retry, stop_after_attempt, wait_fixed

# === Logger ===
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("resultsabacus/pairs_trading_v10.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

init(autoreset=True)

# === API Keys ===
def load_api_keys():
    with open("api_keys.txt") as f:
        lines = f.read().splitlines()
    api_key = lines[0].split("=")[1].strip()
    secret = lines[1].split("=")[1].strip()
    return api_key, secret

# === Binance Exchange ===
async def get_exchange():
    api_key, secret = load_api_keys()
    return ccxt.binance({
        'apiKey': api_key,
        'secret': secret,
        'enableRateLimit': True,
        'options': {'defaultType': 'future'}
    })

# === Veri Çekme ve Cache ===
@retry(stop=stop_after_attempt(3), wait=wait_fixed(3))
async def fetch_historical_data(exchange, symbol, timeframe="1d", limit=100):
    cache_path = f"cache/{symbol}/{timeframe}.pkl"
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)

    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            data = pickle.load(f)
            if datetime.now(timezone.utc) - data[-1][0] < timedelta(hours=1):
                return data

    since = int((datetime.now(timezone.utc) - timedelta(days=120)).timestamp() * 1000)
    ohlcv = await exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=limit)
    parsed = [(datetime.fromtimestamp(x[0]/1000, tz=timezone.utc), x[4]) for x in ohlcv]
    with open(cache_path, "wb") as f:
        pickle.dump(parsed, f)
    return parsed

async def fetch_all_historical_data(exchange, symbols):
    price_data = {}
    for symbol in tqdm(symbols, desc="Veriler Yükleniyor"):
        try:
            data = await fetch_historical_data(exchange, symbol)
            price_data[symbol] = pd.Series(dict(data))
        except Exception as e:
            logging.warning(f"{symbol} verisi cekilemedi: {e}")
    return price_data

# === Korelasyon ve Cointegrasyon Analizi ===
async def analyze_pair(exchange, price_data, symbol1, symbol2):
    try:
        df = pd.concat([price_data[symbol1], price_data[symbol2]], axis=1).dropna()
        if len(df) < 50:
            return None

        corr = df.corr().iloc[0, 1]
        if corr < 0.65:
            return None

        pvalue = coint(df.iloc[:, 0], df.iloc[:, 1])[1]
        if pvalue > 0.1:
            return None

        y = df.iloc[:, 0]
        x = add_constant(df.iloc[:, 1])
        model = OLS(y, x).fit()
        hedge = model.params[1]

        if np.std(model.resid[-10:]) / np.std(model.resid) > 1.2:
            return None

        return round(corr, 2), round(pvalue, 3), round(hedge, 3)

    except Exception as e:
        logging.warning(f"Hata (analyze_pair) - {symbol1}/{symbol2}: {e}")
        return None

async def analyze_all_pairs(exchange, price_data):
    from itertools import combinations
    results = []
    for i, (sym1, sym2) in enumerate(combinations(price_data.keys(), 2), 1):
        result = await analyze_pair(exchange, price_data, sym1, sym2)
        if result:
            results.append((i, sym1, sym2, *result))

    if results:
        headers = ["No", "Sembol1", "Sembol2", "Korelasyon", "P-Value", "Hedge"]
        print(tabulate(results, headers=headers))
    else:
        logging.info("Uygun parite bulunamadi.")
    return results

# === Ana İş Akışı ===
async def main():
    logging.info("V10 Sistem Basladi")
    try:
        exchange = await get_exchange()
        await exchange.load_markets()

        symbols = [s for s in exchange.symbols if s.endswith("/USDT") and ":" not in s]
        symbols = sorted(symbols, key=lambda s: exchange.markets[s]["info"].get("volume", 0), reverse=True)[:60]

        price_data = await fetch_all_historical_data(exchange, symbols)
        results = await analyze_all_pairs(exchange, price_data)

        await exchange.close()

    except Exception as e:
        logging.error(f"Bir hata oluştu: {e}")

if __name__ == "__main__":
    asyncio.run(main())
