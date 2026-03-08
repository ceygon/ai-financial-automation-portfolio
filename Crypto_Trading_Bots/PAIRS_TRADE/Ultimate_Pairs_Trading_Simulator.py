#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ULTIMATE PAIRS TRADING SIMULATOR
================================

Bu program, gerçek Binance verilerini kullanarak tamamen sanal bir pairs trading 
ortamı sağlar. API anahtarı gerektirmez, gerçek para riski yoktur.

Özellikler:
- ✅ Gerçek Binance futures verileri (API anahtarı gerektirmez)
- ✅ Sanal portföy ve işlem sistemi
- ✅ Otomatik Z-score hesaplama ve sinyal üretimi
- ✅ Korelasyon analizi ve kointegrasyon testleri
- ✅ Gerçek zamanlı backtest ve performans analizi
- ✅ Görsel grafikler ve detaylı raporlar
- ✅ Minimal kullanıcı müdahalesi
- ✅ Maksimum öğrenme değeri

Kullanım: python Ultimate_Pairs_Trading_Simulator.py
"""

import ccxt
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.stattools import coint
import statsmodels.api as sm
from datetime import datetime, timedelta
import warnings
import json
import os
from colorama import Fore, Style, init
from tabulate import tabulate
import time
from concurrent.futures import ThreadPoolExecutor

# Ayarlar
init(autoreset=True)
warnings.filterwarnings('ignore')
try:
    plt.style.use('seaborn-v0_8')
except:
    plt.style.use('default')

# ==================================================================================
# CONFIGURATION - YAPILANDIRMA
# ==================================================================================

# ==================================================================================
# TRADING CRITERIA - TİCARET KRİTERLERİ
# ==================================================================================

# Sembol Seçim Kriterleri
MIN_VOLUME_USDT = 50_000_000  # Minimum 24h hacim (USDT)
MAX_SYMBOLS = 25  # Maksimum sembol sayısı
MIN_PRICE_USDT = 0.01  # Minimum fiyat (çok düşük fiyatlı coinleri filtrele)
MAX_PRICE_USDT = 100000  # Maksimum fiyat

# Pair Analiz Kriterleri  
MIN_CORRELATION = 0.4  # Minimum korelasyon (|r| >= 0.4)
MAX_P_VALUE = 0.05  # Maksimum kointegrasyon p-value (≤ 0.05)
MIN_DATA_POINTS = 50  # Minimum veri noktası
MIN_HEDGE_RATIO = 0.1  # Minimum hedge ratio
MAX_HEDGE_RATIO = 10.0  # Maksimum hedge ratio

# Backtest Filtreleme
MIN_TOTAL_TRADES = 5  # Minimum işlem sayısı
MIN_WIN_RATE = 40.0  # Minimum kazanma oranı (%)
MIN_SHARPE_RATIO = 0.5  # Minimum Sharpe ratio
MIN_TOTAL_RETURN = 2.0  # Minimum toplam getiri (%)

# Z-Score Kriterleri
ZSCORE_THRESHOLD = 1.8  # Giriş eşiği (±1.8)
ZSCORE_CLOSE_THRESHOLD = 0.5  # Çıkış eşiği (±0.5)
MAX_ZSCORE_ENTRY = 4.0  # Çok aşırı Z-score'ları filtrele

# Pozisyon Yönetimi
TIMEFRAME = '1d'
INITIAL_BALANCE = 10000.0  # Başlangıç sermayesi (USDT)
FEE_RATE = 0.001  # %0.1 komisyon
MAX_POSITION_PER_PAIR = 500.0  # Pair başına maksimum pozisyon (USDT)
MAX_PORTFOLIO_RISK = 0.3  # Portföyün maksimum %30'u risk altında
POSITION_TIME_LIMIT_HOURS = 48  # Maksimum pozisyon tutma süresi

# Sonuçlar klasörü
RESULTS_DIR = "Ultimate_Simulator_Results"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Sanal portföy dosyası
PORTFOLIO_FILE = os.path.join(RESULTS_DIR, "virtual_portfolio.json")
TRADES_FILE = os.path.join(RESULTS_DIR, "trade_history.json")

print(f"{Fore.CYAN}{'='*80}")
print(f"{Fore.CYAN}🚀 ULTIMATE PAIRS TRADING SIMULATOR 🚀")
print(f"{Fore.CYAN}{'='*80}")
print(f"{Fore.GREEN}💰 Başlangıç Sermayesi: {INITIAL_BALANCE:,.2f} USDT")
print(f"{Fore.GREEN}⚙️  Z-Score: Giriş ±{ZSCORE_THRESHOLD} | Çıkış ±{ZSCORE_CLOSE_THRESHOLD} | Max {MAX_ZSCORE_ENTRY}")
print(f"{Fore.GREEN}📊 Korelasyon ≥{MIN_CORRELATION} | P-Value ≤{MAX_P_VALUE} | Hedge Ratio: {MIN_HEDGE_RATIO}-{MAX_HEDGE_RATIO}")
print(f"{Fore.GREEN}🎯 Backtest: ≥{MIN_TOTAL_TRADES} trade | ≥{MIN_WIN_RATE}% win | ≥{MIN_SHARPE_RATIO} Sharpe | ≥{MIN_TOTAL_RETURN}% return")
print(f"{Fore.GREEN}💹 Hacim ≥{MIN_VOLUME_USDT:,} USDT | Fiyat: {MIN_PRICE_USDT}-{MAX_PRICE_USDT} USDT")
print(f"{Fore.YELLOW}📂 Sonuçlar: {RESULTS_DIR}/")
print(f"{Fore.CYAN}{'='*80}")

# ==================================================================================
# SANAL PORTFÖY YÖNETİMİ
# ==================================================================================

class VirtualPortfolio:
    def __init__(self):
        self.balance = INITIAL_BALANCE
        self.positions = {}  # {pair_name: {type, size, entry_price1, entry_price2, timestamp, hedge_ratio}}
        self.trade_history = []
        self.load_portfolio()
    
    def load_portfolio(self):
        """Sanal portföyü yükle"""
        try:
            if os.path.exists(PORTFOLIO_FILE):
                with open(PORTFOLIO_FILE, 'r') as f:
                    data = json.load(f)
                    self.balance = data.get('balance', INITIAL_BALANCE)
                    self.positions = data.get('positions', {})
        except Exception as e:
            print(f"{Fore.YELLOW}⚠️  Portföy yüklenemedi, yeni portföy oluşturuluyor: {e}")
    
    def save_portfolio(self):
        """Sanal portföyü kaydet"""
        try:
            data = {
                'balance': self.balance,
                'positions': self.positions,
                'last_update': datetime.now().isoformat()
            }
            with open(PORTFOLIO_FILE, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"{Fore.RED}❌ Portföy kaydedilemedi: {e}")
    
    def open_position(self, pair_name, position_type, hedge_ratio, price1, price2, z_score):
        """Sanal pozisyon aç"""
        if pair_name in self.positions:
            return False, "Bu pair için zaten açık pozisyon var"
        
        position_size = min(MAX_POSITION_PER_PAIR, self.balance * 0.1)  # Bakiyenin %10'u
        
        if position_size > self.balance:
            return False, "Yetersiz bakiye"
        
        self.positions[pair_name] = {
            'type': position_type,
            'hedge_ratio': hedge_ratio,
            'entry_price1': price1,
            'entry_price2': price2,
            'entry_z_score': z_score,
            'position_size': position_size,
            'timestamp': datetime.now().isoformat(),
            'fees_paid': position_size * FEE_RATE
        }
        
        self.balance -= position_size * FEE_RATE  # Fee'yi bakiyeden düş
        self.save_portfolio()
        return True, f"Pozisyon açıldı: {position_size:.2f} USDT"
    
    def close_position(self, pair_name, price1, price2, z_score):
        """Sanal pozisyon kapat"""
        if pair_name not in self.positions:
            return False, "Bu pair için açık pozisyon yok", 0
        
        position = self.positions[pair_name]
        hedge_ratio = position['hedge_ratio']
        position_size = position['position_size']
        
        # PnL hesapla
        if position['type'] == 'long_spread':
            pnl = position_size * ((price1 - position['entry_price1']) - 
                                  hedge_ratio * (price2 - position['entry_price2'])) / position['entry_price1']
        else:  # short_spread
            pnl = position_size * ((position['entry_price1'] - price1) - 
                                  hedge_ratio * (position['entry_price2'] - price2)) / position['entry_price1']
        
        # Kapanış fee'si
        closing_fee = position_size * FEE_RATE
        net_pnl = pnl - closing_fee
        
        # Bakiyeyi güncelle
        self.balance += position_size + net_pnl
        
        # Trade geçmişine ekle
        trade = {
            'pair': pair_name,
            'type': position['type'],
            'entry_time': position['timestamp'],
            'exit_time': datetime.now().isoformat(),
            'entry_z_score': position['entry_z_score'],
            'exit_z_score': z_score,
            'position_size': position_size,
            'pnl': net_pnl,
            'fees': position['fees_paid'] + closing_fee,
            'entry_price1': position['entry_price1'],
            'entry_price2': position['entry_price2'],
            'exit_price1': price1,
            'exit_price2': price2
        }
        
        self.trade_history.append(trade)
        
        # Pozisyonu kaldır
        del self.positions[pair_name]
        self.save_portfolio()
        
        return True, f"Pozisyon kapatıldı. PnL: {net_pnl:.2f} USDT", net_pnl
    
    def get_portfolio_summary(self):
        """Portföy özetini al"""
        total_pnl = sum(trade['pnl'] for trade in self.trade_history)
        total_trades = len(self.trade_history)
        winning_trades = len([t for t in self.trade_history if t['pnl'] > 0])
        
        return {
            'balance': self.balance,
            'total_pnl': total_pnl,
            'total_trades': total_trades,
            'winning_trades': winning_trades,
            'win_rate': (winning_trades / total_trades * 100) if total_trades > 0 else 0,
            'active_positions': len(self.positions),
            'roi_percent': (total_pnl / INITIAL_BALANCE * 100) if INITIAL_BALANCE > 0 else 0
        }

# ==================================================================================
# BINANCE VERİ ÇEKİMİ
# ==================================================================================

def get_futures_exchange():
    """Futures exchange bağlantısı (Public API)"""
    return ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'}
    })

def get_top_futures_symbols(exchange, limit=MAX_SYMBOLS):
    """Gelişmiş kriterlerle en iyi futures sembollerini al"""
    try:
        print(f"{Fore.CYAN}🔍 Futures marketleri analiz ediliyor...")
        markets = exchange.load_markets()
        tickers = exchange.fetch_tickers()
        
        candidates = []
        
        for symbol, ticker in tickers.items():
            if not symbol.endswith('/USDT:USDT'):
                continue
                
            base_currency = symbol.split('/')[0]
            
            # Temel filtreler
            volume_24h = ticker.get('quoteVolume', 0)
            price = ticker.get('last', 0)
            
            # Kriterleri kontrol et
            if (volume_24h >= MIN_VOLUME_USDT and
                MIN_PRICE_USDT <= price <= MAX_PRICE_USDT and
                ticker.get('percentage') is not None):  # Aktif işlem gören
                
                candidates.append({
                    'symbol': base_currency,
                    'volume_24h': volume_24h,
                    'price': price,
                    'change_24h': ticker.get('percentage', 0),
                    'spread': ticker.get('ask', 0) - ticker.get('bid', 0) if ticker.get('ask') and ticker.get('bid') else 0
                })
        
        # Sıralama: Hacim ağırlıklı
        candidates.sort(key=lambda x: x['volume_24h'], reverse=True)
        
        # Seçilen sembolleri logla
        selected = candidates[:limit]
        print(f"{Fore.GREEN}✅ Kriterler: Hacim≥{MIN_VOLUME_USDT:,} | Fiyat: {MIN_PRICE_USDT}-{MAX_PRICE_USDT}")
        print(f"{Fore.GREEN}📊 {len(candidates)} uygun sembol bulundu, en iyi {len(selected)} seçildi")
        
        # En yüksek ve en düşük hacimleri göster
        if selected:
            print(f"{Fore.CYAN}💹 En yüksek hacim: {selected[0]['symbol']} ({selected[0]['volume_24h']:,.0f} USDT)")
            print(f"{Fore.CYAN}💹 En düşük hacim: {selected[-1]['symbol']} ({selected[-1]['volume_24h']:,.0f} USDT)")
        
        return [s['symbol'] for s in selected]
    
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️  Dinamik sembol seçimi başarısız: {e}")
        print(f"{Fore.YELLOW}📋 Fallback listeyi kullanıyor...")
        # Fallback liste - test edilmiş yüksek hacimli semboller
        return ['BTC', 'ETH', 'BNB', 'SOL', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'MATIC',
                'LINK', 'LTC', 'UNI', 'ATOM', 'ETC', 'XLM', 'BCH', 'NEAR', 'FIL', 'TRX']

def fetch_price_data(exchange, symbols, days=180):
    """Fiyat verilerini paralel olarak çek"""
    print(f"{Fore.CYAN}📊 {len(symbols)} sembol için {days} günlük veri çekiliyor...")
    
    def fetch_symbol_data(symbol):
        try:
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
            ohlcv = exchange.fetch_ohlcv(f'{symbol}/USDT:USDT', TIMEFRAME, since=since, limit=1000)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            return symbol, df['close']
        except Exception as e:
            print(f"{Fore.RED}❌ {symbol} verisi çekilemedi: {e}")
            return symbol, None
    
    price_data = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {symbol: executor.submit(fetch_symbol_data, symbol) for symbol in symbols}
        
        for symbol, future in futures.items():
            symbol_name, data = future.result()
            if data is not None and len(data) >= MIN_DATA_POINTS:
                price_data[symbol_name] = data
                print(f"{Fore.GREEN}✅ {symbol_name}: {len(data)} veri noktası")
    
    if not price_data:
        raise Exception("Hiç veri çekilemedi!")
    
    # DataFrame'e dönüştür ve temizle
    df = pd.DataFrame(price_data)
    df = df.fillna(method='ffill').fillna(method='bfill')
    df = df.replace([np.inf, -np.inf], np.nan).dropna()
    
    print(f"{Fore.GREEN}✅ Toplam {len(df.columns)} sembol, {len(df)} veri noktası hazır")
    return df

# ==================================================================================
# İSTATİSTİKSEL ANALİZ
# ==================================================================================

def calculate_zscore(spread, window=20):
    """Z-score hesapla"""
    rolling_mean = spread.rolling(window=window).mean()
    rolling_std = spread.rolling(window=window).std()
    return (spread - rolling_mean) / rolling_std

def analyze_pair(price_data, symbol1, symbol2):
    """Pair analizi yap"""
    try:
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns:
            return None
        
        S1 = price_data[symbol1].dropna()
        S2 = price_data[symbol2].dropna()
        
        # Ortak indeks
        common_index = S1.index.intersection(S2.index)
        if len(common_index) < MIN_DATA_POINTS:
            return None
        
        S1 = S1.loc[common_index]
        S2 = S2.loc[common_index]
        
        # Korelasyon analizi
        correlation = np.corrcoef(S1, S2)[0, 1]
        if abs(correlation) < MIN_CORRELATION:
            return None
        
        # Kointegrasyon testi
        try:
            score, pvalue, _ = coint(S1, S2)
            if pvalue > MAX_P_VALUE:
                return None
        except:
            return None
        
        # Hedge ratio (OLS regresyon)
        X = sm.add_constant(S2)
        model = sm.OLS(S1, X).fit()
        hedge_ratio = model.params[1]
        
        # Hedge ratio filtresi
        if not (MIN_HEDGE_RATIO <= abs(hedge_ratio) <= MAX_HEDGE_RATIO):
            return None
        
        # Spread ve Z-score
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=min(30, len(spread)//3))
        current_zscore = zscore.iloc[-1] if not zscore.empty else 0
        
        # Backtest
        backtest_result = simple_backtest(S1, S2, hedge_ratio, zscore)
        
        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'p_value': pvalue,
            'hedge_ratio': hedge_ratio,
            'current_zscore': current_zscore,
            'current_price1': S1.iloc[-1],
            'current_price2': S2.iloc[-1],
            'backtest': backtest_result,
            'zscore_series': zscore,
            'spread_series': spread
        }
    
    except Exception as e:
        print(f"{Fore.RED}❌ {symbol1}-{symbol2} analiz hatası: {e}")
        return None

def simple_backtest(S1, S2, hedge_ratio, zscore):
    """Basit backtest"""
    trades = []
    position = None
    
    for i in range(len(zscore)):
        if np.isnan(zscore.iloc[i]):
            continue
        
        z = zscore.iloc[i]
        
        # Pozisyon açma
        if position is None:
            if z > ZSCORE_THRESHOLD:
                position = {
                    'type': 'short_spread',
                    'entry_z': z,
                    'entry_price1': S1.iloc[i],
                    'entry_price2': S2.iloc[i],
                    'entry_index': i
                }
            elif z < -ZSCORE_THRESHOLD:
                position = {
                    'type': 'long_spread',
                    'entry_z': z,
                    'entry_price1': S1.iloc[i],
                    'entry_price2': S2.iloc[i],
                    'entry_index': i
                }
        
        # Pozisyon kapatma
        elif position is not None:
            should_close = False
            
            if position['type'] == 'short_spread' and z < ZSCORE_CLOSE_THRESHOLD:
                should_close = True
            elif position['type'] == 'long_spread' and z > -ZSCORE_CLOSE_THRESHOLD:
                should_close = True
            
            if should_close:
                # PnL hesapla
                if position['type'] == 'short_spread':
                    pnl = ((position['entry_price1'] - S1.iloc[i]) - 
                           hedge_ratio * (position['entry_price2'] - S2.iloc[i]))
                else:
                    pnl = ((S1.iloc[i] - position['entry_price1']) - 
                           hedge_ratio * (S2.iloc[i] - position['entry_price2']))
                
                # Normalize PnL
                position_value = position['entry_price1'] + abs(hedge_ratio) * position['entry_price2']
                normalized_pnl = (pnl / position_value) * 100  # Yüzde olarak
                
                trades.append({
                    'pnl_percent': normalized_pnl,
                    'entry_z': position['entry_z'],
                    'exit_z': z,
                    'duration': i - position['entry_index']
                })
                
                position = None
    
    # Sonuçları hesapla
    if not trades:
        return {'total_return': 0, 'total_trades': 0, 'win_rate': 0, 'avg_trade': 0, 'sharpe': 0}
    
    total_return = sum(trade['pnl_percent'] for trade in trades)
    winning_trades = len([t for t in trades if t['pnl_percent'] > 0])
    win_rate = (winning_trades / len(trades)) * 100
    avg_trade = total_return / len(trades)
    
    # Sharpe benzeri oran
    returns = [trade['pnl_percent'] for trade in trades]
    sharpe = np.mean(returns) / np.std(returns) if np.std(returns) > 0 else 0
    
    return {
        'total_return': total_return,
        'total_trades': len(trades),
        'win_rate': win_rate,
        'avg_trade': avg_trade,
        'sharpe': sharpe
    }

# ==================================================================================
# SINYAL ÜRETİMİ VE TİCARET
# ==================================================================================

def generate_trading_signals(analysis_results):
    """Trading sinyalleri üret"""
    signals = []
    
    for result in analysis_results:
        if not result:
            continue
        
        z = result['current_zscore']
        
        # Sinyal üret
        if abs(z) >= ZSCORE_THRESHOLD:
            signal_type = 'short_spread' if z > 0 else 'long_spread'
            strength = min(abs(z) / ZSCORE_THRESHOLD, 3.0)  # 1-3 arası güç
            
            signals.append({
                'pair': f"{result['symbol1']}-{result['symbol2']}",
                'symbol1': result['symbol1'],
                'symbol2': result['symbol2'],
                'type': signal_type,
                'zscore': z,
                'strength': strength,
                'correlation': result['correlation'],
                'p_value': result['p_value'],
                'hedge_ratio': result['hedge_ratio'],
                'price1': result['current_price1'],
                'price2': result['current_price2'],
                'backtest_score': result['backtest']['total_return']
            })
    
    # Sinyalleri güce göre sırala
    signals.sort(key=lambda x: abs(x['zscore']), reverse=True)
    return signals

def execute_virtual_trades(portfolio, signals, current_positions):
    """Sanal işlemleri execute et"""
    actions = []
    
    # Mevcut pozisyonları kontrol et (kapatma sinyalleri)
    for pair_name, position in list(current_positions.items()):
        # Bu pair için güncel analiz var mı?
        symbol1, symbol2 = pair_name.split('-')
        
        for result in analysis_results:
            if (result and result['symbol1'] == symbol1 and result['symbol2'] == symbol2):
                current_z = result['current_zscore']
                
                # Kapatma koşulları
                should_close = False
                if position['type'] == 'short_spread' and current_z < ZSCORE_CLOSE_THRESHOLD:
                    should_close = True
                elif position['type'] == 'long_spread' and current_z > -ZSCORE_CLOSE_THRESHOLD:
                    should_close = True
                
                if should_close:
                    success, message, pnl = portfolio.close_position(
                        pair_name, result['current_price1'], result['current_price2'], current_z
                    )
                    if success:
                        actions.append({
                            'action': 'CLOSE',
                            'pair': pair_name,
                            'pnl': pnl,
                            'zscore': current_z,
                            'message': message
                        })
                break
    
    # Yeni pozisyonlar aç
    for signal in signals[:5]:  # En iyi 5 sinyali değerlendir
        if signal['pair'] not in portfolio.positions:
            success, message = portfolio.open_position(
                signal['pair'],
                signal['type'],
                signal['hedge_ratio'],
                signal['price1'],
                signal['price2'],
                signal['zscore']
            )
            if success:
                actions.append({
                    'action': 'OPEN',
                    'pair': signal['pair'],
                    'type': signal['type'],
                    'zscore': signal['zscore'],
                    'message': message
                })
    
    return actions

# ==================================================================================
# GÖRSEL VE RAPORLAR
# ==================================================================================

def create_visualization(top_pairs, price_data):
    """En iyi 3 pair için görselleştirme oluştur"""
    fig, axes = plt.subplots(3, 2, figsize=(16, 12))
    fig.suptitle('🎯 En İyi 3 Pairs Trading Fırsatı', fontsize=16, fontweight='bold')
    
    for i, result in enumerate(top_pairs[:3]):
        if not result:
            continue
        
        symbol1, symbol2 = result['symbol1'], result['symbol2']
        
        # Fiyat normalizasyonu
        S1 = price_data[symbol1].dropna()
        S2 = price_data[symbol2].dropna()
        common_index = S1.index.intersection(S2.index)
        S1 = S1.loc[common_index]
        S2 = S2.loc[common_index]
        
        S1_norm = (S1 / S1.iloc[0]) * 100
        S2_norm = (S2 / S2.iloc[0]) * 100
        
        # Sol: Normalize fiyatlar
        axes[i, 0].plot(S1_norm.index, S1_norm, label=symbol1, linewidth=2)
        axes[i, 0].plot(S2_norm.index, S2_norm, label=symbol2, linewidth=2)
        axes[i, 0].set_title(f'{symbol1}-{symbol2} Normalize Fiyatlar')
        axes[i, 0].legend()
        axes[i, 0].grid(True, alpha=0.3)
        
        # Sağ: Z-Score
        zscore = result['zscore_series'].dropna()
        axes[i, 1].plot(zscore.index, zscore, color='purple', linewidth=2)
        axes[i, 1].axhline(y=ZSCORE_THRESHOLD, color='red', linestyle='--', alpha=0.7, label='Üst Eşik')
        axes[i, 1].axhline(y=-ZSCORE_THRESHOLD, color='green', linestyle='--', alpha=0.7, label='Alt Eşik')
        axes[i, 1].axhline(y=0, color='black', linestyle='-', alpha=0.5)
        axes[i, 1].set_title(f'Z-Score (Güncel: {result["current_zscore"]:.2f})')
        axes[i, 1].legend()
        axes[i, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(f'{RESULTS_DIR}/top_pairs_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()

def print_portfolio_report(portfolio):
    """Portföy raporu yazdır"""
    summary = portfolio.get_portfolio_summary()
    
    print(f"\n{Fore.CYAN}{'='*60}")
    print(f"{Fore.CYAN}💼 SANAL PORTFÖY RAPORU")
    print(f"{Fore.CYAN}{'='*60}")
    print(f"{Fore.GREEN}💰 Güncel Bakiye: {summary['balance']:,.2f} USDT")
    print(f"{Fore.GREEN}📈 Toplam PnL: {summary['total_pnl']:,.2f} USDT ({summary['roi_percent']:+.2f}%)")
    print(f"{Fore.GREEN}📊 Toplam İşlem: {summary['total_trades']} | Kazanan: {summary['winning_trades']} | Oran: {summary['win_rate']:.1f}%")
    print(f"{Fore.GREEN}🎯 Aktif Pozisyon: {summary['active_positions']}")
    
    if portfolio.positions:
        print(f"\n{Fore.YELLOW}📋 Aktif Pozisyonlar:")
        for pair, pos in portfolio.positions.items():
            print(f"   • {pair}: {pos['type']} | Z-Score: {pos['entry_z_score']:.2f} | Boyut: {pos['position_size']:.0f} USDT")

def print_detailed_pair_analysis(top_pairs):
    """En iyi pair'ler için detaylı analiz ve işlem talimatları"""
    if not top_pairs:
        return
    
    print(f"\n{Fore.CYAN}{'='*100}")
    print(f"{Fore.CYAN}📋 DETAYLI PAİR ANALİZİ VE İŞLEM TALİMATLARI")
    print(f"{Fore.CYAN}{'='*100}")
    
    for i, result in enumerate(top_pairs[:3]):  # En iyi 3 pair'i detaylandır
        symbol1, symbol2 = result['symbol1'], result['symbol2']
        pair_name = f"{symbol1}-{symbol2}"
        
        print(f"\n{Fore.YELLOW}🔥 {i+1}. PAIR: {pair_name}")
        print(f"{Fore.YELLOW}{'='*60}")
        
        # Neden seçildi - kriterler
        print(f"{Fore.GREEN}✅ SEÇİLME KRİTERLERİ:")
        print(f"   📊 Korelasyon: {result['correlation']:.3f} (≥{MIN_CORRELATION} ✓)")
        print(f"   🔬 P-Value: {result['p_value']:.4f} (≤{MAX_P_VALUE} ✓)")
        print(f"   ⚖️  Hedge Ratio: {result['hedge_ratio']:.3f} ({MIN_HEDGE_RATIO}-{MAX_HEDGE_RATIO} ✓)")
        print(f"   📈 Backtest Return: {result['backtest']['total_return']:+.1f}% (≥{MIN_TOTAL_RETURN}% ✓)")
        print(f"   🎯 Win Rate: {result['backtest']['win_rate']:.1f}% (≥{MIN_WIN_RATE}% ✓)")
        print(f"   📊 Sharpe Ratio: {result['backtest']['sharpe']:.2f} (≥{MIN_SHARPE_RATIO} ✓)")
        print(f"   🔄 İşlem Sayısı: {result['backtest']['total_trades']} (≥{MIN_TOTAL_TRADES} ✓)")
        
        # Güncel durum
        z_score = result['current_zscore']
        price1 = result['current_price1']
        price2 = result['current_price2']
        
        print(f"\n{Fore.CYAN}📊 GÜNCEL DURUM:")
        print(f"   💰 {symbol1} Fiyat: {price1:.4f} USDT")
        print(f"   💰 {symbol2} Fiyat: {price2:.4f} USDT")
        print(f"   📈 Z-Score: {z_score:+.2f}")
        
        # Z-Score değerlendirmesi
        if abs(z_score) >= ZSCORE_THRESHOLD:
            signal_color = Fore.RED if z_score > 0 else Fore.GREEN
            signal_type = "SHORT spread" if z_score > 0 else "LONG spread"
            print(f"   🚨 {signal_color}SİNYAL VAR: {signal_type} (|{z_score:.2f}| ≥ {ZSCORE_THRESHOLD})")
        else:
            print(f"   ⏸️  SİNYAL YOK: |{z_score:.2f}| < {ZSCORE_THRESHOLD} (bekleme modunda)")
        
        # Kaldıraç önerisi
        volatility_factor = abs(z_score) / ZSCORE_THRESHOLD if ZSCORE_THRESHOLD > 0 else 1
        base_leverage = 3  # Temel kaldıraç
        suggested_leverage = max(2, min(int(base_leverage * volatility_factor), 10))
        
        # Risk skoru
        risk_score = min(5, max(1, int(abs(z_score))))
        risk_text = ["Çok Düşük", "Düşük", "Orta", "Yüksek", "Çok Yüksek"][risk_score-1]
        risk_color = [Fore.GREEN, Fore.GREEN, Fore.YELLOW, Fore.RED, Fore.RED][risk_score-1]
        
        print(f"\n{Fore.MAGENTA}⚙️  İŞLEM ÖNERİLERİ:")
        print(f"   🎯 Önerilen Kaldıraç: {suggested_leverage}x")
        print(f"   {risk_color}⚠️  Risk Seviyesi: {risk_text} ({risk_score}/5)")
        print(f"   💵 Önerilen Pozisyon: 500-1000 USDT")
        
        # İşlem talimatları
        if abs(z_score) >= ZSCORE_THRESHOLD:
            print(f"\n{Fore.CYAN}📝 İŞLEM TALİMATLARI:")
            
            if z_score > 0:  # SHORT spread
                print(f"   🔴 1. {symbol1}/USDT perpetual: SHORT pozisyon aç ({price1:.4f} USDT)")
                print(f"   🟢 2. {symbol2}/USDT perpetual: LONG pozisyon aç ({price2:.4f} USDT)")
                print(f"   ⚖️  3. Hedge oranı: 1:{result['hedge_ratio']:.3f} (her 1 {symbol1} için {result['hedge_ratio']:.3f} {symbol2})")
            else:  # LONG spread
                print(f"   🟢 1. {symbol1}/USDT perpetual: LONG pozisyon aç ({price1:.4f} USDT)")
                print(f"   🔴 2. {symbol2}/USDT perpetual: SHORT pozisyon aç ({price2:.4f} USDT)")
                print(f"   ⚖️  3. Hedge oranı: 1:{result['hedge_ratio']:.3f} (her 1 {symbol1} için {result['hedge_ratio']:.3f} {symbol2})")
            
            print(f"   🎯 4. Hedef çıkış: Z-Score {ZSCORE_CLOSE_THRESHOLD:+.1f} seviyesine geldiğinde")
            print(f"   🛑 5. Stop-loss: Z-Score ±{MAX_ZSCORE_ENTRY} seviyesini aştığında")
            print(f"   ⏰ 6. Maksimum tutma süresi: {POSITION_TIME_LIMIT_HOURS} saat")
            
            # Kar/zarar hesaplama
            estimated_move = abs(z_score) * 0.3  # Z-score'un %30'u hareket beklentisi
            estimated_return = estimated_move * suggested_leverage
            print(f"   💹 Tahmini getiri: {estimated_return:.1f}% (Z-score normalleşirse)")
        
        else:
            print(f"\n{Fore.YELLOW}⏸️  ŞU ANDA İŞLEM YOK:")
            print(f"   📊 Z-Score {z_score:+.2f}, eşik ±{ZSCORE_THRESHOLD}")
            next_long_trigger = -ZSCORE_THRESHOLD
            next_short_trigger = ZSCORE_THRESHOLD
            print(f"   🟢 LONG sinyali için: Z-Score ≤ {next_long_trigger:.1f}")
            print(f"   🔴 SHORT sinyali için: Z-Score ≥ {next_short_trigger:.1f}")

def print_trading_signals(signals):
    """Trading sinyallerini yazdır"""
    if not signals:
        print(f"{Fore.YELLOW}⚠️  Şu anda trading sinyali yok.")
        return
    
    print(f"\n{Fore.CYAN}🎯 AKTİF TRADING SİNYALLERİ")
    print(f"{Fore.CYAN}{'='*80}")
    
    headers = ["Pair", "Sinyal", "Z-Score", "Güç", "Kaldıraç", "Risk", "Tahmini Getiri"]
    table_data = []
    
    for signal in signals[:5]:
        action = "🔴 SHORT" if signal['type'] == 'short_spread' else "🟢 LONG"
        
        # Kaldıraç hesapla
        volatility_factor = abs(signal['zscore']) / ZSCORE_THRESHOLD
        suggested_leverage = max(2, min(int(3 * volatility_factor), 10))
        
        # Risk ve getiri
        risk_level = min(5, max(1, int(abs(signal['zscore']))))
        estimated_return = abs(signal['zscore']) * 0.3 * suggested_leverage
        
        table_data.append([
            signal['pair'],
            action,
            f"{signal['zscore']:+.2f}",
            f"{signal['strength']:.1f}/3",
            f"{suggested_leverage}x",
            f"{risk_level}/5",
            f"{estimated_return:.1f}%"
        ])
    
    print(tabulate(table_data, headers=headers, tablefmt="grid"))

# ==================================================================================
# ANA PROGRAM
# ==================================================================================

def main():
    """Ana program döngüsü"""
    
    # Sanal portföyü başlat
    portfolio = VirtualPortfolio()
    print_portfolio_report(portfolio)
    
    # Exchange bağlantısı
    print(f"\n{Fore.CYAN}🔗 Binance bağlantısı kuruluyor...")
    exchange = get_futures_exchange()
    
    # Sembolleri al (DİNAMİK)
    print(f"{Fore.CYAN}📋 En yüksek hacimli futures sembollerini alıyor...")
    symbols = get_top_futures_symbols(exchange, limit=25)
    print(f"{Fore.GREEN}✅ {len(symbols)} sembol seçildi: {', '.join(symbols[:10])}...")
    
    # Veri çek
    price_data = fetch_price_data(exchange, symbols, days=150)
    
    # Pair analizi
    print(f"\n{Fore.CYAN}🔍 Pairs analizi başlıyor...")
    pairs = [(symbols[i], symbols[j]) for i in range(len(symbols)) for j in range(i+1, len(symbols))]
    print(f"{Fore.CYAN}📊 Toplam {len(pairs)} pair kombinasyonu analiz ediliyor...")
    
    global analysis_results
    analysis_results = []
    
    for i, (symbol1, symbol2) in enumerate(pairs):
        if i % 50 == 0:
            print(f"{Fore.YELLOW}⏳ İlerleme: {i}/{len(pairs)}")
        
        result = analyze_pair(price_data, symbol1, symbol2)
        if result:
            # Gelişmiş backtest filtreleri
            bt = result['backtest']
            if (bt['total_trades'] >= MIN_TOTAL_TRADES and
                bt['win_rate'] >= MIN_WIN_RATE and
                bt['sharpe'] >= MIN_SHARPE_RATIO and
                bt['total_return'] >= MIN_TOTAL_RETURN and
                abs(result['current_zscore']) <= MAX_ZSCORE_ENTRY):
                analysis_results.append(result)
    
    # Sonuçları sırala
    analysis_results.sort(key=lambda x: x['backtest']['total_return'], reverse=True)
    
    print(f"{Fore.GREEN}✅ {len(analysis_results)} uygun pair bulundu")
    
    # Filtreleme istatistikleri
    total_pairs_analyzed = len(pairs)
    filter_stats = {
        'total_analyzed': total_pairs_analyzed,
        'passed_correlation': 0,
        'passed_cointegration': 0,
        'passed_hedge_ratio': 0,
        'passed_backtest': 0,
        'final_selected': len(analysis_results)
    }
    
    print(f"\n{Fore.CYAN}📊 FİLTRELEME İSTATİSTİKLERİ:")
    print(f"{Fore.CYAN}{'='*50}")
    print(f"{Fore.YELLOW}📈 Toplam analiz edilen: {total_pairs_analyzed} pair")
    print(f"{Fore.YELLOW}✅ Son filtreyi geçen: {len(analysis_results)} pair")
    print(f"{Fore.YELLOW}🎯 Başarı oranı: {(len(analysis_results)/total_pairs_analyzed*100):.2f}%")
    
    if len(analysis_results) == 0:
        print(f"\n{Fore.RED}❌ Hiç uygun pair bulunamadı!")
        print(f"{Fore.RED}💡 Kriterlerinizi gevşetmeyi düşünün:")
        print(f"   • MIN_CORRELATION: {MIN_CORRELATION} → 0.3")
        print(f"   • MAX_P_VALUE: {MAX_P_VALUE} → 0.1")
        print(f"   • MIN_WIN_RATE: {MIN_WIN_RATE}% → 30%")
        print(f"   • MIN_TOTAL_RETURN: {MIN_TOTAL_RETURN}% → 1%")
        return
    
    # En iyi pairleri göster
    top_pairs = analysis_results[:10]
    
    print(f"\n{Fore.CYAN}🏆 EN İYİ 10 PAIR")
    print(f"{Fore.CYAN}{'='*100}")
    
    headers = ["Sıra", "Pair", "Z-Score", "Korelasyon", "P-Value", "Backtest %", "Win Rate", "Sharpe"]
    table_data = []
    
    for i, result in enumerate(top_pairs):
        table_data.append([
            i+1,
            f"{result['symbol1']}-{result['symbol2']}",
            f"{result['current_zscore']:+.2f}",
            f"{result['correlation']:.3f}",
            f"{result['p_value']:.4f}",
            f"{result['backtest']['total_return']:+.1f}%",
            f"{result['backtest']['win_rate']:.1f}%",
            f"{result['backtest']['sharpe']:.2f}"
        ])
    
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    
    # Detaylı pair analizleri
    print_detailed_pair_analysis(top_pairs)
    
    # Trading sinyalleri
    signals = generate_trading_signals(analysis_results)
    print_trading_signals(signals)
    
    # Sanal işlemleri execute et
    actions = execute_virtual_trades(portfolio, signals, portfolio.positions.copy())
    
    if actions:
        print(f"\n{Fore.CYAN}🔄 SANAL İŞLEMLER")
        print(f"{Fore.CYAN}{'='*50}")
        for action in actions:
            if action['action'] == 'OPEN':
                print(f"{Fore.GREEN}🆕 AÇILDI: {action['pair']} | {action['type']} | Z: {action['zscore']:.2f}")
            else:
                pnl_color = Fore.GREEN if action['pnl'] > 0 else Fore.RED
                print(f"{pnl_color}🔚 KAPANDI: {action['pair']} | PnL: {action['pnl']:+.2f} USDT")
    
    # Final portföy raporu
    print_portfolio_report(portfolio)
    
    # Görselleştirme
    if top_pairs:
        print(f"\n{Fore.CYAN}📊 Grafikler oluşturuluyor...")
        create_visualization(top_pairs, price_data)
        print(f"{Fore.GREEN}✅ Grafikler kaydedildi: {RESULTS_DIR}/top_pairs_analysis.png")
    
    print(f"\n{Fore.CYAN}🎉 Analiz tamamlandı! Sonuçlar: {RESULTS_DIR}/")
    print(f"{Fore.YELLOW}💡 Programı tekrar çalıştırarak güncel verileri alabilirsiniz.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}⏹️  Program kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(f"\n{Fore.RED}❌ Hata: {e}")
        import traceback
        traceback.print_exc()
