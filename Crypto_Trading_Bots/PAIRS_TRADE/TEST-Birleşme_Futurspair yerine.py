import ccxt
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.stattools import coint
import datetime
import warnings
from tabulate import tabulate
from colorama import Fore, Style, init
import os
from concurrent.futures import ThreadPoolExecutor
import logging
import statsmodels.api as sm

# Colorama ve loglama başlat
init()
warnings.filterwarnings('ignore')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.FileHandler("futures_pairs_trading.log"), logging.StreamHandler()]
)

# Sabitler
ZSCORE_THRESHOLD = 1.5  # Daha fazla sinyal için
ZSCORE_CLOSE_THRESHOLD = 0.5  # Z-score kapanma eşiği
FEE_RATE = 0.001  # %0.1 komisyon oranı
MIN_CORRELATION = 0.7  # Minimum korelasyon
MAX_P_VALUE = 0.05  # Maksimum p-value
RESULTS_DIR = "results_futures"

# Sonuçlar için dizin oluştur
os.makedirs(RESULTS_DIR, exist_ok=True)

# Binance bağlantısı (futures)
futures_exchange = ccxt.binance({
    'enableRateLimit': True,
    'options': {'defaultType': 'future'}
})

# Varsayılan semboller (MATIC -> POL)
DEFAULT_SYMBOLS = ['BTC', 'ETH', 'BNB', 'SOL', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'POL',
                   'LINK', 'LTC', 'UNI', 'ATOM', 'ETC', 'XLM', 'BCH', 'NEAR', 'FIL', 'VET']

# Futures piyasasında en hacimli sembolleri al
def get_futures_symbols(limit=25):
    try:
        logging.info("Futures sembolleri çekiliyor...")
        markets = futures_exchange.load_markets()
        logging.info(f"Toplam {len(markets)} market yüklendi.")
        
        # Perpetual futures sembollerini filtrele
        perpetual_symbols = [
            symbol.split('/')[0] for symbol in markets
            if symbol.endswith('USDT') and markets[symbol].get('info', {}).get('contractType') == 'PERPETUAL'
        ]
        logging.info(f"{len(perpetual_symbols)} perpetual sembol bulundu: {perpetual_symbols[:10]}...")

        if not perpetual_symbols:
            logging.warning("Hiç perpetual sembol bulunamadı, varsayılan semboller kullanılıyor.")
            return DEFAULT_SYMBOLS[:limit]

        # Ticker verilerini al
        tickers = futures_exchange.fetch_tickers()
        volumes = [
            {'symbol': symbol, 'volume': tickers.get(f'{symbol}/USDT', {}).get('baseVolume', 0)}
            for symbol in perpetual_symbols
        ]
        logging.info(f"{len(volumes)} ticker verisi alındı.")

        # Hacme göre sırala
        volumes.sort(key=lambda x: x['volume'], reverse=True)
        valid_symbols = [v['symbol'] for v in volumes][:limit]
        
        if not valid_symbols:
            logging.warning("Hacimli sembol bulunamadı, varsayılan semboller kullanılıyor.")
            return DEFAULT_SYMBOLS[:limit]

        logging.info(f"En yüksek hacimli {len(valid_symbols)} sembol: {valid_symbols}")
        return valid_symbols
    except Exception as e:
        logging.error(f"Futures sembolleri alınamadı: {str(e)}")
        logging.info("Varsayılan semboller kullanılıyor.")
        return DEFAULT_SYMBOLS[:limit]

# Veri çekme
def fetch_historical_data(symbol, days, timeframe='1d'):
    try:
        since = int((datetime.datetime.now() - datetime.timedelta(days=days)).timestamp() * 1000)
        ohlcv = futures_exchange.fetch_ohlcv(f'{symbol}/USDT', timeframe, since, limit=days)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        logging.info(f"{symbol}/USDT için {len(df)} veri noktası çekildi.")
        return df['close'].rename(symbol)
    except Exception as e:
        logging.error(f"{symbol} verisi çekilemedi: {e}")
        return None

def fetch_all_historical_data(symbols, days):
    data = {}
    print(f"Veri çekiliyor: {symbols}")
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {symbol: executor.submit(fetch_historical_data, symbol, days) for symbol in symbols}
        for symbol, future in futures.items():
            result = future.result()
            if result is not None and len(result) > 30:
                data[symbol] = result
                logging.info(f"{symbol} için veri başarıyla çekildi.")
            else:
                logging.warning(f"{symbol} için yeterli veri çekilemedi, atlanıyor.")
    return data

# Z-score hesaplama
def calculate_zscore(spread, window=20):
    mean = spread.rolling(window=window).mean()
    std = spread.rolling(window=window).std()
    return (spread - mean) / std

# Çift analizi
def analyze_pair(symbol1_data, symbol2_data, symbol1, symbol2):
    try:
        df = pd.DataFrame({symbol1: symbol1_data, symbol2: symbol2_data}).dropna()
        if len(df) < 30:
            return None

        # Korelasyon
        correlation = df[symbol1].corr(df[symbol2])
        if correlation < MIN_CORRELATION:
            return None

        # Kointegrasyon
        score, pvalue, _ = coint(df[symbol1], df[symbol2])
        if pvalue > MAX_P_VALUE:
            return None

        # Hedge oranı (regresyon)
        model = sm.OLS(df[symbol1], sm.add_constant(df[symbol2])).fit()
        hedge_ratio = model.params[1]

        # Spread ve Z-score
        spread = df[symbol1] - hedge_ratio * df[symbol2]
        zscore = calculate_zscore(spread).dropna()
        if len(zscore) == 0:
            return None

        # Mevcut Z-score
        current_zscore = zscore.iloc[-1]

        # Volatilite ve risk-getiri
        volatility = spread.rolling(window=20).std().iloc[-1]
        spread_change = spread.iloc[-1] - spread.mean()
        expected_profit = abs(spread_change) * (1 - 2 * FEE_RATE)
        risk_reward_ratio = expected_profit / volatility if volatility > 0 else 0

        return {
            'symbol1': symbol1,
            'symbol2': symbol2,
            'correlation': correlation,
            'pvalue': pvalue,
            'hedge_ratio': hedge_ratio,
            'spread': spread,
            'zscore': zscore,
            'current_zscore': current_zscore,
            'volatility': volatility,
            'expected_profit': expected_profit,
            'risk_reward_ratio': risk_reward_ratio
        }
    except Exception as e:
        logging.error(f"{symbol1}-{symbol2} analizi başarısız: {e}")
        return None

# Backtest
def backtest_strategy(pair_result):
    zscore = pair_result['zscore']
    spread = pair_result['spread']
    symbol1 = pair_result['symbol1']
    symbol2 = pair_result['symbol2']
    hedge_ratio = pair_result['hedge_ratio']

    positions = pd.DataFrame(index=zscore.index, columns=[symbol1, symbol2, 'profit', 'cumulative_profit'])
    positions = positions.fillna(0)

    profits = []
    position_open = False
    entry_spread = 0
    position_type = ""

    for i in range(1, len(zscore)):
        current_zscore = zscore.iloc[i]
        current_spread = spread.iloc[i]
        prev_zscore = zscore.iloc[i-1]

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
            close_position = False
            if abs(current_zscore) <= ZSCORE_CLOSE_THRESHOLD:
                close_position = True
            elif (position_type == "short_spread" and current_zscore > ZSCORE_THRESHOLD * 1.5) or \
                 (position_type == "long_spread" and current_zscore < -ZSCORE_THRESHOLD * 1.5):
                close_position = True

            if close_position:
                profit = abs(entry_spread - current_spread) / (abs(entry_spread) + 1e-10) * (1 - 2 * FEE_RATE) * 100
                profits.append(profit)
                positions.iloc[i]['profit'] = profit
                positions.iloc[i][symbol1] = 0
                positions.iloc[i][symbol2] = 0
                position_open = False

        positions.iloc[i]['cumulative_profit'] = positions.iloc[i-1]['cumulative_profit'] + positions.iloc[i]['profit']

    total_profit = sum(profits) if profits else 0
    num_trades = len(profits)
    win_rate = len([p for p in profits if p > 0]) / num_trades * 100 if num_trades > 0 else 0
    avg_profit = np.mean(profits) if profits else 0
    cumulative = positions['cumulative_profit'].dropna()
    max_drawdown = (cumulative - cumulative.cummax()).min() if len(cumulative) > 0 else 0
    sharpe_ratio = np.mean(profits) / np.std(profits) * np.sqrt(252) if profits and np.std(profits) > 1e-10 else 0

    return {
        'total_profit': total_profit,
        'num_trades': num_trades,
        'win_rate': win_rate,
        'avg_profit': avg_profit,
        'max_drawdown': max_drawdown,
        'sharpe_ratio': sharpe_ratio,
        'positions': positions
    }

# Grafik oluşturma
def plot_pair_analysis(pair_result, historical_data, backtest_results, save_path):
    fig, (ax1, ax2, ax3, ax4) = plt.subplots(4, 1, figsize=(12, 20))
    
    symbol1, symbol2 = pair_result['Pair'].split('-')
    
    norm_s1 = historical_data[symbol1] / historical_data[symbol1].iloc[0]
    norm_s2 = historical_data[symbol2] / historical_data[symbol2].iloc[0]
    ax1.plot(norm_s1.index, norm_s1, label=symbol1)
    ax1.plot(norm_s2.index, norm_s2, label=symbol2)
    ax1.set_title(f"Normalize Fiyatlar: {symbol1} vs {symbol2}")
    ax1.legend()
    ax1.grid(True)

    spread = pair_result['spread']
    zscore = pair_result['zscore']
    hedge_ratio = pair_result.get('hedge_ratio', 1.0)

    ax2.plot(spread.index, spread)
    ax2.axhline(y=spread.mean(), color='r', linestyle='--')
    ax2.set_title(f"Spread ({symbol1} - {hedge_ratio:.4f} * {symbol2})")
    ax2.grid(True)

    ax3.plot(zscore.index, zscore, label='Z-Score')
    ax3.axhline(y=ZSCORE_THRESHOLD, color='r', linestyle='--', label=f'Üst Eşik ({ZSCORE_THRESHOLD})')
    ax3.axhline(y=-ZSCORE_THRESHOLD, color='g', linestyle='--', label=f'Alt Eşik ({-ZSCORE_THRESHOLD})')
    ax3.axhline(y=ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--', label=f'Kapanma Eşiği (±{ZSCORE_CLOSE_THRESHOLD})')
    ax3.axhline(y=-ZSCORE_CLOSE_THRESHOLD, color='orange', linestyle='--')
    
    positions = backtest_results['positions']
    long_signals = positions[positions[symbol1] == 1].index
    if not long_signals.empty:
        ax3.scatter(long_signals, zscore.loc[long_signals], color='green', marker='^', s=100, label='Long Spread')
    short_signals = positions[positions[symbol1] == -1].index
    if not short_signals.empty:
        ax3.scatter(short_signals, zscore.loc[short_signals], color='red', marker='v', s=100, label='Short Spread')
    ax3.set_title(f"Z-Score (Mevcut: {pair_result['Current Z-Score']:.4f})")
    ax3.legend()
    ax3.grid(True)

    ax4.plot(positions['cumulative_profit'].index, positions['cumulative_profit'])
    ax4.set_title("Kümülatif Kâr/Zarar")
    ax4.grid(True)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

# Korelasyon matrisi
def create_correlation_matrix(historical_data):
    price_df = pd.DataFrame(historical_data)
    price_df = price_df.dropna(axis=1, how='any')
    if price_df.empty:
        logging.error("Korelasyon matrisi için yeterli veri yok.")
        return None
    corr_matrix = price_df.corr()
    plt.figure(figsize=(12, 10))
    mask = np.triu(np.ones_like(corr_matrix, dtype=bool))
    sns.heatmap(corr_matrix, mask=mask, annot=True, cmap='coolwarm', fmt='.2f')
    plt.title('Futures Coinleri Korelasyon Matrisi')
    plt.tight_layout()
    save_path = os.path.join(RESULTS_DIR, 'correlation_matrix.png')
    plt.savefig(save_path, dpi=300)
    plt.close()
    return corr_matrix

# Performans karşılaştırma grafiği
def plot_performance_comparison(results_df):
    plt.figure(figsize=(12, 8))
    sns.barplot(x='Pair', y='Total Profit', data=results_df.head(10))
    plt.title('En İyi 10 Pairs Trading Stratejisi Kâr Karşılaştırması')
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(os.path.join(RESULTS_DIR, 'profit_comparison.png'), dpi=300)
    plt.close()

# Ana fonksiyon
def main():
    print("Futures Pairs Trading Analizi")
    print("=" * 50)

    days = 200  # Varsayılan olarak 200 gün
    top_symbols = get_futures_symbols()
    print(f"En yüksek hacimli {len(top_symbols)} futures coin: {', '.join(top_symbols)}")

    historical_data = fetch_all_historical_data(top_symbols, days)
    if len(historical_data) < 2:
        print("Yeterli veri çekilemedi.")
        return

    corr_matrix = create_correlation_matrix(historical_data)
    if corr_matrix is None:
        print("Korelasyon matrisi oluşturulamadı.")
        return
    print(f"Korelasyon matrisi kaydedildi: {os.path.join(RESULTS_DIR, 'correlation_matrix.png')}")

    valid_symbols = list(corr_matrix.index)
    pairs = [(s1, s2) for i, s1 in enumerate(valid_symbols) for s2 in valid_symbols[i+1:] if corr_matrix.loc[s1, s2] >= MIN_CORRELATION]
    print(f"Analiz edilecek {len(pairs)} çift bulundu.")

    results = []
    for symbol1, symbol2 in pairs:
        result = analyze_pair(historical_data[symbol1], historical_data[symbol2], symbol1, symbol2)
        if result:
            backtest = backtest_strategy(result)
            volatility_s1 = np.std(np.diff(historical_data[symbol1]) / historical_data[symbol1][:-1]) * np.sqrt(252)
            volatility_s2 = np.std(np.diff(historical_data[symbol2]) / historical_data[symbol2][:-1]) * np.sqrt(252)
            avg_volatility = (volatility_s1 + volatility_s2) / 2
            safety_score = sum([
                3 if avg_volatility < 0.5 else 2 if avg_volatility < 1.0 else 1 if avg_volatility < 1.5 else 0,
                3 if abs(result['correlation']) > 0.8 else 2 if abs(result['correlation']) > 0.6 else 1,
                3 if result['pvalue'] < 0.01 else 2 if result['pvalue'] < 0.05 else 1
            ])
            profitability_score = sum([
                3 if result['pvalue'] < 0.05 else 0,
                2 if backtest['sharpe_ratio'] > 1 else 0,
                1 if backtest['total_profit'] > 10 else 0,
                1 if backtest['win_rate'] > 55 else 0,
                3 if abs(result['current_zscore']) > ZSCORE_THRESHOLD else 0
            ])
            total_score = profitability_score * 0.7 + safety_score * 0.3
            recommendation = "Nötr"
            action = ""
            if abs(result['current_zscore']) > ZSCORE_THRESHOLD:
                recommendation = "İşlem Aç"
                action = f"{symbol1} {'SHORT' if result['current_zscore'] > 0 else 'LONG'}, {symbol2} {'LONG' if result['current_zscore'] > 0 else 'SHORT'}"
            results.append({
                'Pair': f"{symbol1}-{symbol2}",
                'Correlation': result['correlation'],
                'P-Value': result['pvalue'],
                'Current Z-Score': result['current_zscore'],
                'Winning Rate (%)': backtest['win_rate'],
                'Sharpe Ratio': backtest['sharpe_ratio'],
                'Total Profit': backtest['total_profit'],
                'Max Drawdown': backtest['max_drawdown'],
                'Risk/Reward': result['risk_reward_ratio'],
                'Recommendation': recommendation,
                'Action': action,
                'Profitability Score': profitability_score,
                'Safety Score': safety_score,
                'Total Score': total_score,
                'Price1': historical_data[symbol1].iloc[-1],
                'Price2': historical_data[symbol2].iloc[-1],
                'Volatility': avg_volatility,
                'Backtest': backtest,
                'spread': result['spread'],
                'zscore': result['zscore'],
                'hedge_ratio': result['hedge_ratio']
            })

    if not results:
        print("Uygun çift bulunamadı.")
        return

    results_df = pd.DataFrame(results).sort_values('Total Score', ascending=False)
    top_5 = results_df.head(5)

    table_data = []
    for idx, row in top_5.iterrows():
        table_data.append([
            idx + 1,
            row['Pair'],
            f"{Fore.LIGHTBLUE_EX if abs(row['Correlation']) > 0.7 else Fore.LIGHTBLACK_EX}{row['Correlation']:.4f}{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if row['P-Value'] < 0.05 else Fore.LIGHTRED_EX}{row['P-Value']:.6f}{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if abs(row['Current Z-Score']) > 2.0 else Fore.LIGHTRED_EX}{row['Current Z-Score']:.4f}{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if row['Winning Rate (%)'] > 60 else Fore.LIGHTRED_EX}{row['Winning Rate (%)']:.2f}%{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if row['Sharpe Ratio'] > 1.0 else Fore.LIGHTRED_EX}{row['Sharpe Ratio']:.4f}{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if row['Total Profit'] > 20 else Fore.LIGHTRED_EX}{row['Total Profit']:.4f}%{Style.RESET_ALL}",
            f"{Fore.LIGHTBLUE_EX if row['Recommendation'] == 'İşlem Aç' else Fore.LIGHTBLACK_EX}{row['Recommendation']}{Style.RESET_ALL}",
            row['Action'],
            f"{row['Total Score']:.2f}"
        ])

    print("\n" + "="*120)
    print("FUTURES - EN KARLI 5 PAIRS TRADING FIRSATI")
    print("="*120)
    print(tabulate(table_data, headers=["Sıra", "Pair", "Korelasyon", "P-Value", "Z-Score", "Kazanma Oranı", "Sharpe Ratio", "Toplam Getiri", "Tavsiye", "İşlem", "Toplam Skor"], tablefmt="grid"))

    for idx, row in top_5.iterrows():
        pair = row['Pair']
        save_path = os.path.join(RESULTS_DIR, f"{pair}_analysis.png")
        plot_pair_analysis(row, historical_data, row['Backtest'], save_path)
        print(f"Grafik kaydedildi: {save_path}")

    plot_performance_comparison(results_df)
    print(f"Performans karşılaştırma grafiği kaydedildi: {os.path.join(RESULTS_DIR, 'profit_comparison.png')}")

    print("\n" + "="*120)
    print("DETAYLI İŞLEM TALİMATLARI")
    print("="*120)
    for idx, row in top_5.iterrows():
        leverage = min(5, 10 / abs(row['Current Z-Score'])) if abs(row['Current Z-Score']) > 0 else 3
        leverage = max(2, min(round(leverage), 10))
        print(f"\n{idx+1}. {row['Pair']} (Skor: {row['Total Score']:.2f}):")
        print(f"   Z-Score: {row['Current Z-Score']:.4f}")
        if row['Recommendation'] == 'İşlem Aç':
            short_symbol, long_symbol = row['Action'].split(', ')
            short_symbol = short_symbol.split()[0]
            long_symbol = long_symbol.split()[0]
            short_price = row['Price1'] if short_symbol == row['Pair'].split('-')[0] else row['Price2']
            long_price = row['Price2'] if long_symbol == row['Pair'].split('-')[1] else row['Price1']
            print(f"   a. {short_symbol}/USDT SHORT: {short_price:.4f}")
            print(f"   b. {long_symbol}/USDT LONG: {long_price:.4f}")
            print(f"   c. Kaldıraç: {leverage}x")
            print(f"   d. Kapatma: Z-Score 0.5’e ulaşırsa")
            print(f"   e. Stop-Loss: Z-Score {3.0 if row['Current Z-Score'] > 0 else -3.0:.1f}")
        else:
            print(f"   İşlem önerilmiyor.")

if __name__ == "__main__":
    main()