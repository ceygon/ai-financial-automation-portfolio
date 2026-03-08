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
from io import BytesIO
import base64
import aiohttp
import tempfile
import shutil

# Windows için asyncio politikası
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Colorama ve uyarı ayarları
init()
warnings.filterwarnings("ignore")

# =============================================================================
# CONFIG LOADING - YAPILANDIRMA YÜKLEME
# =============================================================================

def load_config():
    """Config dosyasından ayarları yükle"""
    # Script'in bulunduğu dizinde config.json ara
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_file = os.path.join(script_dir, "config.json")
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        logging.info("Config dosyası başarıyla yüklendi")
        return config
    except FileNotFoundError:
        logging.error(f"Config dosyası bulunamadı: {config_file}")
        print(f"❌ {config_file} dosyası bulunamadı! Lütfen config.json dosyasını oluşturun.")
        return None
    except json.JSONDecodeError as e:
        logging.error(f"Config dosyası JSON formatında değil: {e}")
        print(f"❌ Config dosyası bozuk! JSON formatını kontrol edin.")
        return None
    except Exception as e:
        logging.error(f"Config yükleme hatası: {e}")
        return None

# Global config
CONFIG = load_config()
if CONFIG is None:
    print("⚠️ Config yüklenemedi, program sonlandırılıyor...")
    sys.exit(1)

# =============================================================================
# SAFE FILE OPERATIONS - GÜVENLİ DOSYA İŞLEMLERİ
# =============================================================================

def safe_write_json(file_path, data):
    """JSON dosyasını güvenli şekilde yaz (atomic write)"""
    try:
        # Geçici dosya oluştur
        temp_file = tempfile.NamedTemporaryFile(
            mode='w', 
            delete=False, 
            encoding='utf-8',
            dir=os.path.dirname(file_path),
            suffix='.tmp'
        )
        
        # Geçici dosyaya yaz
        json.dump(data, temp_file, ensure_ascii=False, indent=2)
        temp_file.flush()
        os.fsync(temp_file.fileno())  # Disk'e yazmayı zorla
        temp_file.close()
        
        # Atomik taşıma - Windows'ta rename kullan
        if os.path.exists(file_path):
            backup_path = file_path + '.backup'
            shutil.copy2(file_path, backup_path)  # Backup oluştur
        
        shutil.move(temp_file.name, file_path)
        
        # Backup'ı sil (başarılı ise)
        backup_path = file_path + '.backup'
        if os.path.exists(backup_path):
            os.remove(backup_path)
        
        logging.debug(f"JSON dosyası güvenli şekilde yazıldı: {file_path}")
        return True
        
    except Exception as e:
        logging.error(f"Güvenli JSON yazma hatası ({file_path}): {e}")
        # Geçici dosyayı temizle
        try:
            if 'temp_file' in locals() and os.path.exists(temp_file.name):
                os.remove(temp_file.name)
        except:
            pass
        
        # Backup'tan geri yükle
        backup_path = file_path + '.backup'
        if os.path.exists(backup_path):
            try:
                shutil.copy2(backup_path, file_path)
                logging.info(f"Backup'tan geri yüklendi: {file_path}")
            except Exception as backup_error:
                logging.error(f"Backup geri yükleme hatası: {backup_error}")
        
        return False

# =============================================================================
# MODE CONFIGURATION - MOD YAPILANDIRMASI
# =============================================================================

# Program modları - Sadece Demo ve Monitor Only
TRADING_MODES = {
    "demo": {
        "name": "Demo Mode (Sanal Para + Yeni İşlemler)",
        "description": "Gerçek verilerle sanal para ile test + Yeni işlem aç",
        "requires_api": False,
        "initial_balance": 10000.0
    },
    "monitor_only": {
        "name": "Monitor Only (Sadece Takip Et)",
        "description": "Açık pozisyonları takip et, yeni işlem açma",
        "requires_api": False,
        "initial_balance": None
    }
}

# Kullanıcıdan mode seçimi al
def select_trading_mode():
    print("\n" + "=" * 80)
    print(" " * 20 + "PAIRS TRADING PROGRAMI V9 ENHANCED")
    print("=" * 80)
    print("\nTRADING MODLARI:")
    
    for i, (mode_key, mode_info) in enumerate(TRADING_MODES.items(), 1):
        status = "API Gerektirmez" if not mode_info["requires_api"] else "API Gerektirir"
        print(f"{i}. {mode_info['name']} - {mode_info['description']} ({status})")
    
    while True:
        try:
            choice = input(f"\nSeçiminiz (1-{len(TRADING_MODES)}): ").strip()
            choice_idx = int(choice) - 1
            
            if 0 <= choice_idx < len(TRADING_MODES):
                selected_mode = list(TRADING_MODES.keys())[choice_idx]
                print(f"✅ {TRADING_MODES[selected_mode]['name']} seçildi")
                return selected_mode
            else:
                print(f"❌ Geçersiz seçim! Lütfen 1-{len(TRADING_MODES)} arası bir sayı girin.")
        except ValueError:
            print("❌ Geçersiz giriş! Lütfen sadece sayı girin.")

# Global mode değişkeni
SELECTED_MODE = None
DEMO_MODE = None

# API anahtarları okuma
def read_api_keys(file_path='api_keys.txt'):
    """API anahtarlarını txt dosyasından okur."""
    try:
        with open(file_path, 'r') as f:
            lines = f.readlines()
            api_key = None
            api_secret = None
            
            for line in lines:
                if '=' in line:
                    key, value = line.strip().split('=', 1)
                    if 'apiKey' in key or 'API_KEY' in key:
                        api_key = value
                    elif 'secret' in key or 'API_SECRET' in key:
                        api_secret = value
            
            return api_key, api_secret
    except Exception as e:
        logging.error(f"API anahtarları okunamadı: {e}")
        return None, None

# =============================================================================
# DEMO MODE CONFIGURATION - SANAL İŞLEM MODU
# =============================================================================
DEMO_MODE = True  # Demo modunu aktif/pasif yapmak için

# Demo mode ayarları - Config dosyasından yükleniyor
DEMO_CONFIG = CONFIG["demo_config"]

# Klasör ve dosya tanımları
RESULTS_DIR = "V9_Enhanced_Database"
CACHE_DIR = "cache"

# Klasörleri oluştur (logging ayarlarından önce)
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

# Loglama ayarları
log_level = logging.INFO if DEMO_CONFIG["enable_logging"] else logging.WARNING
logging.basicConfig(
    level=log_level,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(
            "V9_Enhanced_Database/pairs_trading_v9_DEMO.log", encoding="utf-8"
        ),
        logging.StreamHandler(),
    ],
)

# Dosya tanımları
OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")
VIRTUAL_PORTFOLIO_FILE = os.path.join(RESULTS_DIR, "virtual_portfolio.json")
TRADE_HISTORY_FILE = os.path.join(RESULTS_DIR, "trade_history_DEMO.json")
CORRELATION_HISTORY_FILE = os.path.join(RESULTS_DIR, "correlation_history_DEMO.json")

# Cache ayarları
CACHE_FILE = "price_data_cache_DEMO.pkl"
CACHE_DURATION_HOURS = 4

# Profil tanımları - Eski prompt'taki sıkı kriterler
PROFILES = {
    "strict": {
        "MIN_CORRELATION": 0.75,
        "MAX_P_VALUE": 0.05,
        "ZSCORE_THRESHOLD": 2.0,
        "MIN_BACKTEST_PNL": 10.0,
        "HEDGE_STABILITY_THRESHOLD": 0.15,
        "CORRELATION_WINDOW": 60,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
    "enhanced": {  # Orta seviye kriterler
        "MIN_CORRELATION": 0.5,
        "MAX_P_VALUE": 0.15,
        "ZSCORE_THRESHOLD": 1.5,
        "MIN_BACKTEST_PNL": 2.0,
        "HEDGE_STABILITY_THRESHOLD": 0.2,
        "CORRELATION_WINDOW": 30,
        "RECENT_CORR_THRESHOLD": 0.1,
    },
    "balanced": {
        "MIN_CORRELATION": 0.3,
        "MAX_P_VALUE": 0.5,
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": -0.5,
        "HEDGE_STABILITY_THRESHOLD": 2.0,
        "CORRELATION_WINDOW": 8,
        "RECENT_CORR_THRESHOLD": 0.3,
    },
    "aggressive": {
        "MIN_CORRELATION": 0.3,
        "MAX_P_VALUE": 0.5,
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": 0.2,
        "HEDGE_STABILITY_THRESHOLD": 1.0,
        "CORRELATION_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.3,
    },
}

# Profil seçimi - Kullanıcıdan alınacak
def select_trading_profile():
    """Trading profili seçimi"""
    print("\n" + "=" * 80)
    print(" " * 25 + "📊 TRADİNG PROFİLLERİ")
    print("=" * 80)
    
    for i, (profile_key, profile_data) in enumerate(PROFILES.items(), 1):
        print(f"{i}. {profile_key.upper()} Profil:")
        print(f"   • Min Korelasyon: {profile_data['MIN_CORRELATION']}")
        print(f"   • Z-Score Eşiği: {profile_data['ZSCORE_THRESHOLD']}")
        print(f"   • Max P-Value: {profile_data['MAX_P_VALUE']}")
        print(f"   • Risk Seviyesi: {'Düşük' if profile_key == 'strict' else 'Orta' if profile_key == 'enhanced' else 'Yüksek'}")
        print()
    
    while True:
        try:
            choice = input(f"Hangi profili kullanmak istiyorsunuz? (1-{len(PROFILES)}): ").strip()
            choice_idx = int(choice) - 1
            
            if 0 <= choice_idx < len(PROFILES):
                selected_profile = list(PROFILES.keys())[choice_idx]
                print(f"✅ {selected_profile.upper()} profil seçildi")
                return selected_profile
            else:
                print(f"❌ Geçersiz seçim! Lütfen 1-{len(PROFILES)} arası bir sayı girin.")
        except ValueError:
            print("❌ Geçersiz giriş! Lütfen sadece sayı girin.")
        except (KeyboardInterrupt, EOFError):
            print("\n✅ Varsayılan profil (enhanced) seçildi.")
            return "enhanced"

ACTIVE_PROFILE = None  # Main'de seçilecek

# Profil değerleri - Main'de yüklenecek
MIN_CORRELATION = None
MAX_P_VALUE = None
ZSCORE_THRESHOLD = None
MIN_BACKTEST_PNL = None
HEDGE_STABILITY_THRESHOLD = None
CORRELATION_WINDOW = None
RECENT_CORR_THRESHOLD = None

# Sabitler - Config dosyasından yükleniyor
TIMEFRAME = "1d"
FEE_RATE = CONFIG["trading_parameters"]["fee_rate"]
ZSCORE_CLOSE_THRESHOLD = CONFIG["trading_parameters"]["zscore_close_threshold"]
MIN_DATA_POINTS = CONFIG["trading_parameters"]["min_data_points"]
MAX_LEVERAGE = CONFIG["trading_parameters"]["max_leverage"]
MIN_LEVERAGE = CONFIG["trading_parameters"]["min_leverage"]

# GELİŞMİŞ RİSK YÖNETİMİ SABITLERI
DAILY_PORTFOLIO_RISK_PERCENT = 5.0    # Günlük toplam portföy riski %5
MAX_SINGLE_TRADE_RISK_PERCENT = 20.0  # Tek işlem için maksimum margin kaybı %20
EMERGENCY_TOTAL_LOSS_PERCENT = 10.0   # Acil durum: Toplam portföy kaybı %10'da tüm işlemleri kapat
HEDGE_RATIO_MIN = 0.005
HEDGE_RATIO_MAX = 200.0
MAX_POSITION_PER_SYMBOL = CONFIG["risk_management"]["max_position_per_symbol"]
SLIPPAGE_TOLERANCE = CONFIG["trading_parameters"]["slippage_tolerance"]
MIN_POSITION_SIZE = CONFIG["risk_management"]["min_position_size"]
POSITION_TIME_LIMIT_HOURS = CONFIG["risk_management"]["position_time_limit_hours"]
STOP_LOSS_MULTIPLIER = CONFIG["risk_management"]["stop_loss_multiplier"]
TAKE_PROFIT_THRESHOLD = CONFIG["risk_management"]["take_profit_threshold"]
NOTIFICATION_THRESHOLD = 5.0

# =============================================================================
# VIRTUAL PORTFOLIO MANAGEMENT - SANAL PORTFÖY YÖNETİMİ
# =============================================================================

class VirtualPortfolio:
    def __init__(self, initial_balance=10000.0):
        self.balance = initial_balance
        self.initial_balance = initial_balance
        self.positions = {}
        self.trade_history = []
        self.pnl_history = []
        self.total_pnl = 0.0
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.load_portfolio()
    
    def load_portfolio(self):
        """Sanal portföyü diskten yükle"""
        try:
            if os.path.exists(VIRTUAL_PORTFOLIO_FILE):
                with open(VIRTUAL_PORTFOLIO_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.balance = data.get("balance", self.initial_balance)
                    self.positions = data.get("positions", {})
                    self.trade_history = data.get("trade_history", [])
                    self.pnl_history = data.get("pnl_history", [])
                    self.total_pnl = data.get("total_pnl", 0.0)
                    self.total_trades = data.get("total_trades", 0)
                    self.winning_trades = data.get("winning_trades", 0)
                    self.losing_trades = data.get("losing_trades", 0)
                    logging.info(f"Sanal portföy yüklendi: Bakiye={self.balance:.2f} USDT, Açık pozisyonlar={len(self.positions)}")
        except Exception as e:
            logging.error(f"Sanal portföy yüklenirken hata: {e}")
    
    def save_portfolio(self):
        """Sanal portföyü diske kaydet - Güvenli şekilde"""
        try:
            portfolio_data = {
                "balance": self.balance,
                "positions": self.positions,
                "trade_history": self.trade_history,
                "pnl_history": self.pnl_history,
                "total_pnl": self.total_pnl,
                "total_trades": self.total_trades,
                "winning_trades": self.winning_trades,
                "losing_trades": self.losing_trades,
                "last_updated": datetime.now().isoformat()
            }
            
            # Güvenli JSON yazma kullan
            if safe_write_json(VIRTUAL_PORTFOLIO_FILE, portfolio_data):
                logging.info("Sanal portföy güvenli şekilde kaydedildi")
            else:
                logging.error("Sanal portföy kaydedilemedi")
                
        except Exception as e:
            logging.error(f"Sanal portföy kaydedilirken hata: {e}")
    
    def open_position(self, symbol, side, amount, price, leverage=1):
        """Sanal pozisyon aç"""
        position_id = f"{symbol}_{side}_{int(time.time())}"
        position = {
            "symbol": symbol,
            "side": side,  # "long" or "short"
            "amount": amount,
            "entry_price": price,
            "leverage": leverage,
            "margin": amount / leverage,
            "timestamp": datetime.now().isoformat(),
            "pnl": 0.0
        }
        
        required_margin = position["margin"]
        if self.balance < required_margin:
            logging.warning(f"Yetersiz bakiye: Gerekli={required_margin:.2f}, Mevcut={self.balance:.2f}")
            return None
        
        self.balance -= required_margin
        self.positions[position_id] = position
        self.save_portfolio()
        
        logging.info(f"Sanal pozisyon açıldı: {symbol} {side.upper()} {amount:.2f} @ {price:.4f}")
        return position_id
    
    def close_position(self, position_id, current_price):
        """Sanal pozisyon kapat"""
        if position_id not in self.positions:
            logging.warning(f"Pozisyon bulunamadı: {position_id}")
            return None
        
        position = self.positions[position_id]
        entry_price = position["entry_price"]
        amount = position["amount"]
        side = position["side"]
        leverage = position["leverage"]
        
        # PnL hesapla
        if side == "long":
            pnl = (current_price - entry_price) * amount * leverage
        else:  # short
            pnl = (entry_price - current_price) * amount * leverage
        
        # Fee hesapla
        fee = amount * FEE_RATE * 2  # Açış ve kapanış fee'si
        net_pnl = pnl - fee
        
        # Bakiyeyi güncelle
        self.balance += position["margin"] + net_pnl
        
        # İstatistikleri güncelle
        self.total_pnl += net_pnl
        self.total_trades += 1
        if net_pnl > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1
        
        # Trade history'e ekle
        trade_record = {
            "position_id": position_id,
            "symbol": position["symbol"],
            "side": position["side"],
            "amount": amount,
            "entry_price": entry_price,
            "exit_price": current_price,
            "leverage": leverage,
            "pnl": net_pnl,
            "fee": fee,
            "entry_time": position["timestamp"],
            "exit_time": datetime.now().isoformat()
        }
        self.trade_history.append(trade_record)
        
        # Pozisyonu kaldır
        del self.positions[position_id]
        self.save_portfolio()
        
        logging.info(f"Sanal pozisyon kapatıldı: {position['symbol']} {side.upper()} PnL={net_pnl:.2f} USDT")
        return trade_record
    
    def get_position_pnl(self, position_id, current_price):
        """Pozisyon PnL'ini hesapla"""
        if position_id not in self.positions:
            return 0.0
        
        position = self.positions[position_id]
        entry_price = position["entry_price"]
        amount = position["amount"]
        side = position["side"]
        leverage = position["leverage"]
        
        if side == "long":
            pnl = (current_price - entry_price) * amount * leverage
        else:  # short
            pnl = (entry_price - current_price) * amount * leverage
        
        return pnl
    
    def get_portfolio_summary(self):
        """Portföy özetini döndür"""
        total_margin = sum(pos["margin"] for pos in self.positions.values())
        unrealized_pnl = 0.0  # Bu gerçek fiyatlarla hesaplanacak
        
        win_rate = (self.winning_trades / self.total_trades * 100) if self.total_trades > 0 else 0
        
        return {
            "balance": self.balance,
            "total_margin": total_margin,
            "free_balance": self.balance,
            "total_pnl": self.total_pnl,
            "unrealized_pnl": unrealized_pnl,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": win_rate,
            "open_positions": len(self.positions)
        }

# Global virtual portfolio instance - Main'de tanımlanacak
virtual_portfolio = None

# =============================================================================
# BINANCE PUBLIC API FUNCTIONS - HESAP BİLGİSİ GEREKTİRMEZ
# =============================================================================

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(2))
async def get_exchange(api_key=None, api_secret=None, mode="demo"):
    """Mode'a göre exchange bağlantısı oluştur"""
    try:
        if mode == "demo":
            # Public API - Demo mode
            exchange = ccxt.binance({
                'apiKey': None,
                'secret': None,
                'timeout': 30000,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'future',
                }
            })
            await exchange.load_markets()
            logging.info("Demo Mode: Binance Public API bağlantısı başarılı")
        else:
            # Authenticated API - Live/Monitor mode
            if not api_key or not api_secret:
                raise ValueError("Live/Monitor mode için API anahtarları gerekli")
            
            exchange = ccxt.binance({
                'apiKey': api_key,
                'secret': api_secret,
                'timeout': 30000,
                'enableRateLimit': True,
                'options': {
                    'defaultType': 'future',
                }
            })
            await exchange.load_markets()
            exchange.check_required_credentials()
            logging.info(f"{mode.upper()} Mode: Binance Futures API bağlantısı başarılı")
        
        return exchange
    except Exception as e:
        logging.error(f"Exchange bağlantı hatası ({mode} mode): {e}")
        return None

async def get_public_exchange():
    """Legacy support - Public API bağlantısı"""
    return await get_exchange(mode="demo")

async def get_futures_symbols_enhanced(exchange, mode="demo", limit=60):
    """Mode'a göre futures sembollerini çek"""
    try:
        markets = exchange.markets
        futures_symbols = []
        
        logging.info(f"Toplam {len(markets)} market bulundu ({mode} mode)")
        
        # Futures marketleri filtrele
        for symbol, market in markets.items():
            if (market.get('type') == 'future' and 
                market.get('active') and 
                market.get('quote') == 'USDT' and
                '/USDT' in symbol and
                ':' not in symbol and
                not symbol.endswith('_PERP')):
                
                clean_symbol = symbol.replace('/USDT', '')
                futures_symbols.append(clean_symbol)
        
        logging.info(f"Bulunan futures sembol sayısı: {len(futures_symbols)}")
        
        if len(futures_symbols) < 20:
            # Yeterli futures sembol yoksa fallback popüler coinleri kullan
            priority_symbols = ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'LINK', 'UNI', 'LTC', 'XRP', 'SOL', 
                               'AVAX', 'POL', 'ATOM', 'NEAR', 'FTM', 'ALGO', 'VET', 'ICP', 'THETA', 'FIL',
                               'DOGE', 'WIF', 'SYN', 'IMX', 'ACT', 'MELANIA', 'TIA']
            
            final_symbols = []
            for symbol in priority_symbols:
                if symbol in futures_symbols or mode == "demo":
                    final_symbols.append(symbol)
            
            return final_symbols[:20 if mode == "demo" else limit]
        
        # Tüm modlar için hacim bazlı seçim (Demo dahil)
        try:
            tickers = await exchange.fetch_tickers()
            volume_data = []
            
            # Demo mode için daha düşük hacim eşiği
            volume_threshold = 10_000_000 if mode == "demo" else 50_000_000  # 10M vs 50M USDT
            
            for symbol in futures_symbols:
                ticker_symbol = f"{symbol}/USDT:USDT"
                if ticker_symbol in tickers:
                    ticker = tickers[ticker_symbol]
                    volume = ticker.get('quoteVolume', 0) or 0
                    if volume > volume_threshold:
                        volume_data.append((symbol, volume))
            
            # Hacme göre sırala
            volume_data.sort(key=lambda x: x[1], reverse=True)
            top_volume_symbols = [symbol for symbol, volume in volume_data[:limit]]
            
            # Monitor Only mode için açık pozisyon sembollerini ekle
            if mode == "monitor_only":
                try:
                    positions = await exchange.fetch_positions()
                    for pos in positions:
                        if pos['contracts'] > 0:  # Açık pozisyon var
                            symbol = pos['symbol'].replace('/USDT:USDT', '')
                            if symbol not in top_volume_symbols:
                                top_volume_symbols.append(symbol)
                                logging.info(f"Açık pozisyon sembolü eklendi: {symbol}")
                except Exception as e:
                    logging.warning(f"Açık pozisyonlar alınamadı: {e}")
            
            logging.info(f"{mode.upper()} Mode: {len(top_volume_symbols)} yüksek hacimli sembol seçildi (eşik: {volume_threshold:,} USDT)")
            return top_volume_symbols[:20 if mode == "demo" else limit]
            
        except Exception as e:
            logging.error(f"Hacim verileri alınamadı: {e}")
            # Fallback: Mevcut futures sembollerinden seç
            return futures_symbols[:20 if mode == "demo" else limit]
        

        
    except Exception as e:
        logging.error(f"Futures semboller çekilirken hata: {e}")
        # Fallback liste
        fallback = ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'LINK', 'UNI', 'LTC', 'XRP', 'SOL']
        return fallback[:10 if mode == "demo" else 20]

# Cache yönetimi
async def load_cached_data():
    """Cache'den veri yükle"""
    if not os.path.exists(CACHE_FILE):
        logging.info("Cache dosyası bulunamadı, yeni veri çekilecek")
        return None
    try:
        with open(CACHE_FILE, "rb") as f:
            cache = pickle.load(f)
            if "data" not in cache or "timestamp" not in cache:
                logging.warning("Önbellekte gerekli anahtarlar eksik, yeni veri çekilecek")
                return None
            
            data = cache["data"]
            if data.empty:
                logging.warning("Önbellekte boş veri, yeni veri çekilecek")
                return None
                
            valid_columns = [
                col for col in data.columns
                if data[col].dropna().shape[0] >= MIN_DATA_POINTS
            ]
            if len(valid_columns) == 0:
                logging.warning("Önbellekte yeterli veri noktası yok, yeni veri çekilecek")
                return None
            
            data = data[valid_columns]
            cache_time = cache["timestamp"]
            if cache_time.tzinfo is None:
                cache_time = cache_time.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            hours_diff = (now - cache_time).total_seconds() / 3600
            
            if hours_diff < CACHE_DURATION_HOURS:
                logging.info(f"Cache verisi kullanılıyor ({hours_diff:.1f} saat önce güncellenmiş)")
                return data
            else:
                logging.info(f"Cache verisi eski ({hours_diff:.1f} saat önce), yeni veri çekilecek")
                return None
    except Exception as e:
        logging.error(f"Cache yüklenirken hata: {e}", exc_info=True)
        # Bozuk cache dosyasını sil
        try:
            os.remove(CACHE_FILE)
            logging.info("Bozuk cache dosyası silindi")
        except:
            pass
        return None

async def save_cached_data(data):
    """Veri cache'e kaydet"""
    try:
        if data.empty:
            logging.warning("Boş veri cache'e kaydedilmeyecek")
            return
            
        with open(CACHE_FILE, "wb") as f:
            pickle.dump({"timestamp": datetime.now(timezone.utc), "data": data}, f)
        logging.info(f"Veri cache'e kaydedildi: {data.shape}")
    except Exception as e:
        logging.error(f"Cache kaydedilirken hata: {e}")
        # Cache kaydetme başarısız olsa da program devam etsin
        pass

# Telegram bildirimi
async def send_notification(message, chat_id=None, thread_id=None):
    if not DEMO_CONFIG["enable_telegram"]:
        return
    try:
        # Config'den Telegram ayarlarını al
        telegram_config = CONFIG["telegram"]
        bot_token = telegram_config["bot_token"]
        default_chat_id = telegram_config["chat_id"]
        default_thread_id = telegram_config.get("thread_id")
        
        # Parametreler verilmemişse config'den al
        chat_id = chat_id or default_chat_id
        thread_id = thread_id or default_thread_id
        
        bot = telegram.Bot(token=bot_token)
        demo_message = f"🤖 DEMO MODE 🤖\n{message}"
        
        if thread_id:
            await bot.send_message(
                chat_id=chat_id, text=demo_message, message_thread_id=thread_id
            )
        else:
            await bot.send_message(chat_id=chat_id, text=demo_message)
        
        logging.info(f"Telegram bildirimi gönderildi: {message}")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilemedi: {e}")

# Spread grafiği görsel olarak oluşturma
async def send_spread_graph(spread, pair_name, thread_id=None):
    try:
        plt.figure(figsize=(12, 6))
        plt.plot(spread.index, spread.values, label="Spread", linewidth=2)
        plt.axhline(y=np.mean(spread), color="red", linestyle="--", label="Ortalama", alpha=0.7)
        plt.axhline(y=np.mean(spread) + np.std(spread), color="green", linestyle=":", label="+1σ", alpha=0.7)
        plt.axhline(y=np.mean(spread) - np.std(spread), color="green", linestyle=":", label="-1σ", alpha=0.7)
        plt.title(f"🤖 DEMO MODE - {pair_name} Spread Grafiği", fontsize=14)
        plt.xlabel("Tarih")
        plt.ylabel("Spread")
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        
        buf = io.BytesIO()
        plt.savefig(buf, format="png", dpi=300, bbox_inches="tight")
        buf.seek(0)
        plt.close()
        
        if DEMO_CONFIG["ENABLE_TELEGRAM"]:
            bot = telegram.Bot(token="7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0")
            if thread_id:
                await bot.send_photo(
                    chat_id="1647470077",
                    photo=buf,
                    caption=f"🤖 DEMO MODE - {pair_name} Spread Analizi",
                    message_thread_id=thread_id
                )
            else:
                await bot.send_photo(
                    chat_id="1647470077",
                    photo=buf,
                    caption=f"🤖 DEMO MODE - {pair_name} Spread Analizi"
                )
        
        # Base64 encoding for display
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode()
        return f"data:image/png;base64,{img_base64}"
        
    except Exception as e:
        logging.error(f"Spread grafiği gönderilemedi: {e}")
        return None

# Devam eden fonksiyonlar aynı şekilde düzenlenecek...
# Bu ilk kısım, devam etmek için onay bekliyorum.

# =============================================================================
# DEMO MODE PAIR MANAGEMENT - SANAL PAİR YÖNETİMİ
# =============================================================================

def save_open_pair_demo(pair, symbol1, symbol2, action, hedge_ratio, z_score, leverage, position_size, thread_id=None, opening_criteria=None):
    """Demo mode için açık pair'i kaydet - Detaylı kriter kayıtları ile"""
    try:
        if os.path.exists(OPEN_PAIRS_FILE):
            with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
                pairs = json.load(f)
        else:
            pairs = {}
        
        pair_data = {
            "symbol1": symbol1,
            "symbol2": symbol2,
            "action": action,
            "hedge_ratio": hedge_ratio,
            "z_score": z_score,
            "leverage": leverage,
            "position_size": position_size,
            "timestamp": datetime.now().isoformat(),
            "thread_id": thread_id,
            "mode": "DEMO",
            "opening_criteria": opening_criteria or {}
        }
        pairs[pair] = pair_data
        
        # Güvenli JSON yazma kullan
        if safe_write_json(OPEN_PAIRS_FILE, pairs):
            logging.info(f"Demo pair güvenli şekilde kaydedildi: {pair}")
            return True
        else:
            logging.error(f"Demo pair kaydedilemedi: {pair}")
            return False
    except Exception as e:
        logging.error(f"Demo pair kaydedilirken hata: {e}")
        return False

def get_open_pairs_demo():
    """Demo mode için açık pair'leri al"""
    try:
        if os.path.exists(OPEN_PAIRS_FILE):
            with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
                pairs = json.load(f)
            return pairs
        return {}
    except Exception as e:
        logging.error(f"Demo pair'ler alınırken hata: {e}")
        return {}

def remove_closed_pair_demo(symbol1, symbol2):
    """Demo mode için kapatılan pair'i kaldır"""
    try:
        if not os.path.exists(OPEN_PAIRS_FILE):
            return False
        
        with open(OPEN_PAIRS_FILE, "r", encoding="utf-8") as f:
            pairs = json.load(f)
        
        pair_keys_to_remove = []
        for pair_key, pair_data in pairs.items():
            if ((pair_data["symbol1"] == symbol1 and pair_data["symbol2"] == symbol2) or
                (pair_data["symbol1"] == symbol2 and pair_data["symbol2"] == symbol1)):
                pair_keys_to_remove.append(pair_key)
        
        for key in pair_keys_to_remove:
            del pairs[key]
            logging.info(f"Demo pair kaldırıldı: {key}")
        
        # Güvenli JSON yazma kullan
        if safe_write_json(OPEN_PAIRS_FILE, pairs):
            return True
        else:
            logging.error("Demo pair kaldırma dosya yazma hatası")
            return False
    except Exception as e:
        logging.error(f"Demo pair kaldırılırken hata: {e}")
        return False



# =============================================================================
# HISTORICAL DATA FETCHING - GEÇMİŞ VERİ ÇEKME
# =============================================================================

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(5))
async def fetch_historical_data_demo(exchange, symbol, days=200, timeframe="1d", min_data_points=MIN_DATA_POINTS):
    """Demo mode için geçmiş veri çek"""
    try:
        # Public API ile veri çek
        since = exchange.milliseconds() - days * 24 * 60 * 60 * 1000
        symbol_formatted = f"{symbol}/USDT"
        
        if symbol_formatted not in exchange.markets:
            logging.warning(f"Sembol bulunamadı: {symbol_formatted}")
            return None
        
        ohlcv = await exchange.fetch_ohlcv(symbol_formatted, timeframe, since=since)
        
        if len(ohlcv) < min_data_points:
            logging.warning(f"{symbol} için yeterli veri yok: {len(ohlcv)}")
            return None
        
        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        df.set_index("timestamp", inplace=True)
        
        logging.info(f"{symbol} için {len(df)} veri noktası alındı")
        return df
        
    except Exception as e:
        logging.error(f"{symbol} için veri çekilirken hata: {e}")
        return None

async def fetch_all_historical_data_demo(exchange, symbols, days=200):
    """Demo mode için tüm sembollerin geçmiş verilerini çek"""
    try:
        # Cache'den veri yüklemeyi dene
        cached_data = await load_cached_data()
        if cached_data is not None:
            # Eksik sembolleri kontrol et
            missing_symbols = [s for s in symbols if s not in cached_data.columns]
            if not missing_symbols:
                logging.info("Tüm veriler cache'den yüklendi")
                return cached_data
        
        logging.info(f"Toplam {len(symbols)} sembol için {days} günlük veri çekiliyor...")
        
        all_data = {}
        successful_symbols = []
        
        for symbol in tqdm(symbols, desc="Veri çekiliyor"):
            try:
                df = await fetch_historical_data_demo(exchange, symbol, days)
                if df is not None and len(df) >= MIN_DATA_POINTS:
                    all_data[symbol] = df["close"]
                    successful_symbols.append(symbol)
                    await asyncio.sleep(0.1)  # Rate limit için
            except Exception as e:
                logging.error(f"{symbol} için veri çekilirken hata: {e}")
                continue
        
        if not all_data:
            logging.error("Hiçbir sembol için veri alınamadı")
            return pd.DataFrame()
        
        # DataFrame'e dönüştür
        price_data = pd.DataFrame(all_data)
        price_data.fillna(method="ffill", inplace=True)
        price_data.dropna(inplace=True)
        
        # Cache'e kaydet
        await save_cached_data(price_data)
        
        logging.info(f"Toplam {len(successful_symbols)} sembol için veri hazırlandı")
        return price_data
        
    except Exception as e:
        logging.error(f"Veri çekme hatası: {e}")
        return pd.DataFrame()

# =============================================================================
# TECHNICAL ANALYSIS FUNCTIONS - TEKNİK ANALİZ FONKSİYONLARI
# =============================================================================

def calculate_zscore(spread, window=34):
    """Z-score hesapla"""
    try:
        rolling_mean = spread.rolling(window=window).mean()
        rolling_std = spread.rolling(window=window).std()
        return (spread - rolling_mean) / rolling_std
    except Exception as e:
        logging.error(f"Z-score hesaplama hatası: {e}")
        return pd.Series(index=spread.index)

def calculate_zscore_volatility(zscore, window=34):
    """Z-score volatilite hesapla"""
    try:
        return zscore.rolling(window=window).std().iloc[-1]
    except Exception as e:
        logging.error(f"Z-score volatilite hesaplama hatası: {e}")
        return 0.0

def calculate_atr(high, low, close, period=14):
    """Average True Range hesapla"""
    try:
        high_low = high - low
        high_close = np.abs(high - close.shift())
        low_close = np.abs(low - close.shift())
        
        true_range = np.maximum(high_low, np.maximum(high_close, low_close))
        return true_range.rolling(window=period).mean().iloc[-1]
    except Exception as e:
        logging.error(f"ATR hesaplama hatası: {e}")
        return 0.0

def is_hedge_ratio_stable(zscore, threshold=None):
    """Hedge ratio stabilitesini kontrol et"""
    try:
        if threshold is None:
            threshold = HEDGE_STABILITY_THRESHOLD or 0.15
        if len(zscore) < 10:
            return False
        recent_volatility = zscore.tail(10).std()
        return recent_volatility < threshold
    except Exception as e:
        logging.error(f"Hedge ratio stabilite kontrolü hatası: {e}")
        return False

def calculate_garch_volatility(returns):
    """GARCH volatilite hesapla"""
    try:
        if len(returns) < 50:
            return returns.std()
        
        model = arch_model(returns, vol="Garch", p=1, q=1)
        result = model.fit(disp="off")
        return result.conditional_volatility.iloc[-1]
    except Exception as e:
        logging.error(f"GARCH volatilite hesaplama hatası: {e}")
        return returns.std() if len(returns) > 0 else 0.0

def check_recent_correlation(S1, S2, overall_corr, recent_days=10, threshold=None):
    """Son dönem korelasyon kontrolü"""
    try:
        if threshold is None:
            threshold = RECENT_CORR_THRESHOLD or 0.05
        if len(S1) < recent_days or len(S2) < recent_days:
            return True
        
        recent_S1 = S1.tail(recent_days)
        recent_S2 = S2.tail(recent_days)
        recent_corr = np.corrcoef(recent_S1, recent_S2)[0, 1]
        
        if np.isnan(recent_corr):
            return False
        
        correlation_change = abs(recent_corr - overall_corr)
        return correlation_change <= threshold
    except Exception as e:
        logging.error(f"Son dönem korelasyon kontrolü hatası: {e}")
        return False

def calculate_mean_reversion_speed(zscore, window=34):
    """Ortalama geri dönüş hızını hesapla"""
    try:
        if len(zscore) < window:
            return 0.0
        
        # Z-score'un sıfıra dönüş hızını hesapla
        zscore_diff = zscore.diff().abs()
        mean_reversion_speed = zscore_diff.rolling(window=window).mean().iloc[-1]
        
        if np.isnan(mean_reversion_speed) or mean_reversion_speed == 0:
            return 30.0  # Varsayılan değer
        
        return 1.0 / mean_reversion_speed
    except Exception as e:
        logging.error(f"Ortalama geri dönüş hızı hesaplama hatası: {e}")
        return 30.0

# =============================================================================
# PAIR ANALYSIS - PAİR ANALİZİ
# =============================================================================

async def analyze_pair_demo(exchange, price_data, symbol1, symbol2):
    """Demo mode için pair analizi"""
    try:
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            return None
        
        # Fiyat verilerini al
        S1 = price_data[symbol1].dropna()
        S2 = price_data[symbol2].dropna()
        
        # Minimum veri kontrolü
        if len(S1) < MIN_DATA_POINTS or len(S2) < MIN_DATA_POINTS:
            return None
        
        # Ortak zaman aralığını al
        common_index = S1.index.intersection(S2.index)
        if len(common_index) < MIN_DATA_POINTS:
            return None
        
        S1 = S1.loc[common_index]
        S2 = S2.loc[common_index]
        
        # Korelasyon hesapla
        correlation = np.corrcoef(S1, S2)[0, 1]
        min_corr = MIN_CORRELATION or 0.3  # Fallback değer
        if np.isnan(correlation) or correlation < min_corr:
            return None
        
        # Cointegration test
        try:
            coint_result = coint(S1, S2)
            p_value = coint_result[1]
            max_p_val = MAX_P_VALUE or 0.5  # Fallback değer
            if p_value > max_p_val:
                return None
        except Exception as e:
            logging.debug(f"Cointegration test hatası {symbol1}-{symbol2}: {e}")
            return None
        
        # Hedge ratio hesapla (Linear regression)
        X = sm.add_constant(S2)
        model = sm.OLS(S1, X).fit()
        hedge_ratio = model.params[1]
        
        # Hedge ratio aralık kontrolü
        if not (HEDGE_RATIO_MIN <= abs(hedge_ratio) <= HEDGE_RATIO_MAX):
            return None
        
        # Spread hesapla
        spread = S1 - hedge_ratio * S2
        
        # Z-score hesapla
        zscore = calculate_zscore(spread, window=34)
        if zscore.empty:
            return None
        
        current_zscore = zscore.iloc[-1]
        if np.isnan(current_zscore) or np.isinf(current_zscore):
            return None
        
        # Volatilite hesapla
        volatility = calculate_zscore_volatility(zscore, window=34)
        
        # ATR hesapla
        high1 = price_data[symbol1] * 1.01  # Simulate high
        low1 = price_data[symbol1] * 0.99   # Simulate low
        atr1 = calculate_atr(high1, low1, S1)
        
        high2 = price_data[symbol2] * 1.01
        low2 = price_data[symbol2] * 0.99
        atr2 = calculate_atr(high2, low2, S2)
        
        atr = (atr1 + atr2) / 2
        
        # Hedge ratio stabilite kontrolü
        hedge_stability = is_hedge_ratio_stable(zscore)
        
        # Son dönem korelasyon kontrolü
        recent_corr_stable = check_recent_correlation(S1, S2, correlation)
        
        # Ortalama geri dönüş hızı
        mean_reversion_speed = calculate_mean_reversion_speed(zscore)
        
        # Backtest
        backtest_result = backtest_pairs_trading_demo(price_data, symbol1, symbol2, hedge_ratio)
        
        min_backtest = MIN_BACKTEST_PNL or -0.5  # Fallback değer
        if backtest_result["total_pnl"] < min_backtest:
            return None
        
        # Current prices
        price1 = S1.iloc[-1]
        price2 = S2.iloc[-1]
        
        # Trading action belirleme
        zscore_threshold = ZSCORE_THRESHOLD or 1.0  # Fallback değer
        if current_zscore > zscore_threshold:
            action = f"{symbol1} SHORT, {symbol2} LONG"
        elif current_zscore < -zscore_threshold:
            action = f"{symbol1} LONG, {symbol2} SHORT"
        else:
            return None
        
        return {
            "symbol1": symbol1,
            "symbol2": symbol2,
            "correlation": correlation,
            "p_value": p_value,
            "hedge_ratio": hedge_ratio,
            "spread": spread,
            "current_zscore": current_zscore,
            "volatility": volatility,
            "atr": atr,
            "hedge_stability": hedge_stability,
            "recent_corr_stable": recent_corr_stable,
            "mean_reversion_speed": mean_reversion_speed,
            "action": action,
            "price1": price1,
            "price2": price2,
            "backtest_pnl": backtest_result["total_pnl"],
            "backtest_trades": backtest_result["total_trades"],
            "avg_pnl_per_trade": backtest_result["avg_pnl_per_trade"],
            "max_drawdown": backtest_result["max_drawdown"],
            "pnl_drawdown_ratio": backtest_result["pnl_drawdown_ratio"]
        }
        
    except Exception as e:
        logging.error(f"Pair analizi hatası {symbol1}-{symbol2}: {e}")
        return None

def backtest_pairs_trading_demo(price_data, symbol1, symbol2, hedge_ratio):
    """Demo mode için backtest"""
    try:
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            return {"total_pnl": 0, "total_trades": 0, "avg_pnl_per_trade": 0, "max_drawdown": 0, "pnl_drawdown_ratio": 0}
        
        S1 = price_data[symbol1].dropna()
        S2 = price_data[symbol2].dropna()
        
        common_index = S1.index.intersection(S2.index)
        if len(common_index) < MIN_DATA_POINTS:
            return {"total_pnl": 0, "total_trades": 0, "avg_pnl_per_trade": 0, "max_drawdown": 0, "pnl_drawdown_ratio": 0}
        
        S1 = S1.loc[common_index]
        S2 = S2.loc[common_index]
        
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=34)
        
        if zscore.empty:
            return {"total_pnl": 0, "total_trades": 0, "avg_pnl_per_trade": 0, "max_drawdown": 0, "pnl_drawdown_ratio": 0}
        
        positions = []
        trades = []
        current_position = None
        
        for i in range(len(zscore)):
            if np.isnan(zscore.iloc[i]) or np.isinf(zscore.iloc[i]):
                continue
            
            z = zscore.iloc[i]
            
            # Pozisyon açma
            if current_position is None:
                if z > ZSCORE_THRESHOLD:
                    current_position = {
                        "type": "short_spread",
                        "entry_z": z,
                        "entry_price1": S1.iloc[i],
                        "entry_price2": S2.iloc[i],
                        "entry_index": i
                    }
                elif z < -ZSCORE_THRESHOLD:
                    current_position = {
                        "type": "long_spread",
                        "entry_z": z,
                        "entry_price1": S1.iloc[i],
                        "entry_price2": S2.iloc[i],
                        "entry_index": i
                    }
            
            # Pozisyon kapatma
            elif current_position is not None:
                should_close = False
                
                if current_position["type"] == "short_spread" and z < ZSCORE_CLOSE_THRESHOLD:
                    should_close = True
                elif current_position["type"] == "long_spread" and z > -ZSCORE_CLOSE_THRESHOLD:
                    should_close = True
                
                if should_close:
                    # PnL hesapla
                    if current_position["type"] == "short_spread":
                        pnl = ((current_position["entry_price1"] - S1.iloc[i]) - 
                               hedge_ratio * (current_position["entry_price2"] - S2.iloc[i]))
                    else:  # long_spread
                        pnl = ((S1.iloc[i] - current_position["entry_price1"]) - 
                               hedge_ratio * (S2.iloc[i] - current_position["entry_price2"]))
                    
                    # Fee hesapla
                    position_value = current_position["entry_price1"] + abs(hedge_ratio) * current_position["entry_price2"]
                    fee = position_value * FEE_RATE * 2  # Açış ve kapanış fee'si
                    net_pnl = pnl - fee
                    
                    trades.append({
                        "pnl": net_pnl,
                        "entry_z": current_position["entry_z"],
                        "exit_z": z,
                        "duration": i - current_position["entry_index"]
                    })
                    
                    current_position = None
        
        # Sonuçları hesapla
        total_pnl = sum(trade["pnl"] for trade in trades)
        total_trades = len(trades)
        avg_pnl_per_trade = total_pnl / total_trades if total_trades > 0 else 0
        
        # Drawdown hesapla
        cumulative_pnl = 0
        max_pnl = 0
        max_drawdown = 0
        
        for trade in trades:
            cumulative_pnl += trade["pnl"]
            max_pnl = max(max_pnl, cumulative_pnl)
            drawdown = max_pnl - cumulative_pnl
            max_drawdown = max(max_drawdown, drawdown)
        
        pnl_drawdown_ratio = abs(total_pnl / max_drawdown) if max_drawdown > 0 else 0
        
        return {
            "total_pnl": total_pnl,
            "total_trades": total_trades,
            "avg_pnl_per_trade": avg_pnl_per_trade,
            "max_drawdown": max_drawdown,
            "pnl_drawdown_ratio": pnl_drawdown_ratio
        }
        
    except Exception as e:
        logging.error(f"Backtest hatası: {e}")
        return {"total_pnl": 0, "total_trades": 0, "avg_pnl_per_trade": 0, "max_drawdown": 0, "pnl_drawdown_ratio": 0}

# Devam edecek... 

# =============================================================================
# BATCH PROCESSING - TOPLU İŞLEME
# =============================================================================

async def analyze_pairs_batch_demo(exchange, price_data, pairs_batch):
    """Demo mode için toplu pair analizi"""
    try:
        results = []
        for symbol1, symbol2 in pairs_batch:
            result = await analyze_pair_demo(exchange, price_data, symbol1, symbol2)
            if result:
                results.append(result)
        return results
    except Exception as e:
        logging.error(f"Toplu pair analizi hatası: {e}")
        return []

# =============================================================================
# DEMO TRADING EXECUTION - SANAL İŞLEM GERÇEKLEŞTIRME
# =============================================================================

def suggest_leverage(zscore, volatility, spread_range):
    """Kaldıraç önerisi"""
    try:
        base_leverage = 3
        
        # Z-score ne kadar yüksekse kaldıraç o kadar düşük
        zscore_factor = max(0.5, 1.0 - abs(zscore) * 0.1)
        
        # Volatilite ne kadar yüksekse kaldıraç o kadar düşük
        volatility_factor = max(0.5, 1.0 - volatility * 0.5)
        
        # Spread range ne kadar yüksekse kaldıraç o kadar düşük
        spread_factor = max(0.5, 1.0 - spread_range * 0.01)
        
        suggested_leverage = base_leverage * zscore_factor * volatility_factor * spread_factor
        suggested_leverage = max(MIN_LEVERAGE, min(MAX_LEVERAGE, suggested_leverage))
        
        return int(suggested_leverage)
    except Exception as e:
        logging.error(f"Kaldıraç önerisi hatası: {e}")
        return 3

def calculate_position_sizes_demo(total_position_usdt, hedge_ratio, leverage, atr, symbol1, symbol2, price1, price2, action):
    """Demo mode için pozisyon büyüklüğü hesapla - Otomatik dengeleme"""
    try:
        # Risk çarpanı
        risk_multiplier = 1.0
        if atr > 0:
            risk_multiplier = max(0.5, min(2.0, 1.0 / atr))
        
        adjusted_total = total_position_usdt * risk_multiplier
        hedge_ratio_abs = abs(hedge_ratio)
        
        # Action'a göre hangi coin hangi yönde işlem yapılacağını belirle
        if "SHORT" in action and symbol1 in action.split("SHORT")[0]:
            # Symbol1 SHORT, Symbol2 LONG
            short_symbol = symbol1
            long_symbol = symbol2
            short_price = price1
            long_price = price2
        else:
            # Symbol1 LONG, Symbol2 SHORT  
            short_symbol = symbol2
            long_symbol = symbol1
            short_price = price2
            long_price = price1
        
        # Hedge ratio'ya göre pozisyon büyüklüklerini hesapla
        # Total value = short_value + long_value
        # long_value = short_value * hedge_ratio_abs
        # total_value = short_value * (1 + hedge_ratio_abs)
        
        if hedge_ratio_abs >= 1:
            # Büyük hedge ratio durumu
            short_position_usdt = adjusted_total / (1 + hedge_ratio_abs)
            long_position_usdt = short_position_usdt * hedge_ratio_abs
        else:
            # Küçük hedge ratio durumu  
            long_position_usdt = adjusted_total / (1 + (1/hedge_ratio_abs))
            short_position_usdt = long_position_usdt / hedge_ratio_abs
        
        # Her leg için teminat hesapla
        short_margin = short_position_usdt / leverage
        long_margin = long_position_usdt / leverage
        total_margin = short_margin + long_margin
        
        # Pozisyon detayları
        position_details = {
            "short_symbol": short_symbol,
            "long_symbol": long_symbol,
            "short_position_usdt": short_position_usdt,
            "long_position_usdt": long_position_usdt,
            "short_margin": short_margin,
            "long_margin": long_margin,
            "total_margin": total_margin,
            "short_price": short_price,
            "long_price": long_price,
            "risk_multiplier": risk_multiplier
        }
        
        return position_details
        
    except Exception as e:
        logging.error(f"Pozisyon büyüklüğü hesaplama hatası: {e}")
        return None

async def execute_demo_trade(pair_data, action, position_size_usdt, leverage, thread_id=None):
    """Demo mode için işlem gerçekleştir"""
    try:
        symbol1 = pair_data["symbol1"]
        symbol2 = pair_data["symbol2"]
        hedge_ratio = pair_data["hedge_ratio"]
        price1 = pair_data["price1"]
        price2 = pair_data["price2"]
        atr = pair_data["atr"]
        
        # Pozisyon büyüklüklerini hesapla
        pos_details = calculate_position_sizes_demo(
            position_size_usdt, hedge_ratio, leverage, atr, 
            symbol1, symbol2, price1, price2, action
        )
        
        if not pos_details:
            logging.error("Pozisyon hesaplama başarısız")
            return False
        
        # Portföy bakiyesini kontrol et
        portfolio_summary = virtual_portfolio.get_portfolio_summary()
        if portfolio_summary["free_balance"] < pos_details["total_margin"]:
            logging.warning(f"Yetersiz bakiye: Gerekli={pos_details['total_margin']:.2f}, Mevcut={portfolio_summary['free_balance']:.2f}")
            return False
        
        # SIKI RİSK YÖNETİMİ - Son kontrol: %2 portföy riski aşımı
        total_balance = portfolio_summary['balance']
        current_risk_percent = (portfolio_summary['total_margin'] / total_balance) * 100
        new_risk_percent = ((portfolio_summary['total_margin'] + pos_details["total_margin"]) / total_balance) * 100
        
        MAX_PORTFOLIO_RISK_PERCENT = 2.0
        if new_risk_percent > MAX_PORTFOLIO_RISK_PERCENT:
            logging.warning(f"Portföy risk limiti aşılacak: Mevcut={current_risk_percent:.1f}%, Yeni={new_risk_percent:.1f}%, Limit={MAX_PORTFOLIO_RISK_PERCENT}%")
            print(f"⚠️ RİSK LİMİTİ AŞILACAK! İşlem iptal edildi.")
            print(f"   Mevcut risk: {current_risk_percent:.1f}%")
            print(f"   İşlem sonrası risk: {new_risk_percent:.1f}%")
            print(f"   Maksimum izin verilen: {MAX_PORTFOLIO_RISK_PERCENT}%")
            return False
        
        # Pozisyon detaylarını yazdır
        print(f"\n💰 Pozisyon Detayları:")
        print(f"   📈 {pos_details['long_symbol']} LONG: {pos_details['long_position_usdt']:.2f} USDT (Margin: {pos_details['long_margin']:.2f} USDT)")
        print(f"   📉 {pos_details['short_symbol']} SHORT: {pos_details['short_position_usdt']:.2f} USDT (Margin: {pos_details['short_margin']:.2f} USDT)")
        print(f"   💳 Toplam Teminat: {pos_details['total_margin']:.2f} USDT")
        print(f"   ⚖️ Risk Çarpanı: {pos_details['risk_multiplier']:.2f}")
        
        # Pozisyonları aç
        positions_opened = []
        
        # Short pozisyon aç
        short_pos_id = virtual_portfolio.open_position(
            pos_details['short_symbol'], "short", 
            pos_details['short_position_usdt'], 
            pos_details['short_price'], leverage
        )
        if short_pos_id:
            positions_opened.append(short_pos_id)
        
        # Long pozisyon aç
        long_pos_id = virtual_portfolio.open_position(
            pos_details['long_symbol'], "long", 
            pos_details['long_position_usdt'], 
            pos_details['long_price'], leverage
        )
        if long_pos_id:
            positions_opened.append(long_pos_id)
        
        if len(positions_opened) == 2:
            # Pair kaydı - Detaylı kriter kayıtları ile
            pair_name = f"{symbol1}-{symbol2}"
            
            # İşlem açılış kriterlerini kaydet (analiz için)
            opening_criteria = {
                "z_score": pair_data["current_zscore"],
                "correlation": pair_data["correlation"],
                "p_value": pair_data["p_value"],
                "hedge_ratio": hedge_ratio,
                "volatility": pair_data["volatility"],
                "atr": pair_data["atr"],
                "backtest_pnl": pair_data["backtest_pnl"],
                "backtest_trades": pair_data["backtest_trades"],
                "avg_pnl_per_trade": pair_data["avg_pnl_per_trade"],
                "max_drawdown": pair_data["max_drawdown"],
                "pnl_drawdown_ratio": pair_data["pnl_drawdown_ratio"],
                "hedge_stability": str(pair_data["hedge_stability"]),
                "recent_corr_stable": str(pair_data["recent_corr_stable"]),
                "mean_reversion_speed": pair_data["mean_reversion_speed"],
                "leverage": leverage,
                "position_size": position_size_usdt,
                "price1": pair_data["price1"],
                "price2": pair_data["price2"],
                "opening_time": datetime.now().isoformat(),
                "opening_hour": datetime.now().hour,
                "opening_day": datetime.now().strftime('%A'),
                "spread_mean": float(np.mean(pair_data["spread"])),
                "spread_std": float(np.std(pair_data["spread"])),
                "spread_range": float(np.ptp(pair_data["spread"])),
                "market_cap_category": classify_market_cap_category(symbol1, symbol2),
                "pair_type": classify_pair_type(symbol1, symbol2)
            }
            
            save_open_pair_demo(
                pair_name, symbol1, symbol2, action, hedge_ratio, 
                pair_data["current_zscore"], leverage, position_size_usdt, thread_id, opening_criteria
            )
            
            # Bildirim gönder
            notification = f"🤖 DEMO TRADE AÇILDI\n"
            notification += f"Pair: {pair_name}\n"
            notification += f"İşlem: {action}\n"
            notification += f"📈 {pos_details['long_symbol']}: {pos_details['long_position_usdt']:.2f} USDT LONG\n"
            notification += f"📉 {pos_details['short_symbol']}: {pos_details['short_position_usdt']:.2f} USDT SHORT\n"
            notification += f"Kaldıraç: {leverage}x\n"
            notification += f"Z-Score: {pair_data['current_zscore']:.4f}\n"
            notification += f"Hedge Ratio: {hedge_ratio:.4f}"
            
            await send_notification(notification, thread_id=thread_id)
            
            logging.info(f"Demo trade başarılı: {pair_name}")
            return True
        else:
            logging.error(f"Demo trade başarısız: {pair_name}")
            return False
        
    except Exception as e:
        logging.error(f"Demo trade hatası: {e}")
        return False

async def check_and_close_demo_positions(price_data, ask_confirmation=False, demo_mode_check=False):
    """Demo mode için pozisyonları kontrol et ve kapat"""
    try:
        open_pairs = get_open_pairs_demo()
        closed_pairs = []
        
        # Dictionary'yi kopya üzerinden iterate et (hata önleme)
        for pair_name, pair_data in list(open_pairs.items()):
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            
            if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
                continue
            
            # Mevcut fiyatları al
            current_price1 = price_data[symbol1].iloc[-1]
            current_price2 = price_data[symbol2].iloc[-1]
            
            # Spread ve Z-score hesapla
            S1 = price_data[symbol1].dropna()
            S2 = price_data[symbol2].dropna()
            
            common_index = S1.index.intersection(S2.index)
            if len(common_index) < MIN_DATA_POINTS:
                continue
            
            S1 = S1.loc[common_index]
            S2 = S2.loc[common_index]
            
            hedge_ratio = pair_data["hedge_ratio"]
            spread = S1 - hedge_ratio * S2
            zscore = calculate_zscore(spread, window=34)
            
            if zscore.empty:
                continue
            
            current_zscore = zscore.iloc[-1]
            
            # Kapatma koşullarını kontrol et
            should_close = False
            close_reason = ""
            
            # Demo mode kontrolünde daha konservatif davran
            if demo_mode_check:
                # Demo mode'da sadece kritik durumları kapat
                # Z-Score kapatma - Çok konservatif eşik (ortalamaya çok yaklaştığında)
                zscore_close_threshold = ZSCORE_CLOSE_THRESHOLD * 0.1  # Orijinal eşiğin %10'u (0.5 -> 0.05)
                if abs(current_zscore) < zscore_close_threshold:
                    should_close = True
                    close_reason = f"Z-Score ortalamaya döndü: {current_zscore:.4f} < {zscore_close_threshold:.2f}"
            else:
                # Monitor Only mode'da normal kapatma
                # Z-score kapatma - Konservatif eşik
                zscore_close_threshold = ZSCORE_CLOSE_THRESHOLD * 0.3  # Orijinal eşiğin %30'u (0.5 -> 0.15)
                if abs(current_zscore) < zscore_close_threshold:
                    should_close = True
                    close_reason = f"Z-Score kapatma: {current_zscore:.4f} < {zscore_close_threshold:.2f}"
            
            # STOP-LOSS kontrolü - Eşbütünleşme bozulması
            entry_zscore = pair_data.get("z_score", 0)
            zscore_change = abs(current_zscore - entry_zscore)
            
            if demo_mode_check:
                # Demo mode'da daha toleranslı STOP-LOSS
                max_zscore_deviation = STOP_LOSS_MULTIPLIER * 4.0  # Daha yüksek tolerans
                max_zscore_absolute = ZSCORE_THRESHOLD * STOP_LOSS_MULTIPLIER * 2.0  # Daha yüksek mutlak limit
            else:
                # Monitor Only mode'da normal STOP-LOSS
                max_zscore_deviation = STOP_LOSS_MULTIPLIER * 2.0  # Normal Z-Score sapma limiti
                max_zscore_absolute = ZSCORE_THRESHOLD * STOP_LOSS_MULTIPLIER  # Normal mutlak limit
            
            if zscore_change > max_zscore_deviation:
                should_close = True
                close_reason = f"STOP-LOSS: Z-Score sapması {zscore_change:.2f} > {max_zscore_deviation:.2f}"
            
            # Maksimum Z-Score kontrolü - Aşırı sapma
            if abs(current_zscore) > max_zscore_absolute:
                should_close = True
                close_reason = f"STOP-LOSS: Aşırı Z-Score {abs(current_zscore):.2f} > {max_zscore_absolute:.2f}"
            
            # PnL bazlı STOP-LOSS kontrolü
            pair_pnl = 0
            pair_margin = 0
            for pos_id, pos in virtual_portfolio.positions.items():
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    if pos['symbol'] == symbol1:
                        pnl = virtual_portfolio.get_position_pnl(pos_id, current_price1)
                    else:
                        pnl = virtual_portfolio.get_position_pnl(pos_id, current_price2)
                    pair_pnl += pnl
                    pair_margin += pos['margin']
            
            # PnL bazlı STOP-LOSS kontrolü
            if pair_margin > 0:
                loss_percent = abs(pair_pnl) / pair_margin * 100
                
                if demo_mode_check:
                    # Demo mode'da bile agresif stop-loss
                    max_loss_percent = 25  # %25 zarar
                else:
                    # Monitor Only mode'da çok agresif stop-loss
                    max_loss_percent = 20  # %20 zarar
                
                if pair_pnl < 0 and loss_percent > max_loss_percent:
                    should_close = True
                    close_reason = f"STOP-LOSS: Zarar {loss_percent:.1f}% > {max_loss_percent}%"
            
            # Mutlak zarar limiti - ETH-BNB gibi durumları önlemek için
            MAX_LOSS_PER_PAIR = 100.0  # Pozisyon başına maksimum 100 USDT zarar
            if pair_pnl < -MAX_LOSS_PER_PAIR:
                should_close = True
                close_reason = f"STOP-LOSS: Mutlak zarar {abs(pair_pnl):.2f} USDT > {MAX_LOSS_PER_PAIR} USDT"
            
            # Ani fiyat şoku kontrolü - Volatilite patlaması
            try:
                # Pair data'dan entry fiyatlarını al
                entry_time = datetime.fromisoformat(pair_data["timestamp"])
                current_price1 = price_data[symbol1].iloc[-1]
                current_price2 = price_data[symbol2].iloc[-1]
                
                # Entry fiyatlarını virtual portfolio'dan al
                entry_price1 = None
                entry_price2 = None
                for pos_id, pos in virtual_portfolio.positions.items():
                    if pos['symbol'] == symbol1:
                        entry_price1 = pos['entry_price']
                    elif pos['symbol'] == symbol2:
                        entry_price2 = pos['entry_price']
                
                if entry_price1 and entry_price2:
                    price_change1 = abs(current_price1 - entry_price1) / entry_price1
                    price_change2 = abs(current_price2 - entry_price2) / entry_price2
                    
                    PRICE_SHOCK_THRESHOLD = 0.12  # %12 ani hareket
                    
                    # USDT bazlı adaletli risk kontrolü
                    position1_usdt = None
                    position2_usdt = None
                    loss1_usdt = 0
                    loss2_usdt = 0
                    
                    for pos_id, pos in virtual_portfolio.positions.items():
                        if pos['symbol'] == symbol1:
                            position1_usdt = pos['amount']
                            if pos['side'] == 'long':
                                loss1_usdt = (entry_price1 - current_price1) * position1_usdt * pos['leverage']
                            else:  # short
                                loss1_usdt = (current_price1 - entry_price1) * position1_usdt * pos['leverage']
                        elif pos['symbol'] == symbol2:
                            position2_usdt = pos['amount'] 
                            if pos['side'] == 'long':
                                loss2_usdt = (entry_price2 - current_price2) * position2_usdt * pos['leverage']
                            else:  # short
                                loss2_usdt = (current_price2 - entry_price2) * position2_usdt * pos['leverage']
                    
                    # HİBRİT AKILLI ÖNCELİK SİSTEMİ
                    USDT_SHOCK_THRESHOLD = 50.0  # 50 USDT ani zarar
                    EXTREME_PRICE_THRESHOLD = 0.20  # %20 aşırı hareket
                    
                    # 1. USDT kontrolü önce (gerçek zarar odaklı)
                    usdt_shock_triggered = (loss1_usdt < 0 and abs(loss1_usdt) > USDT_SHOCK_THRESHOLD) or (loss2_usdt < 0 and abs(loss2_usdt) > USDT_SHOCK_THRESHOLD)
                    
                    # 2. Aşırı yüzdesel hareket kontrolü (%20+)
                    extreme_move_triggered = price_change1 > EXTREME_PRICE_THRESHOLD or price_change2 > EXTREME_PRICE_THRESHOLD
                    
                    # 3. Normal yüzdesel hareket (%12-20 arası)
                    normal_move_triggered = (price_change1 > PRICE_SHOCK_THRESHOLD or price_change2 > PRICE_SHOCK_THRESHOLD) and not extreme_move_triggered
                    
                    # KARAR MANTIGI:
                    if usdt_shock_triggered:
                        # Gerçek zarar yüksek → Kesin kapat
                        should_close = True
                        close_reason = f"STOP-LOSS: USDT şoku {symbol1}:{loss1_usdt:.1f} {symbol2}:{loss2_usdt:.1f} USDT > {USDT_SHOCK_THRESHOLD}"
                    elif extreme_move_triggered:
                        # Aşırı hareket → Zarar az olsa bile kapat (Black Swan koruması)
                        should_close = True
                        close_reason = f"STOP-LOSS: Aşırı fiyat hareketi {symbol1}:{price_change1*100:.1f}% {symbol2}:{price_change2*100:.1f}% > %20"
                    elif normal_move_triggered and not usdt_shock_triggered:
                        # Normal hareket ama düşük zarar → Zarar eşiğini düşür (daha toleranslı)
                        total_loss_usdt = abs(loss1_usdt) + abs(loss2_usdt) if loss1_usdt < 0 or loss2_usdt < 0 else 0
                        REDUCED_USDT_THRESHOLD = 25.0  # %12-20 hareket için düşük eşik
                        
                        if total_loss_usdt > REDUCED_USDT_THRESHOLD:
                            should_close = True
                            close_reason = f"STOP-LOSS: Orta fiyat hareketi + Zarar {total_loss_usdt:.1f} USDT > {REDUCED_USDT_THRESHOLD}"
                        else:
                            # Normal hareket + düşük zarar → Devam et
                            close_reason = f"TOLERE: Normal hareket {symbol1}:{price_change1*100:.1f}% {symbol2}:{price_change2*100:.1f}%, düşük zarar {total_loss_usdt:.1f} USDT"
            except Exception as e:
                logging.debug(f"Fiyat şoku kontrolü hatası: {e}")
            
            # Zaman limiti
            pair_time = datetime.fromisoformat(pair_data["timestamp"])
            hours_open = (datetime.now() - pair_time).total_seconds() / 3600
            
            if demo_mode_check:
                # Demo mode'da daha uzun zaman limiti (24 saat)
                time_limit = POSITION_TIME_LIMIT_HOURS * 2
            else:
                # Monitor Only mode'da normal zaman limiti
                time_limit = POSITION_TIME_LIMIT_HOURS
            
            if hours_open > time_limit:
                should_close = True
                close_reason = f"Zaman limiti: {hours_open:.1f} saat > {time_limit} saat"
            
            # Erken performans kontrolü - İlk 2 saatte çok kötü performans
            if hours_open >= 2.0 and pair_margin > 0:
                early_loss_percent = abs(pair_pnl) / pair_margin * 100
                if pair_pnl < 0 and early_loss_percent > 15:  # İlk 2 saatte %15+ zarar
                    should_close = True
                    close_reason = f"Erken performans: {early_loss_percent:.1f}% zarar 2 saatte"
            
            # ACİL DURUM KONTROLÜ - Toplam portföy riski
            risk_metrics = calculate_portfolio_risk_metrics()
            if risk_metrics and risk_metrics.get('risk_status') == 'ACİL DURUM':
                should_close = True
                close_reason = f"ACİL DURUM: Toplam portföy kaybı {risk_metrics['total_loss_percent']:.1f}% > {EMERGENCY_TOTAL_LOSS_PERCENT}%"
            
            if should_close:
                # Kullanıcı onayı iste (eğer gerekiyorsa)
                if ask_confirmation:
                    print(f"\n🔔 KAPATMA ONAYI GEREKLİ:")
                    print(f"   Pair: {pair_name}")
                    print(f"   Sebep: {close_reason}")
                    print(f"   Güncel Z-Score: {current_zscore:.4f}")
                    if pair_pnl != 0:
                        print(f"   Tahmini PnL: {pair_pnl:.2f} USDT")
                    
                    try:
                        confirm = input(f"\n💡 {pair_name} pair'ini kapatmak istiyor musunuz? (e/h): ").strip().lower()
                        if confirm not in ['e', 'evet', 'yes', 'y']:
                            print(f"⏭️ {pair_name} kapatma atlandı")
                            continue
                        print(f"✅ {pair_name} kapatma onaylandı")
                    except (KeyboardInterrupt, EOFError):
                        print(f"\n⏭️ {pair_name} kapatma atlandı (kullanıcı girişi)")
                        continue
                
                # Pozisyonları kapat - virtual portfolio'yu copy üzerinden iterate et
                positions_closed = []
                positions_to_close = []
                
                # Önce kapatılacak pozisyonları belirle
                for pos_id, position in list(virtual_portfolio.positions.items()):
                    if position["symbol"] == symbol1 or position["symbol"] == symbol2:
                        positions_to_close.append((pos_id, position))
                
                # Sonra kapat
                for pos_id, position in positions_to_close:
                    if position["symbol"] == symbol1:
                        trade_result = virtual_portfolio.close_position(pos_id, current_price1)
                    else:
                        trade_result = virtual_portfolio.close_position(pos_id, current_price2)
                    
                    if trade_result:
                        positions_closed.append(trade_result)
                
                if positions_closed:
                    # Pair kaydını kaldır
                    remove_closed_pair_demo(symbol1, symbol2)
                    closed_pairs.append(pair_name)
                    
                    # PnL hesapla
                    total_pnl = sum(trade["pnl"] for trade in positions_closed)
                    
                    # TRADE KRİTERLERİ ANALİZİNİ KAYDET
                    try:
                        # Açılış kriterlerini pair_data'dan al
                        opening_criteria = pair_data.get("opening_criteria", {})
                        
                        # Kapatma sonuçları
                        closing_result = {
                            "close_reason": close_reason,
                            "close_time": datetime.now().isoformat(),
                            "close_z_score": current_zscore,
                            "close_price1": current_price1,
                            "close_price2": current_price2,
                            "total_pnl": total_pnl,
                            "positions_closed": len(positions_closed),
                            "trade_duration_hours": hours_open
                        }
                        
                        # Analiz için kaydet (sadece opening_criteria doluysa)
                        if opening_criteria:
                            save_trade_criteria_analysis(pair_name, opening_criteria, closing_result)
                            logging.info(f"Trade analizi kaydedildi: {pair_name}, PnL: {total_pnl:.2f}")
                    except Exception as e:
                        logging.error(f"Trade analizi kaydetme hatası: {e}")
                    
                    # Bildirim gönder
                    notification = f"🤖 DEMO TRADE KAPATILDI\n"
                    notification += f"Pair: {pair_name}\n"
                    notification += f"Sebep: {close_reason}\n"
                    notification += f"PnL: {total_pnl:.2f} USDT\n"
                    notification += f"Güncel Z-Score: {current_zscore:.4f}"
                    
                    await send_notification(notification, thread_id=pair_data.get("thread_id"))
                    
                    logging.info(f"Demo pozisyon kapatıldı: {pair_name}, PnL: {total_pnl:.2f}")
        
        return closed_pairs
        
    except Exception as e:
        logging.error(f"Pozisyon kontrol hatası: {e}")
        return []

async def print_detailed_positions_table():
    """Detaylı pozisyon tablosu yazdır - Pair bazında - Tutarsızlık korumalı"""
    try:
        global price_data
        
        # Pair bazında pozisyonları grupla
        open_pairs = get_open_pairs_demo()
        
        # ÖNEMLİ: Virtual Portfolio'daki tüm pozisyonları göster - pairs dosyası tutarsızlık olsa bile
        if not virtual_portfolio.positions:
            print("📋 Açık pozisyon bulunamadı.")
            return []
        
        print(f"\n🔍 POZISYON TUTARLILIĞI KONTROLÜ:")
        print(f"   • Virtual Portfolio pozisyonları: {len(virtual_portfolio.positions)}")
        print(f"   • Pairs dosyası kayıtları: {len(open_pairs)}")
        
        # Virtual Portfolio'dan tüm sembolleri çıkar
        position_symbols = {}
        for pos_id, pos in virtual_portfolio.positions.items():
            symbol = pos['symbol']
            side = pos['side']
            if symbol not in position_symbols:
                position_symbols[symbol] = []
            position_symbols[symbol].append({
                'pos_id': pos_id,
                'side': side,
                'amount': pos['amount'],
                'entry_price': pos['entry_price'],
                'margin': pos['margin'],
                'timestamp': pos['timestamp']
            })
        
        print(f"   • Virtual Portfolio'daki benzersiz semboller: {len(position_symbols)}")
        print(f"   • Semboller: {', '.join(sorted(position_symbols.keys()))}")
        
        # Eğer pairs dosyası boş ama virtual portfolio'de pozisyon varsa
        if not open_pairs and virtual_portfolio.positions:
            print("⚠️ Virtual Portfolio'de pozisyonlar var ama pairs dosyası boş!")
            print(f"   Pozisyon sayısı: {len(virtual_portfolio.positions)}")
            print(f"   Pairs dosyası: {OPEN_PAIRS_FILE}")
            print("   Individual pozisyonları gösterelim:\n")
            
            # Individual pozisyonları göster
            print("🔍 INDIVIDUAL POZİSYONLAR:")
            for i, (pos_id, pos) in enumerate(virtual_portfolio.positions.items(), 1):
                side_emoji = "📈" if pos['side'] == 'long' else "📉"
                current_price = 0
                pnl = 0
                if pos['symbol'] in price_data.columns:
                    current_price = price_data[pos['symbol']].iloc[-1]
                    pnl = virtual_portfolio.get_position_pnl(pos_id, current_price)
                
                # DEBUG: Entry vs Current price farkını göster
                entry_price = pos['entry_price']
                price_diff = current_price - entry_price
                price_diff_percent = (price_diff / entry_price * 100) if entry_price > 0 else 0
                
                print(f"{i}. {side_emoji} {pos['symbol']} {pos['side'].upper()}: {pos['amount']:.2f} USDT")
                print(f"   📊 Entry: {entry_price:.4f} | Current: {current_price:.4f} | Fark: {price_diff:+.4f} (%{price_diff_percent:+.2f})")
                print(f"   💰 PnL: {pnl:.2f} USDT | Leverage: {pos.get('leverage', 1)}x")
                print("")
            return []
        
        # AKILLI PAIR EŞLEŞTIRME - Tutarsızlıkları düzelt
        matched_pairs = {}
        unmatched_positions = list(virtual_portfolio.positions.items())
        
        # Önce pairs dosyasındaki kayıtlarla eşleştirmeye çalış
        for pair_name, pair_data in open_pairs.items():
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            action = pair_data["action"]
            
            # Bu pair için pozisyonları bul
            pair_positions_list = []
            positions_to_remove = []
            
            for i, (pos_id, pos) in enumerate(unmatched_positions):
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    # Güncel fiyat al
                    current_price = 0
                    pnl = 0
                    if pos['symbol'] in price_data.columns:
                        current_price = price_data[pos['symbol']].iloc[-1]
                        pnl = virtual_portfolio.get_position_pnl(pos_id, current_price)
                    
                    pair_positions_list.append({
                        'pos_id': pos_id,
                        'symbol': pos['symbol'],
                        'side': pos['side'],
                        'amount': pos['amount'],
                        'entry_price': pos['entry_price'],
                        'current_price': current_price,
                        'pnl': pnl,
                        'margin': pos['margin']
                    })
                    positions_to_remove.append(i)
            
            # Bu pair'e ait pozisyonları unmatched listesinden çıkar
            for i in reversed(positions_to_remove):
                unmatched_positions.pop(i)
            
            if pair_positions_list:
                # Pair detaylarını hesapla
                total_margin = sum(p['margin'] for p in pair_positions_list)
                total_pnl = sum(p['pnl'] for p in pair_positions_list)
                
                # TUTARSIZLIK KONTROLÜ - Action ile pozisyonları karşılaştır
                expected_sides = {}
                if "SHORT" in action and symbol1 in action.split("SHORT")[0]:
                    expected_sides[symbol1] = "short"
                    expected_sides[symbol2] = "long"
                elif "SHORT" in action and symbol2 in action.split("SHORT")[0]:
                    expected_sides[symbol2] = "short"
                    expected_sides[symbol1] = "long"
                elif "LONG" in action and symbol1 in action.split("LONG")[0]:
                    expected_sides[symbol1] = "long"
                    expected_sides[symbol2] = "short"
                elif "LONG" in action and symbol2 in action.split("LONG")[0]:
                    expected_sides[symbol2] = "long"
                    expected_sides[symbol1] = "short"
                
                # Gerçek side'ları kontrol et
                actual_sides = {}
                for p in pair_positions_list:
                    actual_sides[p['symbol']] = p['side']
                
                inconsistent = False
                inconsistency_details = []
                for symbol, expected_side in expected_sides.items():
                    if symbol in actual_sides and actual_sides[symbol] != expected_side:
                        inconsistent = True
                        inconsistency_details.append(f"{symbol}: Beklenen={expected_side}, Gerçek={actual_sides[symbol]}")
                
                # Açılış tarihi
                timestamp = pair_data["timestamp"]
                open_time = datetime.fromisoformat(timestamp)
                
                matched_pairs[pair_name] = {
                    'pair_name': pair_name,
                    'action': action,
                    'open_time': open_time,
                    'total_margin': total_margin,
                    'total_pnl': total_pnl,
                    'leverage': pair_data["leverage"],
                    'position_size': pair_data["position_size"],
                    'positions': pair_positions_list,
                    'inconsistent': inconsistent,
                    'inconsistency_details': inconsistency_details
                }
        
        # Kalan eşleşmemiş pozisyonları otomatik pair'lere grupla
        orphan_pairs = {}
        symbols_used = set()
        
        for pos_id, pos in unmatched_positions:
            symbol = pos['symbol']
            if symbol in symbols_used:
                continue
                
            # Bu sembol için pair partner'ı bul
            partner_symbol = None
            partner_pos = None
            
            for other_pos_id, other_pos in unmatched_positions:
                if (other_pos['symbol'] != symbol and 
                    other_pos['symbol'] not in symbols_used):
                    partner_symbol = other_pos['symbol']
                    partner_pos = (other_pos_id, other_pos)
                    break
            
            if partner_pos:
                # Otomatik pair oluştur
                pair_name = f"{symbol}-{partner_symbol}"
                
                # Her iki pozisyon için de PnL hesapla
                current_price1 = 0
                pnl1 = 0
                if symbol in price_data.columns:
                    current_price1 = price_data[symbol].iloc[-1]
                    pnl1 = virtual_portfolio.get_position_pnl(pos_id, current_price1)
                
                current_price2 = 0
                pnl2 = 0
                if partner_symbol in price_data.columns:
                    current_price2 = price_data[partner_symbol].iloc[-1]
                    pnl2 = virtual_portfolio.get_position_pnl(partner_pos[0], current_price2)
                
                auto_action = f"{symbol} {pos['side'].upper()}, {partner_symbol} {partner_pos[1]['side'].upper()}"
                
                orphan_pairs[pair_name] = {
                    'pair_name': pair_name,
                    'action': auto_action,
                    'open_time': datetime.fromisoformat(pos['timestamp']),
                    'total_margin': pos['margin'] + partner_pos[1]['margin'],
                    'total_pnl': pnl1 + pnl2,
                    'leverage': 2,  # Varsayılan
                    'position_size': pos['amount'] + partner_pos[1]['amount'],
                    'positions': [
                        {
                            'pos_id': pos_id,
                            'symbol': symbol,
                            'side': pos['side'],
                            'amount': pos['amount'],
                            'entry_price': pos['entry_price'],
                            'current_price': current_price1,
                            'pnl': pnl1,
                            'margin': pos['margin']
                        },
                        {
                            'pos_id': partner_pos[0],
                            'symbol': partner_symbol,
                            'side': partner_pos[1]['side'],
                            'amount': partner_pos[1]['amount'],
                            'entry_price': partner_pos[1]['entry_price'],
                            'current_price': current_price2,
                            'pnl': pnl2,
                            'margin': partner_pos[1]['margin']
                        }
                    ],
                    'inconsistent': False,
                    'inconsistency_details': [],
                    'auto_generated': True
                }
                
                symbols_used.add(symbol)
                symbols_used.add(partner_symbol)
        
        # Tüm pair'leri birleştir
        all_pairs = {**matched_pairs, **orphan_pairs}
        
        if not all_pairs:
            print("📋 Hiçbir pair oluşturulamadı.")
            return []
        
        # Kar/zarar durumuna göre ayır
        profitable_pairs = [p for p in all_pairs.values() if p['total_pnl'] > 0]
        losing_pairs = [p for p in all_pairs.values() if p['total_pnl'] <= 0]
        
        # Tabloyu yazdır
        print("\n" + "=" * 140)
        print(" " * 45 + "📊 DETAYLI POZİSYON TABLOSU (GELİŞTİRİLMİŞ)")
        print("=" * 140)
        
        # Tutarsızlık uyarıları
        inconsistent_pairs = [p for p in all_pairs.values() if p.get('inconsistent', False)]
        if inconsistent_pairs:
            print(f"\n⚠️ TUTARSIZLIK UYARISI - {len(inconsistent_pairs)} pair'de sorun var:")
            for pair in inconsistent_pairs:
                print(f"   🔴 {pair['pair_name']}: {', '.join(pair['inconsistency_details'])}")
            print("   💡 Bu tutarsızlıklar eski trade açılışlarından kaynaklanabilir.\n")
        
        # Otomatik oluşturulan pair'ler
        auto_pairs = [p for p in all_pairs.values() if p.get('auto_generated', False)]
        if auto_pairs:
            print(f"🤖 OTOMATİK OLUŞTURULAN PAIR'LER: {len(auto_pairs)} adet (pairs dosyasında kayıt yok)")
        
        # Karlı pozisyonlar
        if profitable_pairs:
            print(f"\n🟢 KARLI POZİSYONLAR ({len(profitable_pairs)} adet):")
            print("-" * 140)
            print(f"{'No':<3} {'Pair':<15} {'İşlem':<30} {'Açılış':<19} {'Margin':<12} {'PnL':<12} {'ROI%':<8} {'Durum':<10}")
            print("-" * 140)
            
            for i, pair in enumerate(profitable_pairs, 1):
                time_str = pair['open_time'].strftime('%H:%M %d/%m')
                roi_percent = (pair['total_pnl'] / pair['total_margin']) * 100 if pair['total_margin'] > 0 else 0
                status = "⚠️TUTAR" if pair.get('inconsistent') else "🤖AUTO" if pair.get('auto_generated') else "✅NORM"
                print(f"{i:<3} {pair['pair_name']:<15} {pair['action']:<30} {time_str:<19} "
                      f"{pair['total_margin']:.2f} USDT   {pair['total_pnl']:.2f} USDT   {roi_percent:.1f}%    {status}")
        
        # Zararlı pozisyonlar
        if losing_pairs:
            print(f"\n🔴 ZARARLI POZİSYONLAR ({len(losing_pairs)} adet):")
            print("-" * 140)
            print(f"{'No':<3} {'Pair':<15} {'İşlem':<30} {'Açılış':<19} {'Margin':<12} {'PnL':<12} {'ROI%':<8} {'Durum':<10}")
            print("-" * 140)
            
            for i, pair in enumerate(losing_pairs, len(profitable_pairs) + 1):
                time_str = pair['open_time'].strftime('%H:%M %d/%m')
                roi_percent = (pair['total_pnl'] / pair['total_margin']) * 100 if pair['total_margin'] > 0 else 0
                status = "⚠️TUTAR" if pair.get('inconsistent') else "🤖AUTO" if pair.get('auto_generated') else "✅NORM"
                print(f"{i:<3} {pair['pair_name']:<15} {pair['action']:<30} {time_str:<19} "
                      f"{pair['total_margin']:.2f} USDT   {pair['total_pnl']:.2f} USDT   {roi_percent:.1f}%    {status}")
        
        # Özet
        total_margin = sum(p['total_margin'] for p in all_pairs.values())
        total_pnl = sum(p['total_pnl'] for p in all_pairs.values())
        profitable_count = len(profitable_pairs)
        losing_count = len(losing_pairs)
        total_roi = (total_pnl / total_margin) * 100 if total_margin > 0 else 0
        
        print("-" * 140)
        print(f"📊 ÖZET:")
        print(f"   • Toplam Pair: {len(all_pairs)} | Karlı: {profitable_count} | Zararlı: {losing_count}")
        print(f"   • Toplam Margin: {total_margin:.2f} USDT | Toplam PnL: {total_pnl:.2f} USDT")
        print(f"   • Genel ROI: {total_roi:.1f}% | Başarı Oranı: {(profitable_count/len(all_pairs)*100):.1f}%")
        
        # Risk durumu - GERÇEK %2 Portföy Risk limiti 
        portfolio_summary = virtual_portfolio.get_portfolio_summary()
        risk_usage = (total_margin / portfolio_summary['balance']) * 100
        MAX_PORTFOLIO_RISK_PERCENT = 2.0  # Gerçek risk limiti
        print(f"   • Risk Kullanımı: {risk_usage:.1f}% / {MAX_PORTFOLIO_RISK_PERCENT}%")
        
        # En iyi ve en kötü performans
        if all_pairs:
            best_pair = max(all_pairs.values(), key=lambda x: x['total_pnl'])
            worst_pair = min(all_pairs.values(), key=lambda x: x['total_pnl'])
            print(f"   • En İyi: {best_pair['pair_name']} (+{best_pair['total_pnl']:.2f} USDT)")
            print(f"   • En Kötü: {worst_pair['pair_name']} ({worst_pair['total_pnl']:.2f} USDT)")
        
        print("=" * 140)
        
        return list(all_pairs.values())
        
    except Exception as e:
        logging.error(f"Geliştirilmiş pozisyon tablosu hatası: {e}")
        print(f"❌ Pozisyon tablosu hatası: {e}")
        return []

def calculate_portfolio_risk_metrics():
    """Gelişmiş portföy risk metriklerini hesapla"""
    try:
        summary = virtual_portfolio.get_portfolio_summary()
        initial_balance = DEMO_CONFIG.get("initial_balance", 10000.0)
        
        # Toplam portföy kaybı yüzdesi
        total_loss_percent = abs(summary['total_pnl'] / initial_balance * 100) if summary['total_pnl'] < 0 else 0
        
        # Günlük risk kullanımı (kullanılan margin'e göre)
        daily_risk_usage = (summary['total_margin'] / initial_balance) * 100
        
        # Acil durum seviyesi
        emergency_level = total_loss_percent / EMERGENCY_TOTAL_LOSS_PERCENT * 100
        
        # Risk durumu
        risk_status = "GÜVENLI"
        if daily_risk_usage > DAILY_PORTFOLIO_RISK_PERCENT:
            risk_status = "RİSKLİ"
        if total_loss_percent > EMERGENCY_TOTAL_LOSS_PERCENT / 2:
            risk_status = "TEHLİKELİ"
        if total_loss_percent > EMERGENCY_TOTAL_LOSS_PERCENT:
            risk_status = "ACİL DURUM"
            
        return {
            "total_loss_percent": total_loss_percent,
            "daily_risk_usage": daily_risk_usage,
            "emergency_level": emergency_level,
            "risk_status": risk_status,
            "initial_balance": initial_balance
        }
        
    except Exception as e:
        logging.error(f"Risk metrikleri hesaplama hatası: {e}")
        return {}

async def print_portfolio_summary():
    """Portföy özetini risk metrikleri ile yazdır"""
    try:
        summary = virtual_portfolio.get_portfolio_summary()
        risk_metrics = calculate_portfolio_risk_metrics()
        
        print("\n" + "=" * 70)
        print(" " * 20 + "🤖 DEMO PORTFÖY ÖZETİ")
        print("=" * 70)
        print(f"Toplam Bakiye: {summary['balance']:.2f} USDT")
        print(f"Kullanılan Margin: {summary['total_margin']:.2f} USDT")
        print(f"Serbest Bakiye: {summary['free_balance']:.2f} USDT")
        print(f"Toplam PnL: {summary['total_pnl']:.2f} USDT")
        print(f"Gerçekleşmemiş PnL: {summary['unrealized_pnl']:.2f} USDT")
        print(f"Toplam İşlem: {summary['total_trades']}")
        print(f"Kazanan İşlem: {summary['winning_trades']}")
        print(f"Kaybeden İşlem: {summary['losing_trades']}")
        print(f"Başarı Oranı: {summary['win_rate']:.1f}%")
        print(f"Açık Pozisyonlar: {summary['open_positions']}")
        
        # ROI hesapla
        roi = (summary['total_pnl'] / risk_metrics["initial_balance"]) * 100
        print(f"ROI: {roi:.2f}%")
        
        # GELİŞMİŞ RİSK METRİKLERİ
        print("\n" + "🛡️ RİSK YÖNETİMİ")
        print("-" * 40)
        
        # Portföy riski hesapla (%2 limiti)
        MAX_PORTFOLIO_RISK_PERCENT = 2.0
        portfolio_risk_usage = (summary['total_margin'] / summary['balance']) * 100
        remaining_risk = MAX_PORTFOLIO_RISK_PERCENT - portfolio_risk_usage
        
        print(f"🎯 PORTFÖY RİSK LİMİTİ (%2):")
        print(f"   Kullanılan: {portfolio_risk_usage:.1f}% / {MAX_PORTFOLIO_RISK_PERCENT}%")
        print(f"   Kalan: {remaining_risk:.1f}%")
        print(f"   Durum: {'🟢 GÜVENLİ' if portfolio_risk_usage < 1.5 else '🟡 DİKKAT' if portfolio_risk_usage < 1.8 else '🔴 LİMİT'}")
        
        print(f"\n📊 GENEL RİSK METRİKLERİ:")
        print(f"Risk Durumu: {risk_metrics['risk_status']}")
        print(f"Günlük Risk Kullanımı: {risk_metrics['daily_risk_usage']:.1f}% / {DAILY_PORTFOLIO_RISK_PERCENT}%")
        print(f"Toplam Portföy Kaybı: {risk_metrics['total_loss_percent']:.1f}%")
        print(f"Acil Durum Seviyesi: {risk_metrics['emergency_level']:.1f}% / 100%")
        
        if risk_metrics['risk_status'] == "ACİL DURUM":
            print("🚨 ACİL DURUM: Tüm pozisyonlar kapatılmalı!")
        elif risk_metrics['risk_status'] == "TEHLİKELİ":
            print("⚠️ TEHLİKE: Risk azaltılmalı!")
        elif risk_metrics['risk_status'] == "RİSKLİ":
            print("⚡ RİSKLİ: Yeni işlem açmaktan kaçının!")
        else:
            print("✅ GÜVENLİ: Normal işlem yapabilirsiniz")
            
        print("=" * 70)
        
    except Exception as e:
        logging.error(f"Portföy özeti yazdırma hatası: {e}")

# =============================================================================
# MAIN FUNCTION - ANA FONKSİYON
# =============================================================================

async def show_main_menu():
    """Sadeleştirilmiş ana menü"""
    while True:
        print("\n" + "=" * 80)
        print(" " * 20 + "🚀 PAIRS TRADING SİSTEMİ")
        print("=" * 80)
        print("1. Yeni İşlem Aç")
        print("2. Açık Pozisyonları Takip Et") 
        print("3. Çıkış")
        print("=" * 80)
        
        try:
            choice = input("\nSeçiminiz (1-3): ").strip()
            
            if choice == "1":
                await start_trading_session()
            elif choice == "2":
                await start_position_monitoring()
            elif choice == "3":
                print("💫 Pairs Trading Sistemi kapatılıyor...")
                print("📊 İyi trade'ler dileriz!")
                return
            else:
                print("❌ Geçersiz seçim! Lütfen 1-3 arası bir sayı girin.")
                
        except KeyboardInterrupt:
            print("\n\n💫 Sistem kapatılıyor...")
            return
        except Exception as e:
            print(f"❌ Menü hatası: {e}")
            return

async def start_trading_session():
    """Trading oturumu başlat"""
    while True:
        result = await main_trading_logic()
        if result == "main_menu":
            return  # Ana menüye dön
        else:
            break  # Normal sonlandırma

# Eski menu fonksiyonları kaldırıldı - sadeleştirilmiş sistem

def show_profile_settings():
    """Profil ayarlarını göster"""
    print(f"\n📊 MEVCUT PROFİL AYARLARI:")
    print(f"Aktif Profil: {ACTIVE_PROFILE if ACTIVE_PROFILE else 'Henüz seçilmedi'}")
    if ACTIVE_PROFILE and ACTIVE_PROFILE in PROFILES:
        profile = PROFILES[ACTIVE_PROFILE]
        print(f"Min Korelasyon: {profile['MIN_CORRELATION']}")
        print(f"Z-Score Eşiği: {profile['ZSCORE_THRESHOLD']}")
        print(f"Max P-Value: {profile['MAX_P_VALUE']}")
        print(f"Risk Seviyesi: {'Düşük' if ACTIVE_PROFILE == 'strict' else 'Orta' if ACTIVE_PROFILE == 'enhanced' else 'Yüksek'}")

def show_risk_settings():
    """Risk ayarlarını göster"""
    print(f"\n🛡️ RİSK YÖNETİMİ AYARLARI:")
    print(f"Maksimum Portföy Riski: %2")
    print(f"Demo Başlangıç Bakiyesi: {DEMO_CONFIG['initial_balance']} USDT")
    print(f"Tek İşlem Risk Limiti: %{MAX_SINGLE_TRADE_RISK_PERCENT}")
    print(f"Acil Durum Kaybı Limiti: %{EMERGENCY_TOTAL_LOSS_PERCENT}")

def show_file_locations():
    """Dosya konumlarını göster"""
    print(f"\n📁 DOSYA KONUMLARI:")
    print(f"Ana Veritabanı: {RESULTS_DIR}/")
    print(f"Açık Pozisyonlar: {OPEN_PAIRS_FILE}")
    print(f"Portföy Verisi: {VIRTUAL_PORTFOLIO_FILE}")
    print(f"Trade Analizi: {RESULTS_DIR}/trade_criteria_analysis.json")
    print(f"Cache Klasörü: {CACHE_DIR}/")

def show_detailed_statistics():
    """Detaylı istatistikleri göster"""
    try:
        analysis_file = os.path.join(RESULTS_DIR, "trade_criteria_analysis.json")
        
        if os.path.exists(analysis_file):
            with open(analysis_file, "r", encoding="utf-8") as f:
                analysis_data = json.load(f)
            
            trades = analysis_data.get("trades", [])
            if trades:
                print(f"\n📈 DETAYLI İSTATİSTİKLER:")
                print(f"Toplam işlem sayısı: {len(trades)}")
                
                profitable_trades = [t for t in trades if t.get("is_profitable", False)]
                losing_trades = [t for t in trades if not t.get("is_profitable", False)]
                
                if profitable_trades:
                    avg_profit = sum(t["profit_loss"] for t in profitable_trades) / len(profitable_trades)
                    print(f"Karlı işlem sayısı: {len(profitable_trades)}")
                    print(f"Ortalama kar: {avg_profit:.2f} USDT")
                
                if losing_trades:
                    avg_loss = sum(abs(t["profit_loss"]) for t in losing_trades) / len(losing_trades)
                    print(f"Zararlı işlem sayısı: {len(losing_trades)}")
                    print(f"Ortalama zarar: {avg_loss:.2f} USDT")
                
                # Market cap dağılımı
                market_caps = [t["opening_criteria"].get("market_cap_category", "unknown") for t in trades if "opening_criteria" in t]
                if market_caps:
                    print(f"\nMarket Cap Dağılımı:")
                    for mc in set(market_caps):
                        count = market_caps.count(mc)
                        print(f"  {mc}: {count} işlem")
            else:
                print("📊 Henüz analiz edilecek veri yok.")
        else:
            print("📊 Henüz trade analizi dosyası oluşturulmamış.")
            
    except Exception as e:
        print(f"❌ İstatistik gösterme hatası: {e}")

async def main():
    """Ana fonksiyon - Enhanced Menu System"""
    await show_main_menu()

async def main_trading_logic():
    """Eski main fonksiyonunun trading logic kısmı"""
    global top_symbols, price_data, SELECTED_MODE, DEMO_MODE, ACTIVE_PROFILE
    global OPEN_PAIRS_FILE, VIRTUAL_PORTFOLIO_FILE, TRADE_HISTORY_FILE, CORRELATION_HISTORY_FILE, virtual_portfolio
    
    # Mode seçimi
    SELECTED_MODE = select_trading_mode()
    DEMO_MODE = SELECTED_MODE in ["demo", "monitor_only"]
    
    print("\n" + "=" * 80)
    print(f" " * 15 + f"🚀 {TRADING_MODES[SELECTED_MODE]['name'].upper()}")
    print("=" * 80)
    
    # Monitor Only mode için özel işlem gecikmeli yapılacak
    monitor_only_mode = (SELECTED_MODE == "monitor_only")
    
    # Demo mode için kullanıcı kontrolü
    if SELECTED_MODE == "demo":
        print("Mod: DEMO MODE (Sanal Para)")
        print("İşlem Açma: KULLANICI KONTROLÜ")
        print("Otomatik Monitoring: KAPALI")
        print("Program Bitişi: İşlemler açıldıktan sonra")
        print("=" * 80 + "\n")
    
    # Profil seçimi - Sadece Demo mode için gerekli
    if SELECTED_MODE == "demo":
        ACTIVE_PROFILE = select_trading_profile()
    else:
        # Monitor Only mode için varsayılan profil
        ACTIVE_PROFILE = "balanced"
        print(f"Monitor Only Mode: Varsayılan profil ({ACTIVE_PROFILE}) kullanılıyor")
    
    # Profil değerlerini güncelle - Global değişkenleri ayarla
    global MIN_CORRELATION, MAX_P_VALUE, ZSCORE_THRESHOLD, MIN_BACKTEST_PNL
    global HEDGE_STABILITY_THRESHOLD, CORRELATION_WINDOW, RECENT_CORR_THRESHOLD
    
    profile_config = PROFILES[ACTIVE_PROFILE]
    MIN_CORRELATION = profile_config["MIN_CORRELATION"]
    MAX_P_VALUE = profile_config["MAX_P_VALUE"]
    ZSCORE_THRESHOLD = profile_config["ZSCORE_THRESHOLD"]
    MIN_BACKTEST_PNL = profile_config["MIN_BACKTEST_PNL"]
    HEDGE_STABILITY_THRESHOLD = profile_config["HEDGE_STABILITY_THRESHOLD"]
    CORRELATION_WINDOW = profile_config["CORRELATION_WINDOW"]
    RECENT_CORR_THRESHOLD = profile_config["RECENT_CORR_THRESHOLD"]
    
    # Dosya yapılandırması
    if SELECTED_MODE == "demo":
        log_suffix = "DEMO"
    elif SELECTED_MODE == "monitor_only":
        log_suffix = "MONITOR"
    else:
        log_suffix = "ENHANCED"
    OPEN_PAIRS_FILE = os.path.join(RESULTS_DIR, f"open_pairs_{log_suffix}.json")
    VIRTUAL_PORTFOLIO_FILE = os.path.join(RESULTS_DIR, f"virtual_portfolio_{log_suffix}.json")
    TRADE_HISTORY_FILE = os.path.join(RESULTS_DIR, f"trade_history_{log_suffix}.json")
    CORRELATION_HISTORY_FILE = os.path.join(RESULTS_DIR, f"correlation_history_{log_suffix}.json")
    
    # Virtual portfolio'yu doğru dosya yolu ile tanımla
    virtual_portfolio = VirtualPortfolio(DEMO_CONFIG["initial_balance"] if DEMO_MODE else 10000.0)
    
    # Monitor Only mode kontrolü - dosya yolları ayarlandıktan sonra
    if monitor_only_mode:
        print("Mod: MONITOR ONLY (Sadece Takip)")
        print("Yeni İşlem: KAPALI")
        print("Mevcut Pozisyonlar: TAKİP EDİLİYOR")
        print("=" * 80 + "\n")
        
        # AKILLI DOSYA TESPİTİ - Demo dosyaları varsa onları kullan
        demo_pairs_file = os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")
        demo_portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio_DEMO.json")
        
        # Demo dosyaları var mı kontrol et
        demo_pairs_exist = os.path.exists(demo_pairs_file)
        demo_portfolio_exist = os.path.exists(demo_portfolio_file)
        monitor_pairs_exist = os.path.exists(OPEN_PAIRS_FILE)
        monitor_portfolio_exist = os.path.exists(VIRTUAL_PORTFOLIO_FILE)
        
        print("📂 DOSYA DURUMU KONTROLİ:")
        print(f"   • Demo Pairs: {'✅ Var' if demo_pairs_exist else '❌ Yok'}")
        print(f"   • Demo Portfolio: {'✅ Var' if demo_portfolio_exist else '❌ Yok'}")
        print(f"   • Monitor Pairs: {'✅ Var' if monitor_pairs_exist else '❌ Yok'}")
        print(f"   • Monitor Portfolio: {'✅ Var' if monitor_portfolio_exist else '❌ Yok'}")
        
        # Demo dosyaları varsa ve Monitor dosyaları yoksa, Demo dosyalarını kullan
        if demo_pairs_exist and demo_portfolio_exist and not (monitor_pairs_exist and monitor_portfolio_exist):
            print("\n💡 Demo dosyaları bulundu, Monitor Only için bu dosyalar kullanılacak...")
            
            # Global dosya yollarını Demo dosyalarına yönlendir
            OPEN_PAIRS_FILE = demo_pairs_file
            VIRTUAL_PORTFOLIO_FILE = demo_portfolio_file
            
            # Virtual portfolio'yu yeniden yükle
            virtual_portfolio = VirtualPortfolio(DEMO_CONFIG["initial_balance"] if DEMO_MODE else 10000.0)
            
            print(f"✅ Demo dosyaları Monitor Only modda kullanılıyor")
            print(f"   • Pairs: {OPEN_PAIRS_FILE}")
            print(f"   • Portfolio: {VIRTUAL_PORTFOLIO_FILE}")
        
        # Açık pozisyon var mı kontrol et
        open_pairs = get_open_pairs_demo()
        
        if not virtual_portfolio.positions and not open_pairs:
            print("❌ Takip edilecek açık pozisyon bulunamadı!")
            print("Hem Virtual Portfolio hem de Pairs dosyası boş.")
            need_user_choice = True
        elif not virtual_portfolio.positions:
            print("❌ Virtual Portfolio boş!")
            print(f"Pairs dosyası: {len(open_pairs)} pair var ama Virtual Portfolio boş.")
            need_user_choice = True
        elif not open_pairs:
            print("⚠️ Virtual Portfolio'de pozisyonlar var ama pairs dosyası boş!")
            print(f"Virtual Portfolio: {len(virtual_portfolio.positions)} pozisyon")
            print(f"Pairs dosyası: {len(open_pairs)} pair")
            print("Bu dosya uyumsuzluğu Monitor Only modunu engelliyor.")
            need_user_choice = True
        else:
            need_user_choice = False
        
        if need_user_choice:
            print("\n" + "=" * 80)
            print(" " * 25 + "📋 SEÇENEKLER")
            print("=" * 80)
            print("1. Demo Mode'a geç (Yeni işlemler aç)")
            print("2. Pozisyon dosyalarını kontrol et")
            print("3. Programdan çık")
            
            while True:
                try:
                    choice = input("\nSeçiminiz (1-3): ").strip()
                    
                    if choice == "1":
                        print("\n🔄 Demo Mode'a geçiliyor...")
                        
                        # MONITOR dosyalarından DEMO dosyalarına kopyalama
                        monitor_pairs_file = OPEN_PAIRS_FILE
                        monitor_portfolio_file = VIRTUAL_PORTFOLIO_FILE
                        demo_pairs_file = os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")
                        demo_portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio_DEMO.json")
                        
                        # Monitor dosyaları varsa Demo dosyalarına kopyala
                        if os.path.exists(monitor_pairs_file) and not os.path.exists(demo_pairs_file):
                            shutil.copy2(monitor_pairs_file, demo_pairs_file)
                            print(f"📁 Pairs dosyası kopyalandı: MONITOR → DEMO")
                        
                        if os.path.exists(monitor_portfolio_file) and not os.path.exists(demo_portfolio_file):
                            shutil.copy2(monitor_portfolio_file, demo_portfolio_file)
                            print(f"📁 Portfolio dosyası kopyalandı: MONITOR → DEMO")
                        
                        # Demo mode'a geçiş yap
                        SELECTED_MODE = "demo"
                        DEMO_MODE = True
                        
                        # Ana fonksiyonu demo mode ile tekrar çağır
                        print("=" * 80)
                        print(" " * 20 + "🔄 DEMO MODE'A GEÇİLDİ")
                        print("=" * 80)
                        break
                        
                    elif choice == "2":
                        print(f"\n📂 TÜM DOSYA DURUMU:")
                        
                        # Tüm olası dosyaları kontrol et
                        file_checks = [
                            ("MONITOR Pairs", os.path.join(RESULTS_DIR, "open_pairs_MONITOR.json")),
                            ("MONITOR Portfolio", os.path.join(RESULTS_DIR, "virtual_portfolio_MONITOR.json")),
                            ("DEMO Pairs", os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")),
                            ("DEMO Portfolio", os.path.join(RESULTS_DIR, "virtual_portfolio_DEMO.json")),
                            ("Legacy Portfolio", os.path.join(RESULTS_DIR, "virtual_portfolio.json"))
                        ]
                        
                        for file_name, file_path in file_checks:
                            if os.path.exists(file_path):
                                try:
                                    if "pairs" in file_name.lower():
                                        with open(file_path, 'r', encoding='utf-8') as f:
                                            data = json.load(f)
                                        print(f"   ✅ {file_name}: {len(data)} pair")
                                    else:
                                        with open(file_path, 'r', encoding='utf-8') as f:
                                            data = json.load(f)
                                        positions = data.get('positions', {})
                                        print(f"   ✅ {file_name}: {len(positions)} pozisyon")
                                except:
                                    print(f"   ⚠️ {file_name}: Dosya bozuk")
                            else:
                                print(f"   ❌ {file_name}: Yok")
                        
                        print(f"\n💡 Şu anda kullanılan dosyalar:")
                        print(f"   • Open Pairs: {OPEN_PAIRS_FILE}")
                        print(f"   • Virtual Portfolio: {VIRTUAL_PORTFOLIO_FILE}")
                        
                        print("\n💡 Demo Mode ile yeni işlemler açabilir veya dosyaları manuel düzenleyebilirsiniz.")
                        continue
                        
                    elif choice == "3":
                        print("✅ Program sonlandırılıyor...")
                        return
                        
                    else:
                        print("❌ Geçersiz seçim! Lütfen 1-3 arası bir sayı girin.")
                        
                except (KeyboardInterrupt, EOFError):
                    print("\n✅ Program sonlandırılıyor...")
                    return
            
            # Demo mode seçildiyse devam et, yoksa return et
            if choice != "1":
                return
        
        if not need_user_choice:
            print(f"✅ {len(virtual_portfolio.positions)} açık pozisyon bulundu - Monitoring başlatılıyor...")
        else:
            print(f"✅ Monitoring başlatılıyor...")
        
        # Sadece monitoring yap
        try:
            exchange = await get_exchange(mode="demo")
            if exchange:
                # Sembol listesini mevcut pozisyonlardan al
                symbols_in_positions = list(set(pos['symbol'] for pos in virtual_portfolio.positions.values()))
                top_symbols = symbols_in_positions
                
                # Veri çek
                price_data = await fetch_all_historical_data_demo(exchange, top_symbols, days=200)
                
                await start_monitor_only_mode(exchange)
                await exchange.close()
            else:
                print("❌ Exchange bağlantısı başarısız!")
        except Exception as e:
            print(f"❌ Monitor Only mode hatası: {e}")
        
        print(f"\n🏁 MONITOR ONLY tamamlandı.")
        return
    
    # Loglama yeniden yapılandır
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    
    log_filename = f"pairs_trading_v9_{log_suffix.lower()}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(
                os.path.join(RESULTS_DIR, log_filename), encoding="utf-8"
            ),
            logging.StreamHandler(),
        ],
        force=True
    )
    
    print(f"Profil: {ACTIVE_PROFILE.upper()}")
    print(f"Min Korelasyon: {MIN_CORRELATION}")
    print(f"Z-Score Eşiği: {ZSCORE_THRESHOLD}")
    print(f"Telegram Bildirimleri: {'AÇIK' if DEMO_CONFIG.get('ENABLE_TELEGRAM', True) else 'KAPALI'}")
    print("=" * 80 + "\n")
    
    # Virtual portfolio ayarları
    if DEMO_MODE:
        virtual_portfolio.load_portfolio()
    
    exchange = None
    opened_trades = []
    
    try:
        # Exchange bağlantısı - Demo mode
        exchange = await get_exchange(mode="demo")
        if not exchange:
            print(f"❌ {SELECTED_MODE.upper()} mode için exchange bağlantısı başarısız!")
            return
        
        # Sembol listesini al
        symbol_limit = 20 if DEMO_MODE else 60
        top_symbols = await get_futures_symbols_enhanced(exchange, SELECTED_MODE, limit=symbol_limit)
        if not top_symbols:
            print("❌ Sembol listesi alınamadı!")
            return
        
        print(f"✅ {len(top_symbols)} sembol bulundu: {', '.join(top_symbols[:10])}...")
        
        # Verileri çek
        start_time = time.time()
        price_data = await fetch_all_historical_data_demo(exchange, top_symbols, days=200)
        print(f"✅ Veri çekme süresi: {time.time() - start_time:.2f} saniye")
        
        if price_data.empty or price_data.shape[0] < MIN_DATA_POINTS:
            print("❌ Yeterli veri yok!")
            await send_notification(f"⚠️ {SELECTED_MODE.upper()} MODE: Yeterli veri çekilemedi, işlem durduruldu.")
            return
        
        print(f"✅ Veri boyutu: {price_data.shape}")
        
                # Mevcut pozisyonları kontrol et - Demo mode için sadece kritik durumlar
        closed_pairs = await check_and_close_demo_positions(price_data, ask_confirmation=False, demo_mode_check=True)
        if closed_pairs:
            print(f"✅ {len(closed_pairs)} demo pozisyon kapatıldı (kritik durum): {', '.join(closed_pairs)}")
        
        # Pair kombinasyonlarını oluştur
        pairs = list(combinations(price_data.columns, 2))
        all_pairs = []
        batch_size = 100
        
        print(f"\n🔍 Toplam {len(pairs)} pair kombinasyonu analiz ediliyor...")
        start_time = time.time()
        
        for i in tqdm(range(0, len(pairs), batch_size), desc="Pair analizi"):
            batch = pairs[i:i + batch_size]
            batch_results = await analyze_pairs_batch_demo(exchange, price_data, batch)
            all_pairs.extend(batch_results)
        
        print(f"✅ Pair analiz süresi: {time.time() - start_time:.2f} saniye")
        
        # Actionable pairs filtrele
        start_time = time.time()
        
        filtered_pairs = []
        for pair_data in all_pairs:
            if not pair_data or "current_zscore" not in pair_data:
                continue
            
            current_z = pair_data["current_zscore"]
            # Güvenli threshold değerleri
            zscore_threshold = ZSCORE_THRESHOLD or 1.0
            min_correlation = MIN_CORRELATION or 0.3
            max_p_value = MAX_P_VALUE or 0.5
            min_backtest_pnl = MIN_BACKTEST_PNL or -0.5
            
            if (abs(current_z) >= zscore_threshold and
                pair_data["correlation"] >= min_correlation and
                pair_data["p_value"] <= max_p_value and
                pair_data["backtest_pnl"] >= min_backtest_pnl):
                filtered_pairs.append(pair_data)
        
        # En iyi çiftleri seç
        used_symbols = set()
        actionable_pairs = {}
        
        def calculate_pair_score(pair_data):
            corr_score = pair_data["correlation"] * 100
            p_value_score = (1.0 / max(pair_data["p_value"], 0.001)) * 10
            pnl_score = max(pair_data["backtest_pnl"], 0) / 10
            zscore_score = abs(pair_data["current_zscore"]) * 5
            return corr_score + p_value_score + pnl_score + zscore_score
        
        filtered_pairs.sort(key=calculate_pair_score, reverse=True)
        
        for pair_data in filtered_pairs:
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            
            if symbol1 not in used_symbols and symbol2 not in used_symbols:
                pair_key = f"{symbol1}-{symbol2}"
                actionable_pairs[pair_key] = pair_data
                used_symbols.add(symbol1)
                used_symbols.add(symbol2)
                
                logging.info(f"En iyi çift seçildi: {pair_key} (Skor: {calculate_pair_score(pair_data):.2f})")
        
        print(f"✅ Filtreleme süresi: {time.time() - start_time:.2f} saniye")
        print(f"✅ İşlem yapılabilir {len(actionable_pairs)} pair bulundu")
        
        if not actionable_pairs:
            print("⚠️ İşlem yapılabilir pair bulunamadı!")
            await send_notification(f"⚠️ {SELECTED_MODE.upper()} MODE: İşlem yapılabilir pair bulunamadı.")
            return
        
                # Portföy özetini yazdır
        await print_portfolio_summary()
        
        # Açık pozisyonları kontrol et (tekrar açma)
        open_pairs = get_open_pairs_demo()
        
        # Virtual Portfolio'den de pair'leri tespit et
        virtual_pairs = set()
        if virtual_portfolio.positions:
            symbols = [pos['symbol'] for pos in virtual_portfolio.positions.values()]
            unique_symbols = list(set(symbols))
            
            # Her sembol çifti için pair oluştur (mevcut pozisyonlardan)
            for i, sym1 in enumerate(unique_symbols):
                for j, sym2 in enumerate(unique_symbols):
                    if i < j:  # Çift sayma önlemek için
                        pair_name = f"{sym1}-{sym2}"
                        virtual_pairs.add(pair_name)
        
        print(f"\n📋 PAIR DURUM KARŞILAŞTIRMASI:")
        print(f"   • Pairs dosyasındaki kayıt sayısı: {len(open_pairs)}")
        print(f"   • Virtual Portfolio'den tespit edilen pair sayısı: {len(virtual_pairs)}")
        
        if open_pairs:
            print("🔍 Pairs dosyasındaki kayıtlar:")
            for pair_name in open_pairs.keys():
                print(f"   - {pair_name}")
        
        if virtual_pairs:
            print("🔍 Virtual Portfolio'den tespit edilen pair'ler:")
            for pair_name in sorted(virtual_pairs):
                print(f"   - {pair_name}")
        
        if not open_pairs and not virtual_pairs:
            print("🔍 Hiçbir pair bulunamadı")
        
        # Genel durum
        total_effective_pairs = len(virtual_pairs) if virtual_pairs else len(open_pairs)
        print(f"\n📊 İşlem kontrolü: {total_effective_pairs} pair kontrol edilecek")
        
        # İŞLEM FIRSATLARı değerlendir - KULLANICI KONTROLÜ
        print(f"\n💰 İşlem fırsatları analiz sonuçları ({SELECTED_MODE.upper()} MODE):")
        
        for i, (pair, pair_data) in enumerate(actionable_pairs.items(), 1):
            current_z = pair_data["current_zscore"]
            correlation = pair_data["correlation"]
            p_value = pair_data["p_value"]
            hedge_ratio = pair_data["hedge_ratio"]
            volatility = pair_data["volatility"]
            atr = pair_data["atr"]
            backtest_pnl = pair_data["backtest_pnl"]
            action = pair_data["action"]
            
            suggested_leverage = suggest_leverage(current_z, volatility, np.ptp(pair_data["spread"]))
            
            print(f"\n" + "="*70)
            print(f"🎯 {i}. {pair} PAİR ANALİZİ")
            print(f"="*70)
            print(f"💡 İşlem Önerisi: {action}")
            print(f"📊 Teknik Veriler:")
            print(f"   • Z-Score: {current_z:.4f} (Eşik: {ZSCORE_THRESHOLD})")
            print(f"   • Korelasyon: {correlation:.4f} (Min: {MIN_CORRELATION})")
            print(f"   • P-Value: {p_value:.4f} (Max: {MAX_P_VALUE})")
            print(f"   • Hedge Ratio: {hedge_ratio:.4f}")
            print(f"   • Volatilite: {volatility:.4f}")
            print(f"   • ATR: {atr:.4f}")
            print(f"   • Backtest PnL: {backtest_pnl:.2f} USDT (Min: {MIN_BACKTEST_PNL})")
            print(f"   • Önerilen Kaldıraç: {suggested_leverage}x")
            
            # Spread analizi özeti
            spread = pair_data['spread']
            print(f"\n📈 SPREAD ANALİZİ:")
            print(f"   • Ortalama: {np.mean(spread):.4f}")
            print(f"   • Standart Sapma: {np.std(spread):.4f}")
            print(f"   • Aralık: {np.min(spread):.4f} → {np.max(spread):.4f}")
            
            # Pair neden seçildi açıklaması
            print(f"\n🔍 NEDEN SEÇİLDİ:")
            reasons = []
            if abs(current_z) >= ZSCORE_THRESHOLD:
                z_direction = "Pozitif" if current_z > 0 else "Negatif"
                reasons.append(f"Z-Score {z_direction} eşik aştı ({abs(current_z):.2f} ≥ {ZSCORE_THRESHOLD})")
            if correlation >= MIN_CORRELATION:
                reasons.append(f"Yüksek korelasyon ({correlation:.3f} ≥ {MIN_CORRELATION})")
            if p_value <= MAX_P_VALUE:
                reasons.append(f"İstatistiksel anlamlılık (p={p_value:.4f} ≤ {MAX_P_VALUE})")
            if backtest_pnl >= MIN_BACKTEST_PNL:
                reasons.append(f"Pozitif backtest performansı ({backtest_pnl:.2f} ≥ {MIN_BACKTEST_PNL})")
            
            for reason in reasons:
                print(f"   ✅ {reason}")
            
            # AÇIK POZİSYON KONTROLÜ
            pair_already_open = False
            open_reason = ""
            
            # 1) Pairs dosyasında kontrol et
            open_pairs = get_open_pairs_demo()
            for open_pair_name in open_pairs.keys():
                if pair in open_pair_name or open_pair_name in pair:
                    pair_already_open = True
                    open_reason = "Pairs dosyasında kayıtlı"
                    break
            
            # 2) Virtual Portfolio'da kontrol et (eğer pairs dosyasında yoksa)
            if not pair_already_open and virtual_portfolio.positions:
                pair_symbols = pair.split('-')
                if len(pair_symbols) == 2:
                    sym1, sym2 = pair_symbols
                    position_symbols = [pos['symbol'] for pos in virtual_portfolio.positions.values()]
                    
                    # Her iki sembol de virtual portfolio'da varsa pair açık
                    if sym1 in position_symbols and sym2 in position_symbols:
                        pair_already_open = True
                        open_reason = "Virtual Portfolio'da pozisyonlar mevcut"
            
            if pair_already_open:
                print(f"\n⚠️ {pair} ZATEN AÇIK!")
                print(f"   Sebep: {open_reason}")
                continue  # Bu pair'i atla, sonrakine geç
            
                        # KULLANICI ONAYI İSTEME
            print(f"\n🤔 {pair} için işlem açmak istiyor musunuz?")
            
            # Risk hesaplama
            portfolio_summary = virtual_portfolio.get_portfolio_summary()
            total_balance = portfolio_summary['balance']
            used_margin_percent = (portfolio_summary['total_margin'] / total_balance) * 100
            
            # Risk kontrolü - Toplam risk sınırı
            if used_margin_percent >= DEMO_CONFIG["max_total_risk_percent"]:
                print(f"\n⚠️ RİSK SINIRI AŞILIYOR!")
                print(f"   Kullanılan toplam risk: {used_margin_percent:.1f}%")
                print(f"   Risk limiti: {DEMO_CONFIG['max_total_risk_percent']}%")
                print(f"   Bu pair atlanıyor...")
                continue
            
            # SIKI RİSK YÖNETİMİ - Maksimum %2 Portföy Riski
            MAX_PORTFOLIO_RISK_PERCENT = 2.0  # Maksimum %2 portföy riski
            
            # Mevcut kullanılan risk
            current_risk_percent = (portfolio_summary['total_margin'] / total_balance) * 100
            
            # Kalan kullanılabilir risk
            remaining_risk_percent = MAX_PORTFOLIO_RISK_PERCENT - current_risk_percent
            
            # Bu işlem için kullanılabilir maksimum miktar
            if remaining_risk_percent <= 0:
                print(f"\n⚠️ PORTFÖY RİSK LİMİTİ AŞILIYOR!")
                print(f"   Mevcut risk kullanımı: {current_risk_percent:.1f}%")
                print(f"   Maksimum izin verilen: {MAX_PORTFOLIO_RISK_PERCENT}%")
                print(f"   Bu pair atlanıyor...")
                continue
            
            # Dinamik pozisyon büyüklüğü - Kalan riskin %50'si (çünkü margin gerekiyor)
            position_size = (total_balance * remaining_risk_percent * 0.5) / 100.0
            
            # Minimum ve maksimum pozisyon büyüklüğü kontrolü
            min_position = CONFIG["risk_management"]["min_position_size"]
            max_position = min(CONFIG["risk_management"]["max_position_size"], 
                             total_balance * MAX_PORTFOLIO_RISK_PERCENT / 100.0)  # %2 limitini aşmasın
            position_size = max(min_position, min(max_position, position_size))
            
            print(f"\n💼 POZİSYON BİLGİLERİ:")
            print(f"   💰 Portföy bakiyesi: {total_balance:.2f} USDT")
            print(f"   📊 Bu işlem için miktar: {position_size:.2f} USDT")
            print(f"   🔒 Mevcut risk kullanımı: {current_risk_percent:.1f}%")
            print(f"   🎯 Kalan kullanılabilir risk: {remaining_risk_percent:.1f}%")
            print(f"   ⚠️ Maksimum portföy riski: {MAX_PORTFOLIO_RISK_PERCENT}%")
            print(f"   📈 Önerilen kaldıraç: {suggested_leverage}x")
            
            # Kullanıcı onayı al
            try:
                user_choice = input(f"\n💡 {pair} işlemini açmak istiyor musunuz? (e/h/hepsi/dur): ").strip().lower()
                
                if user_choice in ['e', 'evet', 'yes', 'y']:
                    # Tek pair aç
                    print(f"\n🔄 {pair} için işlem açılıyor...")
                    success = await execute_demo_trade(
                        pair_data, action, position_size, suggested_leverage
                    )
                    
                    if success:
                        opened_trades.append({
                            "pair": pair,
                            "action": action,
                            "position_size": position_size,
                            "leverage": suggested_leverage
                        })
                        print(f"✅ {pair} işlemi başarıyla açıldı!")
                    else:
                        print(f"❌ {pair} işlemi açılamadı!")
                        
                elif user_choice in ['hepsi', 'all', 'a']:
                    # Kalan tüm pair'leri aç
                    print(f"\n🚀 Kalan tüm pair'ler açılıyor...")
                    for j, (remaining_pair, remaining_data) in enumerate(list(actionable_pairs.items())[i-1:], i):
                        # SIKI RİSK KONTROLÜ tekrar
                        portfolio_summary = virtual_portfolio.get_portfolio_summary()
                        total_balance = portfolio_summary['balance']
                        current_risk_percent = (portfolio_summary['total_margin'] / total_balance) * 100
                        remaining_risk_percent = MAX_PORTFOLIO_RISK_PERCENT - current_risk_percent
                        
                        if remaining_risk_percent <= 0:
                            print(f"⚠️ %2 Portföy risk limiti aşıldı, kalan pair'ler atlanıyor...")
                            break
                        
                        # Pozisyon büyüklüğü yeniden hesapla - %2 limitine uygun
                        position_size = (total_balance * remaining_risk_percent * 0.5) / 100.0
                        max_position = min(CONFIG["risk_management"]["max_position_size"], 
                                         total_balance * MAX_PORTFOLIO_RISK_PERCENT / 100.0)
                        position_size = max(min_position, min(max_position, position_size))
                        
                        success = await execute_demo_trade(
                            remaining_data, remaining_data["action"], position_size, 
                            suggest_leverage(remaining_data["current_zscore"], 
                                           remaining_data["volatility"], 
                                           np.ptp(remaining_data["spread"]))
                        )
                        
                        if success:
                            opened_trades.append({
                                "pair": remaining_pair,
                                "action": remaining_data["action"], 
                                "position_size": position_size,
                                "leverage": suggest_leverage(remaining_data["current_zscore"], 
                                                           remaining_data["volatility"], 
                                                           np.ptp(remaining_data["spread"]))
                            })
                            print(f"✅ {remaining_pair} açıldı")
                        else:
                            print(f"❌ {remaining_pair} açılamadı")
                    
                    break  # Tüm pair'ler işlendi, döngüden çık
                    
                elif user_choice in ['dur', 'stop', 's']:
                    print(f"\n🛑 İşlem açma durduruldu.")
                    break  # Döngüden çık
                    
                else:
                    print(f"⏭️ {pair} atlandı")
                    
            except (KeyboardInterrupt, EOFError):
                print(f"\n🛑 Kullanıcı tarafından durduruldu.")
                break
        
                # Final özeti
        print(f"\n📊 İşlem sonrası durum ({SELECTED_MODE.upper()}):")
        await print_portfolio_summary()
        
        if opened_trades:
            print(f"\n🎉 Açılan İşlemler ({SELECTED_MODE.upper()}):")
            for trade in opened_trades:
                print(f"   {trade['pair']}: {trade['action']}, "
                      f"Pozisyon: {trade['position_size']:.2f} USDT, "
                      f"Kaldıraç: {trade['leverage']}x")
        else:
            print(f"\n📋 Yeni İşlem Açılmadı:")
            print(f"   Kullanıcı tarafından atlandı veya işlem başarısız")
        
        # İstatistikleri hesapla
        skipped_pairs = len(actionable_pairs) - len(opened_trades)
        
        # Özet istatistikler
        if skipped_pairs > 0:
            print(f"\n📊 İşlem Özeti:")
            print(f"   ✅ Yeni açılan: {len(opened_trades)}")
            print(f"   ⚠️ Atlandı (zaten açık/risk limiti): {skipped_pairs}")
            print(f"   📈 Toplam uygun pair: {len(actionable_pairs)}")
            print(f"\n💡 NOT: Atlandı sayısı, hem mevcut pozisyonlar hem de risk limiti nedeniyle")
            print(f"      açılamayan pair'leri içerir.")
        
        # Başarı bildirimi
        notification = f"🤖 {SELECTED_MODE.upper()} MODE TAMAMLANDI (OTOMATİK)\n"
        notification += f"Analiz edilen pair: {len(pairs)}\n"
        notification += f"Uygun pair: {len(actionable_pairs)}\n"
        notification += f"Açılan işlem: {len(opened_trades)}\n"
        if skipped_pairs > 0:
            notification += f"Atlandı (açık/risk): {skipped_pairs}"
        
        await send_notification(notification)
        
        # PROGRAM TAMAMLANDI - KULLANICIYA DEVAM SEÇENEĞI SUN
        print(f"\n" + "=" * 80)
        print(" " * 25 + "✅ İŞLEMLER TAMAMLANDI")
        print("=" * 80)
        print("Demo işlemler başarıyla açıldı!")
        print("=" * 80)
        
        await send_notification("✅ DEMO İŞLEMLER AÇILDI\nProgram tamamlandı.")
        
        # Demo mode sonrası seçenek sunma
        if DEMO_MODE:
            if virtual_portfolio.positions:
                print(f"\n💡 {len(virtual_portfolio.positions)} açık pozisyonunuz var. Ne yapmak istiyorsunuz?")
                print("1. Monitor Only modda devam et (Manuel kontrol)")
                print("2. 24/7 Sürekli Monitoring (Otomatik takip)")
                print("3. Trade Kriterlerini Analiz Et")
                print("4. Ana Menüye Dön")
                print("5. Programdan Çık")
                
                while True:
                    try:
                        choice = input("\nSeçiminiz (1-5): ").strip()
                        
                        if choice == "1":
                            print(f"\n🔍 Monitor Only moduna geçiliyor...")
                            
                            # DEMO dosyalarından MONITOR dosyalarına kopyalama
                            demo_pairs_file = os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")
                            demo_portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio_DEMO.json")
                            monitor_pairs_file = os.path.join(RESULTS_DIR, "open_pairs_MONITOR.json")
                            monitor_portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio_MONITOR.json")
                            
                            # Demo dosyaları varsa Monitor dosyalarına kopyala
                            if os.path.exists(demo_pairs_file):
                                shutil.copy2(demo_pairs_file, monitor_pairs_file)
                                print(f"📁 Pairs dosyası kopyalandı: DEMO → MONITOR")
                            
                            if os.path.exists(demo_portfolio_file):
                                shutil.copy2(demo_portfolio_file, monitor_portfolio_file)
                                print(f"📁 Portfolio dosyası kopyalandı: DEMO → MONITOR")
                            
                            # Sembol listesini mevcut pozisyonlardan al
                            symbols_in_positions = list(set(pos['symbol'] for pos in virtual_portfolio.positions.values()))
                            top_symbols = symbols_in_positions
                            
                            # Güncel veri çek
                            price_data = await fetch_all_historical_data_demo(exchange, top_symbols, days=200)
                            
                            # Monitor Only mode başlat
                            await start_monitor_only_mode(exchange)
                            
                            # Monitor only sonrası ana menüye dön seçeneği
                            return_choice = input("\nAna menüye dönmek istiyor musunuz? (e/h): ").strip().lower()
                            if return_choice in ['e', 'evet', 'yes', 'y']:
                                return "main_menu"  # Ana menüye dön
                            break
                            
                        elif choice == "2":
                            print(f"\n🔄 24/7 Sürekli Monitoring başlatılıyor...")
                            
                            # Monitoring aralığı sor
                            try:
                                interval = input("Kontrol aralığı (dakika, varsayılan 5): ").strip()
                                interval = int(interval) if interval else 5
                                interval = max(1, min(60, interval))  # 1-60 dakika arası
                            except:
                                interval = 5
                            
                            print(f"⏰ {interval} dakika aralıklarla monitoring başlıyor...")
                            print("⚠️ Bu mod bilgisayarınızın sürekli açık kalmasını gerektirir!")
                            print("🔄 24/7 protection için VPS kullanmanız önerilir.")
                            
                            confirm = input("\nDevam etmek istiyor musunuz? (e/h): ").strip().lower()
                            if confirm in ['e', 'evet', 'yes', 'y']:
                                await start_continuous_monitoring(exchange, interval)
                            
                            # 24/7 monitoring sonrası ana menüye dön seçeneği
                            return_choice = input("\nAna menüye dönmek istiyor musunuz? (e/h): ").strip().lower()
                            if return_choice in ['e', 'evet', 'yes', 'y']:
                                return "main_menu"  # Ana menüye dön
                            break
                            
                        elif choice == "3":
                            print(f"\n📊 Trade Kriterlerini Analiz Ediliyor...")
                            analyze_profitable_trades()
                            
                            # Analiz sonrası devam seçeneği
                            continue_choice = input("\nAna menüye dönmek istiyor musunuz? (e/h): ").strip().lower()
                            if continue_choice in ['e', 'evet', 'yes', 'y']:
                                return "main_menu"  # Ana menüye dön
                            else:
                                continue
                            
                        elif choice == "4":
                            print("🔙 Ana menüye dönülüyor...")
                            return "main_menu"  # Ana menüye dön
                            
                        elif choice == "5":
                            print("✅ Program sonlandırılıyor...")
                            break
                            
                        else:
                            print("❌ Geçersiz seçim! Lütfen 1-5 arası bir sayı girin.")
                            
                    except (KeyboardInterrupt, EOFError):
                        print("\n✅ Program sonlandırılıyor...")
                        break
            else:
                print("\n💡 Açık pozisyon bulunmuyor.")
                return_choice = input("Ana menüye dönmek istiyor musunuz? (e/h): ").strip().lower()
                if return_choice in ['e', 'evet', 'yes', 'y']:
                    return "main_menu"  # Ana menüye dön
        
        print(f"\n🏁 Trading oturumu tamamlandı.")
        
    except Exception as e:
        logging.error(f"Program hatası: {e}", exc_info=True)
        print(f"❌ Program hatası: {e}")
        await send_notification(f"⚠️ {SELECTED_MODE.upper()} MODE HATA: {e}")
    finally:
        if exchange:
            await exchange.close()
            logging.info("Exchange bağlantısı kapatıldı.")
        print(f"\n🏁 {SELECTED_MODE.upper()} tamamlandı.")

# =============================================================================
# AUTO MONITORING SYSTEM - OTOMATİK MONİTORİNG SİSTEMİ
# =============================================================================

async def start_auto_monitoring_mode(exchange):
    """Otomatik pozisyon takip modu - Kullanıcı müdahalesi olmadan"""
    print("\n" + "=" * 80)
    print(" " * 20 + "🔍 OTOMATİK MONİTORİNG BAŞLADI")
    print("=" * 80)
    print("Açık pozisyonlar sürekli takip ediliyor...")
    print("Manuel kapatma için Ctrl+C basın")
    print("=" * 80 + "\n")
    
    await send_notification("🔄 OTOMATİK MONITORING BAŞLADI\nAçık pozisyonlar takip ediliyor...")
    
    monitoring_count = 0
    
    try:
        while True:
            monitoring_count += 1
            print(f"\n📊 Monitoring #{monitoring_count} - {datetime.now().strftime('%H:%M:%S')}")
            
            # Mevcut pozisyonları kontrol et
            await check_auto_monitoring_positions(exchange)
            
            # Portföy özetini yazdır
            await print_portfolio_summary()
            
            # Belirli aralıklarla bilgilendirme
            if monitoring_count % 5 == 0:  # Her 5 kontrolde
                await send_notification(f"🔄 MONITORING DEVAM EDİYOR\nKontrol #{monitoring_count} tamamlandı")
            
            # Bekleme - Kullanıcı kontrolü ile devam
            try:
                input(f"\n⏳ Devam etmek için Enter'a basın (Ctrl+C ile çık)...")
                await asyncio.sleep(0.5)  # Kısa bekleme
            except EOFError:
                print("⏳ Otomatik devam...")
                await asyncio.sleep(5)  # Otomatik çalışırsa 5 saniye bekle
            
    except KeyboardInterrupt:
        print("\n🛑 Otomatik monitoring durduruldu.")
        await send_notification("🛑 OTOMATİK MONITORING DURDURULDU")
        
        # Manuel monitoring seçeneği sun
        print("\n" + "=" * 80)
        print(" " * 20 + "🔧 MANUEL MONİTORİNG SEÇENEKLERİ")
        print("=" * 80)
        print("1. Tek seferlik kontrol")
        print("2. Tüm pozisyonları kapat")
        print("3. Pozisyonları koru ve programı kapat")
        print("4. Çık")
        
        try:
            choice = input("\nSeçiminiz (1-4): ").strip()
            
            if choice == "1":
                await single_monitoring_check(exchange)
            elif choice == "2":
                await close_all_positions()
            elif choice == "3":
                print("✅ Pozisyonlar korundu. Program kapatılıyor...")
                print("💡 Tekrar monitoring için programı başlatıp 'Monitor Only' seçin.")
                await send_notification("💾 POZİSYONLAR KORUNDU\nProgram kapatıldı. Monitoring için tekrar başlatın.")
            else:
                print("❌ Program sonlandırılıyor.")
        except:
            print("❌ Program sonlandırılıyor.")
    except Exception as e:
        print(f"❌ Otomatik monitoring hatası: {e}")
        await send_notification(f"⚠️ OTOMATİK MONITORING HATA: {e}")

async def start_monitor_only_mode(exchange):
    """Monitor Only Mode - Gelişmiş pozisyon takibi ve yönetimi"""
    print("\n" + "=" * 80)
    print(" " * 20 + "🔍 MONITOR ONLY MODE BAŞLADI")
    print("=" * 80)
    print("Gelişmiş pozisyon takibi ve yönetimi aktif")
    print("Manuel kontrolü için Ctrl+C basın")
    print("=" * 80 + "\n")
    
    # Otomatik kapatma tercihi sor
    print("🤔 OTOMATİK KAPATMA TERCİHİ:")
    print("Monitor Only modda pozisyonlarınız otomatik kapatılsın mı?")
    print("1. Evet - Z-Score ve risk koşullarına göre otomatik kapat")
    print("2. Hayır - Sadece takip et, manuel kapatma")
    print("3. Seçmeli - Her kapatma öncesi onay iste")
    
    auto_close_enabled = True
    auto_close_ask_confirmation = False
    
    while True:
        try:
            choice = input("\nSeçiminiz (1-3): ").strip()
            
            if choice == "1":
                auto_close_enabled = True
                auto_close_ask_confirmation = False
                print("✅ Otomatik kapatma AÇIK - Koşullar sağlandığında pozisyonlar otomatik kapatılacak")
                break
            elif choice == "2":
                auto_close_enabled = False
                auto_close_ask_confirmation = False
                print("✅ Otomatik kapatma KAPALI - Pozisyonlar sadece takip edilecek")
                break
            elif choice == "3":
                auto_close_enabled = True
                auto_close_ask_confirmation = True
                print("✅ Seçmeli kapatma AÇIK - Her kapatma öncesi onay istenecek")
                break
            else:
                print("❌ Geçersiz seçim! Lütfen 1-3 arası bir sayı girin.")
                
        except (KeyboardInterrupt, EOFError):
            print("\n⚠️ Varsayılan: Otomatik kapatma KAPALI")
            auto_close_enabled = False
            auto_close_ask_confirmation = False
            break
    
    await send_notification("🔍 MONITOR ONLY BAŞLADI\nGelişmiş pozisyon takibi aktif...")
    
    monitoring_count = 0
    
    try:
        while True:
            monitoring_count += 1
            print(f"\n📊 Monitor Only #{monitoring_count} - {datetime.now().strftime('%H:%M:%S')}")
            
            # Otomatik pozisyon kontrolü (kapatma koşulları)
            if auto_close_enabled:
                await check_auto_monitoring_positions(exchange, auto_close_ask_confirmation)
            
            # Detaylı pozisyon tablosu
            pair_positions = await print_detailed_positions_table()
            
            # Manuel müdahale için bekleme
            if pair_positions:
                print("\n💡 Seçenekler:")
                print("• Enter: Devam et")
                print("• 'M' + Enter: Pozisyon yönetim menüsü")
                print("• Ctrl+C: Çıkış seçenekleri")
                
                try:
                    user_input = input("\n⏳ ").strip().upper()
                    
                    if user_input == "M":
                        menu_result = await show_position_management_menu(pair_positions)
                        if menu_result == "main_menu":
                            return  # Ana menüye dön
                        # Menu'den sonra güncel verileri tekrar al
                        continue
                    else:
                        # Normal devam
                        await asyncio.sleep(0.5)
                        
                except EOFError:
                    print("⏳ Otomatik devam...")
                    await asyncio.sleep(5)
            else:
                print("\n📋 Açık pozisyon yok. Monitoring durduruluyor...")
                break
                
            # Belirli aralıklarla bilgilendirme
            if monitoring_count % 5 == 0:
                total_pnl = sum(p['total_pnl'] for p in pair_positions)
                await send_notification(f"🔍 MONITOR ONLY DEVAM EDİYOR\nKontrol #{monitoring_count}\nToplam PnL: {total_pnl:.2f} USDT")
            
    except KeyboardInterrupt:
        print("\n🛑 Monitor Only durduruldu.")
        await send_notification("🛑 MONITOR ONLY DURDURULDU")
        
        # Gelişmiş çıkış seçenekleri
        print("\n" + "=" * 80)
        print(" " * 20 + "🔧 MONITOR ONLY ÇIKIŞ SEÇENEKLERİ")
        print("=" * 80)
        print("1. Pozisyon yönetim menüsü")
        print("2. Tek seferlik kontrol")
        print("3. Tüm pair'leri kapat ve çık")
        print("4. Pozisyonları koru ve çık")
        print("5. Ana Menüye Dön")
        print("6. Çık")
        
        try:
            choice = input("\nSeçiminiz (1-6): ").strip()
            
            if choice == "1":
                # Son güncel pozisyon verilerini al
                pair_positions = await print_detailed_positions_table()
                menu_result = await show_position_management_menu(pair_positions)
                if menu_result == "main_menu":
                    return  # Ana menüye dön
                print("✅ Pozisyon yönetimi tamamlandı.")
                
            elif choice == "2":
                await single_monitoring_check(exchange)
                print("✅ Kontrol tamamlandı.")
                
            elif choice == "3":
                confirm = input("⚠️ Tüm pair'leri kapatmak istediğinizden emin misiniz? (evet/hayir): ").strip().lower()
                if confirm in ["evet", "e", "yes", "y"]:
                    await close_all_pairs()
                    print("✅ Tüm pair'ler kapatıldı ve program sonlanıyor.")
                else:
                    print("❌ İşlem iptal edildi.")
                    
            elif choice == "4":
                print("✅ Pozisyonlar korundu. Program kapatılıyor...")
                print("💡 Tekrar monitoring için:")
                print("   - Programı başlat")
                print("   - 'Monitor Only (Sadece Takip Et)' seçin")
                await send_notification("💾 POZİSYONLAR KORUNDU\nMonitor Only program kapatıldı.")
                
            elif choice == "5":
                print("🔙 Ana menüye dönülüyor...")
                return  # Ana menüye dön
                
            else:
                print("❌ Program sonlandırılıyor.")
                
        except:
            print("❌ Program sonlandırılıyor.")
            
    except Exception as e:
        print(f"❌ Monitor Only hatası: {e}")
        await send_notification(f"⚠️ MONITOR ONLY HATA: {e}")

async def check_auto_monitoring_positions(exchange, ask_confirmation=False):
    """Otomatik monitoring için pozisyon kontrolleri"""
    global price_data, top_symbols
    
    try:
        # Güncel fiyat verilerini al
        current_price_data = await fetch_all_historical_data_demo(exchange, top_symbols, days=200)
        
        if current_price_data.empty:
            print("❌ Güncel fiyat verisi alınamadı!")
            return
        
        # Kapatılacak pozisyonları kontrol et
        closed_pairs = await check_and_close_demo_positions(current_price_data, ask_confirmation, demo_mode_check=False)
        
        if closed_pairs:
            print(f"✅ {len(closed_pairs)} pozisyon otomatik kapatıldı: {', '.join(closed_pairs)}")
            
            # Kapatma bildirimi
            notification = f"🎯 OTOMATİK POZISYON KAPATILDI\n"
            notification += f"Kapatılan pair sayısı: {len(closed_pairs)}\n"
            notification += f"Kapatılan pair'ler: {', '.join(closed_pairs)}"
            
            await send_notification(notification)
        else:
            print("ℹ️ Kapatılacak pozisyon bulunamadı.")
        
        # Portföy PnL durumu
        global virtual_portfolio
        
        if virtual_portfolio.positions:
            total_pnl = 0
            for pos_id, pos in virtual_portfolio.positions.items():
                if pos['symbol'] in current_price_data.columns:
                    current_price = current_price_data[pos['symbol']].iloc[-1]
                    pnl = virtual_portfolio.get_position_pnl(pos_id, current_price)
                    total_pnl += pnl
            
            print(f"💰 Toplam Gerçekleşmemiş PnL: {total_pnl:.2f} USDT")
            
            # Önemli PnL değişimi varsa bildir
            if abs(total_pnl) > 50:  # 50 USDT'den fazla
                pnl_status = "KAR" if total_pnl > 0 else "ZARAR"
                await send_notification(f"💰 PnL GÜNCELLEMESI\n{pnl_status}: {abs(total_pnl):.2f} USDT")
        
        # Veri güncelle
        price_data = current_price_data
        
    except Exception as e:
        logging.error(f"Otomatik monitoring kontrol hatası: {e}", exc_info=True)
        print(f"❌ Otomatik monitoring kontrol hatası: {e}")

async def close_pair_by_number(pair_positions, pair_number):
    """Numaraya göre pair'i kapat"""
    try:
        if pair_number < 1 or pair_number > len(pair_positions):
            print(f"❌ Geçersiz numara! 1-{len(pair_positions)} arası seçin.")
            return False
        
        pair_to_close = pair_positions[pair_number - 1]
        pair_name = pair_to_close['pair_name']
        
        print(f"\n🔴 {pair_name} pair'i kapatılıyor...")
        
        # Bu pair'e ait tüm pozisyonları kapat
        closed_count = 0
        total_pnl = 0
        
        symbol1 = pair_to_close['pair_name'].split('-')[0]
        symbol2 = pair_to_close['pair_name'].split('-')[1]
        
        for pos_id, pos in list(virtual_portfolio.positions.items()):
            if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                symbol = pos['symbol']
                if symbol in price_data.columns:
                    current_price = price_data[symbol].iloc[-1]
                    trade_result = virtual_portfolio.close_position(pos_id, current_price)
                    
                    if trade_result:
                        closed_count += 1
                        total_pnl += trade_result['pnl']
                        print(f"   ✅ {symbol} pozisyonu kapatıldı: PnL = {trade_result['pnl']:.2f} USDT")
        
        # Pair kaydını kaldır
        remove_closed_pair_demo(symbol1, symbol2)
        
        print(f"\n📊 PAIR KAPATMA ÖZETİ:")
        print(f"Kapatılan pair: {pair_name}")
        print(f"Kapatılan pozisyon sayısı: {closed_count}")
        print(f"Toplam PnL: {total_pnl:.2f} USDT")
        
        await send_notification(f"🔴 PAIR KAPATILDI\n{pair_name}\nPozisyon: {closed_count}\nPnL: {total_pnl:.2f} USDT")
        
        return True
        
    except Exception as e:
        logging.error(f"Pair kapatma hatası: {e}")
        print(f"❌ Pair kapatma hatası: {e}")
        return False

async def close_all_pairs():
    """Tüm pair'leri kapat"""
    try:
        open_pairs = get_open_pairs_demo()
        if not open_pairs:
            print("ℹ️ Kapatılacak pair yok.")
            return
        
        print(f"\n🔴 {len(open_pairs)} pair kapatılıyor...")
        
        closed_pairs = 0
        total_closed_positions = 0
        total_pnl = 0
        
        for pair_name in list(open_pairs.keys()):
            symbol1, symbol2 = pair_name.split('-')
            
            # Bu pair'e ait pozisyonları kapat
            pair_closed_positions = 0
            pair_pnl = 0
            
            for pos_id, pos in list(virtual_portfolio.positions.items()):
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    symbol = pos['symbol']
                    if symbol in price_data.columns:
                        current_price = price_data[symbol].iloc[-1]
                        trade_result = virtual_portfolio.close_position(pos_id, current_price)
                        
                        if trade_result:
                            pair_closed_positions += 1
                            pair_pnl += trade_result['pnl']
            
            if pair_closed_positions > 0:
                closed_pairs += 1
                total_closed_positions += pair_closed_positions
                total_pnl += pair_pnl
                print(f"   ✅ {pair_name}: {pair_closed_positions} pozisyon, PnL = {pair_pnl:.2f} USDT")
        
        # Tüm pair dosyalarını temizle
        if os.path.exists(OPEN_PAIRS_FILE):
            safe_write_json(OPEN_PAIRS_FILE, {})
        
        print(f"\n📊 TOPLU KAPATMA ÖZETİ:")
        print(f"Kapatılan pair sayısı: {closed_pairs}")
        print(f"Kapatılan toplam pozisyon: {total_closed_positions}")
        print(f"Toplam PnL: {total_pnl:.2f} USDT")
        
        await send_notification(f"🔴 TÜM PAIR'LER KAPATILDI\nPair: {closed_pairs}\nPozisyon: {total_closed_positions}\nPnL: {total_pnl:.2f} USDT")
        
    except Exception as e:
        logging.error(f"Toplu kapatma hatası: {e}")
        print(f"❌ Toplu kapatma hatası: {e}")

async def show_position_management_menu(pair_positions):
    """Pozisyon yönetim menüsü"""
    try:
        print("\n" + "=" * 80)
        print(" " * 25 + "🔧 POZİSYON YÖNETİMİ")
        print("=" * 80)
        print("1. Numaraya göre pair kapat")
        print("2. Tüm pair'leri kapat")
        print("3. Karlı pair'leri kapat")
        print("4. Zararlı pair'leri kapat")
        print("5. Ana Menüye Dön")
        print("6. Geri dön (monitoring'e devam et)")
        
        while True:
            try:
                choice = input("\nSeçiminiz (1-6): ").strip()
                
                if choice == "1":
                    if not pair_positions:
                        print("❌ Kapatılacak pair bulunamadı!")
                        break
                    
                    try:
                        pair_num = int(input(f"Kapatılacak pair numarası (1-{len(pair_positions)}): "))
                        success = await close_pair_by_number(pair_positions, pair_num)
                        if success:
                            print("✅ Pair başarıyla kapatıldı!")
                        break
                    except ValueError:
                        print("❌ Geçersiz numara girişi!")
                        
                elif choice == "2":
                    confirm = input("⚠️ Tüm pair'leri kapatmak istediğinizden emin misiniz? (evet/hayir): ").strip().lower()
                    if confirm in ["evet", "e", "yes", "y"]:
                        await close_all_pairs()
                        print("✅ Tüm pair'ler kapatıldı!")
                    else:
                        print("❌ İşlem iptal edildi.")
                    break
                    
                elif choice == "3":
                    profitable_pairs = [p for p in pair_positions if p['total_pnl'] > 0]
                    if not profitable_pairs:
                        print("❌ Karlı pair bulunamadı!")
                        break
                    
                    confirm = input(f"⚠️ {len(profitable_pairs)} karlı pair'i kapatmak istediğinizden emin misiniz? (evet/hayir): ").strip().lower()
                    if confirm in ["evet", "e", "yes", "y"]:
                        await close_profitable_pairs(profitable_pairs)
                        print("✅ Karlı pair'ler kapatıldı!")
                    else:
                        print("❌ İşlem iptal edildi.")
                    break
                    
                elif choice == "4":
                    losing_pairs = [p for p in pair_positions if p['total_pnl'] <= 0]
                    if not losing_pairs:
                        print("❌ Zararlı pair bulunamadı!")
                        break
                    
                    confirm = input(f"⚠️ {len(losing_pairs)} zararlı pair'i kapatmak istediğinizden emin misiniz? (evet/hayir): ").strip().lower()
                    if confirm in ["evet", "e", "yes", "y"]:
                        await close_losing_pairs(losing_pairs)
                        print("✅ Zararlı pair'ler kapatıldı!")
                    else:
                        print("❌ İşlem iptal edildi.")
                    break
                    
                elif choice == "5":
                    print("🔙 Ana menüye dönülüyor...")
                    return "main_menu"  # Ana menüye dön sinyali
                    
                elif choice == "6":
                    print("🔙 Monitoring'e dönülüyor...")
                    break
                    
                else:
                    print("❌ Geçersiz seçim! Lütfen 1-6 arası bir sayı girin.")
                    
            except (KeyboardInterrupt, EOFError):
                print("\n🔙 Monitoring'e dönülüyor...")
                break
                
    except Exception as e:
        logging.error(f"Pozisyon yönetim menüsü hatası: {e}")
        print(f"❌ Menü hatası: {e}")
    
    return None

async def close_profitable_pairs(profitable_pairs):
    """Karlı pair'leri kapat"""
    try:
        total_pnl = 0
        closed_count = 0
        
        for pair in profitable_pairs:
            pair_name = pair['pair_name']
            symbol1, symbol2 = pair_name.split('-')
            
            # Bu pair'e ait pozisyonları kapat
            for pos_id, pos in list(virtual_portfolio.positions.items()):
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    symbol = pos['symbol']
                    if symbol in price_data.columns:
                        current_price = price_data[symbol].iloc[-1]
                        trade_result = virtual_portfolio.close_position(pos_id, current_price)
                        
                        if trade_result:
                            total_pnl += trade_result['pnl']
            
            # Pair kaydını kaldır
            remove_closed_pair_demo(symbol1, symbol2)
            closed_count += 1
            print(f"   ✅ {pair_name} kapatıldı")
        
        await send_notification(f"🟢 KARLI PAIR'LER KAPATILDI\nAdet: {closed_count}\nToplam PnL: {total_pnl:.2f} USDT")
        
    except Exception as e:
        logging.error(f"Karlı pair kapatma hatası: {e}")

async def close_losing_pairs(losing_pairs):
    """Zararlı pair'leri kapat"""
    try:
        total_pnl = 0
        closed_count = 0
        
        for pair in losing_pairs:
            pair_name = pair['pair_name']
            symbol1, symbol2 = pair_name.split('-')
            
            # Bu pair'e ait pozisyonları kapat
            for pos_id, pos in list(virtual_portfolio.positions.items()):
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    symbol = pos['symbol']
                    if symbol in price_data.columns:
                        current_price = price_data[symbol].iloc[-1]
                        trade_result = virtual_portfolio.close_position(pos_id, current_price)
                        
                        if trade_result:
                            total_pnl += trade_result['pnl']
            
            # Pair kaydını kaldır
            remove_closed_pair_demo(symbol1, symbol2)
            closed_count += 1
            print(f"   ✅ {pair_name} kapatıldı")
        
        await send_notification(f"🔴 ZARARLI PAIR'LER KAPATILDI\nAdet: {closed_count}\nToplam PnL: {total_pnl:.2f} USDT")
        
    except Exception as e:
        logging.error(f"Zararlı pair kapatma hatası: {e}")

# =============================================================================
# 24/7 CONTINUOUS MONITORING SYSTEM - SÜREKLİ MONİTORİNG SİSTEMİ
# =============================================================================

async def start_continuous_monitoring(exchange, check_interval_minutes=5):
    """24/7 sürekli monitoring sistemi"""
    print("\n" + "=" * 80)
    print(" " * 20 + "🔄 24/7 SÜREKLİ MONİTORİNG")
    print("=" * 80)
    print(f"⏰ Kontrol aralığı: {check_interval_minutes} dakika")
    print("🚨 Acil durum: Otomatik pozisyon kapatma")
    print("📱 Telegram bildirimleri aktif")
    print("Ctrl+C ile durdurabilirsiniz")
    print("=" * 80 + "\n")
    
    await send_notification("🔄 24/7 MONİTORİNG BAŞLADI\nSürekli pozisyon takibi aktif...")
    
    monitoring_count = 0
    last_portfolio_status = None
    
    try:
        while True:
            monitoring_count += 1
            current_time = datetime.now().strftime('%H:%M:%S %d/%m')
            print(f"\n🔍 Monitoring #{monitoring_count} - {current_time}")
            
            # Risk durumunu kontrol et
            risk_metrics = calculate_portfolio_risk_metrics()
            current_status = risk_metrics.get('risk_status', 'GÜVENLI')
            
            # Risk durumu değişti mi?
            if last_portfolio_status != current_status:
                status_msg = f"📊 RİSK DURUMU DEĞİŞTİ\n{last_portfolio_status or 'İLK KONTROL'} → {current_status}"
                print(f"📊 Risk durumu: {last_portfolio_status} → {current_status}")
                await send_notification(status_msg)
                last_portfolio_status = current_status
            
            # Acil durum kontrolü
            if current_status == "ACİL DURUM":
                print("🚨 ACİL DURUM TETİKLENDİ!")
                await send_notification("🚨 ACİL DURUM!\nToplam portföy kaybı %10'u aştı!\nTüm pozisyonlar kapatılacak!")
                
                # Tüm pozisyonları kapat
                await close_all_pairs()
                break
            
            # Normal pozisyon kontrolü
            if virtual_portfolio.positions:
                symbols_in_positions = list(set(pos['symbol'] for pos in virtual_portfolio.positions.values()))
                updated_price_data = await fetch_all_historical_data_demo(exchange, symbols_in_positions, days=200)
                
                closed_pairs = await check_and_close_demo_positions(updated_price_data, ask_confirmation=False, demo_mode_check=False)
                
                if closed_pairs:
                    print(f"⚡ {len(closed_pairs)} pozisyon otomatik kapatıldı: {', '.join(closed_pairs)}")
                else:
                    print("✅ Tüm pozisyonlar güvenli aralıkta")
            else:
                print("📋 Açık pozisyon yok - İzleme durduruluyor...")
                await send_notification("📋 TÜM POZİSYONLAR KAPATILDI\n24/7 monitoring sona erdi")
                break
            
            # Periyodik rapor (her 12 kontrolde = 1 saatte)
            if monitoring_count % 12 == 0:
                summary = virtual_portfolio.get_portfolio_summary()
                await send_notification(f"📊 SAATLİK RAPOR\nPnL: {summary['total_pnl']:.2f} USDT\nAçık pozisyon: {summary['open_positions']}\nRisk: {current_status}")
            
            # Bekleme
            await asyncio.sleep(check_interval_minutes * 60)
            
    except KeyboardInterrupt:
        print("\n🛑 24/7 monitoring durduruldu")
        await send_notification("🛑 24/7 MONİTORİNG DURDURULDU\nKullanıcı tarafından sonlandırıldı")
    except Exception as e:
        error_msg = f"❌ 24/7 monitoring hatası: {e}"
        print(error_msg)
        logging.error(error_msg)
        await send_notification(f"❌ MONİTORİNG HATASI\n{e}")

def calculate_risk_based_position_size(total_balance, max_portfolio_risk_percent=2.0, max_pairs=5):
    """Risk bazlı pozisyon büyüklüğü hesapla - %2 Portföy Limiti"""
    try:
        # Maksimum portföy riski miktarı
        max_portfolio_risk_amount = total_balance * (max_portfolio_risk_percent / 100)
        
        # Her pair için maksimum risk (eşit dağıtım)
        risk_per_pair = max_portfolio_risk_amount / max_pairs
        
        # Pozisyon büyüklüğü (margin gereksinimi %50 kabul ederek)
        # Çünkü 1000 USDT pozisyon için ~500 USDT margin gerekiyor (2x kaldıraç ile)
        position_size = risk_per_pair * 2.0  # Margin'in 2 katı pozisyon açabilir
        
        # Minimum ve maksimum limitler
        min_position = CONFIG["risk_management"]["min_position_size"]
        max_position = min(CONFIG["risk_management"]["max_position_size"], 
                          max_portfolio_risk_amount)  # %2 limitini aşmasın
        
        position_size = max(min_position, min(max_position, position_size))
        
        return {
            "position_size": position_size,
            "risk_per_pair": risk_per_pair,
            "max_portfolio_risk_amount": max_portfolio_risk_amount,
            "max_portfolio_risk_percent": max_portfolio_risk_percent,
            "max_pairs": max_pairs
        }
        
    except Exception as e:
        logging.error(f"Risk bazlı pozisyon hesaplama hatası: {e}")
        return {
            "position_size": 100.0,  # Fallback
            "risk_per_pair": 20.0,
            "max_portfolio_risk_amount": 100.0,
            "max_portfolio_risk_percent": 2.0,
            "max_pairs": 5
        }

async def close_all_positions():
    """Legacy fonksiyon - Artık close_all_pairs kullanılıyor"""
    await close_all_pairs()

async def single_monitoring_check(exchange):
    """Tek seferlik monitoring kontrolü"""
    print("\n📊 Tek seferlik pozisyon kontrolü yapılıyor...")
    
    await check_auto_monitoring_positions(exchange)
    await print_portfolio_summary()
    
    print("✅ Monitoring kontrolü tamamlandı.")

# =============================================================================
# DEMO MODE FUNCTIONS - SADECE DEMO MODLARI KALDI
# =============================================================================

def classify_market_cap_category(symbol1, symbol2):
    """Market cap kategorisini sınıflandır"""
    major_coins = ['BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'LINK', 'UNI', 'LTC', 'XRP', 'SOL']
    mid_cap_coins = ['AVAX', 'POL', 'ATOM', 'NEAR', 'FTM', 'ALGO', 'VET', 'ICP', 'THETA', 'FIL']
    
    symbol1_category = "major" if symbol1 in major_coins else "mid" if symbol1 in mid_cap_coins else "small"
    symbol2_category = "major" if symbol2 in major_coins else "mid" if symbol2 in mid_cap_coins else "small"
    
    if symbol1_category == "major" and symbol2_category == "major":
        return "major_major"
    elif symbol1_category == "major" or symbol2_category == "major":
        return "major_mixed"
    elif symbol1_category == "mid" and symbol2_category == "mid":
        return "mid_mid"
    elif symbol1_category == "mid" or symbol2_category == "mid":
        return "mid_mixed"
    else:
        return "small_small"

def classify_pair_type(symbol1, symbol2):
    """Pair tipini sınıflandır"""
    defi_coins = ['UNI', 'LINK', 'AAVE', 'COMP', 'YFI', 'SNX', 'MKR']
    layer1_coins = ['BTC', 'ETH', 'ADA', 'DOT', 'SOL', 'AVAX', 'NEAR', 'ATOM', 'ALGO']
    payment_coins = ['LTC', 'XRP', 'BCH', 'DOGE', 'XLM']
    platform_coins = ['BNB', 'FTT', 'CRO', 'LEO']
    
    def get_sector(symbol):
        if symbol in defi_coins:
            return "defi"
        elif symbol in layer1_coins:
            return "layer1"
        elif symbol in payment_coins:
            return "payment"
        elif symbol in platform_coins:
            return "platform"
        else:
            return "other"
    
    sector1 = get_sector(symbol1)
    sector2 = get_sector(symbol2)
    
    if sector1 == sector2:
        return f"same_sector_{sector1}"
    else:
        return f"cross_sector_{sector1}_{sector2}"

def save_trade_criteria_analysis(pair_name, opening_criteria, closing_result):
    """İşlem kriterlerini ve sonuçlarını analiz için kaydet"""
    try:
        analysis_file = os.path.join(RESULTS_DIR, "trade_criteria_analysis.json")
        
        # Mevcut analiz verilerini yükle
        if os.path.exists(analysis_file):
            with open(analysis_file, "r", encoding="utf-8") as f:
                analysis_data = json.load(f)
        else:
            analysis_data = {"trades": [], "summary": {}}
        
        # Yeni trade kaydı
        trade_record = {
            "pair_name": pair_name,
            "opening_criteria": opening_criteria,
            "closing_result": closing_result,
            "profit_loss": closing_result.get("total_pnl", 0),
            "is_profitable": closing_result.get("total_pnl", 0) > 0,
            "analyzed_at": datetime.now().isoformat()
        }
        
        analysis_data["trades"].append(trade_record)
        
        # Güvenli JSON yazma
        if safe_write_json(analysis_file, analysis_data):
            logging.info(f"Trade analizi kaydedildi: {pair_name}")
        
    except Exception as e:
        logging.error(f"Trade analizi kaydetme hatası: {e}")

def analyze_profitable_trades():
    """Karlı işlemleri analiz et ve öneriler oluştur"""
    try:
        analysis_file = os.path.join(RESULTS_DIR, "trade_criteria_analysis.json")
        
        if not os.path.exists(analysis_file):
            print("📊 Henüz analiz edilecek işlem verisi yok.")
            return None
        
        with open(analysis_file, "r", encoding="utf-8") as f:
            analysis_data = json.load(f)
        
        trades = analysis_data.get("trades", [])
        if not trades:
            print("📊 Analiz edilecek işlem bulunamadı.")
            return None
        
        profitable_trades = [t for t in trades if t["is_profitable"]]
        losing_trades = [t for t in trades if not t["is_profitable"]]
        
        print(f"\n📊 İŞLEM ANALİZİ RAPORU")
        print("=" * 70)
        print(f"Toplam işlem: {len(trades)}")
        print(f"Karlı işlem: {len(profitable_trades)} (%{len(profitable_trades)/len(trades)*100:.1f})")
        print(f"Zararlı işlem: {len(losing_trades)} (%{len(losing_trades)/len(trades)*100:.1f})")
        
        if profitable_trades:
            print(f"\n🟢 KARLI İŞLEMLERİN ORTAK ÖZELLİKLERİ:")
            analyze_criteria_patterns(profitable_trades, "KARLI")
        
        if losing_trades:
            print(f"\n🔴 ZARARLI İŞLEMLERİN ORTAK ÖZELLİKLERİ:")
            analyze_criteria_patterns(losing_trades, "ZARARLI")
        
        # Öneriler oluştur
        recommendations = generate_trade_recommendations(profitable_trades, losing_trades)
        print(f"\n💡 GELECEKTEKİ İŞLEMLER İÇİN ÖNERİLER:")
        for rec in recommendations:
            print(f"   • {rec}")
        
        return {
            "profitable_trades": profitable_trades,
            "losing_trades": losing_trades,
            "recommendations": recommendations
        }
        
    except Exception as e:
        logging.error(f"Karlı işlem analizi hatası: {e}")
        print(f"❌ Analiz hatası: {e}")
        return None

def analyze_criteria_patterns(trades, trade_type):
    """Belirli trade tipinin kriter desenlerini analiz et"""
    try:
        if not trades:
            return
        
        # Z-Score analizi
        z_scores = [t["opening_criteria"]["z_score"] for t in trades if "z_score" in t["opening_criteria"]]
        if z_scores:
            avg_z_score = sum(z_scores) / len(z_scores)
            print(f"   🎯 Ortalama Z-Score: {avg_z_score:.3f}")
            print(f"   📊 Z-Score aralığı: {min(z_scores):.3f} - {max(z_scores):.3f}")
        
        # Korelasyon analizi
        correlations = [t["opening_criteria"]["correlation"] for t in trades if "correlation" in t["opening_criteria"]]
        if correlations:
            avg_correlation = sum(correlations) / len(correlations)
            print(f"   🔗 Ortalama Korelasyon: {avg_correlation:.3f}")
        
        # Kaldıraç analizi
        leverages = [t["opening_criteria"]["leverage"] for t in trades if "leverage" in t["opening_criteria"]]
        if leverages:
            avg_leverage = sum(leverages) / len(leverages)
            print(f"   ⚡ Ortalama Kaldıraç: {avg_leverage:.1f}x")
        
        # Market cap kategorisi
        market_caps = [t["opening_criteria"]["market_cap_category"] for t in trades if "market_cap_category" in t["opening_criteria"]]
        if market_caps:
            market_cap_counts = {}
            for mc in market_caps:
                market_cap_counts[mc] = market_cap_counts.get(mc, 0) + 1
            most_common_mc = max(market_cap_counts.items(), key=lambda x: x[1])
            print(f"   💰 En yaygın kategori: {most_common_mc[0]} ({most_common_mc[1]} işlem)")
        
    except Exception as e:
        logging.error(f"Kriter desen analizi hatası: {e}")

def generate_trade_recommendations(profitable_trades, losing_trades):
    """Analiz sonuçlarına göre öneriler oluştur"""
    recommendations = []
    
    try:
        if profitable_trades:
            # Karlı işlemlerden öneriler
            profitable_z_scores = [t["opening_criteria"]["z_score"] for t in profitable_trades if "z_score" in t["opening_criteria"]]
            if profitable_z_scores:
                avg_profitable_z = sum(profitable_z_scores) / len(profitable_z_scores)
                recommendations.append(f"Optimal Z-Score aralığı: {avg_profitable_z:.2f} civarı")
            
            profitable_correlations = [t["opening_criteria"]["correlation"] for t in profitable_trades if "correlation" in t["opening_criteria"]]
            if profitable_correlations:
                avg_profitable_corr = sum(profitable_correlations) / len(profitable_correlations)
                recommendations.append(f"Tercih edilen minimum korelasyon: {avg_profitable_corr:.2f}")
            
            # Market cap analizi
            profitable_market_caps = [t["opening_criteria"]["market_cap_category"] for t in profitable_trades if "market_cap_category" in t["opening_criteria"]]
            if profitable_market_caps:
                most_profitable_mc = max(set(profitable_market_caps), key=profitable_market_caps.count)
                recommendations.append(f"En başarılı kategori: {most_profitable_mc} pair'leri")
        
        if not recommendations:
            recommendations.append("Henüz yeterli veri yok, daha fazla işlem gerekli")
        
        return recommendations
        
    except Exception as e:
        logging.error(f"Öneri oluşturma hatası: {e}")
        return ["Analiz verileri yetersiz"]

async def start_position_monitoring():
    """Açık pozisyonları takip et ve akıllı kapatma önerileri sun"""
    global virtual_portfolio, OPEN_PAIRS_FILE, VIRTUAL_PORTFOLIO_FILE, price_data
    
    print("\n" + "=" * 80)
    print(" " * 20 + "📊 POZİSYON TAKİP SİSTEMİ")
    print("=" * 80)
    
    # Dosya tespiti ve yükleme
    try:
        # Demo dosyalarını kontrol et
        demo_pairs_file = os.path.join(RESULTS_DIR, "open_pairs_DEMO.json")
        demo_portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio_DEMO.json")
        
        if os.path.exists(demo_pairs_file) and os.path.exists(demo_portfolio_file):
            OPEN_PAIRS_FILE = demo_pairs_file
            VIRTUAL_PORTFOLIO_FILE = demo_portfolio_file
            print("💡 Demo dosyaları bulundu ve yükleniyor...")
        else:
            print("❌ Açık pozisyon dosyaları bulunamadı!")
            input("Ana menüye dönmek için Enter'a basın...")
            return
        
        # Virtual portfolio'yu yükle
        virtual_portfolio = VirtualPortfolio(DEMO_CONFIG["initial_balance"])
        
        if not virtual_portfolio.positions:
            print("📋 Takip edilecek açık pozisyon bulunamadı.")
            print("💡 Önce 'Yeni İşlem Aç' seçeneğini kullanarak pozisyon açın.")
            input("Ana menüye dönmek için Enter'a basın...")
            return
        
        print(f"✅ {len(virtual_portfolio.positions)} açık pozisyon bulundu")
        
        # Exchange bağlantısı ve güncel veriler
        exchange = await get_exchange(mode="demo")
        if not exchange:
            print("❌ Exchange bağlantı hatası!")
            return
        
        # Sembol listesi
        symbols_in_positions = list(set(pos['symbol'] for pos in virtual_portfolio.positions.values()))
        price_data = await fetch_all_historical_data_demo(exchange, symbols_in_positions, days=200)
        
        if price_data.empty:
            print("❌ Güncel fiyat verisi alınamadı!")
            await exchange.close()
            return
        
        # Ana takip döngüsü
        monitoring_count = 0
        while True:
            monitoring_count += 1
            
            print(f"\n📊 Takip #{monitoring_count} - {datetime.now().strftime('%H:%M:%S')}")
            
            # Pozisyonları analiz et ve önerileri sun
            suggestions = await analyze_positions_for_closure()
            
            # Detaylı pozisyon tablosu
            await print_detailed_positions_table()
            
            # Kapatma önerileri varsa sun
            if suggestions:
                await present_closure_suggestions(suggestions)
            
            print(f"\n💡 Seçenekler:")
            print("• Enter: Takip etmeye devam et")
            print("• 'R' + Enter: Tüm pozisyonları yeniden analiz et")
            print("• 'P' + Enter: Portföy detaylarını göster")
            print("• 'Q' + Enter: Ana menüye dön")
            
            try:
                user_input = input("\n⏳ ").strip().upper()
                
                if user_input == "Q":
                    break
                elif user_input == "R":
                    # Güncel veriler çek
                    price_data = await fetch_all_historical_data_demo(exchange, symbols_in_positions, days=200)
                    continue
                elif user_input == "P":
                    await print_portfolio_summary()
                    continue
                else:
                    # Normal devam
                    await asyncio.sleep(0.5)
                    
            except (KeyboardInterrupt, EOFError):
                print("\n📊 Takip sistemi sonlandırılıyor...")
                break
        
        await exchange.close()
        print("✅ Pozisyon takip sistemi tamamlandı.")
        
    except Exception as e:
        logging.error(f"Pozisyon takip sistemi hatası: {e}")
        print(f"❌ Takip sistemi hatası: {e}")

async def analyze_positions_for_closure():
    """Pozisyonları analiz et ve kapatma önerileri oluştur"""
    try:
        suggestions = []
        open_pairs = get_open_pairs_demo()
        
        for pair_name, pair_data in open_pairs.items():
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            hedge_ratio = pair_data["hedge_ratio"]
            entry_zscore = pair_data.get("z_score", 0)
            pair_timestamp = pair_data["timestamp"]
            
            # Semboller veri setinde var mı kontrol et
            if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
                continue
            
            # Güncel Z-score hesapla
            S1 = price_data[symbol1].dropna()
            S2 = price_data[symbol2].dropna()
            common_index = S1.index.intersection(S2.index)
            
            if len(common_index) < MIN_DATA_POINTS:
                continue
                
            S1 = S1.loc[common_index]
            S2 = S2.loc[common_index]
            spread = S1 - hedge_ratio * S2
            zscore = calculate_zscore(spread, window=34)
            
            if zscore.empty:
                continue
                
            current_zscore = zscore.iloc[-1]
            
            # PnL hesapla
            pair_pnl = 0
            pair_margin = 0
            for pos_id, pos in virtual_portfolio.positions.items():
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    if pos['symbol'] == symbol1:
                        current_price = price_data[symbol1].iloc[-1]
                    else:
                        current_price = price_data[symbol2].iloc[-1]
                    pnl = virtual_portfolio.get_position_pnl(pos_id, current_price)
                    pair_pnl += pnl
                    pair_margin += pos['margin']
            
            # Açık kalma süresi
            open_time = datetime.fromisoformat(pair_timestamp)
            hours_open = (datetime.now() - open_time).total_seconds() / 3600
            
            # KAPATMA KRİTERLERİNİ KONTROL ET
            closure_reasons = []
            priority = 0
            
            # 1. MEAN REVERSION - Z-Score sıfıra yaklaştı (en önemli)
            if abs(current_zscore) < 0.3:  # Çok yakın ortalamaya
                closure_reasons.append(f"🎯 Mean Reversion: Z-Score {current_zscore:.3f} (hedef kâr noktası)")
                priority = max(priority, 5)
            elif abs(current_zscore) < 0.6:
                closure_reasons.append(f"📈 Kâr Alma Fırsatı: Z-Score {current_zscore:.3f}")
                priority = max(priority, 4)
            
            # 2. STOP LOSS - Aşırı Z-Score sapması  
            zscore_deviation = abs(current_zscore - entry_zscore)
            if zscore_deviation > 3.0:  # Entry'den 3 birim sapma
                closure_reasons.append(f"🛑 STOP LOSS: Z-Score çok sapıtı ({zscore_deviation:.2f} birim)")
                priority = max(priority, 5)
            
            # 3. PnL BAZLI KARARLAR
            if pair_margin > 0:
                roi_percent = (pair_pnl / pair_margin) * 100
                
                # Take Profit
                if roi_percent > 50:  # %50+ kâr
                    closure_reasons.append(f"💰 Take Profit: %{roi_percent:.1f} kâr")
                    priority = max(priority, 4)
                elif roi_percent > 20:  # %20+ kâr
                    closure_reasons.append(f"💵 İyi Kâr: %{roi_percent:.1f} ROI")
                    priority = max(priority, 3)
                
                # Stop Loss
                elif roi_percent < -30:  # %30+ zarar
                    closure_reasons.append(f"🚨 STOP LOSS: %{roi_percent:.1f} zarar")
                    priority = max(priority, 5)
                elif roi_percent < -15:  # %15+ zarar
                    closure_reasons.append(f"⚠️ Yüksek Zarar: %{roi_percent:.1f}")
                    priority = max(priority, 3)
            
            # 4. ZAMAN LİMİTİ
            max_hours = POSITION_TIME_LIMIT_HOURS or 24
            if hours_open > max_hours:
                closure_reasons.append(f"⏰ Zaman Limiti: {hours_open:.1f}h > {max_hours}h")
                priority = max(priority, 2)
            elif hours_open > max_hours * 0.8:  # %80'i geçti
                closure_reasons.append(f"⏳ Süre Uyarısı: {hours_open:.1f}h / {max_hours}h")
                priority = max(priority, 1)
            
            # 5. TREND DEĞİŞİMİ - Z-Score yön değiştirdi
            if len(zscore) >= 5:
                recent_trend = zscore.tail(5).diff().mean()
                if entry_zscore > 1 and recent_trend > 0.1:  # Pozitif entry, artan trend
                    closure_reasons.append(f"📊 Trend Değişimi: Z-Score artıyor (kötüleşiyor)")
                    priority = max(priority, 2)
                elif entry_zscore < -1 and recent_trend < -0.1:  # Negatif entry, azalan trend
                    closure_reasons.append(f"📊 Trend Değişimi: Z-Score düşüyor (kötüleşiyor)")
                    priority = max(priority, 2)
            
            # Önerileri listeye ekle
            if closure_reasons:
                suggestions.append({
                    'pair_name': pair_name,
                    'pair_data': pair_data,
                    'current_zscore': current_zscore,
                    'entry_zscore': entry_zscore,
                    'pair_pnl': pair_pnl,
                    'pair_margin': pair_margin,
                    'hours_open': hours_open,
                    'closure_reasons': closure_reasons,
                    'priority': priority,
                    'roi_percent': (pair_pnl / pair_margin * 100) if pair_margin > 0 else 0
                })
        
        # Önceliklere göre sırala (yüksek öncelik önce)
        suggestions.sort(key=lambda x: x['priority'], reverse=True)
        
        return suggestions
        
    except Exception as e:
        logging.error(f"Pozisyon analizi hatası: {e}")
        return []

async def present_closure_suggestions(suggestions):
    """Kapatma önerilerini kullanıcıya sun"""
    try:
        print(f"\n" + "=" * 80)
        print(" " * 25 + "🤔 KAPATMA ÖNERİLERİ")
        print("=" * 80)
        
        for i, suggestion in enumerate(suggestions, 1):
            pair_name = suggestion['pair_name']
            pnl = suggestion['pair_pnl']
            roi = suggestion['roi_percent']
            priority = suggestion['priority']
            reasons = suggestion['closure_reasons']
            
            # Öncelik seviyesine göre emoji
            priority_emoji = "🔥" if priority >= 5 else "⚡" if priority >= 4 else "💡" if priority >= 3 else "ℹ️"
            
            print(f"\n{priority_emoji} {i}. {pair_name}")
            print(f"   💰 PnL: {pnl:.2f} USDT (%{roi:.1f} ROI)")
            print(f"   📊 Öncelik: {priority}/5")
            print(f"   📋 Sebepler:")
            for reason in reasons:
                print(f"      • {reason}")
        
        print(f"\n" + "=" * 80)
        print("💡 Öneriler:")
        print("• Yüksek öncelikli (🔥⚡) önerileri ciddi olarak değerlendirin")
        print("• Mean Reversion sinyalleri en güvenilir kar alma noktalarıdır")
        print("• Stop Loss uyarılarını dikkate alın")
        
        # Kullanıcı karar verme
        if suggestions:
            print(f"\n🤔 Bu önerilerden herhangi birini uygulamak istiyor musunuz?")
            print("• 'Y' + Enter: Evet, önerileri uygula")
            print("• Enter: Hayır, takip etmeye devam et")
            
            try:
                user_choice = input("\nKararınız: ").strip().upper()
                
                if user_choice == 'Y':
                    await execute_closure_suggestions(suggestions)
                else:
                    print("✅ Takip etmeye devam ediliyor...")
                    
            except (KeyboardInterrupt, EOFError):
                print("✅ Takip etmeye devam ediliyor...")
        
    except Exception as e:
        logging.error(f"Öneri sunma hatası: {e}")

async def execute_closure_suggestions(suggestions):
    """Seçilen önerileri uygula"""
    try:
        print(f"\n📋 HANGİ ÖNERİLERİ UYGULAMAK İSTİYORSUNUZ?")
        print("(Örnek: 1,2,3 veya 'hepsi')")
        
        for i, suggestion in enumerate(suggestions, 1):
            pair_name = suggestion['pair_name']
            pnl = suggestion['pair_pnl']
            roi = suggestion['roi_percent']
            print(f"{i}. {pair_name} ({pnl:+.1f} USDT, %{roi:.1f})")
        
        user_input = input("\nSeçiminiz: ").strip().lower()
        
        pairs_to_close = []
        
        if user_input == "hepsi":
            pairs_to_close = suggestions
        else:
            # Numaraları parse et
            try:
                numbers = [int(x.strip()) for x in user_input.split(',')]
                for num in numbers:
                    if 1 <= num <= len(suggestions):
                        pairs_to_close.append(suggestions[num-1])
            except:
                print("❌ Geçersiz format!")
                return
        
        if not pairs_to_close:
            print("❌ Hiçbir pair seçilmedi!")
            return
        
        # Seçilen pair'leri kapat
        total_pnl = 0
        closed_count = 0
        
        for suggestion in pairs_to_close:
            pair_name = suggestion['pair_name']
            pair_data = suggestion['pair_data']
            symbol1 = pair_data["symbol1"]
            symbol2 = pair_data["symbol2"]
            
            print(f"\n🔴 {pair_name} kapatılıyor...")
            
            # Bu pair'e ait pozisyonları kapat
            positions_closed = []
            for pos_id, pos in list(virtual_portfolio.positions.items()):
                if pos['symbol'] == symbol1 or pos['symbol'] == symbol2:
                    symbol = pos['symbol']
                    if symbol in price_data.columns:
                        current_price = price_data[symbol].iloc[-1]
                        trade_result = virtual_portfolio.close_position(pos_id, current_price)
                        
                        if trade_result:
                            positions_closed.append(trade_result)
                            print(f"   ✅ {symbol} pozisyonu kapatıldı: {trade_result['pnl']:+.2f} USDT")
            
            if positions_closed:
                # Pair kaydını kaldır
                remove_closed_pair_demo(symbol1, symbol2)
                pair_pnl = sum(trade['pnl'] for trade in positions_closed)
                total_pnl += pair_pnl
                closed_count += 1
                
                print(f"   💰 {pair_name} toplam PnL: {pair_pnl:+.2f} USDT")
        
        print(f"\n📊 KAPATMA ÖZETİ:")
        print(f"✅ Kapatılan pair sayısı: {closed_count}")
        print(f"💰 Toplam PnL: {total_pnl:+.2f} USDT")
        
        # Bildirim gönder
        if closed_count > 0:
            await send_notification(f"🎯 AKILLI KAPATMA\n{closed_count} pair kapatıldı\nToplam PnL: {total_pnl:+.2f} USDT")
        
        input("\nDevam etmek için Enter'a basın...")
        
    except Exception as e:
        logging.error(f"Öneri uygulama hatası: {e}")
        print(f"❌ Kapatma hatası: {e}")

async def start_trading_session():
    """Trading oturumu başlat"""
    while True:
        result = await main_trading_logic()
        if result == "main_menu":
            return  # Ana menüye dön
        else:
            break  # Normal sonlandırma

if __name__ == "__main__":
    asyncio.run(main()) 