import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timedelta, UTC
import pytz
import ccxt.async_support as ccxt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import tenacity
from colorama import Fore, Style, init
from tabulate import tabulate

# Windows için SelectorEventLoop ayarlaması
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

init(autoreset=True)

# Türkçe ay isimleri
turkish_months = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
    7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
}

# Özel Türkçe tarih formatlayıcı
class TurkishDateFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        dt = datetime.fromtimestamp(record.created, tz=pytz.UTC)
        turkey_tz = pytz.timezone("Europe/Istanbul")
        turkey_time = dt.astimezone(turkey_tz)
        return (
            f"{turkey_time.day} {turkish_months[turkey_time.month]} {turkey_time.year} "
            f"{turkey_time.hour:02d}:{turkey_time.minute:02d}:{turkey_time.second:02d}"
        )

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("monitor.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger()
for handler in logger.handlers:
    if isinstance(handler, logging.FileHandler):
        handler.setFormatter(TurkishDateFormatter('%(asctime)s - %(levelname)s - %(message)s'))
        handler.stream.reconfigure(encoding='utf-8')

# Sabitler
RESULTS_DIR = "resultsabacus"
CACHE_DIR = "cache"
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
Z_SCORE_HISTORY_FILE = os.path.join(RESULTS_DIR, "z_score_history.json")
ZSCORE_CLOSE_THRESHOLD = 0.3
ZSCORE_THRESHOLD = 1.8
ZSCORE_UPPER_THRESHOLD = 2.0
MIN_DATA_POINTS = 25
MIN_DATA_POINTS_VOLATILITY = 7
VOLATILITY_WINDOW = 7
CHECK_INTERVAL_SECONDS = 300
SYMBOLS_LIMIT = 60
AUTO_CLOSE_PNL_THRESHOLD = -50.0
MIN_CORRELATION = 0.65
WARNING_THRESHOLD = 3
NOTIFICATION_COOLDOWN = 300
AUTO_CLOSE_PROFIT_THRESHOLD = 5.0

# Global değişkenler
previous_z_scores = {}
z_score_history = {}
pnl_history = {}
correlation_warnings = {}
notification_history = {}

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

async def send_notification(message, chat_id='1647470077'):
    try:
        import telegram
        bot = telegram.Bot(token='7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0')
        await bot.send_message(chat_id=chat_id, text=message)
        logging.info(f"Telegram bildirimi gönderildi: {message}")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilemedi: {e}")

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_futures_exchange(api_key, api_secret):
    try:
        logging.info("Binance Futures bağlantısı kuruluyor...")
        exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
        await exchange.load_markets()
        await exchange.fetch_ticker('BTC/USDT:USDT')
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulamadı: {e}")
        raise RuntimeError(f"Bağlantı hatası: {str(e)}. Lütfen internet bağlantınızı ve API anahtarlarınızı kontrol edin.")

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_open_positions(exchange):
    try:
        positions = await exchange.fetch_positions()
        open_positions = []
        for pos in positions:
            if float(pos['contracts']) != 0:
                open_positions.append({
                    'symbol': pos['symbol'].split('/')[0].upper(),
                    'amount': float(pos['contracts']),
                    'side': pos['side'].upper(),
                    'unrealized_pnl': float(pos['unrealizedPnl']),
                    'entry_price': float(pos['entryPrice']),
                    'current_price': float(pos['markPrice']),
                    'timestamp': pos.get('datetime', datetime.now(UTC).isoformat() + "Z")
                })
        return open_positions
    except Exception as e:
        logging.error(f"Açık pozisyonlar alınamadı: {e}")
        raise

def get_open_pairs():
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            logging.info("open_pairs.json bulunamadı, boş liste döndürülüyor.")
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
        logging.info(f"open_pairs.json'dan {len(cleaned_pairs)} parite yüklendi: {seen_pairs}")
        return cleaned_pairs
    except Exception as e:
        logging.error(f"Açık pariteler alınamadı: {e}")
        return []

def save_open_pairs(pairs):
    try:
        os.makedirs(os.path.dirname(OPEN_PAIRS_FILE), exist_ok=True)
        with open(OPEN_PAIRS_FILE, 'w', encoding='utf-8') as f:
            json.dump(pairs, f, indent=2, ensure_ascii=False)
        with open(OPEN_PAIRS_FILE, 'r', encoding='utf-8') as f:
            saved_pairs = json.load(f)
            saved_pair_keys = {f"{p['symbol1']}-{p['symbol2']}" for p in saved_pairs}
            new_pair_keys = {f"{p['symbol1']}-{p['symbol2']}" for p in pairs}
            if saved_pair_keys == new_pair_keys:
                logging.info(f"open_pairs.json başarıyla güncellendi, {len(pairs)} parite kaydedildi: {new_pair_keys}")
            else:
                logging.error(f"open_pairs.json güncelleme hatası: Beklenen {new_pair_keys}, kaydedilen {saved_pair_keys}")
                raise ValueError("open_pairs.json güncellenirken hata oluştu.")
    except Exception as e:
        logging.error(f"open_pairs.json kaydedilemedi: {e}")
        raise

def load_price_data():
    try:
        price_data_path = os.path.join(RESULTS_DIR, "price_data.pkl")
        if os.path.exists(price_data_path):
            return pd.read_pickle(price_data_path)
        else:
            logging.error("price_data.pkl dosyası bulunamadı.")
            return pd.DataFrame()
    except Exception as e:
        logging.error(f"price_data.pkl okunamadı: {e}")
        return pd.DataFrame()

def cache_file_path(symbol, timeframe):
    return os.path.join(CACHE_DIR, f"{symbol}_{timeframe}.pkl")

def save_to_cache(symbol, timeframe, df):
    path = cache_file_path(symbol, timeframe)
    os.makedirs(CACHE_DIR, exist_ok=True)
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
    mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=UTC)
    age = (datetime.now(UTC) - mtime).total_seconds()
    return age < max_age_seconds

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def fetch_historical_data(exchange, symbol, days=200, timeframe='1d', min_data_points=MIN_DATA_POINTS):
    try:
        symbol = symbol.upper()
        if is_cache_fresh(symbol, timeframe):
            df = load_from_cache(symbol, timeframe)
            if df is not None and len(df) >= min_data_points:
                logging.info(f"{symbol} verisi önbellekten yüklendi.")
                return df

        market_symbol = f"{symbol}/USDT:USDT"
        markets = await exchange.load_markets()
        if market_symbol not in markets:
            logging.error(f"{symbol}/USDT piyasası Binance Futures’ta mevcut değil. Sembol: {market_symbol}")
            return None
        
        since = int((datetime.now(UTC) - timedelta(days=days)).timestamp() * 1000)
        ohlcv = await exchange.fetch_ohlcv(market_symbol, timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        if len(df) < min_data_points:
            logging.warning(f"{symbol} için yeterli veri yok: {len(df)} veri noktası.")
            return None
        df = df['close'].rename(symbol)
        save_to_cache(symbol, timeframe, df)
        return df
    except Exception as e:
        logging.error(f"{symbol} için veri çekilemedi: {e}")
        return None

async def validate_open_pairs(exchange, open_pairs):
    valid_pairs = []
    invalid_pairs = []
    markets = await exchange.load_markets()
    
    for pair in open_pairs:
        symbol1 = pair['symbol1'].upper()
        symbol2 = pair['symbol2'].upper()
        market1 = f"{symbol1}/USDT:USDT"
        market2 = f"{symbol2}/USDT:USDT"
        if market1 in markets and market2 in markets:
            valid_pairs.append(pair)
        else:
            invalid_pairs.append(pair)
            logging.error(f"Geçersiz parite: {symbol1}-{symbol2}. Sembol1: {market1} {'mevcut' if market1 in markets else 'mevcut değil'}, Sembol2: {market2} {'mevcut' if market2 in markets else 'mevcut değil'}")
    
    if invalid_pairs:
        print(f"{Fore.RED}Geçersiz pariteler tespit edildi: {[f'{p['symbol1']}-{p['symbol2']}' for p in invalid_pairs]}{Style.RESET_ALL}")
        confirm = await async_input_with_timeout(
            f"Geçersiz pariteleri ({[f'{p['symbol1']}-{p['symbol2']}' for p in invalid_pairs]}) open_pairs.json'dan kaldırmak istiyor musunuz? (Evet/Hayır): ",
            timeout=60,
            default="evet"
        )
        if confirm == 'evet':
            save_open_pairs(valid_pairs)
            for pair in invalid_pairs:
                pair_key = f"{pair['symbol1']}-{pair['symbol2']}"
                await send_notification(f"🗑️ Geçersiz Parite Kaldırıldı: {pair_key}\n"
                                       f"Sebep: Sembol(ler) Binance Futures’ta mevcut değil.")
            return valid_pairs
        else:
            logging.warning(f"Geçersiz pariteler ({[f'{p['symbol1']}-{p['symbol2']}' for p in invalid_pairs]}) kullanıcı tarafından tutuldu.")
    return open_pairs

def calculate_volatility(prices, window=VOLATILITY_WINDOW):
    try:
        if prices is None or len(prices) < 2:
            return 0
        log_returns = np.log(prices[1:] / prices[:-1])
        if len(log_returns) == 0:
            return 0
        return np.std(log_returns) * 100
    except Exception as e:
        logging.error(f"Volatilite hesaplanamadı: {e}")
        return 0

def calculate_zscore(spread, window=20):
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

def calculate_spread_and_zscore(exchange, prices1, prices2, hedge_ratio):
    df = pd.DataFrame({'prices1': prices1, 'prices2': prices2})
    df = df.dropna()
    if len(df) < 20:
        return None, None
    prices1_aligned = df['prices1'].values
    prices2_aligned = df['prices2'].values
    spread = prices1_aligned - hedge_ratio * prices2_aligned
    zscore = calculate_zscore(spread, window=20)
    return spread, zscore[-1]

def get_zscore_history(pair_key):
    try:
        if not os.path.exists(Z_SCORE_HISTORY_FILE):
            return []
        with open(Z_SCORE_HISTORY_FILE, 'r', encoding='utf-8') as f:
            z_score_history = json.load(f)
        return z_score_history.get(pair_key, [])
    except Exception as e:
        logging.error(f"Z-score tarihçesi alınamadı: {e}")
        return []

def evaluate_initial_z_score(initial_z_score):
    if initial_z_score is None:
        return "Başlangıç Z-skoru bilinmiyor."
    abs_initial_z = abs(initial_z_score)
    if 1.5 <= abs_initial_z <= 2:
        return "İdeal giriş aralığında (±1.5 ila ±2), iyi bir başlangıç."
    elif abs_initial_z < 1.5:
        return "Çok düşük Z-skoru ile giriş (±1.5’in altında), kâr potansiyeli sınırlı olabilir."
    else:
        return "Yüksek Z-skoru ile giriş (±2’nin üzerinde), riskli bir başlangıç."

def plot_progress_bar(distance_to_close, max_distance=4.0):
    bar_length = 20
    progress = max(0, min(1, (max_distance - distance_to_close) / max_distance))
    filled = int(bar_length * progress)
    bar = '=' * filled + ' ' * (bar_length - filled)
    return f"[{bar}] ({distance_to_close:.4f})"

async def close_position(exchange, symbol, side, amount, max_retries=3):
    try:
        symbol = symbol.upper()
        market_symbol = f"{symbol}/USDT:USDT"
        close_side = "buy" if side.lower() == "sell" else "sell"
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        params = {'positionSide': position_side}

        for attempt in range(max_retries):
            try:
                positions = await exchange.fetch_positions([market_symbol])
                position_exists = False
                actual_amount = 0
                actual_side = side
                for pos in positions:
                    if pos['symbol'].split('/')[0].upper() == symbol and float(pos['contracts']) != 0:
                        position_exists = True
                        actual_amount = float(pos['contracts'])
                        actual_side = pos['side'].upper()
                        break

                if not position_exists or actual_amount == 0:
                    logging.info(f"{symbol} için kapatılacak açık pozisyon bulunamadı veya miktar sıfır.")
                    print(f"{Fore.YELLOW}{symbol} için kapatılacak açık pozisyon bulunamadı veya zaten kapanmış.{Style.RESET_ALL}")
                    return True

                if actual_side != side:
                    logging.warning(f"{symbol} için verilen pozisyon yönü ({side}) ile mevcut yön ({actual_side}) uyuşmuyor. Mevcut yön kullanılacak.")
                    close_side = "buy" if actual_side.lower() == "sell" else "sell"
                    params['positionSide'] = "SHORT" if actual_side.lower() == "sell" else "LONG"

                if abs(actual_amount) < abs(amount):
                    amount = actual_amount

                if attempt == 0:
                    params['reduceOnly'] = True
                else:
                    params.pop('reduceOnly', None)

                expected_price = (await exchange.fetch_ticker(f"{symbol}/USDT:USDT"))['last']
                current_price = (await exchange.fetch_ticker(f"{symbol}/USDT:USDT"))['last']
                if abs(current_price - expected_price) / expected_price > 0.01:
                    logging.error(f"{symbol} için fiyat kayması tespit edildi. Emir iptal edildi.")
                    return False

                order = await exchange.create_market_order(
                    symbol=market_symbol,
                    side=close_side,
                    amount=abs(amount),
                    params=params
                )
                logging.info(f"{symbol} için {actual_side} pozisyonu kapatıldı: {order}")
                print(f"{Fore.GREEN}{symbol} için {actual_side} pozisyonu kapatıldı: {order}{Style.RESET_ALL}")
                return True

            except Exception as e:
                error_msg = str(e).lower()
                if "-1106" in error_msg or "reduceonly" in error_msg:
                    logging.warning(f"{symbol} için ReduceOnly hatası alındı (deneme {attempt + 1}/{max_retries}). Tekrar deneniyor...")
                    params.pop('reduceOnly', None)
                    await asyncio.sleep(0.5)
                    continue
                elif "-2019" in error_msg or "margin is insufficient" in error_msg:
                    logging.error(f"{symbol} için yetersiz marjin hatası: {e}")
                    print(f"{Fore.RED}Hata: {symbol} için pozisyon kapatılamadı. Yetersiz marjin. Detay: {e}{Style.RESET_ALL}")
                    return False
                else:
                    logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
                    print(f"{Fore.RED}Hata: {symbol} için pozisyon kapatılamadı. Detay: {e}{Style.RESET_ALL}")
                    print(f"{Fore.RED}Lütfen Binance Futures panelinden pozisyonun durumunu kontrol edin.{Style.RESET_ALL}")
                    return False

        logging.error(f"{symbol} için pozisyon {max_retries} denemede kapatılamadı.")
        print(f"{Fore.RED}Hata: {symbol} için pozisyon {max_retries} denemede kapatılamadı.{Style.RESET_ALL}")
        print(f"{Fore.RED}Lütfen Binance Futures panelinden pozisyonun durumunu kontrol edin.{Style.RESET_ALL}")
        return False

    except Exception as e:
        logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
        print(f"{Fore.RED}Hata: {symbol} için pozisyon kapatılamadı. Detay: {e}{Style.RESET_ALL}")
        print(f"{Fore.RED}Lütfen Binance Futures panelinden pozisyonun durumunu kontrol edin.{Style.RESET_ALL}")
        return False

async def check_broken_positions(exchange, open_pairs):
    open_positions = await get_open_positions(exchange)
    broken_positions = []
    profitable_positions = []

    for pos in open_positions:
        symbol = pos['symbol']
        matched_pair = None
        for pair in open_pairs:
            if symbol in [pair['symbol1'], pair['symbol2']]:
                matched_pair = pair
                break
        if not matched_pair:
            broken_positions.append(pos)
            if pos['unrealized_pnl'] > 0:
                pos['potential_pair'] = None
                for pair in open_pairs:
                    pair_key = f"{pair['symbol1']}-{pair['symbol2']}"
                    if pair_key in ['VIRTUAL-WLD'] and symbol in ['WIF', 'VIRTUAL', 'WLD']:
                        pos['potential_pair'] = pair_key
                        break
                profitable_positions.append(pos)

    if broken_positions:
        print("\nTakip Edilmeyen Pozisyonlar:")
        total_broken_pnl = 0
        for pos in broken_positions:
            duration = datetime.now(UTC) - datetime.fromisoformat(pos['timestamp'].replace("Z", "+00:00"))
            days = duration.days
            hours, remainder = divmod(duration.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            prices = await fetch_historical_data(exchange, pos['symbol'], days=30, min_data_points=MIN_DATA_POINTS_VOLATILITY)
            volatility = calculate_volatility(prices.values if prices is not None else []) if prices is not None else 0
            pos_pnl = pos['unrealized_pnl']
            pos_color = Fore.CYAN if pos_pnl >= 0 else Fore.RED
            status = "artıda" if pos_pnl >= 0 else "ekside"
            pair_info = f", Potansiyel Parite: {pos['potential_pair']}" if pos.get('potential_pair') else ""
            print(f"  {pos['symbol']}: {pos_color}{pos_pnl:.4f} USDT {status}{Style.RESET_ALL}, Volatilite: {Fore.MAGENTA if volatility > 30 else ''}{volatility:.2f}%{Style.RESET_ALL}, "
                  f"{days} gün, {hours} saat, {minutes} dakika süredir açık{pair_info}")
            print(f"  Öneri: Binance Futures panelinden pozisyonu manuel olarak kontrol edin.")
            total_broken_pnl += pos['unrealized_pnl']
        
        print(f"Takip Edilmeyen Pozisyonların Toplam Kâr/Zararı: {Fore.CYAN if total_broken_pnl >= 0 else Fore.RED}{total_broken_pnl:.4f} USDT{Style.RESET_ALL}")
        await send_notification(
            f"⚠️ Takip Edilmeyen Pozisyonlar Tespit Edildi\n"
            f"Toplam Kâr/Zarar: {total_broken_pnl:.4f} USDT\n"
            f"Binance panelini kontrol edin."
        )

    if profitable_positions:
        print("\nKârda Olan Takip Edilmeyen Pozisyonlar:")
        for pos in profitable_positions:
            pos_pnl = pos['unrealized_pnl']
            pair_info = f", Potansiyel Parite: {pos['potential_pair']}" if pos.get('potential_pair') else ""
            print(f"  {pos['symbol']}: {Fore.GREEN}{pos_pnl:.4f} USDT kârda{Style.RESET_ALL}{pair_info}")
            print(f"  Öneri: Pozisyonu manuel olarak kapatmayı değerlendirin.")
        await send_notification(
            f"💰 Kârda Olan Takip Edilmeyen Pozisyonlar Tespit Edildi\n"
            f"Semboller: {', '.join([pos['symbol'] for pos in profitable_positions])}\n"
            f"Binance panelinde kontrol edin ve kâr realizasyonu yapmayı değerlendirin."
        )

    return broken_positions

def format_turkish_datetime(dt):
    turkey_tz = pytz.timezone("Europe/Istanbul")
    turkey_time = dt.astimezone(turkey_tz)
    return (
        f"{turkey_time.day} {turkish_months[turkey_time.month]} {turkey_time.year} "
        f"{turkey_time.hour:02d}:{turkey_time.minute:02d}:{turkey_time.second:02d}"
    )

def display_countdown(seconds_remaining):
    minutes = seconds_remaining // 60
    seconds = seconds_remaining % 60
    print(f"\rSonraki kontrol: {minutes:02d}:{seconds:02d} (Manuel kontrol için Y’ye, çıkmak için Q’ya basın)", end='', flush=True)

async def countdown_task(seconds):
    countdown = seconds
    while countdown > 0:
        display_countdown(countdown)
        await asyncio.sleep(1)
        countdown -= 1
    print("\nGeri sayım bitti.")

async def async_input_with_timeout(prompt, timeout=CHECK_INTERVAL_SECONDS, default=None):
    print(prompt, end='', flush=True)
    loop = asyncio.get_event_loop()
    future = loop.create_future()

    def on_input():
        try:
            user_input = input()
            if not future.done():
                future.set_result(user_input.strip().lower())
        except Exception as e:
            if not future.done():
                future.set_exception(e)

    loop.run_in_executor(None, on_input)

    try:
        result = await asyncio.wait_for(future, timeout=timeout)
        return result
    except asyncio.TimeoutError:
        if not future.done():
            future.cancel()
        return default
    except asyncio.CancelledError:
        if not future.done():
            future.cancel()
        raise

async def monitor_positions(exchange):
    price_data = load_price_data()
    
    while True:
        current_time = datetime.now(UTC)
        print(f"\nKontrol başlıyor: {Fore.BLUE}{format_turkish_datetime(current_time)}{Style.RESET_ALL}")
        logging.info(f"Kontrol döngüsü başladı: {format_turkish_datetime(current_time)}")

        open_pairs = get_open_pairs()
        if not open_pairs:
            print("Açık parite bulunamadı.")
            await asyncio.sleep(CHECK_INTERVAL_SECONDS)
            continue

        open_pairs = await validate_open_pairs(exchange, open_pairs)
        if not open_pairs:
            print("Geçerli açık parite bulunamadı.")
            await asyncio.sleep(CHECK_INTERVAL_SECONDS)
            continue

        open_positions = await get_open_positions(exchange)
        total_pnl = 0
        pair_pnl_dict = {}
        pairs_to_remove = []
        summary_data = []

        if price_data.empty:
            print(f"{Fore.RED}HATA: Fiyat verileri yüklenemedi. Yeni veri çekiliyor...{Style.RESET_ALL}")
            for symbol in set([pair['symbol1'] for pair in open_pairs] + [pair['symbol2'] for pair in open_pairs]):
                if symbol not in price_data:
                    prices = await fetch_historical_data(exchange, symbol)
                    if prices is not None:
                        price_data[symbol] = prices

        profitable_pairs = []
        for pair in open_pairs:
            symbol1 = pair['symbol1']
            symbol2 = pair['symbol2']
            pair_key = f"{symbol1}-{symbol2}"
            
            positions = []
            for pos in open_positions:
                if pos['symbol'] in [symbol1, symbol2]:
                    positions.append(pos)

            if len(positions) != 2:
                print(f"{Fore.RED}{pair_key} için beklenen pozisyonlar bulunamadı ({len(positions)}).{Style.RESET_ALL}")
                confirm = await async_input_with_timeout(
                    f"{pair_key} paritesini açık pozisyonlar listesinden kaldırmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="evet"
                )
                if confirm == 'evet':
                    pairs_to_remove.append(pair_key)
                    print(f"{pair_key} paritesi listeden kaldırıldı.")
                    await send_notification(f"🗑️ Parite Kaldırıldı: {pair_key}\n"
                                           f"Sebep: Eksik pozisyonlar ({len(positions)} pozisyon bulundu).")
                continue

            symbol1_pos = next((pos for pos in positions if pos['symbol'] == symbol1), None)
            symbol2_pos = next((pos for pos in positions if pos['symbol'] == symbol2), None)
            if not symbol1_pos or not symbol2_pos:
                print(f"{Fore.RED}{pair_key} için pozisyonlar eksik.{Style.RESET_ALL}")
                confirm = await async_input_with_timeout(
                    f"{pair_key} paritesini açık pozisyonlar listesinden kaldırmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="evet"
                )
                if confirm == 'evet':
                    pairs_to_remove.append(pair_key)
                    print(f"{pair_key} paritesi listeden kaldırıldı.")
                    await send_notification(f"🗑️ Parite Kaldırıldı: {pair_key}\n"
                                           f"Sebep: Eksik pozisyonlar.")
                continue

            prices1 = price_data.get(symbol1)
            prices2 = price_data.get(symbol2)
            pair_pnl = symbol1_pos['unrealized_pnl'] + symbol2_pos['unrealized_pnl']
            
            # Kümülatif Stop Loss ve Take Profit kontrolü
            cumulative_pnl = pair_pnl
            stop_loss_threshold = -10.0
            take_profit_threshold = 10.0

            if cumulative_pnl <= stop_loss_threshold:
                print(f"{pair_key} STOP LOSS tetiklendi! Toplam zarar: {cumulative_pnl:.2f} USDT")
                await send_notification(f"🛑 STOP LOSS: {pair_key}\nToplam Zarar: {cumulative_pnl:.2f} USDT")
                confirm = await async_input_with_timeout(
                    f"{pair_key} için STOP LOSS tetiklendi ({cumulative_pnl:.2f} USDT), pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="hayır"
                )
                if confirm == 'evet':
                    success1 = await close_position(exchange, symbol1, symbol1_pos['side'], symbol1_pos['amount'])
                    success2 = await close_position(exchange, symbol2, symbol2_pos['side'], symbol2_pos['amount'])
                    if success1 and success2:
                        print(f"{Fore.GREEN}{pair_key} çifti başarıyla kapatıldı.{Style.RESET_ALL}")
                        await send_notification(f"✅ Çift Kapatıldı: {pair_key}\nKâr/Zarar: {pair_pnl:.4f} USDT")
                        pairs_to_remove.append(pair_key)
                    else:
                        print(f"{Fore.RED}{pair_key} çifti tam olarak kapatılamadı. Binance panelini kontrol edin.{Style.RESET_ALL}")
                        await send_notification(f"❌ Çift Kapatılamadı: {pair_key}\nSebep: {symbol1 if not success1 else symbol2} pozisyonu kapatılamadı.")
                continue

            if cumulative_pnl >= take_profit_threshold:
                print(f"{pair_key} TAKE PROFIT tetiklendi! Toplam kâr: {cumulative_pnl:.2f} USDT")
                await send_notification(f"🎯 TAKE PROFIT: {pair_key}\nToplam Kâr: {cumulative_pnl:.2f} USDT")
                confirm = await async_input_with_timeout(
                    f"{pair_key} için TAKE PROFIT tetiklendi ({cumulative_pnl:.2f} USDT), pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="hayır"
                )
                if confirm == 'evet':
                    success1 = await close_position(exchange, symbol1, symbol1_pos['side'], symbol1_pos['amount'])
                    success2 = await close_position(exchange, symbol2, symbol2_pos['side'], symbol2_pos['amount'])
                    if success1 and success2:
                        print(f"{Fore.GREEN}{pair_key} çifti başarıyla kapatıldı.{Style.RESET_ALL}")
                        await send_notification(f"✅ Çift Kapatıldı: {pair_key}\nKâr/Zarar: {pair_pnl:.4f} USDT")
                        pairs_to_remove.append(pair_key)
                    else:
                        print(f"{Fore.RED}{pair_key} çifti tam olarak kapatılamadı. Binance panelini kontrol edin.{Style.RESET_ALL}")
                        await send_notification(f"❌ Çift Kapatılamadı: {pair_key}\nSebep: {symbol1 if not success1 else symbol2} pozisyonu kapatılamadı.")
                continue
            
            if prices1 is None or prices2 is None:
                print(f"{Fore.RED}{pair_key} için fiyat verisi alınamadı, atlanıyor.{Style.RESET_ALL}")
                logging.error(f"{pair_key} için fiyat verisi eksik: {symbol1} {'eksik' if prices1 is None else 'mevcut'}, {symbol2} {'eksik' if prices2 is None else 'mevcut'}")
                await send_notification(
                    f"⚠️ Fiyat Verisi Hatası: {pair_key}\n"
                    f"Eksik Sembol: {symbol1 if prices1 is None else symbol2}\n"
                    f"Binance Futures’ta sembolün mevcut olduğunu kontrol edin."
                )
                total_pnl += pair_pnl
                pair_pnl_dict[pair_key] = pair_pnl
                if pair_pnl > AUTO_CLOSE_PROFIT_THRESHOLD:
                    print(f"{Fore.GREEN}{pair_key} kârda: {pair_pnl:.4f} USDT. Fiyat verisi eksik olduğu için Z-Skoru hesaplanamadı.{Style.RESET_ALL}")
                    profitable_pairs.append((pair_key, pair_pnl, symbol1, symbol1_pos, symbol2, symbol2_pos))
                    confirm = await async_input_with_timeout(
                        f"{pair_key} çiftinde kâr var ({pair_pnl:.4f} USDT, eşik: {AUTO_CLOSE_PROFIT_THRESHOLD} USDT), pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ",
                        timeout=60,
                        default="hayır"
                    )
                    if confirm == 'evet':
                        success1 = await close_position(exchange, symbol1, symbol1_pos['side'], symbol1_pos['amount'])
                        success2 = await close_position(exchange, symbol2, symbol2_pos['side'], symbol2_pos['amount'])
                        if success1 and success2:
                            print(f"{Fore.GREEN}{pair_key} çifti başarıyla kapatıldı.{Style.RESET_ALL}")
                            await send_notification(f"✅ Çift Kapatıldı: {pair_key}\nKâr/Zarar: {pair_pnl:.4f} USDT")
                            pairs_to_remove.append(pair_key)
                        else:
                            print(f"{Fore.RED}{pair_key} çifti tam olarak kapatılamadı. Binance panelini kontrol edin.{Style.RESET_ALL}")
                            await send_notification(f"❌ Çift Kapatılamadı: {pair_key}\nSebep: {symbol1 if not success1 else symbol2} pozisyonu kapatılamadı.")
                summary_data.append({
                    "Parite": pair_key,
                    "Kâr/Zarar (USDT)": f"{pair_pnl:.4f}",
                    "Aksiyon": "Manuel Kontrol",
                    "Neden": "Fiyat verisi eksik, Z-Skoru hesaplanamadı"
                })
                continue

            hedge_ratio = pair.get('hedge_ratio', 1.0)
            initial_z_score = pair.get('initial_z_score', None)
            timestamp = pair.get('timestamp', datetime.now(UTC).isoformat() + "Z")
            max_profit = pair.get('max_profit', 0.0)
            max_drawdown = pair.get('max_drawdown', 0.0)

            spread, current_z = calculate_spread_and_zscore(exchange, prices1, prices2, hedge_ratio)
            if current_z is None:
                print(f"{Fore.RED}{pair_key} için Z-score hesaplanamadı, atlanıyor.{Style.RESET_ALL}")
                continue

            df = pd.DataFrame({'prices1': prices1, 'prices2': prices2}).dropna()
            correlation = None
            if len(df) >= 20:
                correlation = np.corrcoef(df['prices1'].values, df['prices2'].values)[0, 1]
                logging.info(f"{pair_key} için korelasyon: {correlation:.4f}")
                if correlation < MIN_CORRELATION:
                    if pair_key not in correlation_warnings:
                        correlation_warnings[pair_key] = 1
                    else:
                        correlation_warnings[pair_key] += 1
                    
                    if correlation_warnings[pair_key] >= WARNING_THRESHOLD:
                        logging.warning(f"{pair_key} paritesinde düşük korelasyon ({correlation:.4f})")
                        await send_notification(
                            f"⚠️ Düşük Korelasyon Uyarısı: {pair_key}\n"
                            f"Korelasyon: {correlation:.4f}\n"
                            f"Pozisyonlarınızı gözden geçirin."
                        )
                else:
                    correlation_warnings[pair_key] = 0

            total_pnl += pair_pnl
            pair_pnl_dict[pair_key] = pair_pnl

            if pair_key not in pnl_history:
                pnl_history[pair_key] = []
            pnl_history[pair_key].append(pair_pnl)

            max_profit = max(max_profit, pair_pnl) if pair_pnl > 0 else max_profit
            max_drawdown = min(max_drawdown, pair_pnl) if pair_pnl < 0 else max_drawdown

            pair['max_profit'] = max_profit
            pair['max_drawdown'] = max_drawdown

            zscore_history = get_zscore_history(pair_key)
            zscore_history.append(current_z)
            zscore_history = zscore_history[-3:]
            with open(Z_SCORE_HISTORY_FILE, 'r', encoding='utf-8') as f:
                full_zscore_history = json.load(f) if os.path.exists(Z_SCORE_HISTORY_FILE) else {}
            full_zscore_history[pair_key] = zscore_history
            with open(Z_SCORE_HISTORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(full_zscore_history, f, indent=2, ensure_ascii=False)

            duration = datetime.now(UTC) - datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            days = duration.days
            hours, remainder = divmod(duration.seconds, 3600)
            minutes, _ = divmod(remainder, 60)

            prices1_vol = await fetch_historical_data(exchange, symbol1, days=30, min_data_points=MIN_DATA_POINTS_VOLATILITY)
            prices2_vol = await fetch_historical_data(exchange, symbol2, days=30, min_data_points=MIN_DATA_POINTS_VOLATILITY)
            volatility1 = calculate_volatility(prices1_vol.values if prices1_vol is not None else []) or 0
            volatility2 = calculate_volatility(prices2_vol.values if prices2_vol is not None else []) or 0
            volatility_diff = abs(volatility1 - volatility2)

            if volatility1 > 30 or volatility2 > 30:
                logging.warning(f"{pair_key} paritesinde yüksek volatilite: {symbol1}: {volatility1:.2f}%, {symbol2}: {volatility2:.2f}%")
                await send_notification(
                    f"⚠️ Yüksek Volatilite Uyarısı: {pair_key}\n"
                    f"{symbol1}: {volatility1:.2f}%, {symbol2}: {volatility2:.2f}%\n"
                    f"Pozisyonlarınızı gözden geçirin."
                )
            if volatility_diff > 15:
                logging.warning(f"{pair_key} paritesinde volatilite farkı %15’i aşıyor: {volatility_diff:.2f}%")
                await send_notification(
                    f"⚠️ Volatilite Farkı Uyarısı: {pair_key}\n"
                    f"Volatilite Farkı: {volatility_diff:.2f}% (%15’i aşıyor)\n"
                    f"Bu parite riskli olabilir, dikkatli olun."
                )

            zscore_change = 0.0
            if len(zscore_history) > 1:
                zscore_change = zscore_history[-1] - zscore_history[-2]
            
            distance_to_close = abs(current_z) - ZSCORE_CLOSE_THRESHOLD

            print(f"Parite: {Fore.BLUE}{pair_key}{Style.RESET_ALL}")
            zscore_color = Fore.BLUE if abs(current_z) <= ZSCORE_CLOSE_THRESHOLD else Fore.YELLOW if abs(current_z) <= 1.0 else ''
            print(f"Z-Skoru: {zscore_color}{current_z:.4f}{Style.RESET_ALL}")
            print(f"Z-Skoru Değişimi: {Fore.MAGENTA if abs(zscore_change) > 0.1 else ''}{zscore_change:+.4f}{Style.RESET_ALL}")
            print(f"Kapanma Eşiğine Mesafe: {zscore_color}{distance_to_close:.4f}{Style.RESET_ALL}")
            print(f"Kapanma Eşiği İlerlemesi: {plot_progress_bar(distance_to_close)}")
            
            initial_eval = evaluate_initial_z_score(initial_z_score)
            initial_color = Fore.GREEN if "ideal" in initial_eval.lower() else (Fore.RED if "riskli" in initial_eval.lower() else Fore.YELLOW)
            print(f"Başlangıç Z-Skoru: {initial_z_score if initial_z_score else 'Bilinmiyor'}")
            print(f"Değerlendirme: {initial_color}{initial_eval}{Style.RESET_ALL}")
            
            print(f"Z-Skoru Trendi (Son 3 Kontrol): {' -> '.join(map(lambda x: f'{x:.4f}', zscore_history))}")
            
            symbol1_color = Fore.GREEN if symbol1_pos['unrealized_pnl'] >= 0 else Fore.RED
            vol1_color = Fore.MAGENTA if volatility_diff > 15 or volatility1 > 30 else ''
            print(f"{symbol1}: {symbol1_color}{symbol1_pos['unrealized_pnl']:.4f} USDT{Style.RESET_ALL}, Volatilite: {vol1_color}{volatility1:.2f}%{Style.RESET_ALL}")
            
            symbol2_color = Fore.GREEN if symbol2_pos['unrealized_pnl'] >= 0 else Fore.RED
            vol2_color = Fore.MAGENTA if volatility_diff > 15 or volatility2 > 30 else ''
            print(f"{symbol2}: {symbol2_color}{symbol2_pos['unrealized_pnl']:.4f} USDT{Style.RESET_ALL}, Volatilite: {vol2_color}{volatility2:.2f}%{Style.RESET_ALL}")
            
            corr_color = Fore.RED if correlation and correlation < MIN_CORRELATION else ''
            print(f"Korelasyon: {corr_color}{correlation if correlation is not None else 'Bilinmiyor'}{Style.RESET_ALL}")
            
            print(f"Maksimum Kâr: {Fore.GREEN if max_profit > 0 else ''}{max_profit:.2f} USDT{Style.RESET_ALL}")
            print(f"Maksimum Zarar: {Fore.RED if max_drawdown < 0 else ''}{max_drawdown:.2f} USDT{Style.RESET_ALL}")
            
            pair_color = Fore.GREEN if pair_pnl >= 0 else Fore.RED
            print(f"Toplam Kâr/Zarar: {pair_color}{pair_pnl:.4f} USDT{Style.RESET_ALL}")
            print(f"Pozisyon {days} gün, {hours} saat, {minutes} dakika süredir açık")

            comment = f"Z-skoru {'0.3\'e yaklaşıyor, dikkatli izlenmeli' if distance_to_close <= 1.0 else '0.3\'e uzak, izlemeye devam edilebilir'}."
            if abs(zscore_change) > 0.1:
                comment += f" Ancak Z-skoru hızla değişiyor ({zscore_change:+.4f})."
            
            suggestion = ""
            if pair_pnl > 0:
                profitable_pairs.append((pair_key, pair_pnl, symbol1, symbol1_pos, symbol2, symbol2_pos))
                if abs(current_z) <= ZSCORE_CLOSE_THRESHOLD:
                    suggestion += f"Z-skoru kapanma eşiğine ulaştı ({current_z:.4f}), kâr realizasyonu için kapatmayı değerlendirin."
                elif distance_to_close <= 1.0:
                    suggestion += "Z-skoru kapanma eşiğine yakın, kâr realizasyonu için kapatmayı değerlendirin."
                else:
                    suggestion += f"Kâr var ({pair_pnl:.2f} USDT), izlemeye devam edebilirsiniz."
                    if max_profit > 0 and pair_pnl < max_profit * 0.5:
                        suggestion += f" Maksimum kârın ({max_profit:.2f} USDT) %50’sinden fazla düşüş var, kâr realizasyonu önerilir."
            else:
                suggestion += "Zarar var, izlemeye devam edebilirsiniz. Z-skoru kapanma eşiğine ulaşırsa uyarı gönderilecek."

            if abs(current_z) > ZSCORE_UPPER_THRESHOLD:
                suggestion += f" Z-skoru açılıyor, spread’in kapanması daha uzun sürebilir."
            if volatility_diff > 15:
                suggestion += f" Volatilite farkı %15’i aşıyor, bu parite riskli olabilir."
            if volatility1 > 30 or volatility2 > 30:
                suggestion += f" Yüksek volatilite, fiyat hareketleri öngörülemez olabilir."
            if correlation and abs(correlation) < MIN_CORRELATION:
                suggestion += f" Korelasyon düşük (< {MIN_CORRELATION}), bu parite riskli olabilir."

            print(f"Yorum: {comment}")
            print(f"Öneri: {Fore.YELLOW}{suggestion}{Style.RESET_ALL}")

            if abs(current_z) <= ZSCORE_CLOSE_THRESHOLD and pair_pnl > 0:
                print(f"{Fore.BLUE}{pair_key}: Z-Skoru kapanma eşiğine ulaştı ({current_z:.4f}), kârda ({pair_pnl:.4f} USDT).{Style.RESET_ALL}")
                message = (f"🚨 Kapanma Sinyali: {pair_key}\n"
                           f"Z-Skoru: {current_z:.4f}\n"
                           f"Kâr/Zarar: {pair_pnl:.4f} USDT\n"
                           f"Spread: {spread[-1]:.4f} (Min: {np.min(spread):.4f}, Max: {np.max(spread):.4f})\n"
                           f"Kapatma için onay gerekiyor.")
                await send_notification(message)
                confirm = await async_input_with_timeout(
                    f"{pair_key} için Z-Skoru kapanma eşiğine ulaştı ({current_z:.4f}), kârda ({pair_pnl:.4f} USDT), pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="hayır"
                )
                if confirm == 'evet':
                    success1 = await close_position(exchange, symbol1, symbol1_pos['side'], symbol1_pos['amount'])
                    success2 = await close_position(exchange, symbol2, symbol2_pos['side'], symbol2_pos['amount'])
                    if success1 and success2:
                        print(f"{Fore.GREEN}{pair_key} çifti başarıyla kapatıldı.{Style.RESET_ALL}")
                        await send_notification(f"✅ Çift Kapatıldı: {pair_key}\nKâr/Zarar: {pair_pnl:.4f} USDT")
                        pairs_to_remove.append(pair_key)
                    else:
                        print(f"{Fore.RED}{pair_key} çifti tam olarak kapatılamadı. Binance panelini kontrol edin.{Style.RESET_ALL}")
                        await send_notification(f"❌ Çift Kapatılamadı: {pair_key}\nSebep: {symbol1 if not success1 else symbol2} pozisyonu kapatılamadı.")
            
            elif abs(current_z) <= ZSCORE_CLOSE_THRESHOLD and pair_pnl <= 0:
                if pair_key in notification_history:
                    last_notified = notification_history[pair_key]
                    if (current_time - last_notified).total_seconds() < NOTIFICATION_COOLDOWN:
                        logging.info(f"{pair_key} için bildirim atlanıyor.")
                    else:
                        message = (f"⚠️ Z-Skoru Düşük: {pair_key}\n"
                                   f"Z-Skoru: {current_z:.4f}\n"
                                   f"Kâr/Zarar: {pair_pnl:.4f} USDT\n"
                                   f"Spread: {spread[-1]:.4f} (Min: {np.min(spread):.4f}, Max: {np.max(spread):.4f})\n"
                                   f"Manuel kontrol edin.")
                        await send_notification(message)
                        notification_history[pair_key] = current_time
                else:
                    message = (f"⚠️ Z-Skoru Düşük: {pair_key}\n"
                               f"Z-Skoru: {current_z:.4f}\n"
                               f"Kâr/Zarar: {pair_pnl:.4f} USDT\n"
                               f"Spread: {spread[-1]:.4f} (Min: {np.min(spread):.4f}, Max: {np.max(spread):.4f})\n"
                               f"Manuel kontrol edin.")
                    await send_notification(message)
                    notification_history[pair_key] = current_time

            elif pair_pnl > AUTO_CLOSE_PROFIT_THRESHOLD:
                confirm = await async_input_with_timeout(
                    f"{pair_key} çiftinde kâr var ({pair_pnl:.4f} USDT, eşik: {AUTO_CLOSE_PROFIT_THRESHOLD} USDT), pozisyonları kapatmak istiyor musunuz? (Evet/Hayır): ",
                    timeout=60,
                    default="hayır"
                )
                if confirm == 'evet':
                    success1 = await close_position(exchange, symbol1, symbol1_pos['side'], symbol1_pos['amount'])
                    success2 = await close_position(exchange, symbol2, symbol2_pos['side'], symbol2_pos['amount'])
                    if success1 and success2:
                        print(f"{Fore.GREEN}{pair_key} çifti başarıyla kapatıldı.{Style.RESET_ALL}")
                        await send_notification(f"✅ Çift Kapatıldı: {pair_key}\nKâr/Zarar: {pair_pnl:.4f} USDT")
                        pairs_to_remove.append(pair_key)
                    else:
                        print(f"{Fore.RED}{pair_key} çifti tam olarak kapatılamadı. Binance panelini kontrol edin.{Style.RESET_ALL}")
                        await send_notification(f"❌ Çift Kapatılamadı: {pair_key}\nSebep: {symbol1 if not success1 else symbol2} pozisyonu capatılamadı.")

            print("-" * 30)

            action = ""
            reason = ""
            if pair_pnl > 0:
                if abs(current_z) <= ZSCORE_CLOSE_THRESHOLD:
                    action = "Kâr Al Kapat"
                    reason = f"Z-skoru kapanma eşiğine ulaştı ({current_z:.4f})"
                elif max_profit > 0 and pair_pnl < max_profit * 0.5:
                    action = "Kâr Al Kapat"
                    reason = "Maksimum kârın %50’sinden fazla düşüş var"
                elif distance_to_close <= 1.0:
                    action = "Kâr Al Kapat"
                    reason = "Kâr var, Z-skoru kapanma eşiğine yakın"
                else:
                    action = "Takip Et"
                    reason = "Kâr var, Z-skoru yüksek"
            else:
                action = "Takip Et"
                reason = "Zarar var, izlemeye devam edin"
                
            summary_data.append({
                "Parite": pair_key,
                "Kâr/Zarar (USDT)": f"{pair_pnl:.4f}",
                "Aksiyon": action,
                "Neden": reason
            })

        if profitable_pairs:
            print("\nKârda Olan Pozisyonlar:")
            for pair_key, pair_pnl, _, _, _, _ in profitable_pairs:
                print(f"  {pair_key}: {Fore.GREEN}{pair_pnl:.4f} USDT kârda{Style.RESET_ALL}")
            await send_notification(
                f"💰 Kârda Olan Pozisyonlar Tespit Edildi\n"
                f"Pariteler: {', '.join([pair_key for pair_key, _, _, _, _, _ in profitable_pairs])}\n"
                f"Toplam Kâr: {sum([pair_pnl for _, pair_pnl, _, _, _, _ in profitable_pairs]):.4f} USDT\n"
                f"Kâr realizasyonu yapmayı değerlendirin."
            )

        if pairs_to_remove:
            open_pairs = get_open_pairs()
            pairs_to_keep = [p for p in open_pairs if f"{p['symbol1']}-{p['symbol2']}" not in pairs_to_remove]
            save_open_pairs(pairs_to_keep)
            for pair_key in pairs_to_remove:
                logging.info(f"{pair_key} paritesi open_pairs.json'dan kaldırıldı.")

        broken_positions = await check_broken_positions(exchange, open_pairs)

        print(f"Takip Edilen Pozisyonların Toplam Kâr/Zararı: {Fore.GREEN if total_pnl >= 0 else Fore.RED}{total_pnl:.4f} USDT{Style.RESET_ALL}")
        
        overall_pnl = total_pnl
        total_comment = "Genel olarak kâr var, izlemeye devam edilebilir."
        if overall_pnl < 0:
            total_comment = "Genel olarak zarar var, pozisyonlar gözden geçirilmeli."
        elif abs(overall_pnl) < 5:
            total_comment = "Kâr/zarar düşük, piyasa hareketleri izlenmeli."
        print(f"Genel Yorum: {Fore.YELLOW}{total_comment}{Style.RESET_ALL}")

        if summary_data:
            print("\n=== Yönetici Özeti ===")
            table_data = [[d["Parite"], d["Kâr/Zarar (USDT)"], d["Aksiyon"], d["Neden"]] for d in summary_data]
            
            for pos in broken_positions:
                pos_pnl = pos['unrealized_pnl']
                pair_info = f" (Potansiyel Parite: {pos['potential_pair']})" if pos.get('potential_pair') else ""
                table_data.append([
                    f"{pos['symbol']}{pair_info}",
                    f"{pos_pnl:.4f}",
                    "Manuel Kontrol",
                    "Bozulmuş pozisyon, Binance üzerinden kontrol edin"
                ])
            
            print(tabulate(table_data, headers=["Parite", "Kâr/Zarar (USDT)", "Aksiyon", "Neden"], tablefmt="grid"))
            print("=====================\n")

        countdown_task_obj = asyncio.create_task(countdown_task(CHECK_INTERVAL_SECONDS))
        user_input = await async_input_with_timeout(
            "",
            timeout=CHECK_INTERVAL_SECONDS,
            default=None
        )

        if user_input == 'q':
            countdown_task_obj.cancel()
            try:
                await countdown_task_obj
            except asyncio.CancelledError:
                pass
            print("\nProgramdan çıkılıyor...")
            await send_notification("Monitor.py durduruldu.")
            return
        elif user_input == 'y':
            countdown_task_obj.cancel()
            try:
                await countdown_task_obj
            except asyncio.CancelledError:
                pass
            print("\nDöngü yeniden başlatılıyor...")
            continue

        try:
            await countdown_task_obj
        except asyncio.CancelledError:
            pass

async def main():
    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        print(f"{Fore.RED}HATA: api_keys.txt dosyası bulunamadı veya formatı yanlış!{Style.RESET_ALL}")
        return

    exchange = None
    try:
        exchange = await get_futures_exchange(api_key, api_secret)
        await monitor_positions(exchange)
    except Exception as e:
        print(f"{Fore.RED}HATA: İşlem sırasında hata oluştu. Detay: {e}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Öneri: Lütfen 'aiodns' kütüphanesini kurun (`pip install aiodns`) ve internet bağlantınızı kontrol edin.{Style.RESET_ALL}")
        logging.error(f"İşlem sırasında hata: {e}")
    finally:
        if exchange is not None:
            try:
                await exchange.close()
                logging.info("Binance Futures bağlantısı kapatıldı.")
            except Exception as e:
                logging.error(f"Bağlantı kapatılırken hata: {e}")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nProgram kullanıcı tarafından durduruldu.")
        logging.info("Program kullanıcı tarafından durduruldu.")