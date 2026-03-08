#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
PAIRS TRADING MONITORING SCRIPT
Açık pozisyonları takip eden ayrı script
"""

import asyncio
import json
import os
import logging
from datetime import datetime
import time
import pandas as pd
import numpy as np
from itertools import combinations
import ccxt
import requests
from tqdm import tqdm
import tenacity

# =============================================================================
# CONFIGURATION - YAPILANDIRMA
# =============================================================================

# Temel parametreler
ZSCORE_THRESHOLD = 1.5
MIN_CORRELATION = 0.7
MAX_P_VALUE = 0.05
MIN_BACKTEST_PNL = 0.1
MIN_DATA_POINTS = 100
HEDGE_STABILITY_THRESHOLD = 0.3
RECENT_CORR_THRESHOLD = 0.1

# Demo profil ayarları
DEMO_CONFIG = {
    'INITIAL_BALANCE': 10000.0,
    'ENABLE_TELEGRAM': True,
    'TELEGRAM_BOT_TOKEN': "7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0",
    'TELEGRAM_CHAT_ID': "1647470077",
    'TELEGRAM_THREAD_ID': "2"
}

# Aktif profil
ACTIVE_PROFILE = "abacus"

# Klasör yolları
RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resultsabacus")
os.makedirs(RESULTS_DIR, exist_ok=True)

# Logging ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(RESULTS_DIR, "monitoring.log")),
        logging.StreamHandler()
    ]
)

# =============================================================================
# VIRTUAL PORTFOLIO CLASS
# =============================================================================

class VirtualPortfolio:
    def __init__(self, initial_balance=10000.0):
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.positions = {}
        self.closed_positions = []
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.portfolio_file = os.path.join(RESULTS_DIR, "virtual_portfolio.json")
        self.load_portfolio()
    
    def load_portfolio(self):
        """Portföy verilerini yükle"""
        try:
            if os.path.exists(self.portfolio_file):
                with open(self.portfolio_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.balance = data.get('balance', self.initial_balance)
                    self.positions = data.get('positions', {})
                    self.closed_positions = data.get('closed_positions', [])
                    self.total_trades = data.get('total_trades', 0)
                    self.winning_trades = data.get('winning_trades', 0)
                    self.losing_trades = data.get('losing_trades', 0)
                    logging.info(f"Sanal portföy yüklendi: Bakiye={self.balance:.2f} USDT, Açık pozisyonlar={len(self.positions)}")
            else:
                logging.info("Yeni sanal portföy oluşturuldu")
        except Exception as e:
            logging.error(f"Portföy yükleme hatası: {e}")
    
    def save_portfolio(self):
        """Portföy verilerini kaydet"""
        try:
            data = {
                'balance': self.balance,
                'positions': self.positions,
                'closed_positions': self.closed_positions,
                'total_trades': self.total_trades,
                'winning_trades': self.winning_trades,
                'losing_trades': self.losing_trades,
                'last_updated': datetime.now().isoformat()
            }
            with open(self.portfolio_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logging.info("Sanal portföy kaydedildi")
        except Exception as e:
            logging.error(f"Portföy kaydetme hatası: {e}")
    
    def get_position_pnl(self, position_id, current_price):
        """Pozisyon PnL hesapla"""
        try:
            if position_id not in self.positions:
                return 0.0
            
            position = self.positions[position_id]
            entry_price = position['entry_price']
            amount = position['amount']
            side = position['side']
            leverage = position.get('leverage', 1)
            
            if side == 'long':
                pnl = (current_price - entry_price) * amount * leverage
            else:  # short
                pnl = (entry_price - current_price) * amount * leverage
            
            return pnl
        except Exception as e:
            logging.error(f"PnL hesaplama hatası: {e}")
            return 0.0
    
    def close_position(self, position_id, current_price):
        """Pozisyon kapat"""
        try:
            if position_id not in self.positions:
                return False
            
            position = self.positions[position_id]
            pnl = self.get_position_pnl(position_id, current_price)
            
            # Pozisyon bilgilerini closed_positions'a ekle
            closed_position = position.copy()
            closed_position['exit_price'] = current_price
            closed_position['pnl'] = pnl
            closed_position['exit_time'] = datetime.now().isoformat()
            
            self.closed_positions.append(closed_position)
            
            # Bakiyeyi güncelle
            margin_used = position['margin_used']
            self.balance += margin_used + pnl
            
            # İstatistikleri güncelle
            self.total_trades += 1
            if pnl > 0:
                self.winning_trades += 1
            else:
                self.losing_trades += 1
            
            # Pozisyonu kaldır
            del self.positions[position_id]
            
            logging.info(f"Pozisyon kapatıldı: {position['symbol']} {position['side'].upper()} - PnL: {pnl:.2f} USDT")
            
            self.save_portfolio()
            return True
            
        except Exception as e:
            logging.error(f"Pozisyon kapatma hatası: {e}")
            return False

# =============================================================================
# TELEGRAM FUNCTIONS
# =============================================================================

async def send_notification(message, chat_id=None, thread_id=None):
    """Telegram bildirimi gönder"""
    if not DEMO_CONFIG.get('ENABLE_TELEGRAM', False):
        return
    
    try:
        bot_token = DEMO_CONFIG['TELEGRAM_BOT_TOKEN']
        chat_id = chat_id or DEMO_CONFIG['TELEGRAM_CHAT_ID']
        thread_id = thread_id or DEMO_CONFIG.get('TELEGRAM_THREAD_ID')
        
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        
        data = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        if thread_id:
            data['message_thread_id'] = thread_id
        
        response = requests.post(url, json=data, timeout=10)
        
        if response.status_code == 200:
            logging.info(f"Telegram bildirimi gönderildi: {message[:50]}...")
        else:
            logging.error(f"Telegram bildirimi hatası: {response.status_code}")
    
    except Exception as e:
        logging.error(f"Telegram bildirimi hatası: {e}")

# =============================================================================
# BINANCE PUBLIC API FUNCTIONS
# =============================================================================

async def get_public_exchange():
    """Public Binance API bağlantısı"""
    try:
        exchange = ccxt.binance({
            'apiKey': '',
            'secret': '',
            'sandbox': False,
            'enableRateLimit': True,
            'options': {
                'defaultType': 'spot'
            }
        })
        
        # Async olmayan load_markets kullan
        exchange.load_markets()
        logging.info("Binance Public API bağlantısı başarılı")
        return exchange
    except Exception as e:
        logging.error(f"Binance bağlantı hatası: {e}")
        return None

@tenacity.retry(stop=tenacity.stop_after_attempt(3), wait=tenacity.wait_fixed(5))
async def fetch_historical_data_demo(exchange, symbol, days=200, timeframe="1d", min_data_points=100):
    """Demo için historical data çek"""
    try:
        # Binance için sembol formatını düzenle
        symbol_formatted = f"{symbol}/USDT"
        
        ohlcv = exchange.fetch_ohlcv(symbol_formatted, timeframe, limit=days)
        
        if len(ohlcv) < min_data_points:
            logging.warning(f"{symbol} için yeterli veri yok: {len(ohlcv)} < {min_data_points}")
            return None
        
        # DataFrame'e çevir
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        
        logging.info(f"{symbol} için {len(df)} veri noktası alındı")
        return df['close']
        
    except Exception as e:
        logging.error(f"{symbol} için veri çekilirken hata: {e}")
        return None

async def fetch_all_historical_data_demo(exchange, symbols, days=200):
    """Tüm semboller için veri çek"""
    try:
        logging.info(f"Toplam {len(symbols)} sembol için {days} günlük veri çekiliyor...")
        
        all_data = {}
        
        for symbol in tqdm(symbols, desc="Veri çekiliyor"):
            data = await fetch_historical_data_demo(exchange, symbol, days)
            if data is not None:
                all_data[symbol] = data
        
        if not all_data:
            logging.error("Hiç veri çekilemedi!")
            return pd.DataFrame()
        
        # Veriyi birleştir
        df = pd.DataFrame(all_data)
        df.dropna(inplace=True)  # Eksik verileri kaldır
        
        logging.info(f"Toplam {len(df.columns)} sembol için veri hazırlandı")
        return df
        
    except Exception as e:
        logging.error(f"Veri çekme hatası: {e}")
        return pd.DataFrame()

# =============================================================================
# OPEN PAIRS MANAGEMENT
# =============================================================================

def get_open_pairs_demo():
    """Açık pair'leri getir"""
    try:
        pairs_file = os.path.join(RESULTS_DIR, "open_pairs_demo.json")
        if os.path.exists(pairs_file):
            with open(pairs_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []
    except Exception as e:
        logging.error(f"Açık pair'ler yüklenemedi: {e}")
        return []

def remove_closed_pair_demo(symbol1, symbol2):
    """Kapatılan pair'i listeden kaldır"""
    try:
        pairs_file = os.path.join(RESULTS_DIR, "open_pairs_demo.json")
        pairs = get_open_pairs_demo()
        
        pairs = [p for p in pairs if not (
            (p['symbol1'] == symbol1 and p['symbol2'] == symbol2) or
            (p['symbol1'] == symbol2 and p['symbol2'] == symbol1)
        )]
        
        with open(pairs_file, 'w', encoding='utf-8') as f:
            json.dump(pairs, f, ensure_ascii=False, indent=2)
        
        logging.info(f"Kapatılan pair kaldırıldı: {symbol1}-{symbol2}")
        return True
    except Exception as e:
        logging.error(f"Pair kaldırma hatası: {e}")
        return False

# =============================================================================
# ZSCORE CALCULATIONS
# =============================================================================

def calculate_zscore(spread, window=34):
    """Z-score hesapla"""
    rolling_mean = spread.rolling(window=window).mean()
    rolling_std = spread.rolling(window=window).std()
    zscore = (spread - rolling_mean) / rolling_std
    return zscore

# =============================================================================
# POSITION MONITORING
# =============================================================================

async def check_and_close_demo_positions(price_data):
    """Demo pozisyonları kontrol et ve kapat"""
    try:
        closed_pairs = []
        open_pairs = get_open_pairs_demo()
        
        if not open_pairs:
            return closed_pairs
        
        portfolio = VirtualPortfolio()
        
        for pair_info in open_pairs:
            symbol1 = pair_info['symbol1']
            symbol2 = pair_info['symbol2']
            hedge_ratio = pair_info['hedge_ratio']
            
            # Fiyat verilerini kontrol et
            if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
                logging.warning(f"Fiyat verisi eksik: {symbol1}-{symbol2}")
                continue
            
            # Spread hesapla
            spread = np.log(price_data[symbol1]) - hedge_ratio * np.log(price_data[symbol2])
            
            # Z-score hesapla
            zscore = calculate_zscore(spread)
            current_zscore = zscore.iloc[-1]
            
            # Kapatma koşulu: Z-score 0.5'e yaklaştı
            if abs(current_zscore) < 0.5:
                
                # İlgili pozisyonları bul ve kapat
                positions_to_close = []
                for pos_id, pos in portfolio.positions.items():
                    if pos['symbol'] in [symbol1, symbol2]:
                        positions_to_close.append(pos_id)
                
                # Pozisyonları kapat
                for pos_id in positions_to_close:
                    pos = portfolio.positions[pos_id]
                    current_price = price_data[pos['symbol']].iloc[-1]
                    portfolio.close_position(pos_id, current_price)
                
                # Pair'i kapat
                remove_closed_pair_demo(symbol1, symbol2)
                closed_pairs.append(f"{symbol1}-{symbol2}")
                
                logging.info(f"Pair kapatıldı: {symbol1}-{symbol2} (Z-score: {current_zscore:.4f})")
                
                # Bildirim gönder
                await send_notification(f"🎯 POZISYON KAPATILDI\n{symbol1}-{symbol2}\nZ-score: {current_zscore:.4f}\nPozisyonlar otomatik kapatıldı.")
        
        return closed_pairs
        
    except Exception as e:
        logging.error(f"Pozisyon kontrol hatası: {e}")
        return []

async def print_portfolio_summary():
    """Portföy özetini yazdır"""
    try:
        portfolio = VirtualPortfolio()
        
        # Temel bilgiler
        total_balance = portfolio.balance
        used_margin = sum(pos.get('margin_used', 0) for pos in portfolio.positions.values())
        free_balance = total_balance
        
        # PnL hesapla (bu fonksiyon için current price gerekiyor, şimdilik 0)
        total_pnl = 0.0
        unrealized_pnl = 0.0
        
        # İstatistikler
        total_trades = portfolio.total_trades
        winning_trades = portfolio.winning_trades
        losing_trades = portfolio.losing_trades
        success_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
        
        # ROI hesapla
        roi = ((total_balance - portfolio.initial_balance) / portfolio.initial_balance) * 100
        
        print("=" * 60)
        print(" " * 20 + "🤖 DEMO PORTFÖY ÖZETİ")
        print("=" * 60)
        print(f"Toplam Bakiye: {total_balance:.2f} USDT")
        print(f"Kullanılan Margin: {used_margin:.2f} USDT")
        print(f"Serbest Bakiye: {free_balance:.2f} USDT")
        print(f"Toplam PnL: {total_pnl:.2f} USDT")
        print(f"Gerçekleşmemiş PnL: {unrealized_pnl:.2f} USDT")
        print(f"Toplam İşlem: {total_trades}")
        print(f"Kazanan İşlem: {winning_trades}")
        print(f"Kaybeden İşlem: {losing_trades}")
        print(f"Başarı Oranı: {success_rate:.1f}%")
        print(f"Açık Pozisyonlar: {len(portfolio.positions)}")
        print(f"ROI: {roi:.2f}%")
        print("=" * 60)
        
    except Exception as e:
        logging.error(f"Portföy özeti yazdırma hatası: {e}")

# =============================================================================
# MONITORING FUNCTIONS
# =============================================================================

async def check_monitoring_positions(exchange):
    """Monitoring için pozisyon kontrolleri"""
    try:
        # Popüler coinler listesi
        popular_coins = [
            'BTC', 'ETH', 'BNB', 'ADA', 'DOT', 'LINK', 'UNI', 'LTC', 'XRP', 'SOL',
            'AVAX', 'ATOM', 'NEAR', 'FTM', 'ALGO', 'VET', 'ICP', 'THETA', 'FIL'
        ]
        
        # Güncel fiyat verilerini al
        current_price_data = await fetch_all_historical_data_demo(exchange, popular_coins, days=200)
        
        if current_price_data.empty:
            print("❌ Güncel fiyat verisi alınamadı!")
            return
        
        # Kapatılacak pozisyonları kontrol et
        closed_pairs = await check_and_close_demo_positions(current_price_data)
        
        if closed_pairs:
            print(f"✅ {len(closed_pairs)} pozisyon kapatıldı: {', '.join(closed_pairs)}")
            
            # Kapatma bildirimi
            notification = f"🎯 POZISYON KAPATILDI\n"
            notification += f"Kapatılan pair sayısı: {len(closed_pairs)}\n"
            notification += f"Kapatılan pair'ler: {', '.join(closed_pairs)}"
            
            await send_notification(notification)
        else:
            print("ℹ️ Kapatılacak pozisyon bulunamadı.")
        
        # Portföy PnL durumu
        portfolio = VirtualPortfolio()
        
        if portfolio.positions:
            total_pnl = 0
            for pos_id, pos in portfolio.positions.items():
                if pos['symbol'] in current_price_data.columns:
                    current_price = current_price_data[pos['symbol']].iloc[-1]
                    pnl = portfolio.get_position_pnl(pos_id, current_price)
                    total_pnl += pnl
            
            print(f"💰 Toplam PnL: {total_pnl:.2f} USDT")
            
            # Önemli PnL değişimi varsa bildir
            if abs(total_pnl) > 50:  # 50 USDT'den fazla
                pnl_status = "KAR" if total_pnl > 0 else "ZARAR"
                await send_notification(f"💰 PnL GÜNCELLEMESI\n{pnl_status}: {abs(total_pnl):.2f} USDT")
        
    except Exception as e:
        logging.error(f"Monitoring kontrol hatası: {e}")
        print(f"❌ Monitoring kontrol hatası: {e}")

async def continuous_monitoring():
    """Sürekli monitoring"""
    monitoring_interval = 300  # 5 dakika
    
    print(f"\n🔄 Sürekli monitoring başladı (Her {monitoring_interval//60} dakikada kontrol)")
    print("   Ctrl+C ile durdurmak için...")
    
    await send_notification("🔄 MONITORING BAŞLADI\nAçık pozisyonlar takip ediliyor...")
    
    monitoring_count = 0
    exchange = None
    
    try:
        # Public API bağlantısı
        exchange = await get_public_exchange()
        if not exchange:
            print("❌ Binance Public API bağlantısı başarısız!")
            return
        
        while True:
            monitoring_count += 1
            print(f"\n📊 Monitoring #{monitoring_count} - {datetime.now().strftime('%H:%M:%S')}")
            
            # Mevcut pozisyonları kontrol et
            await check_monitoring_positions(exchange)
            
            # Portföy özetini yazdır
            await print_portfolio_summary()
            
            # Belirli aralıklarla bilgilendirme
            if monitoring_count % 12 == 0:  # Her 1 saatte
                await send_notification(f"🔄 MONITORING DEVAM EDİYOR\nKontrol #{monitoring_count} tamamlandı\nSürekli takip ediliyor...")
            
            # Bekleme
            print(f"⏳ {monitoring_interval} saniye bekleniyor...")
            await asyncio.sleep(monitoring_interval)
            
    except KeyboardInterrupt:
        print("\n🛑 Monitoring durduruldu.")
        await send_notification("🛑 MONITORING DURDURULDU\nPozisyon takibi sonlandırıldı.")
    except Exception as e:
        print(f"❌ Monitoring hatası: {e}")
        await send_notification(f"⚠️ MONITORING HATA: {e}")
    finally:
        if exchange:
            await exchange.close()

# =============================================================================
# MAIN MONITORING FUNCTION
# =============================================================================

async def main():
    """Ana monitoring fonksiyonu"""
    print("\n" + "=" * 80)
    print(" " * 20 + "🔍 PAIRS TRADING MONITORING")
    print("=" * 80)
    
    # Portföy durumunu kontrol et
    portfolio = VirtualPortfolio()
    open_pairs = get_open_pairs_demo()
    
    print(f"📊 Mevcut Durum:")
    print(f"   Bakiye: {portfolio.balance:.2f} USDT")
    print(f"   Açık Pozisyonlar: {len(portfolio.positions)}")
    print(f"   Takip Edilen Pair'ler: {len(open_pairs)}")
    
    if not portfolio.positions and not open_pairs:
        print("\n⚠️ Takip edilecek pozisyon bulunamadı!")
        return
    
    # Monitoring başlat
    await continuous_monitoring()

if __name__ == "__main__":
    asyncio.run(main()) 