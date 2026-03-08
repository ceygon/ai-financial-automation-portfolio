import time
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.stattools import coint
import statsmodels.api as sm
from datetime import datetime, timedelta
import warnings
import ccxt
import logging
from concurrent.futures import ThreadPoolExecutor
import os
from colorama import Fore, Style, init
from tabulate import tabulate

# Colorama’yı başlat
init()
warnings.filterwarnings('ignore')

# Sonuçlar için klasör oluştur
RESULTS_DIR = "resultsabacus"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(RESULTS_DIR, "pairs_trading.log")),
        logging.StreamHandler()
    ]
)

# Sabitler
TIMEFRAME = '1d'  # Günlük veri
FEE_RATE = 0.001  # %0.1 komisyon oranı
MIN_CORRELATION = 0.7  # Minimum korelasyon eşiği
MAX_P_VALUE = 0.05  # Maksimum p-değeri eşiği
ZSCORE_THRESHOLD = 1.5  # Z-score eşiği
ZSCORE_CLOSE_THRESHOLD = 0.5  # Z-score kapanma eşiği
MAX_RETURN = 100  # Maksimum getiri sınırı (%)

def get_futures_exchange(api_key=None, api_secret=None):
    """Futures piyasası için exchange nesnesi oluşturur"""
    try:
        exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulurken hata: {e}")
        raise

def get_futures_symbols(exchange, limit=25):
    """Futures piyasasında en hacimli sembolleri alır"""
    try:
        markets = exchange.load_markets()
        allowed_symbols = ['BTC', 'ETH', 'SOL', 'BNB', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'LINK', 'LTC', 'UNI']
        perpetual_symbols = [
            symbol.split('/')[0] for symbol in markets
            if symbol.endswith('USDT:USDT') and markets[symbol].get('info', {}).get('contractType') == 'PERPETUAL'
            and symbol.split('/')[0] in allowed_symbols
        ]
        tickers = exchange.fetch_tickers()
        volumes = [
            {'symbol': symbol, 'volume': tickers.get(f'{symbol}/USDT:USDT', {}).get('quoteVolume', 0)}
            for symbol in perpetual_symbols
        ]
        volumes.sort(key=lambda x: x['volume'], reverse=True)
        top_symbols = [v['symbol'] for v in volumes if v['volume'] > 50000000][:limit]
        if not top_symbols:
            logging.warning("Hacimli sembol bulunamadı, varsayılan semboller kullanılıyor.")
            top_symbols = allowed_symbols
        logging.info(f"En yüksek hacimli {len(top_symbols)} futures sembolü: {top_symbols}")
        for v in volumes[:limit]:
            logging.info(f"Sembol: {v['symbol']}, Hacim: {v['volume']:.2f} USDT")
        return top_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınırken hata: {e}")
        top_symbols = allowed_symbols
        logging.info(f"Hata nedeniyle varsayılan semboller döndü: {top_symbols}")
        return top_symbols

def fetch_historical_data(exchange, symbol, days=200, timeframe=TIMEFRAME):
    """Binance’tan geçmiş fiyat verilerini çeker"""
    try:
        since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
        ohlcv = exchange.fetch_ohlcv(f'{symbol}/USDT:USDT', timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        logging.info(f"{symbol}/USDT için {len(df)} veri noktası çekildi.")
        return df['close'].rename(symbol)
    except Exception as e:
        logging.error(f"{symbol} verisi çekilemedi: {e}")
        return None

def fetch_all_historical_data(exchange, symbols, days=200):
    """Tüm semboller için geçmiş verileri paralel olarak çeker"""
    data = {}
    print(f"Geçmiş fiyat verileri çekiliyor ({days} gün)...")
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {symbol: executor.submit(fetch_historical_data, exchange, symbol, days) for symbol in symbols}
        for symbol, future in futures.items():
            result = future.result()
            if result is not None and len(result) >= 180:  # En az 180 gün veri
                print(f"{symbol}/USDT futures verileri çekiliyor...")
                data[symbol] = result
                logging.info(f"{symbol} için veri başarıyla çekildi.")
            else:
                logging.warning(f"{symbol} için yeterli veri çekilemedi, atlanıyor.")
    price_data = pd.DataFrame(data)
    price_data = price_data.fillna(method='ffill').fillna(method='bfill')
    return price_data

def create_correlation_matrix(price_data, save_output=True):
    """Korelasyon matrisini oluşturur ve kaydeder"""
    if not save_output:
        return None
    corr_matrix = price_data.corr()
    plt.figure(figsize=(12, 10))
    mask = np.triu(np.ones_like(corr_matrix, dtype=bool))
    sns.heatmap(corr_matrix, mask=mask, annot=True, cmap='coolwarm', fmt='.2f')
    plt.title('Futures Coinleri Korelasyon Matrisi')
    plt.tight_layout()
    save_path = os.path.join(RESULTS_DIR, 'correlation_matrix.png')
    plt.savefig(save_path, dpi=300)
    plt.close()
    return corr_matrix

def calculate_zscore(spread, window=20):
    """Rolling window ile Z-score hesaplar"""
    spread_series = pd.Series(spread)
    mean = spread_series.rolling(window=window).mean()
    std = spread_series.rolling(window=window).std()
    zscore = (spread_series - mean) / std
    return zscore.fillna(0).values

def analyze_pair(price_data, symbol1, symbol2, fee_rate=FEE_RATE):
    """İki sembol arasındaki pairs trading potansiyelini analiz eder"""
    try:
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        if len(S1) < 100 or len(S2) < 100 or np.std(S1) < 1e-10 or np.std(S2) < 1e-10:
            return None

        correlation = np.corrcoef(S1, S2)[0, 1]
        if abs(correlation) < MIN_CORRELATION:
            return None

        try:
            score, pvalue, _ = coint(S1, S2)
        except:
            return None
        if pvalue > MAX_P_VALUE:
            return None

        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        if abs(hedge_ratio) > 1000:
            logging.warning(f"{symbol1}-{symbol2} için hedge oranı ({hedge_ratio:.4f}) çok yüksek, atlanıyor.")
            return None

        spread = S1 - hedge_ratio * S2
        z_score = calculate_zscore(spread, window=20)
        if np.isnan(z_score).all():
            return None
        current_z = z_score[-1]

        volatility_s1 = np.std(np.diff(S1) / S1[:-1]) * np.sqrt(252)
        volatility_s2 = np.std(np.diff(S2) / S2[:-1]) * np.sqrt(252)
        avg_volatility = (volatility_s1 + volatility_s2) / 2

        spread_change = spread[-1] - np.mean(spread)
        expected_profit = abs(spread_change) * (1 - 2 * fee_rate)
        volatility = np.std(spread[-20:]) if len(spread) >= 20 else np.std(spread)
        risk_reward_ratio = expected_profit / volatility if volatility > 0 else 0

        safety_score = sum([
            3 if avg_volatility < 0.5 else 2 if avg_volatility < 1.0 else 1 if avg_volatility < 1.5 else 0,
            3 if abs(correlation) > 0.8 else 2 if abs(correlation) > 0.6 else 1,
            3 if pvalue < 0.01 else 2 if pvalue < 0.05 else 1
        ])

        recommendation = "Nötr"
        action = ""
        if abs(current_z) > ZSCORE_THRESHOLD:
            recommendation = "İşlem Aç"
            action = f"{symbol1} {'SHORT' if current_z > 0 else 'LONG'}, {symbol2} {'LONG' if current_z > 0 else 'SHORT'}"

        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'p_value': pvalue,
            'hedge_ratio': hedge_ratio,
            'current_zscore': current_z,
            'spread': spread,
            'zscore': z_score,
            'volatility': avg_volatility,
            'risk_reward_ratio': risk_reward_ratio,
            'safety_score': safety_score,
            'recommendation': recommendation,
            'action': action,
            'price1': price_data[symbol1].iloc[-1],
            'price2': price_data[symbol2].iloc[-1]
        }
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analiz edilirken hata: {e}")
        return None

def backtest_strategy(pair_result, price_data, fee_rate=FEE_RATE):
    """Pairs trading stratejisini geçmiş verilerle test eder"""
    try:
        symbol1 = pair_result['symbol1']
        symbol2 = pair_result['symbol2']
        hedge_ratio = pair_result['hedge_ratio']
        zscore = pair_result['zscore']
        spread = pair_result['spread']
        price1 = price_data[symbol1].values
        price2 = price_data[symbol2].values

        positions = pd.DataFrame(index=price_data.index, columns=[symbol1, symbol2, 'profit'])
        positions = positions.fillna(0)
        profits = []
        position_open = False
        entry_spread = 0
        position_type = ""

        for i in range(1, len(zscore)):
            current_zscore = zscore[i]
            current_spread = spread[i]
            prev_zscore = zscore[i-1]
            avg_price = (price1[i] + hedge_ratio * price2[i]) / 2

            if not position_open:
                if prev_zscore <= ZSCORE_THRESHOLD and current_zscore > ZSCORE_THRESHOLD:
                    positions.iloc[i][symbol1] = -1
                    positions.iloc[i][symbol2] = hedge_ratio
                    entry_spread = current_spread
                    position_open = True
                    position_type = "short_spread"
                elif prev_zscore >= -ZSCORE_THRESHOLD and current_zscore < -ZSCORE_THRESHOLD:
                    positions.iloc[i][symbol1] = 1
                    positions.iloc[i][symbol2] = -hedge_ratio
                    entry_spread = current_spread
                    position_open = True
                    position_type = "long_spread"
            else:
                if abs(current_zscore) <= ZSCORE_CLOSE_THRESHOLD:
                    profit = abs(entry_spread - current_spread) / (abs(avg_price) + 1e-10) * (1 - 2 * fee_rate) * 100
                    profit = max(min(profit, MAX_RETURN), -MAX_RETURN)
                    profits.append(profit)
                    positions.iloc[i]['profit'] = profit
                    positions.iloc[i][symbol1] = 0
                    positions.iloc[i][symbol2] = 0
                    position_open = False
                else:
                    positions.iloc[i][symbol1] = positions.iloc[i-1][symbol1]
                    positions.iloc[i][symbol2] = positions.iloc[i-1][symbol2]

        positions['cumulative_profit'] = positions['profit'].cumsum().fillna(method='ffill').fillna(0)

        total_return = sum(profits) if profits else 0
        num_trades = len(profits)
        win_rate = len([p for p in profits if p > 0]) / num_trades * 100 if num_trades > 0 else 0
        sharpe_ratio = np.mean(profits) / np.std(profits) * np.sqrt(252) if profits and np.std(profits) > 1e-10 else 0
        cumulative = positions['cumulative_profit'].dropna()
        max_drawdown = (cumulative - cumulative.cummax()).min() if len(cumulative) > 0 else 0

        return {
            'total_return': total_return,
            'num_trades': num_trades,
            'win_rate': win_rate,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'positions': positions
        }
    except Exception as e:
        logging.error(f"Backtest sırasında hata: {e}")
        return {
            'total_return': 0,
            'num_trades': 0,
            'win_rate': 0,
            'sharpe_ratio': 0,
            'max_drawdown': 0,
            'positions': pd.DataFrame()
        }

def plot_pair_analysis(pair_result, price_data, backtest_results, save_output=True):
    """Pairs trading analizi için grafik oluşturur"""
    if not save_output:
        return False
    try:
        symbol1 = pair_result['symbol1']
        symbol2 = pair_result['symbol2']
        pair = f"{symbol1}-{symbol2}"
        
        fig, (ax1, ax2, ax3, ax4) = plt.subplots(4, 1, figsize=(14, 20))

        norm_s1 = price_data[symbol1] / price_data[symbol1].iloc[0]
        norm_s2 = price_data[symbol2] / price_data[symbol2].iloc[0]
        ax1.plot(price_data.index, norm_s1, label=symbol1)
        ax1.plot(price_data.index, norm_s2, label=symbol2)
        ax1.set_title(f"Normalize Fiyatlar: {symbol1} vs {symbol2}")
        ax1.legend()
        ax1.grid(True)

        ax2.plot(price_data.index, pair_result['spread'])
        ax2.axhline(y=np.mean(pair_result['spread']), color='r', linestyle='--')
        ax2.set_title(f"Spread ({symbol1} - {pair_result['hedge_ratio']:.4f} * {symbol2})")
        ax2.grid(True)

        ax3.plot(price_data.index, pair_result['zscore'], label='Z-Score')
        ax3.axhline(y=ZSCORE_THRESHOLD, color='r', linestyle='--', label=f'Üst Eşik ({ZSCORE_THRESHOLD})')
        ax3.axhline(y=-ZSCORE_THRESHOLD, color='g', linestyle='--', label=f'Alt Eşik (-{ZSCORE_THRESHOLD})')
        ax3.axhline(y=ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--', label=f'Kapanma Eşiği (±{ZSCORE_CLOSE_THRESHOLD})')
        ax3.axhline(y=-ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--')
        positions = backtest_results['positions']
        long_signals = positions[positions[symbol1] == 1].index
        short_signals = positions[positions[symbol1] == -1].index
        if not long_signals.empty:
            ax3.scatter(long_signals, pair_result['zscore'].loc[long_signals], color='green', marker='^', s=100, label='Long Sinyali')
        if not short_signals.empty:
            ax3.scatter(short_signals, pair_result['zscore'].loc[short_signals], color='red', marker='v', s=100, label='Short Sinyali')
        ax3.set_title(f"Z-Score (Mevcut: {pair_result['current_zscore']:.4f})")
        ax3.legend()
        ax3.grid(True)

        ax4.plot(positions.index, positions['cumulative_profit'], label='Kümülatif Getiri')
        ax4.set_title(f"Kümülatif Getiri (%)")
        ax4.legend()
        ax4.grid(True)

        plt.tight_layout()
        plt.savefig(os.path.join(RESULTS_DIR, f"{pair}_analysis.png"), dpi=300, bbox_inches='tight')
        plt.close()
        return True
    except Exception as e:
        logging.error(f"Grafik oluşturulurken hata: {e}")
        return False

def plot_performance_comparison(results_df, save_output=True):
    """En iyi 10 çiftin getirilerini karşılaştırır"""
    if not save_output:
        return
    plt.figure(figsize=(12, 8))
    sns.barplot(x='Pair', y='Total Return (%)', data=results_df.head(10))
    plt.title('En İyi 10 Pairs Trading Stratejisi Kâr Karşılaştırması')
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, 'profit_comparison.png'), dpi=300)
    plt.close()

def format_value_colored(value, good_threshold, bad_threshold, format_str=".4f"):
    """Değere göre renkli formatlama yapar"""
    if value > good_threshold:
        return f"{Fore.LIGHTBLUE_EX}{value:{format_str}}{Style.RESET_ALL}"
    elif value < bad_threshold:
        return f"{Fore.LIGHTRED_EX}{value:{format_str}}{Style.RESET_ALL}"
    else:
        return f"{Fore.LIGHTBLACK_EX}{value:{format_str}}{Style.RESET_ALL}"

def get_wallet_balance(exchange):
    """Binance Futures cüzdan bakiyesini alır"""
    try:
        balance = exchange.fetch_balance(params={'type': 'future'})
        available_balance = float(balance['USDT']['free'])
        print(f"Cüzdanınızdaki kullanılabilir USDT bakiyesi: {available_balance:.2f} USDT")
        return available_balance
    except Exception as e:
        logging.error(f"Cüzdan bakiyesi alınırken hata: {e}")
        print(f"Hata: Cüzdan bakiyesi alınamadı. Detay: {e}")
        return 0

def calculate_position_sizes(position_size_usdt, hedge_ratio, leverage):
    """Pozisyon büyüklüklerini ve teminatı hesaplar"""
    short_position_usdt = position_size_usdt
    long_position_usdt = position_size_usdt * hedge_ratio
    short_margin = short_position_usdt / leverage
    long_margin = long_position_usdt / leverage
    total_margin = short_margin + long_margin
    return short_position_usdt, long_position_usdt, total_margin

def check_minimum_order_size(exchange, symbol, amount_usdt):
    """Binance Futures’ta minimum işlem miktarını kontrol eder"""
    try:
        markets = exchange.load_markets()
        market = markets[symbol]
        min_amount = market['limits']['cost']['min'] or 5.0
        if amount_usdt < min_amount:
            print(f"Hata: {symbol} için işlem miktarı ({amount_usdt:.2f} USDT) minimum sınırın ({min_amount:.2f} USDT) altında.")
            return False
        return True
    except Exception as e:
        logging.error(f"Minimum işlem miktarı kontrolü sırasında hata: {e}")
        print(f"Hata: Minimum işlem miktarı kontrolü yapılamadı. Detay: {e}")
        return False

def check_open_positions(exchange, symbol):
    """Belirtilen sembol için açık pozisyonları kontrol eder"""
    try:
        positions = exchange.fetch_positions([symbol])
        for position in positions:
            if position['contracts'] > 0:
                side = position['side']
                amount = position['contracts']
                entry_price = position['entryPrice']
                current_price = position['markPrice']
                unrealized_pnl = position['unrealizedPnl']
                print(f"{symbol} için açık pozisyon bulundu:")
                print(f"  Yön: {side.upper()}")
                print(f"  Miktar: {amount:.2f}")
                print(f"  Giriş Fiyatı: {entry_price:.2f} USDT")
                print(f"  Mevcut Fiyat: {current_price:.2f} USDT")
                print(f"  Gerçekleşmemiş Kâr/Zarar: {unrealized_pnl:.2f} USDT")
                return True, position
        return False, None
    except Exception as e:
        logging.error(f"Açık pozisyonlar kontrol edilirken hata: {e}")
        print(f"Hata: Açık pozisyonlar kontrol edilemedi. Detay: {e}")
        return False, None

def close_position(exchange, symbol, side, amount):
    """Belirtilen pozisyonu kapatır"""
    try:
        close_side = "buy" if side.lower() == "sell" else "sell"
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        order = exchange.create_market_order(
            symbol=symbol,
            side=close_side,
            amount=amount,
            params={
                'positionSide': position_side,
                'reduceOnly': True
            }
        )
        print(f"{symbol} için {side} pozisyonu kapatıldı: {order}")
        return True
    except Exception as e:
        logging.error(f"{symbol} için pozisyon kapatılırken hata: {e}")
        print(f"Hata: {symbol} için pozisyon kapatılamadı. Detay: {e}")
        return False

def calculate_zscore_for_pair(exchange, pair, price_data):
    """Belirtilen parite için mevcut Z-score’u hesaplar"""
    try:
        symbol1, symbol2 = pair.split('-')
        symbol1_pair = f"{symbol1}/USDT:USDT"
        symbol2_pair = f"{symbol2}/USDT:USDT"

        ticker1 = exchange.fetch_ticker(symbol1_pair)
        ticker2 = exchange.fetch_ticker(symbol2_pair)
        current_price1 = ticker1['last']
        current_price2 = ticker2['last']
        if current_price1 <= 0 or current_price2 <= 0:
            raise ValueError(f"Geçersiz fiyat: {symbol1}: {current_price1}, {symbol2}: {current_price2}")

        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=20)
        current_zscore = zscore[-1]
        return current_zscore
    except Exception as e:
        logging.error(f"{pair} için Z-score hesaplanırken hata: {e}")
        print(f"Hata: {pair} için Z-score hesaplanamadı. Detay: {e}")
        return None

def check_and_close_positions(exchange, price_data):
    """Açık pozisyonları kontrol eder ve Z-score’a göre kapatır"""
    print("\n" + "="*120)
    print(" "*45 + "AÇIK POZİSYONLARI KONTROL ETME")
    print("="*120 + "\n")

    try:
        positions = exchange.fetch_positions()
        if not positions:
            print("Açık pozisyon bulunamadı.")
            return

        for position in positions:
            if position['contracts'] > 0:
                symbol = position['symbol']
                side = position['side']
                amount = position['contracts']
                entry_price = position['entryPrice']
                current_price = position['markPrice']
                unrealized_pnl = position['unrealizedPnl']

                symbol1 = symbol.split('/')[0]
                other_symbol = input(f"{symbol1} için açık pozisyon bulundu. İlgili diğer sembolü girin (örneğin LINK): ").strip()
                pair = f"{symbol1}-{other_symbol}"

                zscore = calculate_zscore_for_pair(exchange, pair, price_data)
                if zscore is None:
                    continue

                print(f"\nAçık Pozisyon: {symbol}")
                print(f"  Parite: {pair}")
                print(f"  Yön: {side.upper()}")
                print(f"  Miktar: {amount:.2f}")
                print(f"  Giriş Fiyatı: {entry_price:.2f} USDT")
                print(f"  Mevcut Fiyat: {current_price:.2f} USDT")
                print(f"  Gerçekleşmemiş Kâr/Zarar: {unrealized_pnl:.2f} USDT")
                print(f"  Mevcut Z-Score: {zscore:.4f}")

                if abs(zscore) <= ZSCORE_CLOSE_THRESHOLD:
                    print(f"Z-Score ({zscore:.4f}) kapanma eşiğine ({ZSCORE_CLOSE_THRESHOLD}) ulaştı.")
                    confirm = input("Pozisyonu kapatmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
                    if confirm == 'evet':
                        close_position(exchange, symbol, side, amount)
                    else:
                        print("Pozisyon kapatılmadı.")
                else:
                    print(f"Z-Score ({zscore:.4f}) henüz kapanma eşiğine ({ZSCORE_CLOSE_THRESHOLD}) ulaşmadı.")
                    confirm = input(f"Kâr/Zarar: {unrealized_pnl:.2f} USDT. Yine de pozisyonu kapatmak istiyor musunuz? (Evet/Hayır): ").strip().lower()
                    if confirm == 'evet':
                        close_position(exchange, symbol, side, amount)
                    else:
                        print("Pozisyon kapatılmadı.")

    except Exception as e:
        logging.error(f"Açık pozisyonlar kontrol edilirken hata: {e}")
        print(f"Hata: Açık pozisyonlar kontrol edilemedi. Detay: {e}")

def place_futures_order(exchange, symbol, side, amount, leverage):
    """Binance Futures’ta işlem açar"""
    try:
        exchange.set_leverage(leverage, symbol)
        print(f"{symbol} için kaldıraç {leverage}x olarak ayarlandı.")
        position_side = "SHORT" if side.lower() == "sell" else "LONG"
        order = exchange.create_market_order(
            symbol=symbol,
            side=side.lower(),
            amount=amount,
            params={'positionSide': position_side}
        )
        print(f"{symbol} için {side} pozisyonu başarıyla açıldı: {order}")
        return True
    except Exception as e:
        logging.error(f"{symbol} için {side} pozisyonu açılırken hata: {e}")
        print(f"Hata: {symbol} için {side} pozisyonu açılamadı. Detay: {e}")
        return False

def execute_trade(exchange, pair, action, position_size_usdt, hedge_ratio, leverage):
    """Seçilen parite için işlem yapar"""
    symbol1, symbol2 = pair.split('-')
    short_symbol = action.split(" ")[0]
    long_symbol = action.split(" ")[2]

    symbol1_pair = f"{symbol1}/USDT:USDT"
    symbol2_pair = f"{symbol2}/USDT:USDT"

    short_position_usdt, long_position_usdt, total_margin = calculate_position_sizes(position_size_usdt, hedge_ratio, leverage)

    wallet_balance = get_wallet_balance(exchange)
    if wallet_balance < total_margin:
        print(f"Yetersiz bakiye! Gerekli teminat: {total_margin:.2f} USDT, Mevcut bakiye: {wallet_balance:.2f} USDT")
        return False

    try:
        ticker1 = exchange.fetch_ticker(symbol1_pair)
        ticker2 = exchange.fetch_ticker(symbol2_pair)
        price1 = ticker1['last']
        price2 = ticker2['last']
        if price1 <= 0 or price2 <= 0:
            raise ValueError(f"Geçersiz fiyat: {symbol1}: {price1}, {symbol2}: {price2}")
    except Exception as e:
        logging.error(f"{pair} için fiyat alınamadı: {e}")
        print(f"Hata: {pair} için fiyat alınamadı. İşlem iptal edildi.")
        return False

    short_amount = short_position_usdt / price1 if short_symbol == symbol1 else short_position_usdt / price2
    long_amount = long_position_usdt / price2 if long_symbol == symbol2 else long_position_usdt / price1

    if not check_minimum_order_size(exchange, symbol1_pair, short_position_usdt):
        return False
    if not check_minimum_order_size(exchange, symbol2_pair, long_position_usdt):
        return False

    has_open_position1, _ = check_open_positions(exchange, symbol1_pair)
    has_open_position2, _ = check_open_positions(exchange, symbol2_pair)
    if has_open_position1 or has_open_position2:
        confirm = input(f"{symbol1} veya {symbol2} için zaten açık pozisyon var. Yine de devam etmek istiyor musunuz? (Evet/Hayır): ").strip().lower()
        if confirm != 'evet':
            print("İşlem iptal edildi.")
            return False

    short_pair = symbol1_pair if short_symbol == symbol1 else symbol2_pair
    short_success = place_futures_order(exchange, short_pair, 'sell', short_amount, leverage)

    long_pair = symbol2_pair if long_symbol == symbol2 else symbol1_pair
    long_success = place_futures_order(exchange, long_pair, 'buy', long_amount, leverage)

    if short_success and long_success:
        return True
    else:
        print("İşlem başarısız oldu. Lütfen hata mesajlarını kontrol edin.")
        return False

def main():
    print("\n" + "="*120)
    print(" "*40 + "FUTURES PAIRS TRADING ANALİZ PROGRAMI")
    print("="*120 + "\n")

    save_output = input("Grafikler ve sonuçlar 'resultsabacus' klasörüne kaydedilsin mi? (e/evet, h/hayır): ").strip().lower() in ['e', 'evet']
    
    days = 200
    futures_exchange = get_futures_exchange()
    top_symbols = get_futures_symbols(futures_exchange, limit=25)
    print(f"Futures piyasasında işlem gören en yüksek hacimli coin’ler: {', '.join(top_symbols)}")
    
    price_data = fetch_all_historical_data(futures_exchange, top_symbols, days)
    
    if price_data.empty or price_data.shape[0] < 100:
        logging.error("Yeterli veri yok veya veriler geçersiz.")
        print("Yeterli veri yok veya veriler geçersiz.")
        return
    
    print(f"Veri boyutu: {price_data.shape}")
    
    corr_matrix = create_correlation_matrix(price_data, save_output)
    if save_output:
        print(f"Korelasyon matrisi kaydedildi: {os.path.join(RESULTS_DIR, 'correlation_matrix.png')}")
    
    pairs = [(s1, s2) for i, s1 in enumerate(price_data.columns) for s2 in price_data.columns[i+1:]]
    print(f"\nToplam {len(pairs)} parite kombinasyonu analiz edilecek...")
    
    results = []
    for symbol1, symbol2 in pairs:
        result = analyze_pair(price_data, symbol1, symbol2)
        if result:
            backtest_results = backtest_strategy(result, price_data)
            
            profitability_score = sum([
                3 if result['p_value'] < 0.05 else 0,
                2 if backtest_results['sharpe_ratio'] > 1 else 0,
                1 if backtest_results['total_return'] > 10 else 0,
                1 if backtest_results['win_rate'] > 55 else 0,
                3 if result['recommendation'] == "İşlem Aç" else 0
            ])
            total_score = profitability_score * 0.7 + result['safety_score'] * 0.3
            
            results.append({
                'Pair': f"{symbol1}-{symbol2}",
                'Correlation': result['correlation'],
                'P-Value': result['p_value'],
                'Current Z-Score': result['current_zscore'],
                'Winning Rate (%)': backtest_results['win_rate'],
                'Sharpe Ratio': backtest_results['sharpe_ratio'],
                'Total Return (%)': backtest_results['total_return'],
                'Recommendation': result['recommendation'],
                'Action': result['action'],
                'Profitability Score': profitability_score,
                'Safety Score': result['safety_score'],
                'Total Score': total_score,
                'Price1': result['price1'],
                'Price2': result['price2'],
                'Volatility': result['volatility'],
                'Risk/Reward': result['risk_reward_ratio'],
                'Hedge Ratio': result['hedge_ratio'],
                'Max Drawdown': backtest_results['max_drawdown'],
                'Num Trades': backtest_results['num_trades'],
                'full_result': result,
                'backtest_results': backtest_results
            })
    
    if not results:
        logging.error("Hiçbir geçerli sonuç bulunamadı.")
        print("Hiçbir geçerli sonuç bulunamadı.")
        return
    
    results_df = pd.DataFrame(results).sort_values('Total Score', ascending=False).reset_index(drop=True)
    
    if save_output:
        plot_performance_comparison(results_df, save_output)
        print(f"Performans karşılaştırma grafiği kaydedildi: {os.path.join(RESULTS_DIR, 'profit_comparison.png')}")
    
    top_5_results = results_df.head(5)
    table_data = []
    for idx, row in top_5_results.iterrows():
        recommendation = f"{Fore.LIGHTBLUE_EX}İşlem Aç{Style.RESET_ALL}" if row['Recommendation'] == 'İşlem Aç' else f"{Fore.LIGHTBLACK_EX}Nötr{Style.RESET_ALL}"
        table_data.append([
            idx + 1,
            row['Pair'],
            format_value_colored(row['Correlation'], 0.7, 0.4),
            format_value_colored(row['P-Value'], 0.05, 0.1, ".6f"),
            format_value_colored(abs(row['Current Z-Score']), 2.0, 1.0),
            format_value_colored(row['Winning Rate (%)'], 60, 50, ".2f"),
            format_value_colored(row['Sharpe Ratio'], 1.0, 0.0),
            format_value_colored(row['Total Return (%)'], 20, 0, ".2f"),
            format_value_colored(row['Risk/Reward'], 1.0, 0.0, ".2f"),
            recommendation,
            row['Action'],
            f"{row['Total Score']:.2f}",
            row['Num Trades']
        ])
        result = row['full_result']
        backtest_results = row['backtest_results']
        plot_pair_analysis(result, price_data, backtest_results, save_output)
    
    headers = ["Sıra", "Pair", "Korelasyon", "P-Value", "Z-Score", "Kazanma Oranı", "Sharpe Ratio", 
               "Toplam Getiri", "Risk/Getiri", "Tavsiye", "İşlem", "Toplam Skor", "İşlem Sayısı"]
    
    print("\n" + "="*120)
    print(" "*40 + "FUTURES - EN KARLI 5 PAIRS TRADING FIRSATI")
    print("="*120 + "\n")
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    
    print("\n" + "="*120)
    print(" "*45 + "DETAYLI İŞLEM TALİMATLARI")
    print("="*120)
    
    actionable_pairs = []
    for idx, row in top_5_results.iterrows():
        pair = row['Pair']
        z_score = row['Current Z-Score']
        action = row['Action']
        total_score = row['Total Score']
        hedge_ratio = row['Hedge Ratio']
        symbol1, symbol2 = pair.split('-')
        symbol1_pair = f"{symbol1}/USDT:USDT"
        symbol2_pair = f"{symbol2}/USDT:USDT"

        try:
            ticker1 = futures_exchange.fetch_ticker(symbol1_pair)
            ticker2 = futures_exchange.fetch_ticker(symbol2_pair)
            current_price1 = ticker1['last']
            current_price2 = ticker2['last']
            if current_price1 <= 0 or current_price2 <= 0:
                raise ValueError(f"Geçersiz fiyat: {symbol1}: {current_price1}, {symbol2}: {current_price2}")
        except Exception as e:
            logging.error(f"{pair} için fiyat alınamadı: {e}")
            print(f"Uyarı: {pair} için gerçek zamanlı fiyat alınamadı. İşlem talimatları güvenilir olmayabilir.")
            continue
        
        print(f"\n{idx + 1}. {pair} İçin İşlem Talimatları (Toplam Skor: {total_score:.2f}):")
        print(f"   Mevcut Z-Score: {z_score:.4f}")
        print(f"   Hedge Oranı: {hedge_ratio:.4f} (1 birim {symbol1} = {hedge_ratio:.4f} birim {symbol2})")
        
        if row['Recommendation'] == 'İşlem Aç' and "SHORT" in action and "LONG" in action:
            short_symbol = symbol1 if z_score > 0 else symbol2
            long_symbol = symbol2 if z_score > 0 else symbol1
            short_price = current_price1 if short_symbol == symbol1 else current_price2
            long_price = current_price2 if long_symbol == symbol2 else current_price1
            leverage = min(5, 10 / abs(z_score)) if abs(z_score) > 0 else 3
            leverage = max(2, min(round(leverage), 10))
            print(f"   a. {short_symbol}/USDT perpetual kontratında {short_price:.4f} fiyatından SHORT pozisyon açın.")
            print(f"   b. {long_symbol}/USDT perpetual kontratında {long_price:.4f} fiyatından LONG pozisyon açın.")
            print(f"   c. Önerilen kaldıraç: {leverage}x (risk toleransınıza göre ayarlayın)")
            print(f"   d. Önerilen pozisyon büyüklüğü: 50-100 USDT (bakiyenize göre ayarlayın)")
            print(f"   e. Z-Score {ZSCORE_CLOSE_THRESHOLD}'a yaklaştığında (şu anki değer: {z_score:.4f}) her iki pozisyonu da kapatın.")
            actionable_pairs.append({
                'index': idx + 1,
                'pair': pair,
                'action': action,
                'hedge_ratio': hedge_ratio,
                'leverage': leverage
            })
        else:
            print(f"   Şu anda bu çift için işlem önerilmiyor. Z-Score’un ±{ZSCORE_THRESHOLD} eşiğini geçmesini bekleyin.")
    
    api_key = input("\nBinance API Key’inizi girin (açık pozisyon kontrolü için, iptal için boş bırakın): ").strip()
    api_secret = input("Binance API Secret’ınızı girin (açık pozisyon kontrolü için, iptal için boş bırakın): ").strip()
    if not api_key or not api_secret:
        print("API bilgileri eksik. Açık pozisyon kontrolü ve işlem açma işlemi iptal edildi.")
        return

    futures_exchange = get_futures_exchange(api_key, api_secret)
    check_and_close_positions(futures_exchange, price_data)

    print("\n" + "="*120)
    print(" "*45 + "OTOMATİK İŞLEM AÇMA")
    print("="*120 + "\n")
    
    if not actionable_pairs:
        print(f"Şu anda işlem açmaya uygun bir çift bulunamadı. Z-Score’un ±{ZSCORE_THRESHOLD} eşiğini geçen bir çift bekleyin.")
        return
    
    print("İşlem açmaya uygun çiftler:")
    for pair in actionable_pairs:
        print(f"{pair['index']}. {pair['pair']} - {pair['action']}")
    
    try:
        choice = int(input("\nHangi çift için işlem açmak istiyorsunuz? (Sıra numarasını girin, iptal için 0): "))
        if choice == 0:
            print("İşlem iptal edildi.")
            return
        selected_pair = next((p for p in actionable_pairs if p['index'] == choice), None)
        if not selected_pair:
            print("Geçersiz seçim. İşlem iptal edildi.")
            return
    except ValueError:
        print("Geçersiz giriş. İşlem iptal edildi.")
        return

    wallet_balance = get_wallet_balance(futures_exchange)
    if wallet_balance <= 0:
        print("Bakiye alınamadı veya yetersiz. İşlem iptal edildi.")
        return

    leverage = selected_pair['leverage']
    try:
        leverage_input = input(f"Kaldıraç oranını girin (önerilen: {leverage}x, 1-10 arasında): ")
        leverage = int(leverage_input) if leverage_input.strip() else leverage
        leverage = max(1, min(leverage, 10))
    except ValueError:
        print(f"Geçersiz giriş. Önerilen kaldıraç kullanılacak: {leverage}x")

    max_position_size = wallet_balance * leverage
    print(f"\nMevcut bakiyeniz: {wallet_balance:.2f} USDT")
    print(f"Seçilen kaldıraçla ({leverage}x) açabileceğiniz maksimum pozisyon büyüklüğü: {max_position_size:.2f} USDT")
    try:
        position_size_input = input("Toplam pozisyon büyüklüğünü girin (USDT, örn: 50): ")
        position_size_usdt = float(position_size_input) if position_size_input.strip() else 50
        if position_size_usdt <= 0:
            raise ValueError("Pozisyon büyüklüğü sıfır veya negatif olamaz.")
    except ValueError as e:
        print(f"Geçersiz giriş veya hata: {e}. Varsayılan olarak 50 USDT kullanılacak.")
        position_size_usdt = 50

    short_position_usdt, long_position_usdt, total_margin = calculate_position_sizes(position_size_usdt, selected_pair['hedge_ratio'], leverage)

    if total_margin > wallet_balance:
        print(f"Yetersiz bakiye! Gerekli teminat: {total_margin:.2f} USDT, Mevcut bakiye: {wallet_balance:.2f} USDT")
        print("Daha küçük bir pozisyon büyüklüğü veya daha düşük bir kaldıraç oranı seçin.")
        return

    print(f"\nSeçilen çift: {selected_pair['pair']}")
    print(f"İşlem yönü: {selected_pair['action']}")
    print(f"Kaldıraç: {leverage}x")
    print(f"Short pozisyon: {short_position_usdt:.2f} USDT (Teminat: {short_position_usdt / leverage:.2f} USDT)")
    print(f"Long pozisyon: {long_position_usdt:.2f} USDT (Teminat: {long_position_usdt / leverage:.2f} USDT)")
    print(f"Toplam gerekli teminat: {total_margin:.2f} USDT")
    print(f"İşlem sonrası kalan bakiye: {(wallet_balance - total_margin):.2f} USDT")

    confirm = input("Bu işlemle devam etmek istiyor musunuz? (Evet/Hayır): ").strip().lower()
    if confirm != 'evet':
        print("İşlem iptal edildi.")
        return

    success = execute_trade(
        futures_exchange,
        selected_pair['pair'],
        selected_pair['action'],
        position_size_usdt,
        selected_pair['hedge_ratio'],
        leverage
    )
    
    if success:
        print(f"\nİşlem başarıyla tamamlandı. Pozisyonlar açıldı.")
        print(f"Short pozisyon: {short_position_usdt:.2f} USDT")
        print(f"Long pozisyon: {long_position_usdt:.2f} USDT")
        print(f"Kullanılan teminat: {total_margin:.2f} USDT")
    else:
        print("\nİşlem başarısız oldu. Pozisyonlar açılamadı.")
    
    if save_output:
        csv_path = os.path.join(RESULTS_DIR, "pairs_trading_results.csv")
        results_df.drop(['full_result', 'backtest_results'], axis=1).to_csv(csv_path, index=False)
        print(f"\nTüm sonuçlar CSV dosyasına kaydedildi: {csv_path}")
        print("\nAnaliz ve işlem tamamlandı. Tüm grafikler ve sonuçlar 'resultsabacus' klasörüne kaydedildi.")
    else:
        print("\nAnaliz ve işlem tamamlandı. Çıktılar kaydedilmedi.")

if __name__ == "__main__":
    main()