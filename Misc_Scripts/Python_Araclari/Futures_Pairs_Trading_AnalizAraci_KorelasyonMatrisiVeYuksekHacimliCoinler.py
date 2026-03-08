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

# Colorama'yı başlat (Windows için gerekli)
init()

# Hata uyarılarını gizle
warnings.filterwarnings('ignore')

# Betik adından türetilmiş sonuçlar için klasör oluştur
SCRIPT_NAME = os.path.splitext(os.path.basename(__file__))[0]
RESULTS_DIR = f"{SCRIPT_NAME}_results"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Loglama ayarları - Yeni RESULTS_DIR kullanılacak
LOG_FILE_PATH = os.path.join(RESULTS_DIR, "pairs_trading.log") # Log dosya adı aynı kalabilir veya betik adını içerebilir
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE_PATH, encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# Sabitler
TIMEFRAME = '1d'  # Günlük veri
FEE_RATE = 0.001  # %0.1 komisyon oranı
MIN_CORRELATION = 0.4  # Minimum korelasyon eşiği
MAX_P_VALUE = 0.05  # Maksimum p-değeri eşiği
ZSCORE_THRESHOLD = 2.0  # Z-score eşiği (endüstri standardı ±2)
ZSCORE_CLOSE_THRESHOLD = 0.5  # Z-score'un kapanma eşiği (spread ortalamaya yaklaşınca)

def get_futures_exchange():
    """Futures piyasası için exchange nesnesi oluşturur"""
    try:
        futures_exchange = ccxt.binance({
            'enableRateLimit': True,
            'options': {
                'defaultType': 'future',  # Futures piyasasını kullan
            }
        })
        logging.info("Binance Futures bağlantısı başarıyla kuruldu.")
        return futures_exchange
    except Exception as e:
        logging.error(f"Binance Futures bağlantısı kurulurken hata: {e}")
        raise

def get_futures_symbols(exchange, limit=25):
    """Sadece Futures piyasasında işlem gören coinleri alır"""
    try:
        futures_markets = exchange.load_markets()
        perpetual_symbols = []
        for symbol in futures_markets:
            if symbol.endswith('/USDT:USDT') and 'PERP' in futures_markets[symbol].get('info', {}).get('contractType', ''):
                base_symbol = symbol.split('/')[0]
                perpetual_symbols.append(base_symbol)

        tickers = exchange.fetch_tickers()
        volumes = []
        for symbol, ticker in tickers.items():
            if symbol.endswith('/USDT:USDT'):
                base_currency = symbol.split('/')[0]
                if base_currency in perpetual_symbols:
                    volumes.append({
                        'symbol': base_currency,
                        'volume': ticker['quoteVolume'] if 'quoteVolume' in ticker and ticker['quoteVolume'] else 0
                    })

        volumes.sort(key=lambda x: x['volume'], reverse=True)
        top_symbols = [v['symbol'] for v in volumes[:limit]]
        logging.info(f"En yüksek hacimli {len(top_symbols)} futures sembolü bulundu.")
        return top_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınırken hata: {e}")
        return ['BTC', 'ETH', 'BNB', 'SOL', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'MATIC',
                'LINK', 'LTC', 'UNI', 'ATOM', 'ETC', 'XLM', 'BCH', 'NEAR', 'FIL', 'VET',
                'ALGO', 'ICP', 'APE', 'SAND', 'MANA']

def fetch_historical_data(exchange, symbol, days, timeframe=TIMEFRAME):
    """Binance'tan geçmiş fiyat verilerini çeker"""
    try:
        since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
        ohlcv = exchange.fetch_ohlcv(f'{symbol}/USDT:USDT', timeframe, since=since, limit=1000)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        logging.info(f"{symbol} için {len(df)} adet veri noktası çekildi.")
        return df['close']
    except Exception as e:
        logging.error(f"{symbol} için veri çekilirken hata: {e}")
        return None

def fetch_all_historical_data(exchange, symbols, days):
    """Tüm semboller için geçmiş verileri paralel olarak çeker"""
    pairs_data = {}
    print(f"Geçmiş fiyat verileri çekiliyor ({days} gün)...")
    
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {symbol: executor.submit(fetch_historical_data, exchange, symbol, days) for symbol in symbols}
        for symbol, future in futures.items():
            result = future.result()
            if result is not None and len(result) > 30:
                print(f"{symbol}/USDT futures verileri çekiliyor...")
                pairs_data[symbol] = result
    
    logging.info(f"{len(pairs_data)} sembol için veri başarıyla çekildi.")
    
    price_data = pd.DataFrame(pairs_data)
    price_data = price_data.fillna(method='ffill').fillna(method='bfill')
    price_data = price_data.replace([np.inf, -np.inf], np.nan).dropna()
    
    return price_data

def create_correlation_matrix(price_data):
    """Kripto para birimleri arasındaki korelasyon matrisini oluşturur"""
    plt.figure(figsize=(16, 14))
    corr_matrix = price_data.corr()
    mask = np.triu(np.ones_like(corr_matrix, dtype=bool))
    sns.heatmap(corr_matrix, mask=mask, annot=True, cmap='coolwarm', fmt=".2f", linewidths=0.5)
    plt.title('Futures Coinleri Korelasyon Matrisi', fontsize=16)
    plt.tight_layout()
    # Kayıt yolu güncellendi
    plt.savefig(os.path.join(RESULTS_DIR, "korelasyon_matrisi.png"), dpi=300, bbox_inches='tight')
    plt.close()
    
    return corr_matrix

def analyze_pair(price_data, symbol1, symbol2, fee_rate=FEE_RATE):
    """İki sembol arasındaki pairs trading potansiyelini analiz eder"""
    try:
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values

        if np.isnan(S1).any() or np.isnan(S2).any() or np.isinf(S1).any() or np.isinf(S2).any():
            return None

        correlation = np.corrcoef(S1, S2)[0, 1]
        if abs(correlation) < MIN_CORRELATION:
            return None

        try:
            score, pvalue, _ = coint(S1, S2)
        except Exception as e:
            logging.error(f"{symbol1}-{symbol2} kointegrasyon testi başarısız: {e}")
            return None

        model = sm.OLS(S1, sm.add_constant(S2)).fit()
        hedge_ratio = model.params[1]

        spread = S1 - hedge_ratio * S2

        S1_normalized = (S1 - np.mean(S1)) / np.std(S1)
        S2_normalized = (S2 - np.mean(S2)) / np.std(S2)
        spread_normalized = S1_normalized - S2_normalized

        z_score = (spread_normalized - np.mean(spread_normalized)) / np.std(spread_normalized)
        current_z = z_score[-1]

        volatility_s1 = np.std(np.diff(S1) / S1[:-1]) * np.sqrt(252)
        volatility_s2 = np.std(np.diff(S2) / S2[:-1]) * np.sqrt(252)
        avg_volatility = (volatility_s1 + volatility_s2) / 2

        safety_score = 0
        if avg_volatility < 0.5:
            safety_score += 3
        elif avg_volatility < 1.0:
            safety_score += 2
        elif avg_volatility < 1.5:
            safety_score += 1

        if abs(correlation) > 0.8:
            safety_score += 3
        elif abs(correlation) > 0.6:
            safety_score += 2
        elif abs(correlation) > 0.4:
            safety_score += 1

        if pvalue < 0.01:
            safety_score += 3
        elif pvalue < 0.05:
            safety_score += 2
        elif pvalue < 0.1:
            safety_score += 1

        recommendation = "Nötr"
        action_detail = ""

        if abs(current_z) > ZSCORE_THRESHOLD:
            if current_z > ZSCORE_THRESHOLD:
                recommendation = "İşlem Aç"
                action_detail = f"{symbol1} SHORT, {symbol2} LONG"
            else:
                recommendation = "İşlem Aç"
                action_detail = f"{symbol1} LONG, {symbol2} SHORT"

        current_price1 = price_data[symbol1].iloc[-1]
        current_price2 = price_data[symbol2].iloc[-1]

        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'p_value': pvalue,
            'hedge_ratio': hedge_ratio,
            'current_zscore': current_z,
            'spread': spread,
            'spread_normalized': spread_normalized,
            'zscore': z_score,
            'volatility': avg_volatility,
            'safety_score': safety_score,
            'recommendation': recommendation,
            'action': action_detail,
            'price1': current_price1,
            'price2': current_price2,
            'is_cointegrated': pvalue < MAX_P_VALUE
        }
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analiz edilirken hata: {str(e)}")
        return None

def backtest_strategy(pair_result, price_data, fee_rate=FEE_RATE):
    """Pairs trading stratejisini geçmiş verilerle test eder"""
    try:
        symbol1 = pair_result['symbol1']
        symbol2 = pair_result['symbol2']
        hedge_ratio = pair_result['hedge_ratio']
        zscore = pair_result['zscore']
        
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        
        positions = np.zeros(len(zscore))
        for i in range(1, len(zscore)):
            if positions[i-1] == 0:
                if zscore[i-1] > ZSCORE_THRESHOLD:
                    positions[i] = -1  # Short S1, Long S2
                elif zscore[i-1] < -ZSCORE_THRESHOLD:
                    positions[i] = 1   # Long S1, Short S2
            elif positions[i-1] == 1 and zscore[i-1] >= ZSCORE_CLOSE_THRESHOLD:
                positions[i] = 0
            elif positions[i-1] == -1 and zscore[i-1] <= -ZSCORE_CLOSE_THRESHOLD:
                positions[i] = 0
            else:
                positions[i] = positions[i-1]

        S1_returns = np.diff(S1) / S1[:-1]
        S2_returns = np.diff(S2) / S2[:-1]

        positions = positions[:-1]

        strategy_returns = positions * S1_returns - positions * hedge_ratio * S2_returns

        trade_signals = np.diff(np.append(0, positions))
        trade_signals = np.where(trade_signals != 0, 1, 0)
        commission_impact = trade_signals * fee_rate * 2
        
        strategy_returns_after_fee = strategy_returns - commission_impact

        total_return = np.sum(strategy_returns_after_fee) * 100
        num_trades = np.sum(trade_signals)
        win_rate = np.sum(strategy_returns_after_fee > 0) / len(strategy_returns_after_fee) * 100
        sharpe_ratio = np.mean(strategy_returns_after_fee) / np.std(strategy_returns_after_fee) * np.sqrt(252) if np.std(strategy_returns_after_fee) > 0 else 0
        
        cumulative_returns = np.cumprod(1 + strategy_returns_after_fee) - 1
        
        peak = np.maximum.accumulate(cumulative_returns)
        drawdown = (cumulative_returns - peak) / (peak + 1)
        max_drawdown = np.min(drawdown) if len(drawdown) > 0 else 0

        return {
            'total_return': total_return,
            'num_trades': num_trades,
            'win_rate': win_rate,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'positions': positions,
            'strategy_returns': strategy_returns_after_fee,
            'cumulative_returns': cumulative_returns
        }
    except Exception as e:
        logging.error(f"Backtest sırasında hata: {str(e)}")
        return {
            'total_return': 0,
            'num_trades': 0,
            'win_rate': 0,
            'sharpe_ratio': 0,
            'max_drawdown': 0,
            'positions': np.array([]),
            'strategy_returns': np.array([]),
            'cumulative_returns': np.array([])
        }

def plot_pair_analysis(pair_result, price_data, backtest_results):
    """Detaylı parite analiz grafiğini çizer ve kaydeder"""
    try:
        symbol1 = pair_result['symbol1']
        symbol2 = pair_result['symbol2']
        pair = f"{symbol1}-{symbol2}"
        
        plt.figure(figsize=(14, 15))

        # Fiyat grafiği
        plt.subplot(3, 1, 1)
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values
        
        S1_normalized = (S1 - np.mean(S1)) / np.std(S1)
        S2_normalized = (S2 - np.mean(S2)) / np.std(S2)
        
        plt.plot(price_data.index, S1_normalized, label=symbol1, linewidth=2)
        plt.plot(price_data.index, S2_normalized, label=symbol2, linewidth=2)
        plt.title(f'{pair} Normalize Fiyatlar', fontsize=14)
        plt.legend(fontsize=12)
        plt.grid(True)

        # Spread grafiği
        plt.subplot(3, 1, 2)
        plt.plot(price_data.index, pair_result['spread'], color='orange', linewidth=2)
        plt.axhline(y=np.mean(pair_result['spread']), color='r', linestyle='--', label='Ortalama Spread')
        plt.title(f'{pair} Spread', fontsize=14)
        plt.legend(fontsize=12)
        plt.grid(True)

        # Z-score grafiği
        plt.subplot(3, 1, 3)
        plt.plot(price_data.index, pair_result['zscore'], color='purple', linewidth=2)
        plt.axhline(y=ZSCORE_THRESHOLD, color='r', linestyle='-', label=f'Üst Eşik ({ZSCORE_THRESHOLD})', linewidth=1.5)
        plt.axhline(y=-ZSCORE_THRESHOLD, color='g', linestyle='-', label=f'Alt Eşik (-{ZSCORE_THRESHOLD})', linewidth=1.5)
        plt.axhline(y=ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--', label=f'Kapanma Eşiği ({ZSCORE_CLOSE_THRESHOLD})', linewidth=1)
        plt.axhline(y=-ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--', label=f'Kapanma Eşiği (-{ZSCORE_CLOSE_THRESHOLD})', linewidth=1)
        plt.axhline(y=0.0, color='b', linestyle='--', label='Orta Çizgi (0.0)', linewidth=1)
        plt.title(f'{pair} Z-Score (Mevcut: {pair_result["current_zscore"]:.4f})', fontsize=14)
        plt.legend(fontsize=12)
        plt.grid(True)

        plt.figtext(0.02, 0.02,
                   f"Korelasyon: {pair_result['correlation']:.4f} | P-Value: {pair_result['p_value']:.6f} | " +
                   f"Kazanma Oranı: {backtest_results['win_rate']:.2f}% | Sharpe: {backtest_results['sharpe_ratio']:.4f} | " +
                   f"Toplam Getiri: {backtest_results['total_return']:.2f}%",
                   fontsize=10, bbox=dict(facecolor='white', alpha=0.8))

        plt.tight_layout()
        plt.savefig(os.path.join(RESULTS_DIR, f"{pair}_analysis.png"), dpi=300, bbox_inches='tight')
        plt.close()
        logging.info(f"{pair}_analysis.png başarıyla kaydedildi.")
        
        if len(backtest_results['cumulative_returns']) > 0:
            plt.figure(figsize=(14, 6))
            plt.plot(price_data.index[:-1], backtest_results['cumulative_returns'] * 100, color='blue', linewidth=2)
            plt.title(f'{pair} Kümülatif Getiri (%)', fontsize=14)
            plt.grid(True)
            plt.axhline(y=0, color='r', linestyle='--', linewidth=1)
            plt.savefig(os.path.join(RESULTS_DIR, f"{pair}_getiri.png"), dpi=300, bbox_inches='tight')
            plt.close()
        
        return True
    except Exception as e:
        logging.error(f"{pair_result['symbol1']}-{pair_result['symbol2']} için grafik çizilirken hata: {e}")
        return False

def format_value_colored(value, good_threshold, bad_threshold, format_str=".4f"):
    """Değere göre renkli formatlama yapar"""
    if value > good_threshold:
        return f"{Fore.LIGHTBLUE_EX}{value:{format_str}}{Style.RESET_ALL}"  # Açık mavi (iyi)
    elif value < bad_threshold:
        return f"{Fore.LIGHTRED_EX}{value:{format_str}}{Style.RESET_ALL}"  # Kırmızı (kötü)
    else:
        return f"{Fore.LIGHTBLACK_EX}{value:{format_str}}{Style.RESET_ALL}"  # Gri (nötr)

def main():
    print("\n" + "="*120)
    print(" "*40 + "FUTURES PAIRS TRADING ANALİZ PROGRAMI")
    print("="*120 + "\n")
    
    # Kullanıcıdan gün sayısını alma
    try:
        days_input = input("Kaç günlük veri analiz edilsin? (örn: 200): ")
        days = int(days_input) if days_input.strip() else 200
    except ValueError:
        days = 200
        print(f"Geçersiz giriş. Varsayılan değer kullanılacak: {days} gün")

    # Kullanıcıdan sermaye miktarını alma
    try:
        capital_input = input("Toplam sermayenizi girin (USDT, örn: 1000): ")
        capital = float(capital_input) if capital_input.strip() else 1000
    except ValueError:
        capital = 1000
        print(f"Geçersiz giriş. Varsayılan sermaye kullanılacak: {capital} USDT")
    
    # Futures exchange oluştur
    futures_exchange = get_futures_exchange()
    
    # Futures piyasasında işlem gören coinleri al
    top_symbols = get_futures_symbols(futures_exchange, limit=25)
    print(f"Futures piyasasında işlem gören en yüksek hacimli 25 coin: {', '.join(top_symbols)}")
    
    # Tüm semboller için geçmiş verileri çek
    price_data = fetch_all_historical_data(futures_exchange, top_symbols, days)
    
    # Veri kontrolü
    if price_data.empty or price_data.shape[0] < 30:
        logging.error("Yeterli veri yok veya veriler geçersiz. Lütfen daha uzun bir süre seçin.")
        print("Yeterli veri yok veya veriler geçersiz. Lütfen daha uzun bir süre seçin.")
        return
    
    print(f"Veri boyutu: {price_data.shape}")
    
    # Korelasyon matrisi oluştur
    corr_matrix = create_correlation_matrix(price_data)
    print(f"Korelasyon matrisi oluşturuldu ve kaydedildi: {os.path.join(RESULTS_DIR, 'korelasyon_matrisi.png')}")
    
    # Tüm olası ikilileri oluştur
    pairs = []
    for i in range(len(price_data.columns)):
        for j in range(i+1, len(price_data.columns)):
            pairs.append((price_data.columns[i], price_data.columns[j]))
    
    print(f"\nToplam {len(pairs)} parite kombinasyonu analiz edilecek...")
    
    # Pairs trading analizi
    results = []
    for symbol1, symbol2 in pairs:
        result = analyze_pair(price_data, symbol1, symbol2)
        if result:
            backtest_results = backtest_strategy(result, price_data)
            
            profitability_score = 0
            if result['p_value'] < 0.05:
                profitability_score += 3
            if backtest_results['sharpe_ratio'] > 1:
                profitability_score += 2
            if backtest_results['total_return'] > 10:
                profitability_score += 1
            if backtest_results['win_rate'] > 55:
                profitability_score += 1
            if result['recommendation'] == "İşlem Aç":
                profitability_score += 3
            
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
                'Hedge Ratio': result['hedge_ratio'],
                'Max Drawdown': backtest_results['max_drawdown'],
                'Num Trades': backtest_results['num_trades'],
                'full_result': result,
                'backtest_results': backtest_results
            })
    
    # Sonuçları DataFrame'e dönüştür
    if not results:
        logging.error("Hiçbir geçerli sonuç bulunamadı. Lütfen daha fazla veri ile tekrar deneyin.")
        print("Hiçbir geçerli sonuç bulunamadı. Lütfen daha fazla veri ile tekrar deneyin.")
        return
    
    results_df = pd.DataFrame(results)
    results_df = results_df.sort_values('Total Score', ascending=False)
    
    # Karlılık analizi grafiği
    plt.figure(figsize=(14, 8))
    top_10_results = results_df.head(10)
    x = range(len(top_10_results))
    width = 0.35
    
    plt.bar(x, top_10_results['Profitability Score'], width, label='Karlılık Skoru', color='green', alpha=0.7)
    plt.bar([i + width for i in x], top_10_results['Safety Score'], width, label='Güvenlik Skoru', color='blue', alpha=0.7)
    
    plt.xlabel('Pairs')
    plt.ylabel('Skor')
    plt.title('En İyi 10 Pairs Trading Fırsatı - Karlılık ve Güvenlik Analizi')
    plt.xticks([i + width/2 for i in x], top_10_results['Pair'], rotation=45)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, "karlilik_analizi.png"), dpi=300, bbox_inches='tight')
    plt.close()
    
    # Sadece en karlı 5 işlemi al
    top_5_results = results_df.head(5)
    
    # Tablo için verileri hazırla
    table_data = []
    for idx, row in top_5_results.iterrows():
        pair = row['Pair']
        symbol1, symbol2 = pair.split('-')
        
        if row['Recommendation'] == 'İşlem Aç':
            recommendation = f"{Fore.LIGHTBLUE_EX}İşlem Aç{Style.RESET_ALL}"
        else:
            recommendation = f"{Fore.LIGHTBLACK_EX}Nötr{Style.RESET_ALL}"
        
        action = row['Action']
        
        correlation = format_value_colored(row['Correlation'], 0.7, 0.4)
        pvalue = format_value_colored(row['P-Value'], 0.05, 0.1, ".6f")
        zscore = format_value_colored(abs(row['Current Z-Score']), 2.0, 1.0)
        winning_rate = format_value_colored(row['Winning Rate (%)'], 60, 50, ".2f")
        sharpe_ratio = format_value_colored(row['Sharpe Ratio'], 1.0, 0.0)
        total_return = format_value_colored(row['Total Return (%)'], 20, 0, ".2f")
        
        table_data.append([
            idx + 1,
            pair,
            correlation,
            pvalue,
            zscore,
            winning_rate,
            sharpe_ratio,
            total_return,
            recommendation,
            action,
            f"{row['Total Score']:.2f}"
        ])
        
        result = row['full_result']
        backtest_results = row['backtest_results']
        plot_pair_analysis(result, price_data, backtest_results)
    
    headers = [
        "Sıra", "Pair", "Korelasyon", "P-Value", "Z-Score",
        "Kazanma Oranı", "Sharpe Ratio", "Toplam Getiri",
        "Tavsiye", "İşlem", "Toplam Skor"
    ]
    
    print("\n" + "="*120)
    print(" "*40 + "FUTURES - EN KARLI 5 PAIRS TRADING FIRSATI")
    print("="*120 + "\n")
    
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    
    print("\n" + "="*120)
    
    # Detaylı işlem talimatları
    print("\n" + "="*120)
    print(" "*45 + "DETAYLI İŞLEM TALİMATLARI")
    print("="*120)
    
    for idx, row in top_5_results.iterrows():
        pair = row['Pair']
        z_score = row['Current Z-Score']
        action = row['Action']
        total_score = row['Total Score']
        hedge_ratio = row['Hedge Ratio']
        
        symbol1, symbol2 = pair.split('-')
        current_price1 = row['Price1']
        current_price2 = row['Price2']
        
        print(f"\n{idx+1}. {pair} İçin İşlem Talimatları (Toplam Skor: {total_score:.2f}):")
        print(f"   Mevcut Z-Score: {z_score:.4f}")
        print(f"   Hedge Oranı: {hedge_ratio:.4f} (1 birim {symbol1} = {hedge_ratio:.4f} birim {symbol2})")
        
        if row['Recommendation'] == 'İşlem Aç' and "SHORT" in action and "LONG" in action:
            short_symbol = action.split(" ")[0]
            long_symbol = action.split(" ")[2]
            
            short_price = current_price1 if short_symbol == symbol1 else current_price2
            long_price = current_price2 if long_symbol == symbol2 else current_price1
            
            leverage = min(5, 10 / abs(z_score)) if abs(z_score) > 0 else 3
            leverage = max(2, min(round(leverage), 10))
            
            print(f"   a. {short_symbol}/USDT perpetual kontratında {short_price:.4f} fiyatından SHORT pozisyon açın.")
            print(f"   b. {long_symbol}/USDT perpetual kontratında {long_price:.4f} fiyatından LONG pozisyon açın.")
            print(f"   c. Önerilen kaldıraç: {leverage}x (risk toleransınıza göre ayarlayın)")
            print(f"   d. Z-Score {ZSCORE_CLOSE_THRESHOLD}'a yaklaştığında (şu anki değer: {z_score:.4f}) her iki pozisyonu da kapatın.")
            print(f"   e. Pozisyonlarınızı hedge oranına göre dengeli açın (Sermayeniz: {capital} USDT):")
            
            print(f"      - {capital} USDT değerinde {short_symbol} SHORT")
            print(f"      - {capital * hedge_ratio:.2f} USDT değerinde {long_symbol} LONG")
            
            print(f"   f. Beklenen kazanç: {row['Total Return (%)']:.2f}% (geçmiş performansa göre)")
            print(f"   g. Kazanma olasılığı: {row['Winning Rate (%)']:.2f}%")
        else:
            print(f"   Şu anda bu çift için işlem önerilmiyor. Z-Score'un ±{ZSCORE_THRESHOLD} eşiğini geçmesini bekleyin.")
    
    # Sonuçları CSV ve HTML olarak kaydet
    csv_filename = os.path.join(RESULTS_DIR, "pair_analysis_results_futures.csv")
    html_filename = os.path.join(RESULTS_DIR, "top_pairs_report_futures.html")
    
    try:
        results_df.drop(['full_result', 'backtest_results'], axis=1).to_csv(csv_filename, index=False, encoding='utf-8-sig')
        logging.info(f"Analiz sonuçları {csv_filename} dosyasına kaydedildi.")
    except Exception as e:
        logging.error(f"{csv_filename} dosyasına yazılırken hata: {e}")

    try:
        with open(html_filename, "w", encoding="utf-8") as f:
            f.write(html_report)
        logging.info(f"En iyi 20 parite raporu {html_filename} dosyasına kaydedildi.")
    except Exception as e:
        logging.error(f"{html_filename} dosyasına yazılırken hata: {e}")

    print("\nAnaliz tamamlandı. Tüm grafikler ve sonuçlar 'resultsabacus' klasörüne kaydedildi.")

if __name__ == "__main__":
    main()