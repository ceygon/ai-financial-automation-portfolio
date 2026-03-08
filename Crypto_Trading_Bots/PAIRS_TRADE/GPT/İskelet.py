# V10_Pairs_Trading.py

# -----------------------
# 📌 GEREKLİ KÜTÜPHANELER
# -----------------------
import asyncio
import logging
import json
import os
import sys
import warnings
from datetime import datetime, timedelta, timezone

import ccxt.async_support as ccxt
import numpy as np
import pandas as pd
import pytz
from colorama import Fore, Style, init
import telegram

# Windows uyumluluğu
if sys.platform.startswith('win'):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Colorama başlat
init(autoreset=True)

# Uyarıları bastır
warnings.filterwarnings("ignore")

# -----------------------
# 📌 LOG AYARLARI
# -----------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("resultsabacus/v10_trading.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# -----------------------
# 📌 SABİTLER
# -----------------------
RESULTS_DIR = "resultsabacus"
CACHE_DIR = "cache"
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs.json")
AUDIT_LOG_FILE = os.path.join(RESULTS_DIR, "audit_log.txt")
TIMEFRAME = '1d'
ZSCORE_THRESHOLD = 1.8
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_DATA_POINTS = 30
STOPLOSS_THRESHOLD = -10.0  # USDT bazlı
TAKEPROFIT_THRESHOLD = 10.0  # USDT bazlı
SLIPPAGE_TOLERANCE = 0.01  # %1
TELEGRAM_CHAT_ID = '1647470077'
TELEGRAM_TOKEN = '7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0'

# Klasörleri oluştur
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

# Türkçe ay isimleri
turkish_months = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
    7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
}

# -----------------------
# 📌 FONKSİYONLAR: TEMEL ARAÇLAR
# -----------------------

def format_turkish_datetime(dt):
    turkey_tz = pytz.timezone("Europe/Istanbul")
    turkey_time = dt.astimezone(turkey_tz)
    return (
        f"{turkey_time.day} {turkish_months[turkey_time.month]} {turkey_time.year} "
        f"{turkey_time.hour:02d}:{turkey_time.minute:02d}:{turkey_time.second:02d}"
    )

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

async def send_notification(message):
    try:
        bot = telegram.Bot(token=TELEGRAM_TOKEN)
        await bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
        logging.info(f"Telegram bildirimi gönderildi: {message}")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilemedi: {e}")

async def get_exchange():
    api_key, api_secret = read_api_keys()
    exchange = ccxt.binance({
        'apiKey': api_key,
        'secret': api_secret,
        'enableRateLimit': True,
        'options': {'defaultType': 'future'}
    })
    await exchange.load_markets()
    logging.info("Binance Futures bağlantısı başarılı.")
    return exchange

# -----------------------
# 📌 CACHE YÖNETİMİ
# -----------------------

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

def cleanup_cache(max_age_hours=24):
    now = datetime.now(timezone.utc)
    deleted_files = 0
    for filename in os.listdir(CACHE_DIR):
        path = os.path.join(CACHE_DIR, filename)
        if os.path.isfile(path):
            mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
            if (now - mtime) > timedelta(hours=max_age_hours):
                os.remove(path)
                deleted_files += 1
    logging.info(f"Önbellekten {deleted_files} eski dosya silindi.")

# -----------------------
# 📌 BOŞ FONKSİYONLAR (Sonra dolduracağız)
# -----------------------

async def scan_pairs(exchange):
    print(f"{Fore.CYAN}Pariteler taranıyor...{Style.RESET_ALL}")
    # TODO: Buraya tarama kodları yazılacak

async def open_position(exchange, pair_info):
    print(f"{Fore.GREEN}{pair_info} için pozisyon açılıyor...{Style.RESET_ALL}")
    # TODO: Emir açma işlemleri yapılacak

async def monitor_positions(exchange):
    print(f"{Fore.YELLOW}Pozisyonlar izleniyor...{Style.RESET_ALL}")
    # TODO: Açık pozisyonlar izlenecek

# -----------------------
# 📌 ANA ÇALIŞMA FONKSİYONU
# -----------------------

async def main():
    print(f"{Fore.MAGENTA}V10 Enhanced Pairs Trading Başlatılıyor...{Style.RESET_ALL}")
    exchange = await get_exchange()

    while True:
        print("\n" + "-"*50)
        print(f"{Fore.BLUE}İşlem Menüsü:{Style.RESET_ALL}")
        print("1. Pariteleri Tara")
        print("2. Pozisyonları İzle")
        print("3. Cache Temizle")
        print("4. Çıkış")
        choice = input("Seçiminiz (1-4): ").strip()

        if choice == "1":
            await scan_pairs(exchange)
        elif choice == "2":
            await monitor_positions(exchange)
        elif choice == "3":
            cleanup_cache()
            print(f"{Fore.GREEN}Cache temizlendi.{Style.RESET_ALL}")
        elif choice == "4":
            print("Çıkış yapılıyor...")
            await exchange.close()
            break
        else:
            print(f"{Fore.RED}Geçersiz seçim!{Style.RESET_ALL}")

# -----------------------
# 📌 PROGRAM BAŞLAT
# -----------------------
if __name__ == "__main__":
    asyncio.run(main())
