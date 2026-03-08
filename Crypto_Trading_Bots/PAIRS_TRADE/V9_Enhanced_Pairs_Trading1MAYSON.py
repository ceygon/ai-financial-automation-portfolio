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
from sklearn.ensemble import RandomForestClassifier
import seaborn as sns

# Windows için asyncio politikası
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Colorama ve uyarı ayarları
init()
warnings.filterwarnings("ignore")

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(
            "resultsabacus/pairs_trading_v9_enhanced.log", encoding="utf-8"
        ),
        logging.StreamHandler(),
    ],
)

# Klasör ve dosya tanımları
RESULTS_DIR = "resultsabacus"
CACHE_DIR = "cache"
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
CORRELATION_HISTORY_FILE = os.path.join(RESULTS_DIR, "correlation_history.json")
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

# Cache ayarları
CACHE_FILE = "price_data_cache.pkl"
CACHE_DURATION_HOURS = 4

# Profil tanımları
PROFILES = {
    "strict": {
        "MIN_CORRELATION": 0.65,
        "MAX_P_VALUE": 0.1,
        "ZSCORE_THRESHOLD": 1.8,
        "MIN_BACKTEST_PNL": 5.0,
        "HEDGE_STABILITY_THRESHOLD": 0.2,
        "CORRELATION_WINDOW": 60,
        "RECENT_CORR_THRESHOLD": 0.1,
    },
    "balanced": {
        "MIN_CORRELATION": 0.05,
        "MAX_P_VALUE": 0.8,
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": 0.0,
        "HEDGE_STABILITY_THRESHOLD": 2.0,
        "CORRELATION_WINDOW": 8,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
    "aggressive": {
        "MIN_CORRELATION": 0.3,
        "MAX_P_VALUE": 0.5,
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": 0.2,
        "HEDGE_STABILITY_THRESHOLD": 1.0,
        "CORRELATION_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
}
ACTIVE_PROFILE = "balanced"

# Profilden sabit değerleri çek
MIN_CORRELATION = PROFILES[ACTIVE_PROFILE]["MIN_CORRELATION"]
MAX_P_VALUE = PROFILES[ACTIVE_PROFILE]["MAX_P_VALUE"]
ZSCORE_THRESHOLD = PROFILES[ACTIVE_PROFILE]["ZSCORE_THRESHOLD"]
MIN_BACKTEST_PNL = PROFILES[ACTIVE_PROFILE]["MIN_BACKTEST_PNL"]
HEDGE_STABILITY_THRESHOLD = PROFILES[ACTIVE_PROFILE]["HEDGE_STABILITY_THRESHOLD"]
CORRELATION_WINDOW = PROFILES[ACTIVE_PROFILE]["CORRELATION_WINDOW"]
RECENT_CORR_THRESHOLD = PROFILES[ACTIVE_PROFILE]["RECENT_CORR_THRESHOLD"]

# Sabitler
TIMEFRAME = "1d"
FEE_RATE = 0.001
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_DATA_POINTS = 8
MAX_LEVERAGE = 10
MIN_LEVERAGE = 2
HEDGE_RATIO_MIN = 0.005
HEDGE_RATIO_MAX = 200.0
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
            # Zaman damgasını offset-aware (UTC) yap
            if cache_time.tzinfo is None:
                cache_time = cache_time.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)  # UTC zamanı kullan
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
    return os.path.join(CACHE_DIR, f"{symbol}_{timeframe}.pkl")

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

# API anahtarlarını oku
def read_api_keys(file_path="api_keys.txt"):
    try:
        print(f"API anahtar dosyası yolu: {file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            print(f"API anahtar dosyası içeriği: {lines}")
            api_key = None
            api_secret = None
            for line in lines:
                if line.startswith("API_KEY="):
                    api_key = line.split("=")[1].strip()
                elif line.startswith("API_SECRET="):
                    api_secret = line.split("=")[1].strip()
            if not api_key or not api_secret:
                raise ValueError("API anahtarları eksik veya hatalı.")
            return api_key, api_secret
    except FileNotFoundError:
        logging.error(f"API anahtar dosyası bulunamadı: {file_path}")
        print(f"HATA: API anahtar dosyası bulunamadı: {file_path}")
        return None, None
    except ValueError as e:
        logging.error(f"API anahtar dosyası formatı hatalı: {e}")
        print(f"HATA: API anahtar dosyası formatı hatalı. Doğru format:\nAPI_KEY=your_api_key\nAPI_SECRET=your_api_secret")
        return None, None
    except Exception as e:
        logging.error(f"API anahtarları okunamadı: {e}")
        print(f"HATA: API anahtarları okunamadı: {e}")
        return None, None

# Telegram bildirimi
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

# Spread grafiği görsel olarak oluşturma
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
            await bot.send_photo(chat_id=chat_id, photo=buf, message_thread_id=thread_id)
        else:
            await bot.send_photo(chat_id=chat_id, photo=buf)
        plt.close()
        buf.close()
        logging.info(f"{pair} için spread grafiği gönderildi.")
    except Exception as e:
        logging.error(f"Spread grafiği gönderilemedi: {e}")

# Telegram rapor gönderme
async def send_telegram_report():
    realized, unrealized = calculate_realized_unrealized_pnl()
    msg = f"Haftalık Rapor\n\n"
    msg += f"Realized PnL: {realized:.2f} USDT\n"
    msg += f"Unrealized PnL: {unrealized:.2f} USDT\n"
    try:
        with open('closed_trades.json', 'r') as f:
            trades = json.load(f)
            plot_path = plot_trade_summary(trades)
            await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=msg)
            with open(plot_path, 'rb') as img:
                await bot.send_photo(chat_id=TELEGRAM_CHAT_ID, photo=img)
    except Exception as e:
        logging.warning(f"Rapor gönderilemedi: {e}")

def plot_trade_summary(trades):
    outcomes = [1 if t['pnl'] > 0 else 0 for t in trades]
    labels = ['Kârlı' if o == 1 else 'Zararlı' for o in outcomes]
    plt.figure(figsize=(6,4))
    sns.countplot(x=labels)
    plt.title('Gerçekleşen Trade Performansı')
    plt.savefig('trade_summary.png')
    return 'trade_summary.png'

# Açık parite yönetimi
def save_open_pair(
    pair,
    symbol1,
    symbol2,
    action,
    hedge_ratio,
    z_score,
    leverage,
    position_size,
    thread_id=None,
):
    try:
        pairs = []
        if os.path.exists(OPEN_PAIRS_FILE):
            with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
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
            "max_drawdown": 0.0,
            "thread_id": thread_id,
            "open_time": datetime.now(timezone.utc).isoformat(),
        }
        pairs.append(pair_data)

        with open(OPEN_PAIRS_FILE, "w", encoding="utf-8") as f:
            json.dump(pairs, f, indent=2, ensure_ascii=False)
        logging.info(f"{pair} parite işlemi kaydedildi: {action}")
    except Exception as e:
        logging.error(f"Parite kaydedilemedi: {e}")

def remove_closed_pair(symbol1, symbol2):
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            return

        with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
            pairs = json.load(f)

        pairs = [
            p
            for p in pairs
            if not (
                (p["symbol1"] == symbol1 and p["symbol2"] == symbol2)
                or (p["symbol2"] == symbol1 and p["symbol1"] == symbol2)
            )
        ]

        with open(OPEN_PAIRS_FILE, "w", encoding="utf-8") as f:
            json.dump(pairs, f, indent=2, ensure_ascii=False)
        logging.info(f"{symbol1}-{symbol2} parite kaydı silindi.")
    except Exception as e:
        logging.error(f"Parite kaydı silinirken hata: {e}")

def get_open_pairs():
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            return []
        with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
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
        with open(OPEN_PAIRS_FILE, "w", encoding="utf-8") as f:
            json.dump(cleaned_pairs, f, indent=2, ensure_ascii=False)
        return cleaned_pairs
    except Exception as e:
        logging.error(f"Açık pariteler alınamadı: {e}")
        return []

# Spread grafiği (Terminal için)
def plot_spread_graph(spread, window=34):
    try:
        window = min(window, len(spread))
        spread = spread[-window:]
        min_spread = np.min(spread)
        max_spread = np.max(spread)
        current_spread = spread[-1]
        if max_spread == min_spread:
            return "Spread grafiği çizilemedi: Sabit spread değeri."

        normalized_spread = (spread - min_spread) / (max_spread - min_spread)
        current_normalized = (current_spread - min_spread) / (max_spread - min_spread)

        graph_length = 10
        graph = ["-"] * graph_length
        current_pos = min(int(current_normalized * graph_length), graph_length - 1)
        graph[current_pos] = "|"

        graph_str = f"Spread Grafiği (Son {window} Gün):\n"
        graph_str += f"[{' '.join(graph)}]  Mevcut: {current_spread:.4f}, Min: {min_spread:.4f}, Max: {max_spread:.4f}"
        return graph_str
    except Exception as e:
        logging.error(f"Spread grafiği çizilemedi: {e}")
        return "Spread grafiği çizilemedi."

# Binance Futures bağlantısı
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_exchange(api_key=None, api_secret=None):
    try:
        logging.info("Binance Futures bağlantısı kuruluyor...")
        exchange = ccxt.binance(
            {
                "apiKey": api_key,
                "secret": api_secret,
                "enableRateLimit": True,
                "options": {"defaultType": "future"},
            }
        )
        await exchange.load_markets()
        exchange.check_required_credentials()
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulamadı: {e}")
        print(f"HATA: Binance bağlantısı kurulamadı. Lütfen API anahtarlarını ve internet bağlantınızı kontrol edin.")
        raise

# En hacimli semboller
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_symbols(exchange, limit=50):
    try:
        markets = await exchange.load_markets()
        futures_markets = [
            market for market in markets.values()
            if market["type"] == "future" and market["active"] and market["quote"] == "USDT"
        ]
        volumes = []
        seen_symbols = set()  # Yinelenmiş sembolleri takip etmek için
        for market in futures_markets:
            try:
                ticker = await exchange.fetch_ticker(market["symbol"])
                symbol = market["base"]
                if symbol not in seen_symbols:
                    volumes.append({"symbol": symbol, "volume": ticker["quoteVolume"]})
                    seen_symbols.add(symbol)
            except Exception as e:
                logging.error(f"{market['base']} için hacim alınamadı: {e}")
                continue
        volumes.sort(key=lambda x: x["volume"], reverse=True)
        excluded_symbols = {"SUI", "WIF"}
        top_symbols = [
            v["symbol"] for v in volumes
            if v["volume"] > 5000000 and v["symbol"] not in excluded_symbols
        ][:limit]
        logging.info(f"En yüksek hacimli {limit} futures sembolü: {top_symbols}")
        print(f"Futures piyasasında işlem gören coin’ler: {', '.join(top_symbols)}")
        return top_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınırken hata: {e}")
        return []
        
# Tarihi veri çekme
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def fetch_historical_data(
    exchange, symbol, days=100, timeframe="1d", min_data_points=MIN_DATA_POINTS
):
    try:
        symbol = symbol.upper()
        if is_cache_fresh(symbol, timeframe):
            df = load_from_cache(symbol, timeframe)
            if df is not None and len(df) >= min_data_points:
                logging.info(f"{symbol} verisi önbellekten yüklendi.")
                if df.index.tz is None:
                    df.index = df.index.tz_localize("UTC")
                return df

        market_symbol = f"{symbol}/USDT:USDT"
        markets = await exchange.load_markets()
        if market_symbol not in markets:
            logging.warning(f"{symbol}/USDT piyasası mevcut değil.")
            return None

        since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp() * 1000)
        ohlcv = await exchange.fetch_ohlcv(
            market_symbol, timeframe, since=since, limit=2000
        )
        df = pd.DataFrame(
            ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"]
        )
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        if len(df) < min_data_points:
            logging.warning(
                f"{symbol} için yeterli veri yok ({len(df)}), 4h deneniyor."
            )
            if timeframe == "1d":
                return await fetch_historical_data(
                    exchange,
                    symbol,
                    days=days,
                    timeframe="4h",
                    min_data_points=min_data_points,
                )
            return None
        save_to_cache(symbol, timeframe, df)
        logging.info(
            f"{symbol}/USDT için {len(df)} veri noktası çekildi ve önbelleğe kaydedildi."
        )
        return df
    except Exception as e:
        logging.error(f"{symbol} için veri çekilemedi: {e}")
        return None
        
async def analyze_pairs_batch(exchange, price_data, pairs_batch, model=None):
    tasks = [analyze_pair(exchange, price_data, s1, s2) for s1, s2 in pairs_batch]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    actionable_pairs = []
    for r in results:
        if r and model:
            success_prob = predict_trade_success(model, r)
            r['success_prob'] = success_prob
            if success_prob > 0.7:  # Örneğin, %70 başarı olasılığı eşiği
                actionable_pairs.append(r)
    return actionable_pairs

async def fetch_all_historical_data(exchange, symbols, days=100):
    """Tüm semboller için tarihi fiyat verilerini çeker ve önbelleğe kaydeder."""
    cached_data = await load_cached_data()
    now = datetime.now(timezone.utc)
    start_time = now - timedelta(days=days)
    
    if cached_data is not None:
        logging.info("Cache'den veri yükleniyor...")
        last_timestamp = cached_data.index[-1].to_pydatetime()
        if last_timestamp.tzinfo is None:
            last_timestamp = last_timestamp.replace(tzinfo=timezone.utc)
        if (now - last_timestamp).total_seconds() / 3600 < CACHE_DURATION_HOURS:
            logging.info("Önbellek verisi güncel, doğrudan kullanılıyor.")
            return cached_data
        start_time = max(start_time, last_timestamp)

    interval = "1d"
    new_data = []
    unique_symbols = list(dict.fromkeys(symbols))  # Yinelenmiş sembolleri kaldır
    for symbol in tqdm(unique_symbols, desc="Yeni veriler çekiliyor"):
        try:
            since = int(start_time.timestamp() * 1000)
            all_klines = []
            while since < int(now.timestamp() * 1000):
                klines = await exchange.fetch_ohlcv(
                    symbol=symbol + "/USDT:USDT",
                    timeframe=interval,
                    since=since,
                    limit=1000
                )
                if not klines:
                    break
                all_klines.extend(klines)
                since = int(klines[-1][0]) + 1  # Son timestamp'in bir sonrası
                await asyncio.sleep(0.1)  # API rate limit için bekleme
            if not all_klines:
                logging.warning(f"{symbol} için veri çekilemedi.")
                continue
            df = pd.DataFrame(
                all_klines,
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
            df.set_index("timestamp", inplace=True)
            df = df[["close"]].rename(columns={"close": symbol})
            if len(df) < MIN_DATA_POINTS:
                logging.warning(f"{symbol} için yetersiz veri: {len(df)} satır, gereken: {MIN_DATA_POINTS}")
                continue
            new_data.append(df)
            logging.info(f"{symbol} için veri çekildi: {len(df)} satır")
        except Exception as e:
            logging.error(f"{symbol} için veri çekilirken hata: {e}")
            continue

    if not new_data:
        logging.warning("Hiçbir yeni veri çekilemedi, önbellek verisi döndürülüyor.")
        return cached_data if not cached_data.empty else pd.DataFrame()

    try:
        new_df = pd.concat(new_data, axis=1)
        logging.info(f"Yeni veri boyutu: {new_df.shape}, Sütunlar: {new_df.columns.tolist()}")
        if not cached_data.empty:
            logging.info(f"Önbellek veri boyutu: {cached_data.shape}, Sütunlar: {cached_data.columns.tolist()}")
            cached_data = pd.concat([cached_data, new_df]).sort_index()
            cached_data = cached_data[~cached_data.index.duplicated(keep="last")]
            logging.info(f"Birleştirilmiş veri boyutu: {cached_data.shape}")
        else:
            cached_data = new_df
        # Yetersiz veri olan sütunları filtrele
        valid_columns = [
            col for col in cached_data.columns
            if cached_data[col].dropna().shape[0] >= MIN_DATA_POINTS
        ]
        if len(valid_columns) < len(cached_data.columns):
            logging.info(f"Yetersiz veri olan semboller filtrelendi: {set(cached_data.columns) - set(valid_columns)}")
            cached_data = cached_data[valid_columns]
        await save_cached_data(cached_data)
    except Exception as e:
        logging.error(f"Veri birleştirme hatası: {e}")
        return cached_data if not cached_data.empty else pd.DataFrame()

    return cached_data    
# Z-score hesaplama
def calculate_zscore(spread, window=34):
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    std = std.where(std > 1e-8, 1e-8)
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

# Z-score volatilitesi
def calculate_zscore_volatility(zscore, window=34):
    zscore_series = pd.Series(zscore)
    volatility = zscore_series.rolling(window=window).std()
    return volatility.fillna(0).values[-1]

# ATR hesaplama
def calculate_atr(high, low, close, period=14):
    try:
        if high is None or low is None or close is None or len(high) < period:
            logging.warning(f"ATR hesaplaması için yeterli veri yok, varsayılan değer dönüyor.")
            return pd.Series(np.nanmean(high - low) if high is not None and low is not None else 0.01, index=high.index if high is not None else [])
        tr = pd.DataFrame(index=high.index)
        tr["h_l"] = high - low
        tr["h_pc"] = abs(high - close.shift())
        tr["l_pc"] = abs(low - close.shift())
        tr = tr[["h_l", "h_pc", "l_pc"]].max(axis=1)
        return tr.rolling(window=period).mean()
    except Exception as e:
        logging.error(f"ATR hesaplanırken hata: {e}")
        return pd.Series(np.nanmean(high - low) if high is not None and low is not None else 0.01, index=high.index if high is not None else [])

# Hedge oranı stabilite kontrolü
def is_hedge_ratio_stable(zscore, threshold=HEDGE_STABILITY_THRESHOLD):
    zscore_vol = calculate_zscore_volatility(zscore)
    return zscore_vol < threshold

# Hedge oranı kontrolü (daha dar aralık)
def is_valid_hedge_ratio(hedge_ratio):
    return 0.1 <= abs(hedge_ratio) <= 10

# GARCH volatilite hesaplama
def calculate_garch_volatility(returns):
    try:
        am = arch_model(returns * 100, vol="Garch", p=1, q=1)
        res = am.fit(disp="off")
        forecast = res.forecast(horizon=1)
        vol = np.sqrt(forecast.variance.values[-1, :][0]) / 100
        return vol
    except Exception as e:
        logging.warning(f"GARCH volatilite hesaplanamadı: {e}")
        return np.std(returns)

# Son 10 gün korelasyon kontrolü
def check_recent_correlation(
    S1, S2, overall_corr, recent_days=10, threshold=RECENT_CORR_THRESHOLD
):
    recent_S1 = S1[-recent_days:]
    recent_S2 = S2[-recent_days:]
    if len(recent_S1) < recent_days or len(recent_S2) < recent_days:
        logging.warning(f"Yeterli veri yok: {len(recent_S1)}/{recent_days} gün")
        return True
    recent_corr = np.corrcoef(recent_S1, recent_S2)[0, 1]
    if np.isnan(recent_corr):
        logging.warning(f"Son 10 gün korelasyonu NaN, varsayılan olarak geçiliyor.")
        return True
    logging.info(
        f"Son 10 gün korelasyonu: {recent_corr:.4f}, Genel korelasyon: {overall_corr:.4f}, Eşik: {overall_corr * threshold:.4f}"
    )
    return abs(recent_corr) >= overall_corr * threshold

# Mean reversion hızı hesaplama
def calculate_mean_reversion_speed(zscore, window=34):
    try:
        zscore_series = pd.Series(zscore)
        above_threshold = zscore_series[abs(zscore_series) > ZSCORE_THRESHOLD]
        reversion_times = []
        for idx in above_threshold.index:
            future_zscores = zscore_series[idx: idx + window]
            reversion_idx = future_zscores[
                abs(future_zscores) < ZSCORE_CLOSE_THRESHOLD
            ].index
            if not reversion_idx.empty:
                time_diff = (reversion_idx[0] - idx)  # Zaten sayısal index, Timedelta değil
                reversion_times.append(time_diff)
        return np.mean(reversion_times) if reversion_times else float("inf")
    except Exception as e:
        logging.error(f"Mean reversion hızı hesaplanırken hata: {e}")
        return float("inf")
        
# Korelasyon geçmişi takibi
def update_correlation_history(symbol1, symbol2, correlation):
    try:
        history = {}
        if os.path.exists(CORRELATION_HISTORY_FILE):
            with open(CORRELATION_HISTORY_FILE, "r", encoding="utf-8") as f:
                history = json.load(f)

        pair = f"{symbol1}-{symbol2}"
        if pair not in history:
            history[pair] = []
        history[pair].append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "correlation": correlation,
            }
        )

        with open(CORRELATION_HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logging.error(f"Korelasyon geçmişi güncellenemedi: {e}")

# Parite analiz fonksiyonu
async def analyze_pair(exchange, price_data, symbol1, symbol2):
    """Tek bir pariteyi analiz eder ve işlem fırsatı döndürür."""
    try:
        pair_key = f"{symbol1}-{symbol2}"
        cached_result = load_pair_analysis_cache(pair_key)
        if cached_result:
            return cached_result

        symbol1, symbol2 = symbol1.upper(), symbol2.upper()
        excluded_symbols = {"SUI", "WIF", "POPCAT"}
        if symbol1 in excluded_symbols or symbol2 in excluded_symbols:
            logging.info(f"{symbol1}-{symbol2} paritesi atlanıyor (hariç tutulmuş sembol).")
            return None

        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            logging.info(f"{symbol1}-{symbol2} paritesi reddedildi: Fiyat verisi eksik")
            return None

        S1 = price_data[symbol1].dropna().values
        S2 = price_data[symbol2].dropna().values
        window = PROFILES["balanced"]["CORRELATION_WINDOW"]
        min_data_points = max(MIN_DATA_POINTS, window)
        if len(S1) < min_data_points or len(S2) < min_data_points:
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Yetersiz veri (S1: {len(S1)}, S2: {len(S2)}, Gereken: {min_data_points})"
            )
            return None

        min_length = min(len(S1), len(S2))
        S1 = S1[-min_length:]
        S2 = S2[-min_length:]

        if np.std(S1) < 1e-8 or np.std(S2) < 1e-8:
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Yetersiz varyans (std S1: {np.std(S1):.8f}, std S2: {np.std(S2):.8f})"
            )
            return None

        correlation, pvalue = pearsonr(S1[-window:], S2[-window:])
        logging.info(f"{symbol1}-{symbol2} korelasyonu: {correlation:.4f}")
        if np.isnan(correlation) or abs(correlation) < PROFILES["balanced"]["MIN_CORRELATION"]:
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Düşük korelasyon ({correlation:.4f} < {PROFILES['balanced']['MIN_CORRELATION']})"
            )
            return None

        if not check_recent_correlation(S1, S2, correlation):
            logging.warning(f"{symbol1}-{symbol2} için son 10 gün korelasyonu düşük")
            return None

        score, coint_pvalue, _ = coint(S1, S2)
        if coint_pvalue > PROFILES["balanced"]["MAX_P_VALUE"]:
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Yüksek p-değeri ({coint_pvalue:.4f} > {PROFILES['balanced']['MAX_P_VALUE']})"
            )
            return None

        hedge_ratios = []
        for i in range(len(S1) - window, len(S1)):
            if i < window:
                continue
            slice_S1 = S1[i - window : i]
            slice_S2 = S2[i - window : i]
            if len(slice_S1) != window or len(slice_S2) != window:
                logging.debug(f"{symbol1}-{symbol2} için veri dilimi eksik: S1={len(slice_S1)}, S2={len(slice_S2)}")
                continue
            if np.std(slice_S1) < 1e-8 or np.std(slice_S2) < 1e-8:
                logging.debug(f"{symbol1}-{symbol2} için yetersiz varyans: std S1={np.std(slice_S1):.8f}, std S2={np.std(slice_S2):.8f}")
                continue
            try:
                model = sm.OLS(slice_S1, sm.add_constant(slice_S2)).fit()
                if len(model.params) > 1 and not np.isnan(model.params[1]) and model.params[1] != 0:
                    hedge_ratios.append(model.params[1])
                else:
                    logging.debug(f"{symbol1}-{symbol2} için geçersiz OLS modeli: params={model.params}")
            except Exception as e:
                logging.debug(f"{symbol1}-{symbol2} için OLS hatası: {e}")
                continue

        if not hedge_ratios:
            logging.warning(f"{symbol1}-{symbol2} için hedge oranı hesaplanamadı: Boş hedge_ratios listesi")
            return None

        hedge_ratio = hedge_ratios[-1]
        if not is_valid_hedge_ratio(hedge_ratio):
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Geçersiz hedge oranı ({hedge_ratio:.4f})"
            )
            return None

        spread = S1 - hedge_ratio * S2
        z_score = calculate_zscore(spread, window=window)
        current_z = z_score[-1]
        if np.isinf(current_z) or np.isnan(current_z):
            logging.warning(f"{symbol1}-{symbol2} için Z-skoru geçersiz: {current_z}")
            return None

        if not is_hedge_ratio_stable(z_score):
            logging.warning(f"{symbol1}-{symbol2} için Z-score volatilitesi yüksek")
            return None

        ticker1 = await exchange.fetch_ticker(f"{symbol1}/USDT:USDT")
        ticker2 = await exchange.fetch_ticker(f"{symbol2}/USDT:USDT")
        price1 = ticker1["last"]
        price2 = ticker2["last"]

        returns1 = price_data[symbol1].pct_change().dropna()
        returns2 = price_data[symbol2].pct_change().dropna()
        vol1 = calculate_garch_volatility(returns1)
        vol2 = calculate_garch_volatility(returns2)
        avg_vol = (vol1 + vol2) / 2

        df1 = await fetch_historical_data(exchange, symbol1)
        df2 = await fetch_historical_data(exchange, symbol2)
        atr1 = calculate_atr(df1["high"], df1["low"], df1["close"]).iloc[-1]
        atr2 = calculate_atr(df2["high"], df2["low"], df2["close"]).iloc[-1]
        if pd.isna(atr1) or pd.isna(atr2):
            logging.info(f"{symbol1}-{symbol2} paritesi reddedildi: ATR hesaplanamadı")
            return None
        avg_atr = (atr1 + atr2) / 2

        mean_reversion_speed = calculate_mean_reversion_speed(z_score)

        total_pnl, trades, avg_pnl_per_trade, max_drawdown = backtest_pairs_trading(
            price_data, symbol1, symbol2, hedge_ratio
        )
        if total_pnl < PROFILES["balanced"]["MIN_BACKTEST_PNL"]:
            logging.info(
                f"{symbol1}-{symbol2} paritesi reddedildi: Düşük backtest PnL ({total_pnl:.2f} < {PROFILES['balanced']['MIN_BACKTEST_PNL']})"
            )
            return None
        pnl_drawdown_ratio = total_pnl / abs(max_drawdown) if max_drawdown != 0 else float("inf")

        risk_label = "güvenli"
        if abs(correlation) < 0.6 or coint_pvalue > 0.2:
            risk_label = "agresif"
        elif abs(correlation) < 0.7 or coint_pvalue > 0.15:
            risk_label = "dengeli"

        action = f"{symbol1} LONG, {symbol2} SHORT" if current_z < -PROFILES["balanced"]["ZSCORE_THRESHOLD"] else f"{symbol1} SHORT, {symbol2} LONG"

        pair_data = {
            "symbol1": symbol1,
            "symbol2": symbol2,
            "correlation": correlation,
            "p_value": coint_pvalue,
            "hedge_ratio": hedge_ratio,
            "current_zscore": current_z,
            "spread": spread,
            "zscore": z_score,
            "price1": price1,
            "price2": price2,
            "volatility": avg_vol,
            "risk_label": risk_label,
            "atr": avg_atr,
            "mean_reversion_speed": mean_reversion_speed,
            "action": action,
            "backtest_pnl": total_pnl,
            "backtest_trades": len(trades),
            "avg_pnl_per_trade": avg_pnl_per_trade,
            "max_drawdown": max_drawdown,
            "pnl_drawdown_ratio": pnl_drawdown_ratio
        }

        save_pair_analysis_cache(pair_data, pair_key)
        return pair_data

    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analiz edilirken hata: {e}")
        return None
        
# Backtest fonksiyonu
def backtest_pairs_trading(price_data, symbol1, symbol2, hedge_ratio):
    """Parite için backtest yapar ve PnL hesaplar."""
    try:
        S1 = price_data[symbol1].dropna()
        S2 = price_data[symbol2].dropna()
        min_length = min(len(S1), len(S2))
        S1 = S1[-min_length:]
        S2 = S2[-min_length:]
        spread = S1 - hedge_ratio * S2
        z_score = calculate_zscore(spread, window=PROFILES["balanced"]["CORRELATION_WINDOW"])

        total_pnl = 0.0
        trades = []
        position = None
        entry_price1 = entry_price2 = 0.0
        for i in range(1, len(z_score)):
            if position is None:
                if z_score[i] < -PROFILES["balanced"]["ZSCORE_THRESHOLD"]:
                    position = "long_s1_short_s2"
                    entry_price1 = S1.iloc[i]
                    entry_price2 = S2.iloc[i]
                    trades.append(("open", position, i, z_score[i]))
                elif z_score[i] > PROFILES["balanced"]["ZSCORE_THRESHOLD"]:
                    position = "short_s1_long_s2"
                    entry_price1 = S1.iloc[i]
                    entry_price2 = S2.iloc[i]
                    trades.append(("open", position, i, z_score[i]))
            elif position == "long_s1_short_s2" and z_score[i] > -0.5:
                profit = (S1.iloc[i] - entry_price1) - hedge_ratio * (S2.iloc[i] - entry_price2)
                total_pnl += profit
                trades.append(("close", position, i, z_score[i], profit))
                position = None
            elif position == "short_s1_long_s2" and z_score[i] < 0.5:
                profit = (entry_price1 - S1.iloc[i]) - hedge_ratio * (entry_price2 - S2.iloc[i])
                total_pnl += profit
                trades.append(("close", position, i, z_score[i], profit))
                position = None

        avg_pnl_per_trade = total_pnl / len(trades) if trades else 0.0
        drawdowns = [sum(t[4] for t in trades[:i+1] if t[0] == "close") for i in range(len(trades))]
        max_drawdown = min(0, min(drawdowns, default=0))

        logging.debug(f"{symbol1}-{symbol2} backtest sonucu: PnL={total_pnl:.2f}, Trades={len(trades)}")
        return total_pnl, trades, avg_pnl_per_trade, max_drawdown
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} backtest hatası: {e}")
        return 0.0, [], 0.0, 0.0    
def save_pair_analysis_cache(pair_data, pair_key):
    cache_file = os.path.join(CACHE_DIR, "pair_analysis_cache.pkl")
    cache = {}
    if os.path.exists(cache_file):
        with open(cache_file, "rb") as f:
            cache = pickle.load(f)
    cache[pair_key] = {
        "data": pair_data,
        "timestamp": datetime.now(timezone.utc)
    }
    with open(cache_file, "wb") as f:
        pickle.dump(cache, f)

def load_pair_analysis_cache(pair_key, max_age_hours=1):
    cache_file = os.path.join(CACHE_DIR, "pair_analysis_cache.pkl")
    if not os.path.exists(cache_file):
        return None
    with open(cache_file, "rb") as f:
        cache = pickle.load(f)
    if pair_key in cache:
        cache_time = cache[pair_key]["timestamp"]
        if cache_time.tzinfo is None:
            cache_time = cache_time.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - cache_time).total_seconds() / 3600 < max_age_hours:
            return cache[pair_key]["data"]
    return None

# Açık pozisyonlar
@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_open_positions(exchange):
    try:
        positions = await exchange.fetch_positions()
        open_positions = []
        excluded_symbols = {"SUI", "WIF"}
        for pos in positions:
            if float(pos["contracts"]) != 0 and pos["symbol"].split("/")[0].upper() not in excluded_symbols:
                symbol = pos["symbol"].split("/")[0].upper()
                open_positions.append(
                    {
                        "symbol": symbol,
                        "amount": float(pos["contracts"]),
                        "entry_price": float(pos["entryPrice"]),
                        "current_price": float(pos["markPrice"]),
                        "unrealized_pnl": float(pos["unrealizedPnl"]),
                        "side": pos["side"].upper(),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    }
                )
        return open_positions
    except Exception as e:
        logging.error(f"Açık pozisyonlar alınamadı: {e}")
        return []

# Z-score hesaplama (mevcut pozisyonlar için)
async def calculate_zscore_for_pair(exchange, price_data, symbol1, symbol2):
    try:
        symbol1, symbol2 = symbol1.upper(), symbol2.upper()
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            df1 = await fetch_historical_data(exchange, symbol1)
            df2 = await fetch_historical_data(exchange, symbol2)
            if df1 is None or df2 is None:
                raise ValueError(f"{symbol1} veya {symbol2} için veri çekilemedi.")
            price_data[symbol1] = df1["close"]
            price_data[symbol2] = df2["close"]

        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=34)
        current_zscore = zscore[-1]
        return current_zscore, hedge_ratio, spread
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} için Z-score hesaplanırken hata: {e}")
        return None, None, None

# En iyi parite bulma
async def find_best_pair_for_symbol(exchange, price_data, symbol, all_pairs):
    try:
        symbol = symbol.upper()
        excluded_symbols = {"SUI", "WIF"}
        if symbol in excluded_symbols:
            logging.info(f"{symbol} için analiz atlanıyor (hariç tutulmuş sembol).")
            return None

        if symbol not in price_data.columns:
            logging.warning(f"{symbol} için fiyat verisi bulunamadı.")
            await send_notification(
                f"⚠️ {symbol} için fiyat verisi yok. Binance panelinden pozisyonu kontrol edin."
            )
            return None

        matching_pairs = [
            p for p in all_pairs if symbol in [p["symbol1"], p["symbol2"]]
        ]
        if not matching_pairs:
            logging.warning(
                f"{symbol} için uygun parite bulunamadı. Toplam parite sayısı: {len(all_pairs)}"
            )
            logging.info("Tüm pariteler: " + str([f"{p['symbol1']}-{p['symbol2']}" for p in all_pairs]))
            await send_notification(
                f"⚠️ {symbol} için uygun parite bulunamadı. Binance Futures panelinden pozisyonu manuel olarak kontrol edin."
            )
            return None

        best_pair = max(matching_pairs, key=lambda x: x["correlation"], default=None)
        logging.info(
            f"{symbol} için en iyi parite: {best_pair['symbol1']}-{best_pair['symbol2']}, Korelasyon: {best_pair['correlation']:.4f}"
        )
        return best_pair
    except Exception as e:
        logging.error(f"{symbol} için en iyi parite bulunurken hata: {e}")
        await send_notification(
            f"❌ {symbol} için parite bulma hatası: {e}. Binance panelinden kontrol edin."
        )
        return None

# Pozisyon kapatma
async def close_position(exchange, symbol, side, amount, thread_id=None):
    try:
        symbol = symbol.upper()
        # Önce eşleşen pariteyi bul
        open_pairs = get_open_pairs()
        pair_data = None
        pair_symbol = None

        for pair in open_pairs:
            if symbol == pair["symbol1"]:
                pair_symbol = pair["symbol2"]
                pair_data = pair
                break
            elif symbol == pair["symbol2"]:
                pair_symbol = pair["symbol1"]
                pair_data = pair
                break

        if not pair_symbol:
            logging.warning(f"{symbol} için eşleşen parite bulunamadı.")
            return False

        # İlk pozisyonu kapat
        close_side = "buy" if side.lower() == "sell" else "sell"
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        params = {"positionSide": position_side, "reduceOnly": True}

        # İlk sembol için pozisyon kontrolü ve kapatma
        positions = await exchange.fetch_positions([f"{symbol}/USDT:USDT"])
        position_exists = False
        actual_amount = 0

        for pos in positions:
            if (pos["symbol"].split("/")[0].upper() == symbol and
                float(pos["contracts"]) != 0 and
                pos["side"].upper() == side.upper()):
                position_exists = True
                actual_amount = float(pos["contracts"])
                break

        if position_exists:
            order1 = await exchange.create_market_order(
                symbol=f"{symbol}/USDT:USDT",
                side=close_side,
                amount=abs(actual_amount),
                params=params
            )
            logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order1}")

        # İkinci sembol için pozisyon kontrolü ve kapatma
        pair_positions = await exchange.fetch_positions([f"{pair_symbol}/USDT:USDT"])
        pair_position_exists = False
        pair_amount = 0
        pair_side = "sell" if side.lower() == "buy" else "buy"

        for pos in pair_positions:
            if (pos["symbol"].split("/")[0].upper() == pair_symbol and
                float(pos["contracts"]) != 0 and
                pos["side"].upper() == pair_side.upper()):
                pair_position_exists = True
                pair_amount = float(pos["contracts"])
                break

        if pair_position_exists:
            pair_close_side = "buy" if pair_side.lower() == "sell" else "sell"
            pair_position_side = "SHORT" if pair_side.lower() == "sell" else "LONG"
            pair_params = {"positionSide": pair_position_side, "reduceOnly": True}

            order2 = await exchange.create_market_order(
                symbol=f"{pair_symbol}/USDT:USDT",
                side=pair_close_side,
                amount=abs(pair_amount),
                params=pair_params
            )
            logging.info(f"{pair_symbol} için {pair_side} pozisyonu kapatıldı: {order2}")

        # Pozisyonların tamamen kapandığını kontrol et
        await asyncio.sleep(1)
        remaining_positions = await exchange.fetch_positions([f"{symbol}/USDT:USDT", f"{pair_symbol}/USDT:USDT"])
        for pos in remaining_positions:
            symbol_check = pos["symbol"].split("/")[0].upper()
            if (symbol_check in [symbol, pair_symbol] and float(pos["contracts"]) != 0):
                logging.warning(f"{symbol_check} pozisyonu tam olarak kapatılamadı. Kalan miktar: {float(pos['contracts'])}")
                return False

        if pair_data:
            remove_closed_pair(pair_data["symbol1"], pair_data["symbol2"])
            await send_notification(
                f"❌ {pair_data['pair']} pozisyonu kapatıldı.",
                thread_id=pair_data.get("thread_id"),
            )

        return True
    except Exception as e:
        if "reduceonly" in str(e).lower():
            try:
                params.pop("reduceOnly", None)
                order = await exchange.create_market_order(
                    symbol=f"{symbol}/USDT:USDT",
                    side=close_side,
                    amount=abs(amount),
                    params=params,
                )
                logging.info(f"{symbol} için {side} pozisyonu kapatıldı: {order}")

                open_pairs = get_open_pairs()
                for pair in open_pairs:
                    if symbol in [pair["symbol1"], pair["symbol2"]]:
                        remove_closed_pair(pair["symbol1"], pair["symbol2"])
                        await send_notification(
                            f"❌ {pair['pair']} pozisyonu kapatıldı.",
                            thread_id=pair.get("thread_id"),
                        )
                        break
                return True
            except Exception as e2:
                logging.error(f"{symbol} için alternatif kapatma yöntemi başarısız: {e2}")
                return False
        else:
            logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
            return False

# list_broken_pairs fonksiyonu
async def list_broken_pairs(exchange, price_data, all_pairs):
    open_positions = await get_open_positions(exchange)
    open_pairs = get_open_pairs()
    print(f"open_positions formatı: {type(open_positions)}")
    print(f"open_pairs formatı: {type(open_pairs)}")
    broken_positions = []
    paired_symbols = set()
    for pair in open_pairs:
        paired_symbols.add(pair["symbol1"])
        paired_symbols.add(pair["symbol2"])
    for pos in open_positions:
        symbol = pos["symbol"]
        if symbol not in paired_symbols:
            broken_positions.append(pos)
    if broken_positions:
        print("\nManuel Açılmış Pozisyonlar:")
        for pos in broken_positions:
            duration = datetime.now(timezone.utc) - datetime.fromisoformat(
                pos["timestamp"].replace("Z", "+00:00")
            )
            days = duration.days
            hours, remainder = divmod(duration.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            pos_pnl = pos["unrealized_pnl"]
            pos_color = Fore.CYAN if pos_pnl >= 0 else Fore.RED
            status = "artıda" if pos_pnl >= 0 else "eksida"
            print(
                f"  {pos['symbol']}: {pos_color}{pos_pnl:.4f} USDT {status}{Style.RESET_ALL}, "
                f"{days} gün, {hours} saat, {minutes} dakika süredir açık"
            )
            print(f"  Öneri: Binance Futures panelinden pozisyonu takip edin.")
            if "symbol" in pos and "side" in pos and "unrealized_pnl" in pos:
                pos_pnl = pos.get("unrealized_pnl", 0.0)  # Eğer 'unrealized_pnl' eksikse varsayılan olarak 0.0 kullan
                message = (
                    f"⚠️ Manuel Açılmış Pozisyon: {pos['symbol']} {pos['side']}\n"
                    f"Kâr/Zarar: {pos_pnl:.4f} USDT\n"
                    f"Binance üzerinden işlem detaylarını kontrol edin."
                )
                print(message)
            else:
                print("⚠️ 'pos' sözlüğünde gerekli anahtarlar eksik.")

if __name__ == "__main__":
    async def main():
        # API anahtarlarını oku
        api_key, api_secret = read_api_keys("api_keys.txt")
        if not api_key or not api_secret:
            print("API anahtarları eksik veya hatalı. Lütfen 'api_keys.txt' dosyasını kontrol edin.")
            return

        # Binance Futures bağlantısını kur
        exchange = await get_futures_exchange(api_key, api_secret)

        # İşlem yapılacak sembolleri al
        symbols = await get_futures_symbols(exchange, limit=50)
        if not symbols:
            print("Hiçbir sembol bulunamadı. Lütfen Binance API bağlantısını kontrol edin.")
            return

        # Tarihi fiyat verilerini çek
        price_data = await fetch_all_historical_data(exchange, symbols, days=100)
        if price_data.empty:
            print("Tarihi fiyat verileri alınamadı. Lütfen API bağlantısını kontrol edin.")
            return

        # Tüm pariteleri oluştur
        from itertools import combinations
        all_pairs = [{"symbol1": s1, "symbol2": s2} for s1, s2 in combinations(symbols, 2)]

        # Kırık pozisyonları listele
        await list_broken_pairs(exchange, price_data, all_pairs)

    asyncio.run(main())