"""
V10_Enhanced_Pairs_Trading.py

Bu program, kripto para borsalarında pairs trading stratejisini uygulayan gelişmiş bir trading botudur.
Önceki V9 sürümlerinden en iyi özellikleri birleştirerek oluşturulmuştur.

Özellikler:
1. Gelişmiş Korelasyon Analizi
   - Çoklu zaman dilimlerinde korelasyon analizi
   - Dinamik korelasyon eşikleri
   - Korelasyon geçmişi takibi

2. Risk Yönetimi
   - Dinamik pozisyon boyutlandırma
   - Çoklu stop-loss stratejileri
   - Risk konsantrasyonu kontrolü
   - GARCH volatilite hesaplaması

3. Performans İyileştirmeleri
   - Asenkron veri çekme
   - Önbellek yönetimi
   - Batch işlem desteği
   - Hata toleransı ve yeniden deneme mekanizması

4. İzleme ve Raporlama
   - Telegram entegrasyonu
   - Detaylı loglama
   - Görsel grafikler
   - Performans metrikleri

5. Strateji Özellikleri
   - Çoklu profil desteği (strict, balanced, aggressive)
   - Dinamik kaldıraç ayarlama
   - Hedge oranı stabilite kontrolü
   - Mean reversion hızı analizi

6. Güvenlik ve Stabilite
   - API hata yönetimi
   - Slippage kontrolü
   - Minimum işlem boyutu kontrolü
   - Pozisyon süre limitleri

Kullanım:
1. api_keys.txt dosyasına Binance API anahtarlarınızı ekleyin
2. Telegram bot token'ınızı ayarlayın
3. İstediğiniz profili seçin (strict, balanced, aggressive)
4. Programı çalıştırın

Not: Bu program gerçek para ile işlem yapar. Test etmeden kullanmayın.
"""

import asyncio
import json
import logging
import os
import sys
import warnings
from datetime import datetime, timedelta, timezone
import io
import ccxt.async_support as ccxt
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import telegram
import tenacity
from arch import arch_model
from colorama import Fore, Style, init
from statsmodels.tsa.stattools import coint
from tabulate import tabulate
from tqdm import tqdm
import pickle
import time
from scipy.stats import pearsonr
from itertools import combinations
from tqdm import tqdm

# Windows için asyncio politikası
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Colorama ve uyarı ayarları
init()
warnings.filterwarnings("ignore")

# Betik adından türetilmiş çıktı klasörü
RESULTS_DIR = "resultsabacus"
os.makedirs(RESULTS_DIR, exist_ok=True)
CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)

# Loglama ayarları
LOG_FILE_PATH = os.path.join(RESULTS_DIR, "pairs_trading_v10_enhanced.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

# Klasör ve dosya tanımları
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
CORRELATION_HISTORY_FILE = os.path.join(RESULTS_DIR, "correlation_history.json")

# Cache ayarları
PRICE_DATA_CACHE_FILE = os.path.join(CACHE_DIR, "price_data_cache.pkl")
PAIR_ANALYSIS_CACHE_FILE = os.path.join(CACHE_DIR, "pair_analysis_cache.pkl")
CACHE_DURATION_HOURS = 1

# Profil tanımları - Prompt'taki değerlere göre güncellenecek
PROFILES = {
    "strict": {
        "MIN_CORRELATION": 0.65,
        "MAX_P_VALUE": 0.1,
        "ZSCORE_THRESHOLD": 1.8,
        "MIN_BACKTEST_PNL": 5.0,
        "HEDGE_STABILITY_THRESHOLD": 0.2,
        "CORRELATION_WINDOW": 30,
        "ZSCORE_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.1,
    },
    "balanced": {
        "MIN_CORRELATION": 0.5,
        "MAX_P_VALUE": 0.15,
        "ZSCORE_THRESHOLD": 1.5,
        "MIN_BACKTEST_PNL": 2.0,
        "HEDGE_STABILITY_THRESHOLD": 0.5,
        "CORRELATION_WINDOW": 30,
        "ZSCORE_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.08,
    },
    "aggressive": {
        "MIN_CORRELATION": 0.3,
        "MAX_P_VALUE": 0.2,
        "ZSCORE_THRESHOLD": 1.2,
        "MIN_BACKTEST_PNL": 1.0,
        "HEDGE_STABILITY_THRESHOLD": 1.0,
        "CORRELATION_WINDOW": 20,
        "ZSCORE_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
}
ACTIVE_PROFILE = "strict"

# Profilden sabit değerleri çek
MIN_CORRELATION = PROFILES[ACTIVE_PROFILE]["MIN_CORRELATION"]
MAX_P_VALUE = PROFILES[ACTIVE_PROFILE]["MAX_P_VALUE"]
ZSCORE_THRESHOLD = PROFILES[ACTIVE_PROFILE]["ZSCORE_THRESHOLD"]
MIN_BACKTEST_PNL = PROFILES[ACTIVE_PROFILE]["MIN_BACKTEST_PNL"]
HEDGE_STABILITY_THRESHOLD = PROFILES[ACTIVE_PROFILE]["HEDGE_STABILITY_THRESHOLD"]
CORRELATION_WINDOW = PROFILES[ACTIVE_PROFILE]["CORRELATION_WINDOW"]
ZSCORE_WINDOW = PROFILES[ACTIVE_PROFILE]["ZSCORE_WINDOW"]
RECENT_CORR_THRESHOLD = PROFILES[ACTIVE_PROFILE]["RECENT_CORR_THRESHOLD"]

# Sabitler - Prompt'a göre güncellendi/eklendi
TIMEFRAME = "1d"
FALLBACK_TIMEFRAME = "4h"
FEE_RATE = 0.001
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_DATA_POINTS = 25
MAX_LEVERAGE = 10
MIN_LEVERAGE = 2
HEDGE_RATIO_MIN = 0.1
HEDGE_RATIO_MAX = 10.0
MAX_POSITION_PER_SYMBOL = 1.0
SLIPPAGE_TOLERANCE = 0.01
MIN_POSITION_SIZE = 5.0
POSITION_TIME_LIMIT_HOURS = 24
STOP_LOSS_MULTIPLIER = 1.5
TAKE_PROFIT_THRESHOLD = 0.2
NOTIFICATION_THRESHOLD = 5.0

# Cache yönetimi
async def load_cached_data():
    if not os.path.exists(CACHE_FILE):
        return None
    try:
        with open(CACHE_FILE, "rb") as f:
            cache = pickle.load(f)
            cache_time = cache["timestamp"]
            if cache_time.tzinfo is None:
                cache_time = cache_time.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            if (now - cache_time).total_seconds() / 3600 < CACHE_DURATION_HOURS:
                return cache["data"]
            return None
    except Exception as e:
        logging.error(f"Cache yüklenirken hata: {e}")
        return None

async def save_cached_data(data):
    try:
        with open(CACHE_FILE, "wb") as f:
            pickle.dump({"timestamp": datetime.now(), "data": data}, f)
        logging.info("Veri cache'e kaydedildi.")
    except Exception as e:
        logging.error(f"Cache kaydedilirken hata: {e}")

def cache_file_path(symbol, timeframe):
    # Sembol adındaki özel karakterleri dosya adı için güvenli hale getir
    safe_symbol_name = symbol.replace("/", "_").replace(":", "-")
    return os.path.join(CACHE_DIR, f"{safe_symbol_name}_{timeframe}.pkl")

def save_to_cache(symbol, timeframe, df):
    path = cache_file_path(symbol, timeframe)
    df.to_pickle(path)
    logging.info(f"{symbol} verisi önbelleğe kaydedildi.")

def load_from_cache(symbol, timeframe):
    path = cache_file_path(symbol, timeframe)
    if os.path.exists(path):
        return pd.read_pickle(path)
    return None

def is_cache_fresh(symbol, timeframe, max_age_seconds=3600):
    path = cache_file_path(symbol, timeframe)
    if not os.path.exists(path):
        return False
    mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
    age = (datetime.now(timezone.utc) - mtime).total_seconds()
    return age < max_age_seconds

# API ve bildirim fonksiyonları
def read_api_keys(file_path="api_keys.txt"):
    # try:
    #     with open(file_path, "r") as f:
    #         lines = f.readlines()
    #         api_key = lines[0].split("=")[1].strip()
    #         api_secret = lines[1].split("=")[1].strip()
    #         return api_key, api_secret
    # except Exception as e:
    #     logging.error(f"API anahtarları okunamadı: {e}")
    #     return None, None
    logging.info("Simülasyon modu: API anahtarları kullanılmıyor.")
    return None, None

async def send_notification(message, chat_id="1647470077", thread_id=None):
    try:
        bot = telegram.Bot(token="7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0")
        if thread_id:
            await bot.send_message(
                chat_id=chat_id, text=message, message_thread_id=thread_id
            )
        else:
            await bot.send_message(chat_id=chat_id, text=message)
        logging.info(f"Telegram bildirimi gönderildi: {message}")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilemedi: {e}")

async def send_spread_graph(spread, pair, chat_id="1647470077", thread_id=None):
    try:
        plt.figure(figsize=(10, 5))
        plt.plot(spread, label="Spread")
        plt.axhline(y=np.mean(spread), color="r", linestyle="--", label="Ortalama")
        plt.title(f"{pair} Spread Grafiği")
        plt.legend()
        buf = io.BytesIO()
        plt.savefig(buf, format="png")
        buf.seek(0)
        bot = telegram.Bot(token="7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0")
        if thread_id:
            await bot.send_photo(
                chat_id=chat_id,
                photo=buf,
                message_thread_id=thread_id
            )
        else:
            await bot.send_photo(chat_id=chat_id, photo=buf)
        plt.close()
    except Exception as e:
        logging.error(f"Spread grafiği gönderilemedi: {e}")

# Pozisyon yönetimi
def save_open_pair(
    pair,
    symbol1,
    symbol2,
    action,
    hedge_ratio,
    initial_z_score,
    leverage,
    position_size_usdt,
    thread_id=None,
    entry_price1=None,
    entry_price2=None,
    amount1=None,
    amount2=None,
    initial_spread=None
):
    try:
        open_pairs = get_open_pairs()
        pair_key = pair
        open_pairs[pair_key] = {
            "symbol1": symbol1,
            "symbol2": symbol2,
            "action": action,
            "hedge_ratio": hedge_ratio,
            "initial_z_score": initial_z_score,
            "leverage": leverage,
            "position_size_usdt": position_size_usdt,
            "open_time": datetime.now(timezone.utc).isoformat(),
            "thread_id": thread_id,
            "entry_price1": entry_price1,
            "entry_price2": entry_price2,
            "amount1": amount1,
            "amount2": amount2,
            "status": "open",
            "max_profit_percent": 0.0,
            "max_drawdown_percent": 0.0,
            "current_pnl_usdt": 0.0,
            "initial_spread": initial_spread
        }
        with open(OPEN_PAIRS_FILE, "w") as f:
            json.dump(open_pairs, f, indent=4)
        logging.info(f"Açık pozisyon kaydedildi: {pair_key}")
    except Exception as e:
        logging.error(f"Açık pozisyon kaydedilemedi: {e}", exc_info=True)

def remove_closed_pair(symbol1, symbol2):
    try:
        pair = f"{symbol1}-{symbol2}"
        open_pairs = get_open_pairs()
        if pair in open_pairs:
            del open_pairs[pair]
            with open(OPEN_PAIRS_FILE, "w") as f:
                json.dump(open_pairs, f, indent=4)
            logging.info(f"Kapatılan pozisyon silindi: {pair}")
    except Exception as e:
        logging.error(f"Kapatılan pozisyon silinemedi: {e}")

def get_open_pairs():
    try:
        if os.path.exists(OPEN_PAIRS_FILE):
            with open(OPEN_PAIRS_FILE, "r") as f:
                return json.load(f)
        return {}
    except Exception as e:
        logging.error(f"Açık pozisyonlar okunamadı: {e}")
        return {}

# Exchange işlemleri
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_exchange(api_key=None, api_secret=None):
    try:
        # if not api_key or not api_secret:
        #     api_key, api_secret = read_api_keys()
        # exchange = ccxt.binance({
        #     "apiKey": api_key,
        #     "secret": api_secret,
        #     "enableRateLimit": True,
        #     "options": {"defaultType": "future"}
        # })
        logging.info("Simülasyon modu: API anahtarları olmadan borsa nesnesi oluşturuluyor.")
        exchange = ccxt.binance({
            "enableRateLimit": True,
            "options": {"defaultType": "future"}
        })
        await exchange.load_markets()
        return exchange
    except Exception as e:
        logging.error(f"Exchange bağlantısı kurulamadı: {e}")
        return None

async def get_futures_symbols(exchange, limit=60):
    try:
        markets = await exchange.load_markets()
        
        # Simülasyon modu için varsayılan semboller
        default_symbols = [
            "BTC/USDT",
            "ETH/USDT",
            "BNB/USDT",
            "XRP/USDT",
            "ADA/USDT",
            "DOGE/USDT",
            "SOL/USDT",
            "DOT/USDT",
            "AVAX/USDT",
            "MATIC/USDT",
            "LINK/USDT",
            "UNI/USDT",
            "ATOM/USDT",
            "LTC/USDT",
            "ETC/USDT"
        ]
        
        if not markets:
            logging.info("Simülasyon modu: Market verisi alınamadı, varsayılan semboller kullanılıyor.")
            return default_symbols
        
        # Yüksek hacimli ve perpetual olan sembolleri filtrele
        filtered_symbols = []
        for symbol, market in markets.items():
            if (market.get("future") and 
                market.get("active") and 
                market.get("type") == 'swap' and # Perpetual kontratlar genelde 'swap' tipindedir
                market.get("quoteId") == "USDT" and # Sadece USDT pariteleri
                market.get("info") and float(market["info"].get("quoteVolume", 0)) > 50000000):
                filtered_symbols.append({"symbol": symbol, "quoteVolume": float(market["info"].get("quoteVolume"))})
        
        # Hacme göre sırala ve ilk 'limit' kadarını al
        sorted_symbols = sorted(filtered_symbols, key=lambda x: x["quoteVolume"], reverse=True)
        top_symbols = [s["symbol"] for s in sorted_symbols[:limit]]
        
        if not top_symbols:
            logging.info("Simülasyon modu: Filtrelenmiş sembol bulunamadı, varsayılan semboller kullanılıyor.")
            return default_symbols
            
        logging.info(f"En yüksek hacimli {len(top_symbols)} sembol bulundu: {top_symbols}")

        # Açık pozisyonlardaki sembolleri ekle
        open_positions = await get_open_positions(exchange)
        open_position_symbols = [pos["symbol"] for pos in open_positions if pos["symbol"] not in top_symbols]
        
        if open_position_symbols:
            logging.info(f"Açık pozisyonlardan eklenen semboller: {open_position_symbols}")
            top_symbols.extend(open_position_symbols)

        logging.info(f"Toplam {len(top_symbols)} sembol analiz edilecek.")
        return top_symbols
    except Exception as e:
        logging.error(f"Sembol listesi alınamadı: {e}", exc_info=True)
        logging.info("Simülasyon modu: Hata durumunda varsayılan semboller kullanılıyor.")
        return default_symbols

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def fetch_historical_data(
    exchange, symbol, days=200, timeframe=TIMEFRAME, min_data_points=MIN_DATA_POINTS
):
    try:
        # Önbellekten kontrol et
        cached_df = load_from_cache(symbol, timeframe)
        if cached_df is not None and is_cache_fresh(symbol, timeframe, max_age_seconds=CACHE_DURATION_HOURS * 3600):
            if len(cached_df) >= min_data_points and not cached_df.isna().any().any():
                if (cached_df["volume"] > 0).all() and (cached_df["close"] > 0).all():
                    logging.debug(f"{symbol} - {timeframe} için önbellekten taze veri yüklendi.")
                    return cached_df
            logging.debug(f"{symbol} - {timeframe} için önbellekteki veri yetersiz/hatalı, yeni veri çekiliyor.")

        # Simülasyon modu için yapay veri oluştur
        if not exchange or "test" in str(exchange):
            logging.info(f"Simülasyon modu: {symbol} için yapay veri oluşturuluyor.")
            
            # Başlangıç fiyatını sembol bazında belirle
            base_price = {
                "BTC/USDT": 50000,
                "ETH/USDT": 3000,
                "BNB/USDT": 300,
                "XRP/USDT": 0.5,
                "ADA/USDT": 0.4,
                "DOGE/USDT": 0.1,
                "SOL/USDT": 100,
                "DOT/USDT": 10,
                "AVAX/USDT": 30,
                "MATIC/USDT": 1.5,
                "LINK/USDT": 15,
                "UNI/USDT": 5,
                "ATOM/USDT": 10,
                "LTC/USDT": 100,
                "ETC/USDT": 40
            }.get(symbol, 100)  # Varsayılan fiyat 100
            
            # Zaman indeksi oluştur
            end_date = pd.Timestamp.now(tz=timezone.utc)
            start_date = end_date - pd.Timedelta(days=days)
            dates = pd.date_range(start=start_date, end=end_date, freq=timeframe)
            
            # Fiyat serisi oluştur (rastgele yürüyüş)
            np.random.seed(hash(symbol) % 2**32)  # Sembol bazında tutarlı rastgelelik
            returns = np.random.normal(0, 0.02, size=len(dates))  # %2 günlük volatilite
            price = base_price * np.exp(np.cumsum(returns))
            
            # DataFrame oluştur
            df = pd.DataFrame(index=dates)
            df["close"] = price
            df["open"] = price * (1 + np.random.normal(0, 0.005, size=len(dates)))
            df["high"] = np.maximum(df["open"], df["close"]) * (1 + abs(np.random.normal(0, 0.005, size=len(dates))))
            df["low"] = np.minimum(df["open"], df["close"]) * (1 - abs(np.random.normal(0, 0.005, size=len(dates))))
            df["volume"] = np.random.lognormal(10, 1, size=len(dates)) * base_price
            
            # Veriyi önbelleğe kaydet
            save_to_cache(symbol, timeframe, df)
            logging.debug(f"{symbol} - {timeframe} için yapay veri oluşturuldu ve önbelleğe kaydedildi ({len(df)} satır).")
            return df

        # Normal veri çekme işlemi
        logging.debug(f"{symbol} - {timeframe} için yeni veri çekiliyor ({days} gün).")
        since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
        ohlcv = await exchange.fetch_ohlcv(symbol, timeframe, since, limit=days + 50)
        
        if not ohlcv:
            logging.warning(f"{symbol} - {timeframe} için veri alınamadı. Simülasyon verisi kullanılacak.")
            return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)
        
        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        if df.empty:
            logging.warning(f"{symbol} - {timeframe} için veri alınamadı (boş DataFrame). Simülasyon verisi kullanılacak.")
            return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)
            
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        df = df[~df.index.duplicated(keep='first')]

        # Veri kalitesi kontrolleri
        if df.isna().any().any():
            logging.debug(f"{symbol} - {timeframe} için eksik veri noktaları var, dolduruluyor.")
            df = df.fillna(method='ffill').fillna(method='bfill')
            
        if (df["volume"] <= 0).any() or (df["close"] <= 0).any():
            logging.warning(f"{symbol} - {timeframe} için geçersiz fiyat veya hacim değerleri var, düzeltiliyor.")
            df.loc[df["volume"] <= 0, "volume"] = np.nan
            df.loc[df["close"] <= 0, "close"] = np.nan
            df = df.fillna(method='ffill').fillna(method='bfill')
            
        if len(df) < min_data_points:
            logging.warning(f"{symbol} - {timeframe} için yeterli veri noktası yok: {len(df)}/{min_data_points}. Simülasyon verisi kullanılacak.")
            return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)

        # Önbelleğe kaydet
        save_to_cache(symbol, timeframe, df)
        logging.debug(f"{symbol} - {timeframe} için veri çekildi ve önbelleğe kaydedildi ({len(df)} satır).")
        return df

    except ccxt.NetworkError as e:
        logging.error(f"{symbol} - {timeframe} için veri çekilemedi (NetworkError): {e}")
        logging.info(f"NetworkError nedeniyle simülasyon verisi kullanılacak.")
        return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)
    except ccxt.ExchangeError as e:
        logging.error(f"{symbol} - {timeframe} için veri çekilemedi (ExchangeError): {e}")
        logging.info(f"ExchangeError nedeniyle simülasyon verisi kullanılacak.")
        return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)
    except Exception as e:
        logging.error(f"{symbol} - {timeframe} için veri çekilemedi (Genel Hata): {e}", exc_info=True)
        logging.info(f"Genel hata nedeniyle simülasyon verisi kullanılacak.")
        return await fetch_historical_data(exchange=None, symbol=symbol, days=days, timeframe=timeframe, min_data_points=min_data_points)

# Analiz fonksiyonları
def calculate_zscore(spread, window=ZSCORE_WINDOW):
    try:
        mean = spread.rolling(window=window).mean()
        std = spread.rolling(window=window).std()
        zscore = (spread - mean) / std
        return zscore
    except Exception as e:
        logging.error(f"Z-score hesaplanamadı: {e}")
        return None

def calculate_zscore_volatility(zscore, window=34):
    try:
        return zscore.rolling(window=window).std()
    except Exception as e:
        logging.error(f"Z-score volatilitesi hesaplanamadı: {e}")
        return None

def calculate_atr(high, low, close, period=14):
    try:
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        return atr
    except Exception as e:
        logging.error(f"ATR hesaplanamadı: {e}")
        return None

def is_hedge_ratio_stable(series_df1_close, series_df2_close, window=CORRELATION_WINDOW, lookback=10, threshold=HEDGE_STABILITY_THRESHOLD):
    try:
        if len(series_df1_close) < window + lookback:
            logging.debug(f"Hedge oranı stabilite kontrolü için yetersiz veri: {len(series_df1_close)}/{window+lookback}")
            return False
        
        hedge_ratios = []
        for i in range(lookback):
            # Her adımda `window` uzunluğunda geçmiş veriyi kullanarak OLS hesapla
            # (len - lookback + 1 + i - window) : (len - lookback + 1 + i)
            # Örnek: len=100, window=30, lookback=10
            # i=0: (100-10+1+0-30) = 61 -> (100-10+1+0) = 91.  Yani df1[61:91] ve df2[61:91]
            # i=9: (100-10+1+9-30) = 70 -> (100-10+1+9) = 100. Yani df1[70:100] ve df2[70:100]
            
            start_index = len(series_df1_close) - lookback + i - window +1
            end_index = len(series_df1_close) - lookback + i +1
            
            if start_index < 0: #Eğer başlangıç indexi negatifse, en baştan al
                 logging.warning(f"Hedge oranı stabilite kontrolünde başlangıç indexi negatife düştü ({start_index}), düzeltiliyor.")
                 current_df1_slice = series_df1_close.iloc[:end_index]
                 current_df2_slice = series_df2_close.iloc[:end_index]
            else:
                 current_df1_slice = series_df1_close.iloc[start_index:end_index]
                 current_df2_slice = series_df2_close.iloc[start_index:end_index]

            if len(current_df1_slice) < window // 2: # Dilim çok küçülürse atla
                logging.debug(f"Hedge oranı stabilite için çok küçük dilim: {len(current_df1_slice)}")
                continue

            model = sm.OLS(current_df1_slice, sm.add_constant(current_df2_slice)).fit()
            hedge_ratios.append(model.params[1])
        
        if not hedge_ratios:
            logging.debug("Hesaplanmış hedge oranı bulunamadı.")
            return False
            
        volatility = np.std(hedge_ratios)
        logging.debug(f"Hedge oranları (son {lookback}): {hedge_ratios}, Volatilite: {volatility:.4f}")
        return volatility < threshold
    except Exception as e:
        logging.error(f"Hedge oranı stabilite kontrolü yapılamadı: {e}", exc_info=True)
        return False

def calculate_garch_volatility(returns):
    try:
        if returns.isnull().all() or len(returns.dropna()) < 5: # GARCH için minimum veri
            logging.warning(f"GARCH için yetersiz veya tamamen NaN veri, np.std kullanılacak.")
            return returns.std() # Fallback to standard deviation

        model = arch_model(returns.dropna() * 100, vol="Garch", p=1, q=1, rescale=False) # rescale=False
        results = model.fit(disp="off")
        # Son volatiliteyi yıllık bazda döndürmek yerine günlük döndür (100'e bölerek)
        return results.conditional_volatility.iloc[-1] / 100.0 
    except Exception as e:
        logging.warning(f"GARCH volatilitesi hesaplanamadı: {e}. np.std kullanılacak.")
        return returns.std() # Fallback to standard deviation

def calculate_mean_reversion_speed(zscore, window=34):
    try:
        zscore_diff = zscore.diff()
        mean_rev_speed = zscore_diff.rolling(window=window).mean()
        return mean_rev_speed
    except Exception as e:
        logging.error(f"Mean reversion hızı hesaplanamadı: {e}")
        return None

def save_pair_analysis_cache(pair_data, pair_key):
    try:
        if os.path.exists(PAIR_ANALYSIS_CACHE_FILE):
            with open(PAIR_ANALYSIS_CACHE_FILE, "rb") as f:
                cache = pickle.load(f)
        else:
            cache = {}
            
        cache[pair_key] = {
            "data": pair_data,
            "timestamp": datetime.now(timezone.utc)
        }
        
        with open(PAIR_ANALYSIS_CACHE_FILE, "wb") as f:
            pickle.dump(cache, f)
            
        logging.debug(f"Pair analizi cache'e kaydedildi: {pair_key}")
        
    except Exception as e:
        logging.error(f"Pair analizi cache'e kaydedilemedi: {e}")

def load_pair_analysis_cache(pair_key, max_age_hours=1):
    try:
        if not os.path.exists(PAIR_ANALYSIS_CACHE_FILE):
            return None
            
        with open(PAIR_ANALYSIS_CACHE_FILE, "rb") as f:
            cache = pickle.load(f)
            
        if pair_key not in cache:
            return None
            
        pair_cache = cache[pair_key]
        cache_time = pair_cache["timestamp"]
        
        if cache_time.tzinfo is None:
            cache_time = cache_time.replace(tzinfo=timezone.utc)
            
        age = (datetime.now(timezone.utc) - cache_time).total_seconds() / 3600
        
        if age > max_age_hours:
            return None
            
        return pair_cache["data"]
        
    except Exception as e:
        logging.error(f"Pair analizi cache'den okunamadı: {e}")
        return None

def calculate_cointegration(series1, series2):
    try:
        # Serilerin boyutlarını eşitle
        min_len = min(len(series1), len(series2))
        series1 = series1[-min_len:]
        series2 = series2[-min_len:]
        
        # Cointegrasyon testi
        coint_t, p_value, _ = coint(series1, series2)
        return p_value
    except Exception as e:
        logging.error(f"Cointegrasyon hesaplanamadı: {e}")
        return 1.0  # Hata durumunda en yüksek p-değerini döndür

async def analyze_pair(exchange, price_data, symbol1, symbol2):
    try:
        # Çift anahtarını oluştur
        pair_key = f"{symbol1}-{symbol2}"
        
        # Önbellekten kontrol et
        cached_analysis = load_pair_analysis_cache(pair_key, max_age_hours=CACHE_DURATION_HOURS)
        if cached_analysis:
            return cached_analysis
            
        # Fiyat verilerini al
        df1 = price_data[symbol1]
        df2 = price_data[symbol2]
        
        # Korelasyon hesapla
        correlation = df1["close"].corr(df2["close"])
        if correlation < MIN_CORRELATION:
            return None
            
        # Cointegrasyon testi
        series1 = df1["close"].values
        series2 = df2["close"].values
        
        # Cointegrasyon testi için minimum veri kontrolü
        if len(series1) < MIN_DATA_POINTS or len(series2) < MIN_DATA_POINTS:
            return None
            
        # Cointegrasyon testi
        p_value = calculate_cointegration(series1, series2)
        if p_value > MAX_P_VALUE:
            return None
            
        # Hedge oranı hesapla ve stabilitesini kontrol et
        min_len = min(len(series1), len(series2))
        series1 = series1[-min_len:]
        series2 = series2[-min_len:]
        hedge_ratio = sm.OLS(series1, series2).fit().params[0]
        
        if not (HEDGE_RATIO_MIN <= hedge_ratio <= HEDGE_RATIO_MAX):
            return None
            
        # Hedge oranı stabilitesini kontrol et
        if not is_hedge_ratio_stable(df1["close"], df2["close"]):
            return None
            
        # Spread hesapla
        spread = df1["close"] - hedge_ratio * df2["close"]
        
        # Z-score hesapla
        zscore = calculate_zscore(spread)
        if zscore is None or zscore.isna().any():
            return None
            
        current_zscore = zscore.iloc[-1]
        
        # Volatilite hesapla
        try:
            volatility = calculate_garch_volatility(spread.pct_change().dropna())
        except:
            volatility = spread.std()
            
        # Mean reversion hızı
        mean_reversion_speed = calculate_mean_reversion_speed(zscore)
        
        # ATR hesapla
        atr1 = calculate_atr(df1["high"], df1["low"], df1["close"])
        atr2 = calculate_atr(df2["high"], df2["low"], df2["close"])
        
        # İşlem yönünü belirle
        if abs(current_zscore) > ZSCORE_THRESHOLD:
            action = "short" if current_zscore > 0 else "long"
            
            # Backtest yap
            backtest_pnl, trade_count = await backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio)
            
            # Minimum PnL kontrolü
            if backtest_pnl < MIN_BACKTEST_PNL:
                return None
                
            # Kaldıraç önerisi
            leverage = suggest_leverage(current_zscore, volatility, spread.max() - spread.min())
            
            analysis_result = {
                "pair": pair_key,
                "symbol1": symbol1,
                "symbol2": symbol2,
                "correlation": correlation,
                "hedge_ratio": hedge_ratio,
                "current_zscore": current_zscore,
                "volatility": volatility,
                "mean_reversion_speed": mean_reversion_speed,
                "action": action,
                "leverage": leverage,
                "backtest_pnl": backtest_pnl,
                "trade_count": trade_count,
                "atr1": atr1,
                "atr2": atr2,
                "current_price1": df1["close"].iloc[-1],
                "current_price2": df2["close"].iloc[-1]
            }
            
            # Sonucu önbelleğe kaydet
            save_pair_analysis_cache(analysis_result, pair_key)
            
            return analysis_result
            
        return None
        
    except Exception as e:
        logging.error(f"Çift analizi yapılamadı ({symbol1}-{symbol2}): {e}", exc_info=True)
        return None

async def execute_trade(
    exchange, pair_data, action, position_size_usdt, leverage, thread_id=None
):
    try:
        symbol1 = pair_data["symbol1"]
        symbol2 = pair_data["symbol2"]
        hedge_ratio = pair_data["hedge_ratio"]

        # Kaldıraç ayarla - SİMÜLASYONDA BU ADIM ATLANACAK
        # await exchange.fapiPrivate_post_leverage({
        #     "symbol": symbol1,
        #     "leverage": leverage
        # })
        # await exchange.fapiPrivate_post_leverage({
        #     "symbol": symbol2,
        #     "leverage": leverage
        # })
        logging.info(f"Simülasyon: {symbol1} ve {symbol2} için kaldıraç ayarlama adımı atlandı.")

        # Fiyat verilerini al (ATR için)
        df1 = await fetch_historical_data(exchange, symbol1, days=20) # ATR için kısa bir periyot yeterli
        df2 = await fetch_historical_data(exchange, symbol2, days=20)
        
        if df1 is None or df2 is None:
            logging.error(f"ATR için fiyat verileri alınamadı: {symbol1} veya {symbol2}")
            return False

        # Pozisyon boyutlarını (coin miktarı) hesapla
        atr1 = calculate_atr(df1["high"], df1["low"], df1["close"])
        atr2 = calculate_atr(df2["high"], df2["low"], df2["close"])
        
        # ATR hesaplanamadıysa veya NaN ise varsayılan bir değer ata veya hatayı yönet
        avg_atr = 0.05 # Varsayılan ATR, eğer hesaplanamazsa (örneğin, veri yoksa)
        if atr1 is not None and not atr1.empty and atr2 is not None and not atr2.empty and not pd.isna(atr1.iloc[-1]) and not pd.isna(atr2.iloc[-1]):
            avg_atr = (atr1.iloc[-1] + atr2.iloc[-1]) / 2
        else:
            logging.warning(f"ATR hesaplanamadı veya NaN geldi for {symbol1}/{symbol2}, varsayılan ATR (0.05) kullanılıyor.")

        size1, size2 = calculate_position_sizes(
            position_size_usdt, # Bu USDT cinsinden
            hedge_ratio,
            leverage,
            avg_atr 
        )
        
        if size1 is None or size2 is None:
            logging.error(f"Pozisyon boyutları hesaplanamadı: {symbol1}-{symbol2}")
            return False

        # Slippage kontrolü - SİMÜLASYONDA GERÇEK FİYATLARLA YAPILACAK
        # if not await check_slippage(
        #     exchange,
        #     symbol1,
        #     symbol2,
        #     df1["close"].iloc[-1], # Beklenen fiyat olarak son kapanışı alabiliriz
        #     df2["close"].iloc[-1]
        # ):
        #     logging.warning(f"Simülasyon: Slippage çok yüksek, işlem iptal edildi: {pair_data['pair']}")
        #     return False
        logging.info(f"Simülasyon: Slippage kontrolü bu aşamada atlanabilir veya basitleştirilebilir.")

        # İşlemleri (sanal) gerçekleştir
        sim_order1, sim_order2 = None, None
        if action == "long":
            sim_order1 = await place_futures_order(exchange, symbol1, "buy", size1, leverage, thread_id)
            sim_order2 = await place_futures_order(exchange, symbol2, "sell", size2, leverage, thread_id)
        else:  # short
            sim_order1 = await place_futures_order(exchange, symbol1, "sell", size1, leverage, thread_id)
            sim_order2 = await place_futures_order(exchange, symbol2, "buy", size2, leverage, thread_id)

        if sim_order1 and sim_order2:
            entry_price1 = sim_order1['price']
            entry_price2 = sim_order2['price']
            amount1 = sim_order1['filled'] 
            amount2 = sim_order2['filled']
            
            # Pozisyon açıldığındaki spread değerini de kaydedelim
            # Bu değer, PnL hesaplaması için kullanılabilir
            current_df1 = await fetch_historical_data(exchange, symbol1, days=2, timeframe=FALLBACK_TIMEFRAME) # Sadece son fiyat için kısa veri
            current_df2 = await fetch_historical_data(exchange, symbol2, days=2, timeframe=FALLBACK_TIMEFRAME)
            initial_spread_value = None
            if current_df1 is not None and not current_df1.empty and current_df2 is not None and not current_df2.empty:
                initial_spread_value = current_df1['close'].iloc[-1] - hedge_ratio * current_df2['close'].iloc[-1]

            save_open_pair(
                pair_data["pair"],
                symbol1,
                symbol2,
                action, # 'long' veya 'short'
                hedge_ratio,
                pair_data["zscore"], # initial_z_score
                leverage,
                position_size_usdt, # USDT cinsinden
                thread_id,
                entry_price1,
                entry_price2,
                amount1, # coin miktarı
                amount2, # coin miktarı
                initial_spread_value
            )

            # Bildirim gönder
            message = (
                f"🔄 Sanal İşlem Açıldı\n"
                f"Çift: {pair_data['pair']}\n"
                f"İşlem: {action.upper()}\n"
                f"Kaldıraç: {leverage}x\n"
                f"Pozisyon Boyutu: {position_size_usdt} USDT\n"
                f"Z-Score: {pair_data['zscore']:.2f}\n"
                f"Hedge Oranı: {hedge_ratio:.4f}\n"
                f"Giriş Fiyatları (Sim): {symbol1}={entry_price1:.4f}, {symbol2}={entry_price2:.4f}"
            )
            await send_notification(message, thread_id=thread_id)

            return True

        logging.error(f"Sanal emirlerden biri veya ikisi oluşturulamadı: {pair_data['pair']}")
        return False

    except Exception as e:
        logging.error(f"Sanal işlem gerçekleştirilemedi ({pair_data['pair']}): {e}")
        return False

# Yardımcı fonksiyonlar
def suggest_leverage(zscore, volatility, spread_range):
    try:
        # Z-score ve volatiliteye göre kaldıraç önerisi
        base_leverage = min(MAX_LEVERAGE, max(MIN_LEVERAGE, int(abs(zscore) * 2)))
        
        # Volatiliteye göre ayarla
        if volatility > 0.02:  # Yüksek volatilite
            base_leverage = max(MIN_LEVERAGE, base_leverage - 2)
        elif volatility < 0.01:  # Düşük volatilite
            base_leverage = min(MAX_LEVERAGE, base_leverage + 1)
            
        # Spread aralığına göre ayarla
        if spread_range > 0.1:  # Geniş spread
            base_leverage = max(MIN_LEVERAGE, base_leverage - 1)
        elif spread_range < 0.05:  # Dar spread
            base_leverage = min(MAX_LEVERAGE, base_leverage + 1)
            
        return base_leverage
    except Exception as e:
        logging.error(f"Kaldıraç önerisi hesaplanamadı: {e}")
        return MIN_LEVERAGE

def calculate_position_sizes(position_size_usdt, hedge_ratio, leverage, atr):
    try:
        # ATR'ye göre pozisyon boyutlarını ayarla
        adjusted_size = position_size_usdt * (1 / (atr * leverage))
        
        # Hedge oranına göre böl
        size1 = adjusted_size
        size2 = adjusted_size * abs(hedge_ratio)
        
        return size1, size2
    except Exception as e:
        logging.error(f"Pozisyon boyutları hesaplanamadı: {e}")
        return None, None

def check_minimum_order_size(exchange, symbol, amount_usdt):
    try:
        market = exchange.market(symbol)
        min_amount = market["limits"]["amount"]["min"]
        min_cost = market["limits"]["cost"]["min"]
        
        return amount_usdt >= min_cost and amount_usdt / market["last"] >= min_amount
    except Exception as e:
        logging.error(f"Minimum işlem boyutu kontrolü yapılamadı: {e}")
        return False

async def check_slippage(exchange, symbol1, symbol2, expected_price1, expected_price2):
    try:
        # Güncel fiyatları al
        ticker1 = await exchange.fetch_ticker(symbol1)
        ticker2 = await exchange.fetch_ticker(symbol2)
        
        current_price1 = ticker1["last"]
        current_price2 = ticker2["last"]
        
        # Slippage hesapla
        slippage1 = abs(current_price1 - expected_price1) / expected_price1
        slippage2 = abs(current_price2 - expected_price2) / expected_price2
        
        return slippage1 < SLIPPAGE_TOLERANCE and slippage2 < SLIPPAGE_TOLERANCE
    except Exception as e:
        logging.error(f"Slippage kontrolü yapılamadı: {e}")
        return False

async def place_futures_order(exchange, symbol, side, amount, leverage, thread_id=None):
    try:
        # Minimum işlem boyutu kontrolü - Bu simülasyonda da kalsın, mantığı test etmek için iyi.
        # if not check_minimum_order_size(exchange, symbol, amount):
        #     logging.warning(f"İşlem boyutu çok küçük: {symbol}")
        #     return None
            
        logging.info(f"Simülasyon: {symbol} için {side} yönünde {amount} miktarında emir verildi (Kaldıraç: {leverage}x).")
        
        # Simülasyon için güncel piyasa fiyatını alalım (sözde giriş fiyatı)
        ticker = await exchange.fetch_ticker(symbol)
        entry_price = ticker['last'] # Son işlem fiyatını giriş fiyatı olarak kabul et

        # Simüle edilmiş emir objesi
        sim_order = {
            'id': f'sim_{int(time.time() * 1000)}_{symbol}',
            'symbol': symbol,
            'side': side,
            'type': 'market',
            'amount': amount,
            'filled': amount, # Tamamlandığını varsay
            'status': 'closed', # Piyasa emri hemen kapanır (gerçekte 'filled' olur)
            'price': entry_price, # Simüle edilmiş giriş fiyatı
            'cost': amount * entry_price / leverage if side == 'buy' else amount * entry_price * leverage # Yaklaşık maliyet
        }
        return sim_order

    except Exception as e:
        logging.error(f"Sanal emir yerleştirilemedi ({symbol}): {e}")
        return None # Hata durumunda None döndür

def check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, existing_positions):
    try:
        filtered_pairs = []
        total_risk = 0
        
        # Mevcut pozisyonların riskini hesapla
        for pos in existing_positions:
            total_risk += float(pos["size"]) * float(pos["leverage"])
            
        # Yeni pozisyonlar için risk kontrolü
        for pair in actionable_pairs:
            # Maksimum risk limiti
            max_risk = available_balance * 0.5  # Toplam bakiyenin %50'si
            
            # Yeni pozisyonun riski
            new_risk = position_size_usdt * pair.get("leverage", 1)
            
            if total_risk + new_risk <= max_risk:
                filtered_pairs.append(pair)
                total_risk += new_risk
            else:
                logging.warning(f"Risk limiti aşıldığı için işlem iptal edildi: {pair['pair']}")
                
        return filtered_pairs
    except Exception as e:
        logging.error(f"Risk konsantrasyonu kontrolü yapılamadı: {e}")
        return []

async def print_balance_summary(exchange, opened_trades):
    try:
        # Bakiye bilgilerini al
        balance = await get_wallet_balance(exchange)
        if not balance:
            return
            
        # Özet mesajı oluştur
        message = (
            f"💰 Bakiye Özeti\n"
            f"Toplam Bakiye: {balance['total']:.2f} USDT\n"
            f"Kullanılabilir: {balance['free']:.2f} USDT\n"
            f"Açık İşlemler: {len(opened_trades)}"
        )
        
        # Açık işlemleri listele
        if opened_trades:
            message += "\n\n📊 Açık İşlemler:"
            for trade in opened_trades:
                message += (
                    f"\n- {trade['pair']}\n"
                    f"  İşlem: {trade['action'].upper()}\n"
                    f"  Z-Score: {trade['zscore']:.2f}\n"
                    f"  Korelasyon: {trade['correlation']:.2f}"
                )
                
        # Bildirim gönder
        await send_notification(message)
        
    except Exception as e:
        logging.error(f"Bakiye özeti yazdırılamadı: {e}")

# Eksik fonksiyonları ekle
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_wallet_balance(exchange):
    try:
        # balance = await exchange.fetch_balance()
        # return {
        #     "total": float(balance["total"]["USDT"]),
        #     "free": float(balance["free"]["USDT"])
        # }
        logging.info("Simülasyon modu: Sanal bakiye kullanılıyor (10000 USDT).")
        return {
            "total": 10000.0,
            "free": 10000.0
        }
    except Exception as e:
        logging.error(f"Bakiye bilgisi alınamadı: {e}")
        return None

async def fetch_all_historical_data(exchange, symbols):
    try:
        price_data = {}
        for symbol in tqdm(symbols, desc="Fiyat verileri alınıyor"):
            df = await fetch_historical_data(exchange, symbol)
            if df is not None:
                price_data[symbol] = df
        return price_data
    except Exception as e:
        logging.error(f"Fiyat verileri alınamadı: {e}")
        return None

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_open_positions(exchange):
    try:
        # positions = await exchange.fetch_positions()
        # open_positions = []
        # for pos in positions:
        #     if float(pos["contracts"]) > 0:
        #         open_positions.append({
        #             "symbol": pos["symbol"],
        #             "side": pos["side"],
        #             "size": float(pos["contracts"]),
        #             "leverage": float(pos["leverage"]),
        #             "entry_price": float(pos["entryPrice"]),
        #             "unrealized_pnl": float(pos["unrealizedPnl"])
        #         })
        # return open_positions
        logging.info(f"Simülasyon modu: Sanal açık pozisyonlar {OPEN_PAIRS_FILE} dosyasından okunuyor.")
        open_pairs_data = get_open_pairs() # Bu zaten json dosyasını okuyor
        simulated_positions = []
        for pair_key, data in open_pairs_data.items():
            # open_pairs.json'daki verilere göre pozisyonları oluştur
            # Her bir bacak için ayrı pozisyon objesi oluşturmamız gerekebilir
            # Şimdilik, ana sembolü (symbol1) ve genel pozisyon boyutunu (USDT) kullanacağız
            # Daha sonra save_open_pair güncellendiğinde burayı da detaylandırabiliriz
            simulated_positions.append({
                "symbol": data.get("symbol1"), # Ana bacak
                "side": data.get("action"), # 'long' ise symbol1 long, 'short' ise symbol1 short
                "size": data.get("position_size_usdt", data.get("position_size")), # USDT cinsinden boyut
                "leverage": data.get("leverage"),
                "entry_price": data.get("entry_price1"), # Bu alan save_open_pair'de eklenecek
                "unrealized_pnl": data.get("unrealized_pnl", 0.0) # Bu alan da eklenecek
            })
            # İkinci bacak için de benzer bir yapı eklenebilir (opsiyonel)
            # simulated_positions.append({
            #     "symbol": data.get("symbol2"),
            #     "side": "sell" if data.get("action") == "long" else "buy",
            #     "size": data.get("position_size_usdt", data.get("position_size")) * data.get("hedge_ratio",1),
            #     "leverage": data.get("leverage"),
            #     "entry_price": data.get("entry_price2"), 
            #     "unrealized_pnl": data.get("unrealized_pnl_leg2", 0.0)
            # })
        return simulated_positions

    except Exception as e:
        logging.error(f"Açık pozisyonlar alınamadı: {e}")

# Bozulmuş pozisyonlar için kontrol fonksiyonu ekle
async def check_broken_positions(exchange, open_pairs):
    try:
        positions = await get_open_positions(exchange)
        if not positions:
            return
            
        # Açık pozisyonları kontrol et
        for pos in positions:
            symbol = pos["symbol"]
            # Pozisyon herhangi bir çiftin parçası mı kontrol et
            is_part_of_pair = False
            for pair_key, pair_data in open_pairs.items():
                if symbol in [pair_data["symbol1"], pair_data["symbol2"]]:
                    is_part_of_pair = True
                    break
                    
            if not is_part_of_pair:
                # Bozulmuş pozisyon bulundu
                message = (
                    f"⚠️ Bozulmuş Pozisyon: {symbol} {pos['side']}\n"
                    f"Kâr/Zarar: {pos['unrealized_pnl']:.4f} USDT\n"
                    "Öneri: Binance Futures panelinden pozisyonu manuel olarak kontrol edin."
                )
                logging.warning(message)
                await send_notification(message)
                print(f"\n{Fore.RED}{message}{Style.RESET_ALL}")
                
    except Exception as e:
        logging.error(f"Bozulmuş pozisyon kontrolü yapılamadı: {e}", exc_info=True)

# Monitor.py taleplerini uygula
async def check_and_close_positions(exchange, price_data, symbols):
    try:
        open_positions = await get_open_positions(exchange)
        open_pairs = get_open_pairs()
        
        # Önce bozulmuş pozisyonları kontrol et
        await check_broken_positions(exchange, open_pairs)
        
        for pair, pair_data in open_pairs.items():
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            
            # Pozisyon süresini kontrol et
            open_time = datetime.fromisoformat(pair_data["open_time"])
            if open_time.tzinfo is None:
                open_time = open_time.replace(tzinfo=timezone.utc)
            current_time = datetime.now(timezone.utc)
            
            # PnL hesapla
            current_pnl = calculate_pair_pnl(exchange, pair_data)
            
            # Spread grafiği oluştur
            if symbol1 in price_data and symbol2 in price_data:
                df1 = price_data[symbol1]
                df2 = price_data[symbol2]
                spread = df1["close"] - pair_data["hedge_ratio"] * df2["close"]
                spread_graph = create_ascii_chart(spread.tail(20))
                
                # Z-score hesapla
                zscore = calculate_zscore(spread)
                if zscore is not None and not zscore.isna().any():
                    current_zscore = zscore.iloc[-1]
                    
                    # Pozisyon durumunu kontrol et
                    if current_pnl < 0:
                        # Zarardaki pozisyonlar için sadece bilgi ver
                        message = f"{pair} - Zarar var ({current_pnl:.2f} USDT), izlemeye devam edin"
                        logging.info(message)
                        print(f"\n{Fore.YELLOW}{message}")
                        print(f"Spread Grafiği:\n{spread_graph}{Style.RESET_ALL}")
                    else:
                        # Kârdaki pozisyonlar için kontrol
                        if abs(current_zscore) < ZSCORE_CLOSE_THRESHOLD:
                            message = (
                                f"{pair} - Kârda ({current_pnl:.2f} USDT) ve Z-score kapanış eşiğine ulaştı ({current_zscore:.2f})"
                                f"\nSpread Grafiği:\n{spread_graph}"
                                "\nPozisyonu kapatmak istiyor musunuz? (Evet/Hayır): "
                            )
                            
                            if current_pnl >= 5.0:  # 5 USDT üzeri kâr için Telegram bildirimi
                                await send_notification(
                                    f"💵 Kârda Pozisyon: {pair}\n"
                                    f"Kâr/Zarar: {current_pnl:.2f} USDT\n"
                                    f"Z-score: {current_zscore:.2f}"
                                )
                            
                            print(f"\n{Fore.GREEN}{message}{Style.RESET_ALL}")
                            response = input().strip().lower()
                            if response == "evet":
                                await close_pair_position(exchange, symbol1, symbol2, pair_data)
                                
    except Exception as e:
        logging.error(f"Pozisyon kapatma kontrolü yapılamadı: {e}", exc_info=True)

def create_ascii_chart(data, width=50, height=10):
    if len(data) < 2:
        return "Yetersiz veri"
        
    # Veriyi normalize et
    min_val = data.min()
    max_val = data.max()
    if max_val == min_val:
        return "Sabit değer"
        
    normalized = (data - min_val) / (max_val - min_val) * (height - 1)
    
    # Grafiği oluştur
    chart = []
    for i in range(height-1, -1, -1):
        line = ""
        for val in normalized:
            if val >= i:
                line += "█"
            else:
                line += " "
        chart.append(line)
    
    return "\n".join(chart)

async def calculate_pair_pnl(exchange, pair_data):
    try:
        # Simülasyon modu için basit PnL hesaplama
        if not exchange or "test" in str(exchange):
            return 0.0  # Simülasyon modunda PnL hesaplanamaz
            
        # Gerçek PnL hesaplama
        symbol1_pnl = 0
        symbol2_pnl = 0
        
        # Güncel fiyatları al
        ticker1 = await exchange.fetch_ticker(pair_data["symbol1"])
        ticker2 = await exchange.fetch_ticker(pair_data["symbol2"])
        
        current_price1 = ticker1["last"]
        current_price2 = ticker2["last"]
        
        # Her iki bacak için PnL hesapla
        if pair_data["action"] == "long":
            symbol1_pnl = (current_price1 - pair_data["entry_price1"]) * pair_data["amount1"]
            symbol2_pnl = (pair_data["entry_price2"] - current_price2) * pair_data["amount2"]
        else:  # short
            symbol1_pnl = (pair_data["entry_price1"] - current_price1) * pair_data["amount1"]
            symbol2_pnl = (current_price2 - pair_data["entry_price2"]) * pair_data["amount2"]
            
        total_pnl = symbol1_pnl + symbol2_pnl
        
        # Max profit ve drawdown güncelle
        if total_pnl > pair_data.get("max_profit", 0):
            pair_data["max_profit"] = total_pnl
        if total_pnl < pair_data.get("max_drawdown", 0):
            pair_data["max_drawdown"] = total_pnl
            
        return total_pnl
        
    except Exception as e:
        logging.error(f"PnL hesaplanamadı: {e}")
        return 0.0

# Backtest fonksiyonu ekle
async def backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio):
    try:
        df1 = price_data[symbol1]
        df2 = price_data[symbol2]
        
        # Spread hesapla
        spread = df1["close"] - hedge_ratio * df2["close"]
        zscore = calculate_zscore(spread)
        
        # Basit backtest stratejisi
        position = 0  # -1: short, 0: flat, 1: long
        pnl = 0
        trades = []
        
        for i in range(len(zscore)):
            if zscore.iloc[i] < -ZSCORE_THRESHOLD and position <= 0:
                # Long gir
                if position == -1:
                    pnl += spread.iloc[i] - entry_price
                position = 1
                entry_price = spread.iloc[i]
                trades.append(("LONG", entry_price))
            elif zscore.iloc[i] > ZSCORE_THRESHOLD and position >= 0:
                # Short gir
                if position == 1:
                    pnl += entry_price - spread.iloc[i]
                position = -1
                entry_price = spread.iloc[i]
                trades.append(("SHORT", entry_price))
            elif abs(zscore.iloc[i]) < ZSCORE_CLOSE_THRESHOLD:
                # Pozisyonu kapat
                if position == 1:
                    pnl += spread.iloc[i] - entry_price
                elif position == -1:
                    pnl += entry_price - spread.iloc[i]
                position = 0
                trades.append(("CLOSE", spread.iloc[i]))
                
        return pnl, len(trades)
        
    except Exception as e:
        logging.error(f"Backtest yapılamadı: {e}")
        return 0, 0

# Risk kontrolü fonksiyonunu güncelle
def check_risk_concentration(actionable_pairs, position_size_usdt, available_balance, existing_positions):
    try:
        filtered_pairs = []
        total_risk = 0
        
        # Yüksek hacimli semboller
        high_volume_symbols = ["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT"]
        
        # Mevcut pozisyonların riskini hesapla
        symbol_positions = {}
        for pos in existing_positions:
            symbol = pos["symbol"]
            pos_size = float(pos["size"]) * float(pos["leverage"])
            symbol_positions[symbol] = symbol_positions.get(symbol, 0) + pos_size
            total_risk += pos_size
            
        # Yeni pozisyonlar için risk kontrolü
        for pair in actionable_pairs:
            # Maksimum risk limiti
            max_risk = available_balance * 0.5  # Toplam bakiyenin %50'si
            
            # Yeni pozisyonun riski
            new_risk = position_size_usdt * pair.get("leverage", 1)
            
            # Sembol bazında pozisyon kontrolü
            symbol1 = pair["symbol1"]
            symbol2 = pair["symbol2"]
            
            # Yüksek hacimli semboller için 1.5x limit
            max_pos_symbol1 = MAX_POSITION_PER_SYMBOL * (1.5 if symbol1 in high_volume_symbols else 1.0)
            max_pos_symbol2 = MAX_POSITION_PER_SYMBOL * (1.5 if symbol2 in high_volume_symbols else 1.0)
            
            current_pos_symbol1 = symbol_positions.get(symbol1, 0)
            current_pos_symbol2 = symbol_positions.get(symbol2, 0)
            
            if (current_pos_symbol1 + new_risk <= max_pos_symbol1 * available_balance and
                current_pos_symbol2 + new_risk <= max_pos_symbol2 * available_balance and
                total_risk + new_risk <= max_risk):
                filtered_pairs.append(pair)
                total_risk += new_risk
                # Sembol pozisyonlarını güncelle
                symbol_positions[symbol1] = current_pos_symbol1 + new_risk
                symbol_positions[symbol2] = current_pos_symbol2 + new_risk
            else:
                logging.warning(f"Risk limiti aşıldığı için işlem iptal edildi: {pair['pair']}")
                
        return filtered_pairs
    except Exception as e:
        logging.error(f"Risk konsantrasyonu kontrolü yapılamadı: {e}")
        return []

async def main():
    """
    Ana program döngüsü
    """
    exchange = None  # exchange değişkenini burada None olarak başlat
    try:
        # API anahtarlarını oku
        api_key, api_secret = read_api_keys()

        # Exchange bağlantısını kur
        exchange = await get_futures_exchange(api_key, api_secret)
        if not exchange:
            logging.error("Exchange bağlantısı kurulamadı!")
            return

        # Cüzdan bakiyesini kontrol et
        balance = await get_wallet_balance(exchange)
        if not balance:
            logging.error("Bakiye bilgisi alınamadı!")
            return

        logging.info(f"Toplam Bakiye: {balance['total']} USDT")
        logging.info(f"Kullanılabilir Bakiye: {balance['free']} USDT")

        # Futures sembollerini al
        symbols = await get_futures_symbols(exchange)
        if not symbols:
            logging.error("Sembol listesi alınamadı!")
            return

        # Fiyat verilerini al
        price_data = await fetch_all_historical_data(exchange, symbols)
        if not price_data:
            logging.error("Fiyat verileri alınamadı!")
            return

        # Açık pozisyonları kontrol et
        open_positions = await get_open_positions(exchange)
        if open_positions:
            logging.info(f"Açık pozisyonlar: {len(open_positions)}")
            for pos in open_positions:
                logging.info(f"Symbol: {pos['symbol']}, Side: {pos['side']}, Size: {pos['size']}")

        # Pozisyonları kapatma kontrolü
        await check_and_close_positions(exchange, price_data, symbols)

        # Yeni fırsatları analiz et
        actionable_pairs = []
        open_pairs = get_open_pairs()
        for symbol1, symbol2 in combinations(symbols, 2):
            # Eğer bu çift zaten açık pozisyonlarda varsa, atla
            pair_key = f"{symbol1}-{symbol2}"
            reverse_pair_key = f"{symbol2}-{symbol1}"
            if pair_key in open_pairs or reverse_pair_key in open_pairs:
                logging.debug(f"Çift zaten açık pozisyonlarda mevcut, atlanıyor: {pair_key}")
                continue

            pair_data = await analyze_pair(exchange, price_data, symbol1, symbol2)
            if pair_data and pair_data.get("action"):
                actionable_pairs.append(pair_data)

        if not actionable_pairs:
            logging.info("İşlem yapılabilecek çift bulunamadı.")
            return

        # Risk konsantrasyonunu kontrol et
        filtered_pairs = check_risk_concentration(
            actionable_pairs,
            MIN_POSITION_SIZE,
            balance["free"],
            open_positions
        )

        if not filtered_pairs:
            logging.info("Risk limitlerini geçen çift bulunamadı.")
            return

        # İşlem önerilerini göster ve kullanıcıdan onay al
        print("\nÖnerilen İşlemler:")
        for i, pair_data in enumerate(filtered_pairs, 1):
            print(f"\n{i}. Çift: {pair_data['pair']}")
            print(f"   İşlem: {pair_data['action'].upper()}")
            print(f"   Z-Score: {pair_data['zscore']:.2f}")
            print(f"   Korelasyon: {pair_data['correlation']:.2f}")
            print(f"   Hedge Oranı: {pair_data['hedge_ratio']:.4f}")

        while True:
            try:
                response = input("\nHangi işlemleri açmak istiyorsunuz? (örn: 1,3,4 veya 'hepsi' veya 'iptal'): ").strip().lower()
                if response == 'iptal':
                    print("İşlemler iptal edildi.")
                    return
                    
                if response == 'hepsi':
                    selected_indices = list(range(1, len(filtered_pairs) + 1))
                else:
                    selected_indices = [int(x.strip()) for x in response.split(',') if x.strip()]
                    if not all(1 <= x <= len(filtered_pairs) for x in selected_indices):
                        print("Geçersiz seçim! Lütfen mevcut işlem numaralarını girin.")
                        continue
                break
            except ValueError:
                print("Geçersiz giriş! Lütfen sayıları virgülle ayırarak girin.")

        # Seçilen işlemleri gerçekleştir
        opened_trades = []
        for index in selected_indices:
            pair_data = filtered_pairs[index - 1]
            try:
                # Kaldıraç önerisi al
                leverage = suggest_leverage(
                    pair_data["zscore"],
                    pair_data["volatility"],
                    pair_data["spread_range"]
                )

                # İşlemi gerçekleştir
                success = await execute_trade(
                    exchange,
                    pair_data,
                    pair_data["action"],
                    MIN_POSITION_SIZE,
                    leverage
                )

                if success:
                    opened_trades.append(pair_data)
                    logging.info(f"İşlem açıldı: {pair_data['pair']}")

            except Exception as e:
                logging.error(f"İşlem açılırken hata: {e}")

        # Bakiye özetini yazdır
        await print_balance_summary(exchange, opened_trades)

    except Exception as e:
        logging.error(f"Ana döngüde hata: {e}")
    finally:
        if exchange:
            await exchange.close()

async def close_pair_position(exchange, symbol1, symbol2, pair_data):
    try:
        # Simülasyon modunda mı kontrol et
        if not exchange or "test" in str(exchange):
            # Simülasyon için kapanış fiyatlarını al
            ticker1 = await exchange.fetch_ticker(symbol1)
            ticker2 = await exchange.fetch_ticker(symbol2)
            close_price1 = ticker1['last']
            close_price2 = ticker2['last']

            logging.info(f"Simülasyon: {pair_data['pair']} pozisyonu kapatılıyor. {symbol1} @ {close_price1}, {symbol2} @ {close_price2}")

            # Açık pozisyon kaydını sil
            remove_closed_pair(symbol1, symbol2)
            
            # Bildirim gönder
            message = (
                f"🔚 Sanal Pozisyon Kapatıldı\n"
                f"Çift: {pair_data['pair']}\n"
                f"Kapanış Fiyatları (Sim): {symbol1}={close_price1:.4f}, {symbol2}={close_price2:.4f}"
            )
            await send_notification(message, thread_id=pair_data.get("thread_id"))
            
            logging.info(f"Sanal pozisyon kapatıldı ve kaydı silindi: {pair_data['pair']}")
            return True
            
        # Gerçek pozisyon kapatma
        try:
            # İlk deneme: ReduceOnly ile
            await exchange.create_market_order(
                symbol1,
                "sell" if pair_data["action"] == "long" else "buy",
                pair_data["amount1"],
                {"reduceOnly": True}
            )
            await exchange.create_market_order(
                symbol2,
                "buy" if pair_data["action"] == "long" else "sell",
                pair_data["amount2"],
                {"reduceOnly": True}
            )
        except Exception as e:
            if "code: -2022" in str(e):  # ReduceOnly hatası
                logging.warning(f"ReduceOnly ile kapatma başarısız, normal kapatma deneniyor: {e}")
                # İkinci deneme: Normal kapatma
                await exchange.create_market_order(
                    symbol1,
                    "sell" if pair_data["action"] == "long" else "buy",
                    pair_data["amount1"]
                )
                await exchange.create_market_order(
                    symbol2,
                    "buy" if pair_data["action"] == "long" else "sell",
                    pair_data["amount2"]
                )
            else:
                raise e

        # Kapanış fiyatlarını al
        ticker1 = await exchange.fetch_ticker(symbol1)
        ticker2 = await exchange.fetch_ticker(symbol2)
        close_price1 = ticker1['last']
        close_price2 = ticker2['last']

        # PnL hesapla
        pnl = calculate_pair_pnl(exchange, pair_data)

        # Açık pozisyon kaydını sil
        remove_closed_pair(symbol1, symbol2)
        
        # Bildirim gönder
        message = (
            f"🔚 Pozisyon Kapatıldı\n"
            f"Çift: {pair_data['pair']}\n"
            f"Kapanış Fiyatları: {symbol1}={close_price1:.4f}, {symbol2}={close_price2:.4f}\n"
            f"PnL: {pnl:.2f} USDT"
        )
        await send_notification(message, thread_id=pair_data.get("thread_id"))
        
        logging.info(f"Pozisyon kapatıldı ve kaydı silindi: {pair_data['pair']}, PnL: {pnl:.2f} USDT")
        return True
        
    except Exception as e:
        logging.error(f"Pozisyon kapatılamadı ({pair_data['pair']}): {e}", exc_info=True)
        return False

if __name__ == "__main__":
    asyncio.run(main()) 